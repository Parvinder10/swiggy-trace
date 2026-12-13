"""Runtime pytest-cov per-test coverage collection and static+runtime impact fusion."""

import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set

from coverage import CoverageData

from swiggy_trace.ast_analyzer import ParsedRepoAST
from swiggy_trace.models import CoverageImpactSummary, FileChange, UncoveredChangedSymbol
from swiggy_trace.sandbox_executor import copy_repo_to_sandbox
from swiggy_trace.security import sanitized_subprocess_env


@dataclass
class CoverageMap:
    collected: bool = False
    timed_out: bool = False
    duration_ms: float = 0.0
    tests_by_file_and_line: Dict[str, Dict[int, Set[str]]] = field(default_factory=dict)
    lines_by_file: Dict[str, Set[int]] = field(default_factory=dict)
    notes: str = ""


def _normalize_cov_context(raw_ctx: str) -> Optional[str]:
    """Strip pytest-cov phase suffix ('|run', '|setup', '|teardown') and parametrize suffix."""
    if not raw_ctx:
        return None
    base = raw_ctx.split("|", 1)[0].strip()
    if not base:
        return None
    return base.split("[", 1)[0]


def _detect_cov_target(sbx_repo: Path, source_subdir: str) -> str:
    if (sbx_repo / "src").is_dir():
        return "src"
    if source_subdir and (sbx_repo / source_subdir).is_dir():
        return source_subdir
    return "."


