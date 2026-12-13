"""AST-aware Python symbol, import, and call extraction."""

import ast
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from swiggy_trace.git_diff import infer_service_from_path
from swiggy_trace.models import FileChange, SymbolInfo


@dataclass
class ImportBinding:
    local_name: str
    target_module: str
    target_symbol: Optional[str]
    line_number: int


@dataclass
class CallSite:
    caller_symbol_id: str
    callee_name: str
    line_number: int
    file_path: str


@dataclass
class ParsedRepoAST:
    symbols: Dict[str, SymbolInfo]
    file_imports: Dict[str, List[ImportBinding]]
    call_sites: List[CallSite]
    module_to_file: Dict[str, str]
    parse_warnings: List[str]


def _module_name_from_path(rel_path: str, has_src_layout: bool = False) -> str:
    norm = rel_path.replace("\\", "/")
    if has_src_layout and norm.startswith("src/"):
        norm = norm[len("src/") :]
    if norm.endswith("/__init__.py"):
        norm = norm[: -len("/__init__.py")]
    elif norm.endswith(".py"):
        norm = norm[:-3]
    return norm.replace("/", ".")


def _extract_call_name(node: ast.AST) -> Optional[str]:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


class _SymbolVisitor(ast.NodeVisitor):
    def __init__(
        self, rel_path: str, service: str, is_test_file: bool, has_src_layout: bool = False
    ) -> None:
        self.rel_path = rel_path
        self.service = service
        self.is_test_file = is_test_file
        self.module_name = _module_name_from_path(rel_path, has_src_layout=has_src_layout)
        self.symbols: Dict[str, SymbolInfo] = {}
        self.imports: List[ImportBinding] = []
        self.calls: List[CallSite] = []
        self._class_stack: List[str] = []
        self._func_stack: List[str] = []

    def _current_scope_id(self) -> str:
        if self._func_stack:
            return self._func_stack[-1]
        if self._class_stack:
            return f"{self.module_name}.{self._class_stack[-1]}"
        return self.module_name

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            local = alias.asname or alias.name.split(".")[0]
            self.imports.append(
                ImportBinding(
                    local_name=local,
                    target_module=alias.name,
                    target_symbol=None,
                    line_number=node.lineno,
                )
            )

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if not node.module:
            return
        for alias in node.names:
            local = alias.asname or alias.name
            self.imports.append(
                ImportBinding(
                    local_name=local,
                    target_module=node.module,
                    target_symbol=alias.name,
                    line_number=node.lineno,
                )
            )

    def visit_Assign(self, node: ast.Assign) -> None:
        if not self._class_stack and not self._func_stack:
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id.isupper():
                    sym_id = f"{self.module_name}.{target.id}"
                    self.symbols[sym_id] = SymbolInfo(
                        symbol_id=sym_id,
                        name=target.id,
                        kind="constant",
                        file_path=self.rel_path,
                        service=self.service,
                        start_line=node.lineno,
                        end_line=getattr(node, "end_lineno", node.lineno) or node.lineno,
                        is_test=False,
                    )
        self.generic_visit(node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        if not self._class_stack and not self._func_stack and isinstance(node.target, ast.Name):
            if node.target.id.isupper():
                sym_id = f"{self.module_name}.{node.target.id}"
                self.symbols[sym_id] = SymbolInfo(
                    symbol_id=sym_id,
                    name=node.target.id,
                    kind="constant",
                    file_path=self.rel_path,
                    service=self.service,
                    start_line=node.lineno,
                    end_line=getattr(node, "end_lineno", node.lineno) or node.lineno,
                    is_test=False,
                )
        self.generic_visit(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        sym_id = f"{self.module_name}.{node.name}"
        self.symbols[sym_id] = SymbolInfo(
            symbol_id=sym_id,
            name=node.name,
            kind="class",
            file_path=self.rel_path,
            service=self.service,
            start_line=node.lineno,
            end_line=getattr(node, "end_lineno", node.lineno) or node.lineno,
            is_test=self.is_test_file and node.name.startswith("Test"),
        )
        self._class_stack.append(node.name)
        self.generic_visit(node)
        self._class_stack.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        if self._class_stack:
            qual = f"{self._class_stack[-1]}.{node.name}"
            kind = "method"
        else:
            qual = node.name
            kind = "function"
        sym_id = f"{self.module_name}.{qual}"
        is_test_fn = self.is_test_file and node.name.startswith("test_")
        self.symbols[sym_id] = SymbolInfo(
            symbol_id=sym_id,
            name=qual,
            kind=kind,
            file_path=self.rel_path,
            service=self.service,
            start_line=node.lineno,
            end_line=getattr(node, "end_lineno", node.lineno) or node.lineno,
            is_test=is_test_fn,
        )
        self._func_stack.append(sym_id)
        self.generic_visit(node)
        self._func_stack.pop()

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self.visit_FunctionDef(node)  # type: ignore[arg-type]

    def visit_Call(self, node: ast.Call) -> None:
        callee = _extract_call_name(node.func)
        if callee:
            caller = self._current_scope_id()
            if caller in self.symbols:
                self.symbols[caller].calls.append(callee)
            self.calls.append(
                CallSite(
                    caller_symbol_id=caller,
                    callee_name=callee,
                    line_number=node.lineno,
                    file_path=self.rel_path,
                )
            )
        self.generic_visit(node)

    def visit_Name(self, node: ast.Name) -> None:
        if isinstance(node.ctx, ast.Load) and node.id.isupper() and self._func_stack:
            caller = self._current_scope_id()
            if caller in self.symbols and node.id not in self.symbols[caller].calls:
                self.symbols[caller].calls.append(node.id)
                self.calls.append(
                    CallSite(
                        caller_symbol_id=caller,
                        callee_name=node.id,
                        line_number=node.lineno,
                        file_path=self.rel_path,
                    )
                )
        self.generic_visit(node)


def parse_repository_ast(repo_root: Path) -> ParsedRepoAST:
    """Parse all Python source and test files in a repository using Python's AST module."""
    symbols: Dict[str, SymbolInfo] = {}
    file_imports: Dict[str, List[ImportBinding]] = {}
    call_sites: List[CallSite] = []
    module_to_file: Dict[str, str] = {}
    parse_warnings: List[str] = []

    has_src_layout = (repo_root / "src").is_dir()
    skip_dirs = {".venv", ".git", "__pycache__", ".pytest_cache", "build", "dist", "docs", "examples"}

    py_files = sorted(repo_root.rglob("*.py"))
    for py_path in py_files:
        if any(part in skip_dirs for part in py_path.parts):
            continue
        rel_path = py_path.relative_to(repo_root).as_posix()
        mod_name = _module_name_from_path(rel_path, has_src_layout=has_src_layout)
        module_to_file[mod_name] = rel_path
        service = infer_service_from_path(rel_path)
        fname = Path(rel_path).name
        is_test_file = rel_path.startswith(("tests/", "testing/")) and (
            fname.startswith("test_") or fname.endswith("_test.py")
        )

        try:
            source = py_path.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=rel_path)
        except (SyntaxError, UnicodeDecodeError) as exc:
            parse_warnings.append(f"AST parse failed for {rel_path}: {exc}")
            continue

        lines_count = max(1, len(source.splitlines()))
        symbols[mod_name] = SymbolInfo(
            symbol_id=mod_name,
            name=Path(rel_path).stem,
            kind="module",
            file_path=rel_path,
            service=service,
            start_line=1,
            end_line=lines_count,
            is_test=False,
        )

        visitor = _SymbolVisitor(
            rel_path=rel_path,
            service=service,
            is_test_file=is_test_file,
            has_src_layout=has_src_layout,
        )
        visitor.visit(tree)

        symbols.update(visitor.symbols)
        file_imports[rel_path] = visitor.imports
        call_sites.extend(visitor.calls)
        symbols[mod_name].imports = [
            f"{imp.target_module}.{imp.target_symbol}" if imp.target_symbol else imp.target_module
            for imp in visitor.imports
        ]

    return ParsedRepoAST(
        symbols=symbols,
        file_imports=file_imports,
        call_sites=call_sites,
        module_to_file=module_to_file,
        parse_warnings=parse_warnings,
    )


def map_changes_to_symbols(
    file_changes: List[FileChange], parsed_ast: ParsedRepoAST
) -> Tuple[List[FileChange], Set[str]]:
    """Map diff hunk line spans to exact AST symbols in each changed file."""
    changed_symbol_ids: Set[str] = set()
    has_src_layout = any(s.file_path.startswith("src/") for s in parsed_ast.symbols.values())
    for fc in file_changes:
        file_syms = [
            s
            for s in parsed_ast.symbols.values()
            if s.file_path == fc.file_path and s.kind != "module"
        ]
        matched: Set[str] = set()
        for hunk in fc.hunks:
            touched_lines = set(hunk.added_lines) | set(hunk.removed_lines)
            if not touched_lines:
                touched_lines = set(range(hunk.new_start, hunk.new_start + max(1, hunk.new_count)))
            for sym in file_syms:
                if any(sym.start_line <= ln <= sym.end_line for ln in touched_lines):
                    matched.add(sym.symbol_id)
        if not matched:
            mod_name = _module_name_from_path(fc.file_path, has_src_layout=has_src_layout)
            if mod_name in parsed_ast.symbols:
                matched.add(mod_name)
        fc.changed_symbols = sorted(matched)
        changed_symbol_ids.update(matched)
    return file_changes, changed_symbol_ids
