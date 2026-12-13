"""Reproducible real-data extraction and differential label attribution pipeline."""

import hashlib
import io
import json
import subprocess
import sys
import tarfile
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from swiggy_trace.ast_analyzer import map_changes_to_symbols, parse_repository_ast
from swiggy_trace.dependency_graph import build_dependency_graph, precompute_reachability_map
from swiggy_trace.features import (
    FEATURE_COLUMNS,
    assert_no_feature_leakage,
    build_features_for_test,
    feature_vector_to_list,
)
from swiggy_trace.git_diff import parse_unified_diff
from swiggy_trace.real_repo_registry import (
    REAL_DATASET_DIR,
    RepoDescriptor,
    extract_commit_source_diff,
    get_registered_repos,
    list_repo_commits,
)
from swiggy_trace.sandbox_executor import _resolve_nodeid_from_junit, apply_unified_diff_in_directory
from swiggy_trace.security import sanitized_subprocess_env
from swiggy_trace.test_discovery import discover_tests


def _checkout_commit_to_dir(repo_path: Path, commit_sha: str, dest_dir: Path) -> None:
    """Export a clean snapshot of commit_sha using git archive without touching repo working tree."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        ["git", "archive", "--format=tar", commit_sha],
        cwd=str(repo_path),
        capture_output=True,
        timeout=30,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git archive failed for {commit_sha}: {proc.stderr.decode('utf-8', 'replace')}")
    with tarfile.open(fileobj=io.BytesIO(proc.stdout), mode="r:*") as tf:
        tf.extractall(dest_dir, filter="data")


def _run_pytest_junit(
    work_dir: Path,
    junit_path: Path,
    targets: Optional[List[str]] = None,
    timeout_seconds: int = 45,
) -> Tuple[int, bool, Dict[str, List[Tuple[str, float]]], str]:
    """Run pytest inside work_dir and aggregate JUnit results by base AST test nodeid."""
    pythonpath_entries = [str(work_dir)]
    if (work_dir / "src").is_dir():
        pythonpath_entries.insert(0, str(work_dir / "src"))

    cmd = [sys.executable, "-m", "pytest", "-q", "--no-header", f"--junitxml={junit_path}"]
    if targets:
        cmd.extend(targets)

    timed_out = False
    exit_code = -1
    err_summary = ""
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(work_dir),
            env=sanitized_subprocess_env(extra_pythonpath=pythonpath_entries),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
            shell=False,
            check=False,
        )
        exit_code = proc.returncode
        if exit_code in (2, 3, 4):  # pytest internal/usage/collection interruption
            err_summary = (proc.stderr or proc.stdout)[-800:]
    except subprocess.TimeoutExpired:
        timed_out = True
        err_summary = f"Timed out after {timeout_seconds}s"

    by_base: Dict[str, List[Tuple[str, float]]] = {}
    if junit_path.exists():
        try:
            tree = ET.parse(junit_path)
            root = tree.getroot()
            for tc in root.iter("testcase"):
                classname = tc.attrib.get("classname", "")
                name = tc.attrib.get("name", "")
                dur_ms = float(tc.attrib.get("time", "0") or 0.0) * 1000.0
                nodeid = _resolve_nodeid_from_junit(classname, name, work_dir)
                base_nodeid = nodeid.split("[", 1)[0]
                status = "PASSED"
                if tc.find("failure") is not None:
                    status = "FAILED"
                elif tc.find("error") is not None:
                    status = "ERROR"
                elif tc.find("skipped") is not None:
                    status = "SKIPPED"
                by_base.setdefault(base_nodeid, []).append((status, dur_ms))
        except ET.ParseError as exc:
            err_summary = f"JUnit XML parse error: {exc}"

    return exit_code, timed_out, by_base, err_summary


def _aggregate_status(cases: List[Tuple[str, float]]) -> Tuple[str, float]:
    """Reduce parametrized testcase statuses to a single AST test-function status."""
    if not cases:
        return "UNKNOWN", 0.0
    statuses = [s for s, _ in cases]
    avg_dur = sum(d for _, d in cases) / len(cases)
    if "ERROR" in statuses:
        return "ERROR", avg_dur
    if "FAILED" in statuses:
        return "FAILED", avg_dur
    if all(s == "SKIPPED" for s in statuses):
        return "SKIPPED", avg_dur
    if "PASSED" in statuses:
        return "PASSED", avg_dur
    return "UNKNOWN", avg_dur


def extract_real_repo_commits(
    repo: RepoDescriptor,
    max_commits: int = 35,
    timeout_seconds: int = 45,
) -> Dict[str, Any]:
    """
    Extract real (change, test) pairs with differential attribution from a real Git repo.
    Commits are processed in chronological order (oldest -> newest) so historical
    test statistics at commit t only depend on commits < t.
    """
    assert_no_feature_leakage(FEATURE_COLUMNS)
    recent_commits = list_repo_commits(repo, limit=max_commits + 15, source_only=True)
    # Reverse to chronological order (oldest -> newest)
    chronological = list(reversed(recent_commits))

    records: List[Dict[str, Any]] = []
    commit_summaries: List[Dict[str, Any]] = []
    label_counts: Dict[str, int] = {
        "CONFIRMED_PASS": 0,
        "CONFIRMED_CHANGE_FAILURE": 0,
        "UNRELATED_EXISTING_FAILURE": 0,
        "TEST_INFRASTRUCTURE_FAILURE": 0,
        "FLAKY_OR_NONDETERMINISTIC": 0,
        "SKIPPED_OR_UNKNOWN": 0,
    }
    seen_diff_hashes: Set[str] = set()
    duplicates_skipped = 0
    infra_commits_skipped = 0

    # Causal past-only history across processed commits in this repository
    history_counts: Dict[str, Dict[str, float]] = {}

    processed_commits = 0
    for c_meta in chronological:
        if processed_commits >= max_commits:
            break
        commit_sha = c_meta["sha"]
        try:
            parent_sha, src_diff = extract_commit_source_diff(repo, commit_sha, source_only=True)
        except Exception as exc:
            commit_summaries.append(
                {
                    "commit_sha": commit_sha,
                    "status": "SKIPPED_NO_PARENT",
                    "reason": str(exc),
                }
            )
            continue

        if not src_diff.strip():
            continue

        # Filter diff to .py files in source_subdir only
        diff_hash = hashlib.sha256(f"{repo.repo_id}:{src_diff}".encode("utf-8")).hexdigest()
        if diff_hash in seen_diff_hashes:
            duplicates_skipped += 1
            continue

        with tempfile.TemporaryDirectory(prefix=f"st_real_{repo.repo_id}_") as tmp:
            tmp_path = Path(tmp)
            parent_dir = tmp_path / "parent"
            patched_dir = tmp_path / "patched"

            try:
                _checkout_commit_to_dir(repo.path, parent_sha, parent_dir)
                file_changes = parse_unified_diff(src_diff, repo_root=parent_dir)
            except Exception as exc:
                commit_summaries.append(
                    {"commit_sha": commit_sha, "status": "SKIPPED_DIFF_PARSE", "reason": str(exc)}
                )
                continue

            py_changes = [fc for fc in file_changes if fc.file_path.endswith(".py")]
            if not py_changes:
                continue

            # 1. Baseline pytest execution on untouched parent P
            base_exit, base_to, base_cases, base_err = _run_pytest_junit(
                parent_dir, tmp_path / "base_junit.xml", timeout_seconds=timeout_seconds
            )
            if base_to or base_exit in (2, 3, 4) or not base_cases:
                infra_commits_skipped += 1
                label_counts["TEST_INFRASTRUCTURE_FAILURE"] += 1
                commit_summaries.append(
                    {
                        "commit_sha": commit_sha,
                        "status": "TEST_INFRASTRUCTURE_FAILURE",
                        "reason": f"Baseline parent {parent_sha[:8]} failed collection/infra (exit={base_exit}): {base_err}",
                    }
                )
                continue

            # 2. Apply ONLY src_diff onto a fresh copy of parent P -> P + src_diff
            _checkout_commit_to_dir(repo.path, parent_sha, patched_dir)
            try:
                apply_unified_diff_in_directory(src_diff, patched_dir)
            except Exception as exc:
                infra_commits_skipped += 1
                label_counts["TEST_INFRASTRUCTURE_FAILURE"] += 1
                commit_summaries.append(
                    {
                        "commit_sha": commit_sha,
                        "status": "TEST_INFRASTRUCTURE_FAILURE",
                        "reason": f"Patch application error: {exc}",
                    }
                )
                continue

            patch_exit, patch_to, patch_cases, patch_err = _run_pytest_junit(
                patched_dir, tmp_path / "patch_junit.xml", timeout_seconds=timeout_seconds
            )
            if patch_to or patch_exit in (2, 3, 4) or not patch_cases:
                infra_commits_skipped += 1
                label_counts["TEST_INFRASTRUCTURE_FAILURE"] += 1
                commit_summaries.append(
                    {
                        "commit_sha": commit_sha,
                        "status": "TEST_INFRASTRUCTURE_FAILURE",
                        "reason": f"Patched P+src_diff failed collection/infra (exit={patch_exit}): {patch_err}",
                    }
                )
                continue

            # 3. Parse parent P AST & build pre-execution dependency graph + features
            parsed_ast = parse_repository_ast(parent_dir)
            py_changes, changed_sym_ids = map_changes_to_symbols(py_changes, parsed_ast)
            changed_files = {fc.file_path for fc in py_changes}
            graph = build_dependency_graph(parsed_ast, changed_sym_ids, changed_files)
            discovered_tests = discover_tests(parsed_ast)
            if not discovered_tests:
                continue

            affected_services = {fc.service for fc in py_changes}
            past_stats: Dict[str, Dict[str, float]] = {}
            for t in discovered_tests:
                hc = history_counts.get(t.test_nodeid)
                if hc and hc["runs"] > 0:
                    past_stats[t.test_nodeid] = {
                        "fail_rate": hc["fails"] / hc["runs"],
                        "recent_streak": hc["streak"],
                        "avg_duration_ms": hc["dur_sum"] / hc["runs"],
                    }
                else:
                    past_stats[t.test_nodeid] = {
                        "fail_rate": 0.0,
                        "recent_streak": 0.0,
                        "avg_duration_ms": 10.0,
                    }

            # Identify candidate newly-failing tests (PASSED on P, FAILED on P + src_diff)
            candidate_regressions: List[str] = []
            test_attribution: Dict[str, Tuple[str, float]] = {}
            for t in discovered_tests:
                b_stat, b_dur = _aggregate_status(base_cases.get(t.test_nodeid, []))
                p_stat, p_dur = _aggregate_status(patch_cases.get(t.test_nodeid, []))
                if p_stat == "ERROR" or b_stat == "ERROR":
                    test_attribution[t.test_nodeid] = ("TEST_INFRASTRUCTURE_FAILURE", p_dur or b_dur)
                elif b_stat in ("FAILED",) and p_stat in ("FAILED",):
                    test_attribution[t.test_nodeid] = ("UNRELATED_EXISTING_FAILURE", p_dur)
                elif b_stat == "PASSED" and p_stat == "FAILED":
                    candidate_regressions.append(t.test_nodeid)
                    test_attribution[t.test_nodeid] = ("PENDING_VERIFY", p_dur)
                elif b_stat == "PASSED" and p_stat == "PASSED":
                    test_attribution[t.test_nodeid] = ("CONFIRMED_PASS", p_dur)
                else:
                    test_attribution[t.test_nodeid] = ("SKIPPED_OR_UNKNOWN", p_dur or b_dur)

            # 4. Reproducibility check: re-run candidate failing tests on P + src_diff
            verified_failing: Set[str] = set()
            flaky_tests: Set[str] = set()
            if candidate_regressions:
                _, _, verify_cases, _ = _run_pytest_junit(
                    patched_dir,
                    tmp_path / "verify_junit.xml",
                    targets=candidate_regressions,
                    timeout_seconds=timeout_seconds,
                )
                for nid in candidate_regressions:
                    v_stat, _ = _aggregate_status(verify_cases.get(nid, []))
                    if v_stat == "FAILED":
                        verified_failing.add(nid)
                        test_attribution[nid] = (
                            "CONFIRMED_CHANGE_FAILURE",
                            test_attribution[nid][1],
                        )
                    else:
                        flaky_tests.add(nid)
                        test_attribution[nid] = (
                            "FLAKY_OR_NONDETERMINISTIC",
                            test_attribution[nid][1],
                        )

            # First pass to compute affected_services blast radius using precomputed BFS reachability
            reach_map = precompute_reachability_map(graph, changed_sym_ids)
            for t in discovered_tests:
                if any(t.symbol_id in dists for dists in reach_map.values()):
                    affected_services.add(t.service)

            # Emit records & update causal past-only history
            confirmed_pos_this_commit = 0
            confirmed_neg_this_commit = 0
            for t in discovered_tests:
                attr, dur_ms = test_attribution[t.test_nodeid]
                label_counts[attr] = label_counts.get(attr, 0) + 1

                if attr in ("CONFIRMED_PASS", "CONFIRMED_CHANGE_FAILURE"):
                    label = 1 if attr == "CONFIRMED_CHANGE_FAILURE" else 0
                    if label == 1:
                        confirmed_pos_this_commit += 1
                    else:
                        confirmed_neg_this_commit += 1

                    fv, min_dist, dep_paths, _ = build_features_for_test(
                        test=t,
                        file_changes=py_changes,
                        changed_symbol_ids=changed_sym_ids,
                        parsed_ast=parsed_ast,
                        graph=graph,
                        affected_services=affected_services,
                        historical_stats=past_stats,
                        reachability_map=reach_map,
                        include_paths=False,
                    )
                    records.append(
                        {
                            "dataset_source": "real_oss",
                            "repo_id": repo.repo_id,
                            "license": repo.license_name,
                            "commit_index": processed_commits,
                            "commit_sha": commit_sha,
                            "parent_sha": parent_sha,
                            "committed_at": c_meta["committed_at"],
                            "commit_subject": c_meta["subject"],
                            "diff_hash": diff_hash,
                            "test_nodeid": t.test_nodeid,
                            "attribution": attr,
                            "label_fail": label,
                            "duration_ms": round(dur_ms, 2),
                            "min_dep_distance": min_dist,
                            "num_dep_paths": len(dep_paths),
                            "features": fv.model_dump(),
                        }
                    )

                    # Update causal history ONLY with confirmed outcomes AFTER commit t
                    hc = history_counts.setdefault(
                        t.test_nodeid, {"runs": 0.0, "fails": 0.0, "streak": 0.0, "dur_sum": 0.0}
                    )
                    hc["runs"] += 1.0
                    hc["dur_sum"] += dur_ms
                    if label == 1:
                        hc["fails"] += 1.0
                        hc["streak"] += 1.0
                    else:
                        hc["streak"] = 0.0

            seen_diff_hashes.add(diff_hash)
            processed_commits += 1
            print(
                f"[{repo.repo_id}] {processed_commits}/{max_commits} {c_meta['short_sha']} "
                f"pos={confirmed_pos_this_commit} neg={confirmed_neg_this_commit} "
                f"flaky={len(flaky_tests)} | {c_meta['subject'][:50]}",
                flush=True,
            )
            commit_summaries.append(
                {
                    "commit_sha": commit_sha,
                    "short_sha": c_meta["short_sha"],
                    "committed_at": c_meta["committed_at"],
                    "subject": c_meta["subject"],
                    "status": "PROCESSED",
                    "changed_py_files": [fc.file_path for fc in py_changes],
                    "changed_symbols_count": len(changed_sym_ids),
                    "confirmed_failures": confirmed_pos_this_commit,
                    "confirmed_passes": confirmed_neg_this_commit,
                    "flaky_excluded": len(flaky_tests),
                }
            )

    return {
        "repo_id": repo.repo_id,
        "display_name": repo.display_name,
        "license": repo.license_name,
        "upstream_url": repo.upstream_url,
        "rationale": repo.rationale,
        "processed_commits": processed_commits,
        "infra_commits_skipped": infra_commits_skipped,
        "duplicates_skipped": duplicates_skipped,
        "label_counts": label_counts,
        "commit_summaries": commit_summaries,
        "records": records,
    }


def build_and_save_real_dataset(
    output_dir: Path = REAL_DATASET_DIR,
    commit_limits: Optional[Dict[str, int]] = None,
) -> Dict[str, Any]:
    """Extract real OSS datasets across registered real repositories and save provenance + quality reports."""
    output_dir.mkdir(parents=True, exist_ok=True)
    limits = commit_limits or {
        "real-pluggy": 35,
        "real-itsdangerous": 30,
        "real-click": 12,
    }
    repos = get_registered_repos()
    all_records: List[Dict[str, Any]] = []
    repo_reports: List[Dict[str, Any]] = []

    for repo_id, limit in limits.items():
        if repo_id not in repos:
            continue
        repo = repos[repo_id]
        if repo.dataset_source != "real_oss":
            continue
        res = extract_real_repo_commits(repo, max_commits=limit)
        all_records.extend(res["records"])
        repo_reports.append({k: v for k, v in res.items() if k != "records"})

    # Deduplicate across identical (repo_id, diff_hash, test_nodeid)
    seen_pairs: Set[Tuple[str, str, str]] = set()
    deduped_records: List[Dict[str, Any]] = []
    pair_dups = 0
    for rec in all_records:
        key = (rec["repo_id"], rec["diff_hash"], rec["test_nodeid"])
        if key in seen_pairs:
            pair_dups += 1
            continue
        seen_pairs.add(key)
        deduped_records.append(rec)

    # Missing value analysis across all feature columns
    missing_counts: Dict[str, int] = {col: 0 for col in FEATURE_COLUMNS}
    for rec in deduped_records:
        feats = rec["features"]
        for col in FEATURE_COLUMNS:
            val = feats.get(col)
            if val is None or (isinstance(val, float) and (val != val)):  # NaN check
                missing_counts[col] += 1

    total_pos = sum(1 for r in deduped_records if r["label_fail"] == 1)
    total_neg = sum(1 for r in deduped_records if r["label_fail"] == 0)

    jsonl_path = output_dir / "real_benchmark.jsonl"
    with jsonl_path.open("w", encoding="utf-8") as f:
        for rec in deduped_records:
            f.write(json.dumps(rec) + "\n")

    provenance_report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset_source": "real_oss",
        "mixed_with_synthetic": False,
        "extraction_protocol": (
            "For each non-merge commit touching src/**/*.py, parent commit P was exported via git archive "
            "into an isolated temp directory and executed with pytest to obtain baseline pass/fail status. "
            "Only the source diff (P -> C -- src/) was applied onto P, and pytest was executed again. "
            "Candidate failures (PASSED on P, FAILED on P+src_diff) were re-executed to verify determinism. "
            "Unrelated pre-existing failures, flaky/nondeterministic tests, skipped tests, and collection/infra "
            "errors were separated and excluded from supervised labels."
        ),
        "repositories": repo_reports,
        "dataset_statistics": {
            "total_supervised_pairs": len(deduped_records),
            "confirmed_change_failures": total_pos,
            "confirmed_passes": total_neg,
            "positive_failure_rate": round(total_pos / len(deduped_records), 5) if deduped_records else 0.0,
            "pair_duplicates_removed": pair_dups,
            "missing_values_per_feature": missing_counts,
            "zero_missing_values": all(v == 0 for v in missing_counts.values()),
        },
    }

    (output_dir / "dataset_provenance.json").write_text(
        json.dumps(provenance_report, indent=2), encoding="utf-8"
    )
    return provenance_report


if __name__ == "__main__":
    rep = build_and_save_real_dataset()
    print(json.dumps(rep["dataset_statistics"], indent=2))
    for rr in rep["repositories"]:
        print(rr["repo_id"], rr["processed_commits"], rr["label_counts"])
