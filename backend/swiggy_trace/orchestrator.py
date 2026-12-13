"""9-stage agent state machine orchestrator with real-vs-synthetic provenance and audit log."""

import json
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

import joblib
import numpy as np

from swiggy_trace.ai_agent import run_agent_analysis, verify_remediation_in_sandbox
from swiggy_trace.ast_analyzer import map_changes_to_symbols, parse_repository_ast
from swiggy_trace.config import AUDIT_LOG_DIR, ML_ARTIFACTS_DIR, SYNTHETIC_REPO_PATH
from swiggy_trace.coverage_analyzer import (
    CoverageMap,
    analyze_coverage_impact,
    collect_per_test_coverage,
    compute_static_runtime_fusion_score,
)
from swiggy_trace.dependency_graph import (
    build_dependency_graph,
    compute_graph_structural_metrics,
    precompute_reachability_map,
    serialize_impact_subgraph,
)
from swiggy_trace.evidence_retriever import retrieve_evidence_for_test
from swiggy_trace.explainability import compute_batch_shap_attributions
from swiggy_trace.explainer import build_grounded_explanation
from swiggy_trace.features import (
    build_features_for_test,
    compute_deterministic_dependency_score,
    compute_hybrid_score,
    feature_vector_to_list,
)
from swiggy_trace.git_diff import parse_unified_diff
from swiggy_trace.ml_pipeline import load_or_train_ml_bundle
from swiggy_trace.mlops import record_execution_feedback
from swiggy_trace.models import (
    AgentStage,
    AnalysisRun,
    AnalyzeRequest,
    ApprovalRequest,
    AuditEvent,
    GraphMetrics,
    RemediationApprovalRequest,
    TestRiskPrediction,
)
from swiggy_trace.real_repo_registry import (
    extract_commit_source_diff,
    get_registered_repos,
    get_repo_descriptor,
)
from swiggy_trace.sandbox_executor import copy_repo_to_sandbox, execute_tests_in_sandbox
from swiggy_trace.scenarios import get_scenario_by_id
from swiggy_trace.security import scan_text_security, validate_diff_input, validate_test_nodeids
from swiggy_trace.test_discovery import discover_tests
from swiggy_trace.test_proposer import propose_regression_tests


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class TraceOrchestrator:
    """Manages runs through INSPECT -> PARSE -> TRACE -> RETRIEVE -> SCORE -> EXPLAIN -> APPROVE -> EXECUTE -> REPORT."""

    def __init__(
        self,
        repo_root: Path = SYNTHETIC_REPO_PATH,
        artifacts_dir: Path = ML_ARTIFACTS_DIR,
        audit_dir: Path = AUDIT_LOG_DIR,
    ) -> None:
        self.repo_root = repo_root
        self.artifacts_dir = artifacts_dir
        self.audit_dir = audit_dir
        self.audit_dir.mkdir(parents=True, exist_ok=True)
        self._runs: Dict[str, AnalysisRun] = {}
        self._raw_execution_diffs: Dict[str, str] = {}
        self._load_persisted_runs()

    def _run_file(self, run_id: str) -> Path:
        return self.audit_dir / f"{run_id}.json"

    def _persist_run(self, run: AnalysisRun) -> None:
        self._runs[run.run_id] = run
        self._run_file(run.run_id).write_text(run.model_dump_json(indent=2), encoding="utf-8")

    def _load_persisted_runs(self) -> None:
        for fp in sorted(self.audit_dir.glob("run-*.json")):
            try:
                run = AnalysisRun.model_validate_json(fp.read_text(encoding="utf-8"))
                self._runs[run.run_id] = run
            except Exception:
                continue

    def _record_stage(
        self,
        run: AnalysisRun,
        stage: AgentStage,
        status: str,
        message: str,
        details: Optional[dict] = None,
    ) -> None:
        run.current_stage = stage
        if status == "COMPLETED" and stage not in run.completed_stages:
            run.completed_stages.append(stage)
        run.audit_log.append(
            AuditEvent(
                timestamp_utc=_utc_now(),
                stage=stage,
                status=status,  # type: ignore[arg-type]
                message=message,
                details=details or {},
            )
        )

    def _load_real_ml_bundle(self) -> tuple[Optional[dict], Optional[dict]]:
        model_path = self.artifacts_dir / "real_trained_models.joblib"
        report_path = self.artifacts_dir / "real_evaluation_report.json"
        if model_path.exists() and report_path.exists():
            return joblib.load(model_path), json.loads(report_path.read_text(encoding="utf-8"))
        return None, None

    def _resolve_repo_for_run(self, repo_id: str):
        repos = get_registered_repos()
        if repo_id in repos:
            return repos[repo_id]
        if repo_id == "synthetic-swiggy-demo":
            return get_repo_descriptor("synthetic-swiggy-demo")
        raise ValueError(f"Unknown repository: {repo_id}")

    def list_runs(self) -> List[AnalysisRun]:
        return sorted(self._runs.values(), key=lambda r: r.created_at_utc, reverse=True)

    def get_run(self, run_id: str) -> Optional[AnalysisRun]:
        return self._runs.get(run_id)

    def start_analysis(self, req: AnalyzeRequest) -> AnalysisRun:
        """Execute stages INSPECT through EXPLAIN and pause at mandatory human APPROVE gate."""
        repo_desc = self._resolve_repo_for_run(req.repo_id)
        # Allow test overrides when custom repo_root is passed to orchestrator
        effective_repo_path = (
            self.repo_root if req.repo_id == "synthetic-swiggy-demo" else repo_desc.path
        )

        raw_diff = req.raw_diff or ""
        title = req.title or f"{repo_desc.display_name} Change Analysis"
        scenario_id = req.scenario_id
        commit_sha = req.commit_sha
        parent_sha: Optional[str] = None

        if commit_sha:
            if repo_desc.dataset_source != "real_oss" and not raw_diff.strip():
                raise ValueError("Commit SHA extraction is configured for real_oss repositories.")
            parent_sha, raw_diff = extract_commit_source_diff(repo_desc, commit_sha, source_only=True)
            title = req.title or f"[{repo_desc.repo_id}] Commit {commit_sha[:8]}"
            if not raw_diff.strip():
                raise ValueError(f"Commit {commit_sha[:8]} has no diff inside {repo_desc.source_subdir}/.")
        elif scenario_id and not raw_diff.strip():
            sc = get_scenario_by_id(scenario_id, effective_repo_path)
            if not sc:
                raise ValueError(f"Unknown scenario_id: {scenario_id}")
            raw_diff = sc["raw_diff"]
            title = req.title or sc["title"]

        is_synthetic = repo_desc.dataset_source == "synthetic"
        real_bundle, real_report = self._load_real_ml_bundle()
        real_gate = (real_report or {}).get("decision_gate", {})
        ml_validation_status = (
            "SYNTHETIC_DEMO_ONLY"
            if is_synthetic
            else real_gate.get("ml_validation_status", "EXPERIMENTAL_RETAIN_DETERMINISTIC_CORE")
        )
        primary_scoring_basis = "synthetic_demo_ml" if is_synthetic else "deterministic_core"

        run_id = f"run-{uuid.uuid4().hex[:10]}"
        masked_diff, security_report = scan_text_security(raw_diff)
        validation_errors = validate_diff_input(raw_diff)
        security_report.validation_errors = validation_errors
        self._raw_execution_diffs[run_id] = raw_diff

        run = AnalysisRun(
            run_id=run_id,
            created_at_utc=_utc_now(),
            title=title,
            repo_id=repo_desc.repo_id,
            repo_display_name=repo_desc.display_name,
            dataset_source=repo_desc.dataset_source,  # type: ignore[arg-type]
            license_name=repo_desc.license_name,
            commit_sha=commit_sha,
            parent_sha=parent_sha,
            scenario_id=scenario_id,
            is_synthetic_demo=is_synthetic,
            ml_validation_status=ml_validation_status,
            primary_scoring_basis=primary_scoring_basis,  # type: ignore[arg-type]
            current_stage=AgentStage.INSPECT,
            model_used=req.model_name,
            raw_diff=masked_diff,
            security_scan=security_report,
        )

        # Stage 1: INSPECT
        self._record_stage(
            run,
            AgentStage.INSPECT,
            "ENTERED",
            f"Inspecting diff for {repo_desc.display_name} (source={repo_desc.dataset_source}).",
            {"repo_id": repo_desc.repo_id, "commit_sha": commit_sha, "parent_sha": parent_sha},
        )
        if validation_errors:
            self._record_stage(
                run,
                AgentStage.INSPECT,
                "FAILED",
                "; ".join(validation_errors),
                {"validation_errors": validation_errors},
            )
            run.error_message = "; ".join(validation_errors)
            self._persist_run(run)
            return run

        try:
            file_changes = parse_unified_diff(raw_diff, repo_root=effective_repo_path)
        except Exception as exc:
            err = f"Diff inspection failed: {exc}"
            self._record_stage(run, AgentStage.INSPECT, "FAILED", err)
            run.error_message = err
            self._persist_run(run)
            return run

        run.file_changes = file_changes
        self._record_stage(
            run,
            AgentStage.INSPECT,
            "COMPLETED",
            f"Validated {len(file_changes)} changed file(s).",
            {
                "files": [fc.file_path for fc in file_changes],
                "secrets_redacted": security_report.secrets_redacted_count,
                "injection_warnings": len(security_report.prompt_injection_warnings),
            },
        )

        # Checkout parent commit snapshot if analyzing a historical Git commit so AST & evidence match pre-change state
        with tempfile.TemporaryDirectory(prefix="st_inspect_") as tmp_dir:
            if parent_sha:
                inspect_root = Path(tmp_dir) / "parent_snapshot"
                copy_repo_to_sandbox(effective_repo_path, inspect_root, base_commit_sha=parent_sha)
            else:
                inspect_root = effective_repo_path

            # Stage 2: PARSE
            self._record_stage(
                run,
                AgentStage.PARSE,
                "ENTERED",
                "Parsing Python AST symbols and mapping diff hunks.",
            )
            parsed_ast = parse_repository_ast(inspect_root)
            file_changes, changed_symbol_ids = map_changes_to_symbols(file_changes, parsed_ast)
            run.file_changes = file_changes
            self._record_stage(
                run,
                AgentStage.PARSE,
                "COMPLETED",
                f"Mapped {len(changed_symbol_ids)} changed AST symbol(s) across {len(parsed_ast.symbols)} repository symbols.",
                {"changed_symbols": sorted(changed_symbol_ids), "parse_warnings": parsed_ast.parse_warnings},
            )

            # Stage 3: TRACE
            self._record_stage(
                run,
                AgentStage.TRACE,
                "ENTERED",
                "Building traceable dependency graph and discovering tests.",
            )
            changed_files = {fc.file_path for fc in file_changes}
            graph = build_dependency_graph(parsed_ast, changed_symbol_ids, changed_files)
            discovered_tests = discover_tests(parsed_ast)
            reach_map = precompute_reachability_map(graph, changed_symbol_ids)

            affected_services = {fc.service for fc in file_changes}
            for t in discovered_tests:
                if any(t.symbol_id in dists for dists in reach_map.values()):
                    affected_services.add(t.service)

            self._record_stage(
                run,
                AgentStage.TRACE,
                "COMPLETED",
                f"Discovered {len(discovered_tests)} tests and traced {len(graph.edges)} AST edges across {len(affected_services)} module/service group(s).",
                {"affected_services": sorted(affected_services), "total_tests": len(discovered_tests)},
            )

            # Stage 3b: Runtime pytest-cov collection inside isolated sandbox (bounded & optional)
            cov_map = CoverageMap()
            if req.collect_coverage and discovered_tests:
                scoped_targets = None
                if len(discovered_tests) > 350:
                    # On large repos like click, scope pre-execution coverage to same-service/connected test files
                    scoped_files = sorted(
                        {
                            t.file_path
                            for t in discovered_tests
                            if t.service in affected_services
                            or any(t.symbol_id in dists for dists in reach_map.values())
                        }
                    )[:25]
                    if scoped_files:
                        scoped_targets = scoped_files
                cov_map = collect_per_test_coverage(
                    repo_root=inspect_root,
                    source_subdir=repo_desc.source_subdir,
                    test_targets=scoped_targets,
                    timeout_seconds=18 if len(discovered_tests) > 350 else 15,
                )
            coverage_summary = analyze_coverage_impact(file_changes, parsed_ast, cov_map)
            run.coverage_summary = coverage_summary

            # Stage 5a: Feature engineering first so evidence retrieval focuses on relevant + ranked tests cleanly
            feature_rows = []
            meta_rows = []
            if is_synthetic:
                synth_bundle, _ = load_or_train_ml_bundle(effective_repo_path, self.artifacts_dir)
                hist_stats = synth_bundle.get("inference_history_stats", {})
                active_model = synth_bundle["models"][req.model_name]
            else:
                hist_stats = {}
                active_model = real_bundle["models"][req.model_name] if real_bundle else None

            for t in discovered_tests:
                # Only compute full path lists for connected tests to keep large repos (<1s) fast
                fv, dist, paths, direct_syms = build_features_for_test(
                    test=t,
                    file_changes=file_changes,
                    changed_symbol_ids=changed_symbol_ids,
                    parsed_ast=parsed_ast,
                    graph=graph,
                    affected_services=affected_services,
                    historical_stats=hist_stats,
                    reachability_map=reach_map,
                    include_paths=True,
                )
                feature_rows.append(feature_vector_to_list(fv))
                meta_rows.append((t, fv, dist, paths, direct_syms))

            # Stage 4: RETRIEVE (retrieve verbatim snippets for connected tests + top disconnected sample)
            self._record_stage(
                run,
                AgentStage.RETRIEVE,
                "ENTERED",
                "Retrieving verbatim line-cited source and test evidence snippets.",
            )
            evidence_cache = {}
            total_snippets = 0
            # Sort indices so connected tests always get evidence retrieval first
            ordered_indices = sorted(
                range(len(meta_rows)), key=lambda idx: (meta_rows[idx][2], meta_rows[idx][0].test_nodeid)
            )
            for rank_i, idx in enumerate(ordered_indices):
                t, fv, dist, paths, _ = meta_rows[idx]
                if dist < 99 or rank_i < 25:
                    snips = retrieve_evidence_for_test(
                        repo_root=inspect_root,
                        parsed_ast=parsed_ast,
                        graph=graph,
                        test_symbol_id=t.symbol_id,
                        dependency_paths=paths,
                        changed_symbol_ids=changed_symbol_ids,
                    )
                else:
                    snips = []
                evidence_cache[t.test_nodeid] = snips
                total_snippets += len(snips)

            self._record_stage(
                run,
                AgentStage.RETRIEVE,
                "COMPLETED",
                f"Retrieved {total_snippets} line-cited code and test snippets.",
            )

        # Stage 5: SCORE
        self._record_stage(
            run,
            AgentStage.SCORE,
            "ENTERED",
            (
                f"Scoring {len(discovered_tests)} tests: primary core = {primary_scoring_basis}, "
                f"ML status = {ml_validation_status}."
            ),
        )
        X_pred = np.array(feature_rows, dtype=float)
        if active_model is not None and len(feature_rows) > 0:
            ml_probs = active_model.predict_proba(X_pred)[:, 1]
            shap_attrs_all, shap_bases_all, shap_method = compute_batch_shap_attributions(
                active_model, X_pred, top_k=5
            )
        else:
            ml_probs = np.zeros(len(feature_rows), dtype=float)
            shap_attrs_all = [[] for _ in feature_rows]
            shap_bases_all = [None for _ in feature_rows]
            shap_method = "unavailable"

        predictions: List[TestRiskPrediction] = []
        score_by_symbol: Dict[str, float] = {}

        for idx, (t, fv, dist, paths, direct_syms) in enumerate(meta_rows):
            ml_prob = round(float(ml_probs[idx]), 4)
            det_score = compute_deterministic_dependency_score(fv)

            runtime_hits = coverage_summary.runtime_hit_tests.get(t.test_nodeid, 0)
            fusion_score = compute_static_runtime_fusion_score(
                det_score,
                runtime_covered_lines=runtime_hits,
                total_changed_lines=max(1, coverage_summary.total_changed_lines_checked),
            )

            if is_synthetic:
                # Synthetic demo mode shows blended hybrid score clearly labeled synthetic;
                # runtime coverage hit upgrades fusion_score & recommendation when static AST missed it.
                display_score = max(compute_hybrid_score(ml_prob, det_score, fv), fusion_score if runtime_hits > 0 else 0.0)
                scoring_basis = "synthetic_demo"
                ml_experimental = True
            else:
                # Real OSS mode: Decision Gate retains deterministic AST+coverage core as reliable core;
                # ML score is reported transparently as experimental without overriding deterministic triage.
                display_score = fusion_score if coverage_summary.collected else det_score
                scoring_basis = "deterministic_core"
                ml_experimental = ml_validation_status != "VALIDATED_REAL_DATA"

            if display_score >= 0.55 or (dist <= 2 and not fv.diff_is_comment_or_docstring_only and display_score >= 0.35):
                tier = "HIGH"
            elif display_score >= 0.25 or runtime_hits > 0 or (dist <= 4 and not fv.diff_is_comment_or_docstring_only):
                tier = "MEDIUM"
            else:
                tier = "LOW"

            confidence = (
                "HIGH"
                if (dist < 99 and len(evidence_cache[t.test_nodeid]) >= 2) or (runtime_hits > 0 and dist < 99)
                else ("MODERATE" if dist < 99 or runtime_hits > 0 or fv.is_same_service else "LOW_UNCERTAIN")
            )

            recommended = tier in ("HIGH", "MEDIUM")
            g_metrics_dict = compute_graph_structural_metrics(
                graph=graph,
                changed_symbol_ids=changed_symbol_ids,
                test_symbol_id=t.symbol_id,
                reachability_map=reach_map,
            )
            score_by_symbol[t.symbol_id] = display_score
            predictions.append(
                TestRiskPrediction(
                    test_nodeid=t.test_nodeid,
                    test_name=t.test_name,
                    file_path=t.file_path,
                    service=t.service,
                    ml_failure_prob=ml_prob,
                    deterministic_score=det_score,
                    hybrid_score=display_score,
                    fusion_score=fusion_score,
                    runtime_covered_lines=runtime_hits,
                    runtime_coverage_hit=runtime_hits > 0,
                    graph_metrics=GraphMetrics(**g_metrics_dict),
                    feature_attributions=shap_attrs_all[idx],
                    shap_base_value=shap_bases_all[idx],
                    shap_method=shap_method,
                    scoring_basis=scoring_basis,  # type: ignore[arg-type]
                    ml_is_experimental=ml_experimental,
                    confidence_level=confidence,  # type: ignore[arg-type]
                    risk_tier=tier,  # type: ignore[arg-type]
                    min_dep_distance=dist,
                    dependency_paths=paths,
                    direct_changed_symbols=direct_syms,
                    features=fv,
                    evidence=evidence_cache[t.test_nodeid],
                    recommended_for_run=recommended,
                )
            )

        predictions.sort(
            key=lambda p: (p.deterministic_score if not is_synthetic else p.hybrid_score, -p.min_dep_distance),
            reverse=True,
        )
        # Bound UI payload to top 120 tests on very large repos like Click while preserving all flagged tests
        flagged_or_top = [p for p in predictions if p.risk_tier in ("HIGH", "MEDIUM")]
        low_tail = [p for p in predictions if p.risk_tier == "LOW"]
        max_total = max(len(flagged_or_top) + 30, 100)
        trimmed_predictions = (flagged_or_top + low_tail)[:max_total]

        run.dependency_graph = serialize_impact_subgraph(
            graph=graph,
            changed_symbol_ids=changed_symbol_ids,
            affected_test_scores=score_by_symbol,
            parse_warnings=parsed_ast.parse_warnings,
        )
        # Keep graph test nodes manageable on very large repos (keep all connected + top 30)
        if len(run.dependency_graph.nodes) > 180:
            keep_ids = {row[0].symbol_id for row in meta_rows if row[2] < 99}
            kept_nodes = [
                n
                for n in run.dependency_graph.nodes
                if n.node_type != "test" or n.id in keep_ids or (n.risk_score or 0) >= 0.25
            ][:180]
            kept_set = {n.id for n in kept_nodes}
            run.dependency_graph.nodes = kept_nodes
            run.dependency_graph.edges = [
                e for e in run.dependency_graph.edges if e.source in kept_set and e.target in kept_set
            ]

        self._record_stage(
            run,
            AgentStage.SCORE,
            "COMPLETED",
            f"Scored {len(predictions)} tests ({sum(1 for p in predictions if p.risk_tier == 'HIGH')} HIGH, {sum(1 for p in predictions if p.risk_tier == 'MEDIUM')} MEDIUM) via {primary_scoring_basis}.",
        )

        # Stage 6: EXPLAIN
        self._record_stage(run, AgentStage.EXPLAIN, "ENTERED", "Generating evidence-grounded explanations.")
        for p in trimmed_predictions:
            summary, reasons, uncertainty = build_grounded_explanation(
                test_nodeid=p.test_nodeid,
                service=p.service,
                ml_prob=p.ml_failure_prob,
                det_score=p.deterministic_score,
                hybrid_score=p.hybrid_score,
                min_dep_distance=p.min_dep_distance,
                dependency_paths=p.dependency_paths,
                fv=p.features,
                evidence=p.evidence,
            )
            if not is_synthetic and p.ml_is_experimental:
                reasons.append(
                    f"Provenance: Scored via deterministic AST+coverage core (ML model status: {ml_validation_status})."
                )
            if p.runtime_coverage_hit:
                reasons.append(
                    f"Runtime pytest-cov confirmed this test executes {p.runtime_covered_lines} changed line(s)."
                )
            p.explanation_summary = summary
            p.explanation_reasons = reasons
            p.uncertainty_note = uncertainty
        run.predictions = trimmed_predictions
        run.proposed_tests = propose_regression_tests(
            repo_root=inspect_root,
            file_changes=file_changes,
            parsed_ast=parsed_ast,
            coverage_summary=coverage_summary,
        )
        run.agent_analysis = run_agent_analysis(run, preferred_provider=req.agent_provider)
        self._record_stage(
            run,
            AgentStage.EXPLAIN,
            "COMPLETED",
            f"Completed evidence-grounded explanations via {run.agent_analysis.provider_used}.",
            {"provider": run.agent_analysis.provider_used, "proposed_tests": len(run.proposed_tests)},
        )

        # Stage 7: APPROVE (pause for mandatory human approval)
        self._record_stage(
            run,
            AgentStage.APPROVE,
            "BLOCKED",
            "Awaiting explicit human approval before sandbox test execution.",
            {"recommended_tests": [p.test_nodeid for p in trimmed_predictions if p.recommended_for_run]},
        )
        self._persist_run(run)
        return run

    def submit_approval(self, run_id: str, approval: ApprovalRequest) -> AnalysisRun:
        """Process human approval decision and, if approved, execute bounded tests in sandbox."""
        run = self._runs.get(run_id)
        if not run:
            raise KeyError(f"Run not found: {run_id}")
        if run.error_message:
            raise ValueError(f"Cannot approve failed run: {run.error_message}")
        if run.current_stage != AgentStage.APPROVE or run.approval_status != "PENDING":
            raise ValueError(
                f"Run {run_id} is in stage {run.current_stage.value} with approval_status={run.approval_status}; "
                "approval is only valid while APPROVE is PENDING."
            )

        run.approval_record = approval
        if approval.decision == "REJECT":
            run.approval_status = "REJECTED"
            self._record_stage(
                run,
                AgentStage.APPROVE,
                "REJECTED",
                f"Execution rejected by {approval.reviewer}.",
                {"notes": approval.notes},
            )
            self._persist_run(run)
            return run

        nodeid_errors = validate_test_nodeids(approval.approved_tests)
        if nodeid_errors:
            raise ValueError("; ".join(nodeid_errors))

        run.approval_status = "APPROVED"
        self._record_stage(
            run,
            AgentStage.APPROVE,
            "COMPLETED",
            f"Approved {len(approval.approved_tests)} test(s) by {approval.reviewer}.",
            {"approved_tests": approval.approved_tests, "notes": approval.notes},
        )

        repo_desc = self._resolve_repo_for_run(run.repo_id)
        effective_repo_path = (
            self.repo_root if run.repo_id == "synthetic-swiggy-demo" else repo_desc.path
        )

        # Stage 8: EXECUTE
        self._record_stage(
            run,
            AgentStage.EXECUTE,
            "ENTERED",
            f"Executing {len(approval.approved_tests)} approved test(s) inside isolated sandbox.",
        )
        exec_diff = self._raw_execution_diffs.get(run_id, run.raw_diff)
        exec_report = execute_tests_in_sandbox(
            raw_diff=exec_diff,
            approved_tests=approval.approved_tests,
            predictions=run.predictions,
            repo_root=effective_repo_path,
            timeout_seconds=30 if run.dataset_source == "real_oss" else 15,
            base_commit_sha=run.parent_sha,
        )
        run.execution_report = exec_report
        self._record_stage(
            run,
            AgentStage.EXECUTE,
            "COMPLETED",
            f"Sandbox pytest exited with code {exec_report.exit_code} ({exec_report.passed_count} passed, {exec_report.failed_count} failed).",
            {
                "exit_code": exec_report.exit_code,
                "duration_ms": exec_report.duration_ms,
                "timed_out": exec_report.timed_out,
            },
        )

        # Refresh agent root-cause explanation & remediation proposal with post-execution evidence
        run.agent_analysis = run_agent_analysis(run)
        fb_count = record_execution_feedback(run, audit_dir=self.audit_dir)

        # Stage 9: REPORT
        self._record_stage(
            run,
            AgentStage.REPORT,
            "COMPLETED",
            "Generated final execution and prediction audit report.",
            {
                "run_precision_at_recommended": exec_report.run_precision_at_recommended,
                "run_recall_of_failures": exec_report.run_recall_of_failures,
                "feedback_outcomes_recorded": fb_count,
            },
        )
        self._persist_run(run)
        return run

    def submit_remediation_approval(
        self, run_id: str, approval: RemediationApprovalRequest
    ) -> AnalysisRun:
        """Enforce human approval before verifying a proposed remediation patch in sandbox."""
        run = self._runs.get(run_id)
        if not run:
            raise KeyError(f"Run not found: {run_id}")
        if not run.agent_analysis or not run.agent_analysis.proposed_remediation:
            raise ValueError(f"Run {run_id} has no proposed remediation to review.")

        rem = run.agent_analysis.proposed_remediation
        rem.reviewer = approval.reviewer
        rem.review_notes = approval.notes
        if approval.decision == "REJECT":
            rem.approval_status = "REJECTED"
            self._record_stage(
                run,
                AgentStage.REPORT,
                "REJECTED",
                f"Proposed remediation rejected by {approval.reviewer}.",
                {"remediation_id": rem.remediation_id},
            )
            self._persist_run(run)
            return run

        if rem.validation_errors:
            raise ValueError("; ".join(rem.validation_errors))

        tests_to_run = approval.tests_to_run or (
            [o.test_nodeid for o in (run.execution_report.outcomes if run.execution_report else [])]
            or [p.test_nodeid for p in run.predictions if p.recommended_for_run][:15]
        )
        repo_desc = self._resolve_repo_for_run(run.repo_id)
        effective_repo_path = (
            self.repo_root if run.repo_id == "synthetic-swiggy-demo" else repo_desc.path
        )
        verif = verify_remediation_in_sandbox(
            run=run,
            remediation=rem,
            repo_root=effective_repo_path,
            tests_to_run=tests_to_run,
            timeout_seconds=25,
        )
        rem.verification_report = verif
        rem.approval_status = "APPROVED_VERIFIED" if verif.exit_code == 0 else "APPROVED_FAILED"
        self._record_stage(
            run,
            AgentStage.REPORT,
            "COMPLETED",
            f"Remediation {rem.remediation_id} approved by {approval.reviewer} and verified in sandbox (exit={verif.exit_code}, {verif.passed_count} passed, {verif.failed_count} failed).",
            {"remediation_id": rem.remediation_id, "exit_code": verif.exit_code},
        )
        self._persist_run(run)
        return run
