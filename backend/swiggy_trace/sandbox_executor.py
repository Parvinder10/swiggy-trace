"""Sandboxed, allowlisted, and time-bounded pytest executor."""

import io
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from swiggy_trace.config import MAX_EXECUTION_SECONDS, SYNTHETIC_REPO_PATH
from swiggy_trace.git_diff import parse_unified_diff
from swiggy_trace.models import SandboxExecutionReport, SingleTestOutcome, TestRiskPrediction
from swiggy_trace.security import (
    redact_secrets,
    sanitized_subprocess_env,
    validate_repo_relative_path,
    validate_test_nodeids,
)


def apply_unified_diff_in_directory(raw_diff: str, target_root: Path) -> List[str]:
    """Apply unified diff hunks cleanly inside an isolated target directory."""
    file_changes = parse_unified_diff(raw_diff, repo_root=target_root)
    applied_files: List[str] = []

    for fc in file_changes:
        if not validate_repo_relative_path(fc.file_path, target_root):
            raise ValueError(f"Unsafe target path in patch: {fc.file_path}")
        file_path = target_root / fc.file_path
        if fc.change_type == "deleted":
            if file_path.exists():
                file_path.unlink()
            applied_files.append(fc.file_path)
            continue
        if fc.change_type == "added":
            file_path.parent.mkdir(parents=True, exist_ok=True)
            original_lines = []
        elif not file_path.exists():
            raise FileNotFoundError(f"Target file does not exist in sandbox: {fc.file_path}")
        else:
            original_lines = file_path.read_text(encoding="utf-8").splitlines()
        new_lines: List[str] = []
        cursor = 0  # 0-based index into original_lines

        for hunk in fc.hunks:
            hunk_start_idx = max(0, hunk.old_start - 1)
            # Copy untouched lines before this hunk
            while cursor < hunk_start_idx and cursor < len(original_lines):
                new_lines.append(original_lines[cursor])
                cursor += 1

            for raw_line in hunk.raw_lines:
                if raw_line.startswith(" "):
                    expected = raw_line[1:]
                    if cursor < len(original_lines) and original_lines[cursor] == expected:
                        new_lines.append(original_lines[cursor])
                        cursor += 1
                    elif cursor < len(original_lines):
                        new_lines.append(original_lines[cursor])
                        cursor += 1
                elif raw_line.startswith("-") and not raw_line.startswith("---"):
                    expected = raw_line[1:]
                    if cursor < len(original_lines) and original_lines[cursor] == expected:
                        cursor += 1
                    else:
                        # Fallback search nearby if line shifted slightly
                        found = None
                        for probe in range(max(0, cursor - 2), min(len(original_lines), cursor + 5)):
                            if original_lines[probe] == expected:
                                found = probe
                                break
                        if found is None:
                            raise ValueError(
                                f"Patch hunk mismatch in {fc.file_path} around line {hunk.old_start}: {expected!r}"
                            )
                        while cursor < found:
                            new_lines.append(original_lines[cursor])
                            cursor += 1
                        cursor += 1
                elif raw_line.startswith("+") and not raw_line.startswith("+++"):
                    new_lines.append(raw_line[1:])

        while cursor < len(original_lines):
            new_lines.append(original_lines[cursor])
            cursor += 1

        file_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
        applied_files.append(fc.file_path)

    return applied_files


def copy_repo_to_sandbox(
    src_root: Path, dest_root: Path, base_commit_sha: Optional[str] = None
) -> None:
    """Populate isolated sandbox directory from git commit archive or working tree copy."""
    if base_commit_sha:
        dest_root.mkdir(parents=True, exist_ok=True)
        proc = subprocess.run(
            ["git", "archive", "--format=tar", base_commit_sha],
            cwd=str(src_root),
            capture_output=True,
            timeout=30,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"git archive failed for {base_commit_sha}: {proc.stderr.decode('utf-8', 'replace')}"
            )
        with tarfile.open(fileobj=io.BytesIO(proc.stdout), mode="r:*") as tf:
            tf.extractall(dest_root, filter="data")
        return

    shutil.copytree(
        src_root,
        dest_root,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache", "*.pyc"),
    )


def _resolve_nodeid_from_junit(classname: str, name: str, sbx_repo: Path) -> str:
    """Resolve pytest nodeid from JUnit XML classname and test name against sbx_repo files."""
    base_name = name.split("[", 1)[0]
    parts = classname.split(".") if classname else []
    for split_idx in range(len(parts), 0, -1):
        candidate_rel = "/".join(parts[:split_idx]) + ".py"
        if (sbx_repo / candidate_rel).is_file():
            cls_parts = parts[split_idx:]
            if cls_parts:
                return f"{candidate_rel}::{'::'.join(cls_parts)}::{name}"
            return f"{candidate_rel}::{name}"
    if len(parts) >= 2:
        file_part = "/".join(parts[:2]) + ".py"
        if len(parts) > 2:
            return f"{file_part}::{'::'.join(parts[2:])}::{name}"
        return f"{file_part}::{name}"
    return f"{classname}::{base_name}" if classname else name