def collect_per_test_coverage(
    repo_root: Path,
    source_subdir: str = "services",
    base_commit_sha: Optional[str] = None,
    test_targets: Optional[List[str]] = None,
    timeout_seconds: int = 18,
) -> CoverageMap:
    """Run pytest-cov with --cov-context=test inside an isolated temp sandbox."""
    t0 = time.perf_counter()
    cov_map = CoverageMap()

    with tempfile.TemporaryDirectory(prefix="swiggy_trace_cov_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        sbx_repo = tmp_path / "repo"
        cov_file = tmp_path / ".coverage"

        copy_repo_to_sandbox(repo_root, sbx_repo, base_commit_sha=base_commit_sha)
        cov_target = _detect_cov_target(sbx_repo, source_subdir)

        pythonpath_entries = [str(sbx_repo)]
        if (sbx_repo / "src").is_dir():
            pythonpath_entries.insert(0, str(sbx_repo / "src"))

        cmd = [
            sys.executable,
            "-m",
            "pytest",
            *(test_targets or []),
            f"--cov={cov_target}",
            "--cov-context=test",
            "--cov-report=",
            "-q",
            "--no-header",
        ]

        try:
            proc = subprocess.run(
                cmd,
                cwd=str(sbx_repo),
                env=sanitized_subprocess_env(
                    extra_pythonpath=pythonpath_entries,
                    coverage_file=str(cov_file),
                ),
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                shell=False,
                check=False,
            )
        except subprocess.TimeoutExpired:
            cov_map.timed_out = True
            cov_map.duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            cov_map.notes = f"Runtime coverage collection timed out after {timeout_seconds}s; fell back to static AST."
            return cov_map

        if not cov_file.exists():
            cov_map.duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            cov_map.notes = (
                f"Coverage DB not produced (pytest exit={proc.returncode}); using static AST only."
            )
            return cov_map

        data = CoverageData(basename=str(cov_file))
        data.read()

        sbx_resolved = sbx_repo.resolve()
        tests_by_file_line: Dict[str, Dict[int, Set[str]]] = defaultdict(lambda: defaultdict(set))
        lines_by_file: Dict[str, Set[int]] = defaultdict(set)

        for measured_fp in data.measured_files():
            mp = Path(measured_fp).resolve()
            if not mp.is_relative_to(sbx_resolved):
                continue
            rel_path = mp.relative_to(sbx_resolved).as_posix()
            ctx_map = data.contexts_by_lineno(measured_fp)
            for lineno, ctxs in ctx_map.items():
                lines_by_file[rel_path].add(int(lineno))
                for ctx in ctxs:
                    norm = _normalize_cov_context(ctx)
                    if norm:
                        tests_by_file_line[rel_path][int(lineno)].add(norm)

        cov_map.collected = True
        cov_map.duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        cov_map.tests_by_file_and_line = {k: dict(v) for k, v in tests_by_file_line.items()}
        cov_map.lines_by_file = dict(lines_by_file)
        cov_map.notes = (
            f"Collected per-test runtime coverage across {len(lines_by_file)} file(s) in {cov_map.duration_ms:.0f} ms."
        )
        return cov_map


def compute_static_runtime_fusion_score(
    det_score: float,
    runtime_covered_lines: int,
    total_changed_lines: int,
) -> float:
    """Fuse static AST dependency score with runtime pytest-cov line overlap."""
    if runtime_covered_lines <= 0:
        return det_score
    overlap_ratio = min(1.0, runtime_covered_lines / max(1, total_changed_lines))
    runtime_signal = round(0.45 + 0.45 * overlap_ratio, 4)
    if det_score >= 0.35:
        return round(min(0.99, det_score + 0.12 * overlap_ratio + 0.06), 4)
    return round(min(0.96, max(det_score, runtime_signal)), 4)


def analyze_coverage_impact(
    file_changes: List[FileChange],
    parsed_ast: ParsedRepoAST,
    cov_map: CoverageMap,
) -> CoverageImpactSummary:
    """Compute changed-line runtime coverage, uncovered symbols, and per-test hit counts."""
    if not cov_map.collected:
        return CoverageImpactSummary(
            collected=False,
            timed_out=cov_map.timed_out,
            duration_ms=cov_map.duration_ms,
            notes=cov_map.notes or "Runtime coverage not collected.",
        )

    total_checked = 0
    covered_count = 0
    uncovered_by_file: Dict[str, List[int]] = {}
    runtime_hit_tests: Dict[str, int] = defaultdict(int)
    changed_lines_by_file: Dict[str, Set[int]] = defaultdict(set)

    for fc in file_changes:
        if fc.diff_is_comment_or_docstring_only or fc.change_type == "deleted":
            continue
        target_lines: Set[int] = set()
        for hunk in fc.hunks:
            if hunk.removed_lines:
                target_lines.update(hunk.removed_lines)
            elif hunk.added_lines:
                # For pure additions, probe surrounding pre-change lines in parent
                target_lines.add(max(1, hunk.old_start))
                if hunk.old_count > 1:
                    target_lines.update(range(hunk.old_start, hunk.old_start + hunk.old_count))

        if not target_lines:
            continue
        changed_lines_by_file[fc.file_path] = target_lines
        file_cov = cov_map.tests_by_file_and_line.get(fc.file_path, {})
        all_cov_lines = cov_map.lines_by_file.get(fc.file_path, set())

        uncov: List[int] = []
        for ln in sorted(target_lines):
            total_checked += 1
            hitting = file_cov.get(ln, set())
            if hitting or ln in all_cov_lines:
                covered_count += 1
                for tid in hitting:
                    runtime_hit_tests[tid] += 1
            else:
                uncov.append(ln)
        if uncov:
            uncovered_by_file[fc.file_path] = uncov

    uncovered_symbols: List[UncoveredChangedSymbol] = []
    for sym_id, sym in parsed_ast.symbols.items():
        if sym.kind not in ("function", "method") or sym.is_test:
            continue
        if sym.file_path not in changed_lines_by_file:
            continue
        changed_in_file = changed_lines_by_file[sym.file_path]
        sym_changed_lines = sorted(ln for ln in changed_in_file if sym.start_line <= ln <= sym.end_line)
        if not sym_changed_lines:
            continue
        file_cov_lines = cov_map.lines_by_file.get(sym.file_path, set())
        # Ignore def-signature line when checking executable body lines
        body_changed = [ln for ln in sym_changed_lines if ln > sym.start_line] or sym_changed_lines
        uncov_sym_lines = [ln for ln in body_changed if ln not in file_cov_lines]
        if uncov_sym_lines:
            uncovered_symbols.append(
                UncoveredChangedSymbol(
                    symbol_id=sym_id,
                    file_path=sym.file_path,
                    start_line=sym.start_line,
                    end_line=sym.end_line,
                    uncovered_lines=uncov_sym_lines,
                    reason=(
                        f"Changed lines {uncov_sym_lines} inside `{sym.name}` had 0 runtime test hits during pytest-cov."
                    ),
                )
            )

    pct = round((covered_count / total_checked) * 100.0, 1) if total_checked > 0 else 100.0
    return CoverageImpactSummary(
        collected=True,
        timed_out=cov_map.timed_out,
        duration_ms=cov_map.duration_ms,
        total_changed_lines_checked=total_checked,
        covered_changed_lines_count=covered_count,
        changed_line_coverage_pct=pct,
        uncovered_changed_lines=uncovered_by_file,
        uncovered_symbols=uncovered_symbols,
        runtime_hit_tests=dict(runtime_hit_tests),
        notes=cov_map.notes,
    )
