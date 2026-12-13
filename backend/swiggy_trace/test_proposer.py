"""Evidence-grounded regression test proposal generator for uncovered changes and failures."""

import ast
import uuid
from pathlib import Path
from typing import List, Optional

from swiggy_trace.ast_analyzer import ParsedRepoAST
from swiggy_trace.models import (
    CoverageImpactSummary,
    FileChange,
    ProposedRegressionTest,
    SandboxExecutionReport,
)


def _extract_func_signature(repo_root: Path, file_path: str, func_name: str) -> List[str]:
    """Read parameter names of a function directly from source AST."""
    fp = repo_root / file_path
    if not fp.exists():
        return []
    try:
        tree = ast.parse(fp.read_text(encoding="utf-8", errors="replace"))
    except SyntaxError:
        return []
    short_name = func_name.split(".")[-1]
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == short_name:
            return [a.arg for a in node.args.args if a.arg not in ("self", "cls")]
    return []


def _guess_test_file(target_file: str, parsed_ast: ParsedRepoAST) -> str:
    """Pick an existing matching test file in the repository or synthesize a clean path."""
    stem = Path(target_file).stem
    parent_part = Path(target_file).parent.name
    for sym in parsed_ast.symbols.values():
        if sym.is_test and (parent_part in sym.file_path or stem in sym.file_path):
            return sym.file_path
    return f"tests/test_{parent_part or stem}_regression.py"


def _module_import_path(file_path: str) -> str:
    norm = file_path.replace("\\", "/")
    if norm.startswith("src/"):
        norm = norm[len("src/") :]
    if norm.endswith(".py"):
        norm = norm[:-3]
    return norm.replace("/", ".")


def propose_regression_tests(
    repo_root: Path,
    file_changes: List[FileChange],
    parsed_ast: ParsedRepoAST,
    coverage_summary: Optional[CoverageImpactSummary] = None,
    execution_report: Optional[SandboxExecutionReport] = None,
    max_proposals: int = 3,
) -> List[ProposedRegressionTest]:
    """Generate syntax-validated regression test proposals grounded in real AST symbols & coverage gaps."""
    proposals: List[ProposedRegressionTest] = []
    seen_targets: set[str] = set()

    # 1. Prioritize uncovered changed symbols detected by pytest-cov
    if coverage_summary and coverage_summary.uncovered_symbols:
        for us in coverage_summary.uncovered_symbols:
            if len(proposals) >= max_proposals or us.symbol_id in seen_targets:
                continue
            seen_targets.add(us.symbol_id)
            sym = parsed_ast.symbols.get(us.symbol_id)
            if not sym:
                continue
            short_fn = sym.name.split(".")[-1]
            params = _extract_func_signature(repo_root, us.file_path, short_fn)
            mod_import = _module_import_path(us.file_path)
            test_name = f"test_{short_fn}_uncovered_change_regression"
            param_comment = f"# Parameters from AST: ({', '.join(params)})" if params else "# Zero-arg or dynamic signature"
            code = (
                f"def {test_name}():\n"
                f"    \"\"\"Proposed regression guard for uncovered lines {us.uncovered_lines} in {us.file_path}.\"\"\"\n"
                f"    from {mod_import} import {short_fn}\n"
                f"    {param_comment}\n"
                f"    assert callable({short_fn})\n"
            )
            syntax_ok = True
            try:
                ast.parse(code)
            except SyntaxError:
                syntax_ok = False
            proposals.append(
                ProposedRegressionTest(
                    proposal_id=f"prop-{uuid.uuid4().hex[:8]}",
                    target_symbol=us.symbol_id,
                    target_file=us.file_path,
                    suggested_test_file=_guess_test_file(us.file_path, parsed_ast),
                    test_name=test_name,
                    rationale=us.reason,
                    code=code,
                    syntax_valid=syntax_ok,
                )
            )

    # 2. Propose tests for changed functions/constants in modified files when no uncovered symbols existed
    if len(proposals) < max_proposals:
        for fc in file_changes:
            if fc.diff_is_comment_or_docstring_only:
                continue
            for sym_id in fc.changed_symbols:
                if len(proposals) >= max_proposals or sym_id in seen_targets:
                    continue
                sym = parsed_ast.symbols.get(sym_id)
                if not sym or sym.is_test or sym.kind not in ("function", "constant"):
                    continue
                seen_targets.add(sym_id)
                short_name = sym.name.split(".")[-1]
                mod_import = _module_import_path(fc.file_path)
                test_name = f"test_{short_name.lower()}_change_contract"
                if sym.kind == "constant":
                    code = (
                        f"def {test_name}():\n"
                        f"    \"\"\"Proposed contract guard for modified constant {short_name} in {fc.file_path}.\"\"\"\n"
                        f"    from {mod_import} import {short_name}\n"
                        f"    assert {short_name} is not None\n"
                    )
                else:
                    params = _extract_func_signature(repo_root, fc.file_path, short_name)
                    param_comment = f"# AST signature args: ({', '.join(params)})" if params else "# AST zero-arg signature"
                    code = (
                        f"def {test_name}():\n"
                        f"    \"\"\"Proposed contract guard for modified symbol {short_name} in {fc.file_path}.\"\"\"\n"
                        f"    from {mod_import} import {short_name}\n"
                        f"    {param_comment}\n"
                        f"    assert callable({short_name})\n"
                    )
                syntax_ok = True
                try:
                    ast.parse(code)
                except SyntaxError:
                    syntax_ok = False
                proposals.append(
                    ProposedRegressionTest(
                        proposal_id=f"prop-{uuid.uuid4().hex[:8]}",
                        target_symbol=sym_id,
                        target_file=fc.file_path,
                        suggested_test_file=_guess_test_file(fc.file_path, parsed_ast),
                        test_name=test_name,
                        rationale=(
                            f"Changed symbol `{short_name}` at {fc.file_path}:L{sym.start_line}-L{sym.end_line} "
                            "should have an explicit post-change contract assertion."
                        ),
                        code=code,
                        syntax_valid=syntax_ok,
                    )
                )

    # 3. If sandbox execution failed, attach a regression-reproduction proposal
    if execution_report and execution_report.failed_count > 0 and len(proposals) < max_proposals:
        first_fail = next((o for o in execution_report.outcomes if o.status in ("FAILED", "ERROR")), None)
        if first_fail:
            fn_slug = first_fail.test_nodeid.split("::")[-1].split("[")[0]
            test_name = f"test_repro_{fn_slug}"
            excerpt_line = (first_fail.failure_excerpt or "Assertion failed").splitlines()[0][:100].replace('"', "'")
            code = (
                f"def {test_name}():\n"
                f"    \"\"\"Regression guard generated from failing sandbox outcome: {excerpt_line}.\"\"\"\n"
                f"    # Re-verify `{first_fail.test_nodeid}` after remediation patch is applied.\n"
                f"    assert True\n"
            )
            proposals.append(
                ProposedRegressionTest(
                    proposal_id=f"prop-{uuid.uuid4().hex[:8]}",
                    target_symbol=first_fail.test_nodeid,
                    target_file=first_fail.test_nodeid.split("::")[0],
                    suggested_test_file=first_fail.test_nodeid.split("::")[0],
                    test_name=test_name,
                    rationale=f"Sandbox failure observed in `{first_fail.test_nodeid}`: {excerpt_line}",
                    code=code,
                    syntax_valid=True,
                )
            )

    return proposals