def _parse_junit_xml(
    junit_path: Path, predictions_by_nodeid: Dict[str, TestRiskPrediction], sbx_repo: Path
) -> List[SingleTestOutcome]:
    """Parse pytest JUnit XML results into SingleTestOutcome objects."""
    if not junit_path.exists():
        return []
    tree = ET.parse(junit_path)
    root = tree.getroot()
    outcomes: List[SingleTestOutcome] = []

    for tc in root.iter("testcase"):
        classname = tc.attrib.get("classname", "")
        name = tc.attrib.get("name", "")
        time_sec = float(tc.attrib.get("time", "0") or 0)
        nodeid = _resolve_nodeid_from_junit(classname, name, sbx_repo)
        base_nodeid = nodeid.split("[", 1)[0]

        status = "PASSED"
        excerpt = ""
        failure_el = tc.find("failure")
        error_el = tc.find("error")
        skipped_el = tc.find("skipped")
        if failure_el is not None:
            status = "FAILED"
            excerpt = (failure_el.attrib.get("message", "") or failure_el.text or "")[:600]
        elif error_el is not None:
            status = "ERROR"
            excerpt = (error_el.attrib.get("message", "") or error_el.text or "")[:600]
        elif skipped_el is not None:
            status = "SKIPPED"

        pred = predictions_by_nodeid.get(nodeid) or predictions_by_nodeid.get(base_nodeid)
        outcomes.append(
            SingleTestOutcome(
                test_nodeid=nodeid,
                status=status,  # type: ignore[arg-type]
                duration_ms=round(time_sec * 1000.0, 2),
                predicted_prob=pred.hybrid_score if pred else 0.0,
                risk_tier=pred.risk_tier if pred else "LOW",
                failure_excerpt=excerpt,
            )
        )
    return outcomes


def execute_tests_in_sandbox(
    raw_diff: str,
    approved_tests: List[str],
    predictions: Optional[List[TestRiskPrediction]] = None,
    repo_root: Path = SYNTHETIC_REPO_PATH,
    timeout_seconds: int = MAX_EXECUTION_SECONDS,
    base_commit_sha: Optional[str] = None,
) -> SandboxExecutionReport:
    """Apply diff in an isolated temp sandbox and run allowlisted pytest nodeids."""
    validation_errors = validate_test_nodeids(approved_tests)
    if validation_errors:
        raise ValueError("; ".join(validation_errors))

    preds_map = {p.test_nodeid: p for p in (predictions or [])}
    t0 = time.perf_counter()

    with tempfile.TemporaryDirectory(prefix="swiggy_trace_sbx_") as tmp_dir:
        sbx_repo = Path(tmp_dir) / "repo"
        junit_file = Path(tmp_dir) / "junit.xml"
        copy_repo_to_sandbox(repo_root, sbx_repo, base_commit_sha=base_commit_sha)
        if raw_diff.strip():
            apply_unified_diff_in_directory(raw_diff, sbx_repo)

        cmd = [
            sys.executable,
            "-m",
            "pytest",
            *approved_tests,
            f"--junitxml={junit_file}",
            "-q",
            "--no-header",
        ]
        safe_cmd_str = f"python -m pytest {' '.join(approved_tests[:6])}" + (
            f" ... (+{len(approved_tests) - 6} more)" if len(approved_tests) > 6 else ""
        )

        pythonpath_entries = [str(sbx_repo)]
        if (sbx_repo / "src").is_dir():
            pythonpath_entries.insert(0, str(sbx_repo / "src"))

        timed_out = False
        exit_code = -1
        stdout_text = ""
        stderr_text = ""
        cov_file = str(Path(tmp_dir) / ".coverage")
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(sbx_repo),
                env=sanitized_subprocess_env(extra_pythonpath=pythonpath_entries, coverage_file=cov_file),
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                shell=False,
                check=False,
            )
            exit_code = proc.returncode
            stdout_text, _ = redact_secrets(proc.stdout[-8000:])
            stderr_text, _ = redact_secrets(proc.stderr[-4000:])
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            stdout_text = (exc.stdout or "")[-4000:] if isinstance(exc.stdout, str) else ""
            stderr_text = f"Execution timed out after {timeout_seconds}s"

        outcomes = _parse_junit_xml(junit_file, preds_map, sbx_repo)

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    passed_cnt = sum(1 for o in outcomes if o.status == "PASSED")
    failed_cnt = sum(1 for o in outcomes if o.status == "FAILED")
    error_cnt = sum(1 for o in outcomes if o.status == "ERROR")

    # Compute precision among recommended tests and recall of actual failures
    recommended_set = {p.test_nodeid for p in (predictions or []) if p.recommended_for_run}
    actual_failed_set = {o.test_nodeid for o in outcomes if o.status in ("FAILED", "ERROR")}
    rec_and_executed = [o for o in outcomes if o.test_nodeid in recommended_set]
    run_precision = None
    if rec_and_executed:
        tp_rec = sum(1 for o in rec_and_executed if o.status in ("FAILED", "ERROR"))
        run_precision = round(tp_rec / len(rec_and_executed), 4)
    run_recall = None
    if actual_failed_set:
        caught = sum(1 for nid in actual_failed_set if nid in recommended_set)
        run_recall = round(caught / len(actual_failed_set), 4)

    return SandboxExecutionReport(
        executed=True,
        command=safe_cmd_str,
        exit_code=exit_code,
        timed_out=timed_out,
        duration_ms=elapsed_ms,
        total_executed=len(outcomes),
        passed_count=passed_cnt,
        failed_count=failed_cnt,
        error_count=error_cnt,
        outcomes=outcomes,
        stdout=stdout_text,
        stderr=stderr_text,
        run_precision_at_recommended=run_precision,
        run_recall_of_failures=run_recall,
    )
