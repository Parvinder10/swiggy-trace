"""Unified Git diff parser and repository diff extractor."""

import re
import subprocess
from pathlib import Path
from typing import List, Optional

from swiggy_trace.config import ALLOWED_SERVICES
from swiggy_trace.models import DiffHunk, FileChange
from swiggy_trace.security import validate_repo_relative_path

HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(.*)$")


def infer_service_from_path(file_path: str) -> str:
    """Map a repository-relative path to its service or module group name."""
    normalized = file_path.replace("\\", "/")
    parts = normalized.split("/")
    if len(parts) >= 2 and parts[0] == "services" and parts[1] in ALLOWED_SERVICES:
        return parts[1]
    if len(parts) >= 3 and parts[0] == "src":
        stem = Path(normalized).stem
        return f"{parts[1]}.{stem}"
    if len(parts) >= 2 and parts[0] in ("tests", "testing"):
        stem = Path(normalized).stem
        for svc in ALLOWED_SERVICES:
            if svc in stem:
                return svc
        return stem
    if len(parts) >= 2:
        return parts[0]
    return Path(normalized).stem or "root"


def parse_unified_diff(raw_diff: str, repo_root: Optional[Path] = None) -> List[FileChange]:
    """Parse a unified git diff into structured FileChange and DiffHunk records."""
    changes: List[FileChange] = []
    current_file: Optional[FileChange] = None
    current_hunk: Optional[DiffHunk] = None
    old_line = 0
    new_line = 0

    old_path_hint: Optional[str] = None
    for raw_line in raw_diff.splitlines():
        if raw_line.startswith("diff --git "):
            if current_hunk and current_file:
                current_file.hunks.append(current_hunk)
                current_hunk = None
            if current_file:
                changes.append(current_file)
                current_file = None
            old_path_hint = None
            continue

        if raw_line.startswith("--- "):
            p = raw_line[4:].strip()
            old_path_hint = p[2:] if p.startswith("a/") else p
            continue

        if raw_line.startswith("+++ "):
            path_part = raw_line[4:].strip()
            if path_part.startswith("b/"):
                path_part = path_part[2:]
            is_deleted = path_part == "/dev/null"
            effective_path = old_path_hint if is_deleted else path_part
            if not effective_path or effective_path == "/dev/null":
                continue
            if repo_root is not None and not validate_repo_relative_path(effective_path, repo_root):
                raise ValueError(f"Unsafe diff target path rejected: {effective_path}")
            if current_hunk and current_file:
                current_file.hunks.append(current_hunk)
                current_hunk = None
            if current_file and current_file.file_path != effective_path:
                changes.append(current_file)
            ctype = "deleted" if is_deleted else ("added" if old_path_hint == "/dev/null" else "modified")
            current_file = FileChange(
                file_path=effective_path,
                service=infer_service_from_path(effective_path),
                change_type=ctype,  # type: ignore[arg-type]
            )
            continue

        hunk_match = HUNK_RE.match(raw_line)
        if hunk_match and current_file is not None:
            if current_hunk is not None:
                current_file.hunks.append(current_hunk)
            old_start = int(hunk_match.group(1))
            old_count = int(hunk_match.group(2) or "1")
            new_start = int(hunk_match.group(3))
            new_count = int(hunk_match.group(4) or "1")
            current_hunk = DiffHunk(
                old_start=old_start,
                old_count=old_count,
                new_start=new_start,
                new_count=new_count,
                header=hunk_match.group(5).strip(),
            )
            old_line = old_start
            new_line = new_start
            continue

        if current_hunk is not None and current_file is not None:
            current_hunk.raw_lines.append(raw_line)
            if raw_line.startswith("+") and not raw_line.startswith("+++"):
                current_hunk.added_lines.append(new_line)
                current_file.lines_added += 1
                stripped = raw_line[1:].strip()
                if stripped.startswith(("def ", "class ", "return ")):
                    current_file.diff_touches_signature_or_return = True
                if re.match(r"^[A-Z][A-Z0-9_]+\s*[:=]", stripped):
                    current_file.diff_touches_constants = True
                new_line += 1
            elif raw_line.startswith("-") and not raw_line.startswith("---"):
                current_hunk.removed_lines.append(old_line)
                current_file.lines_deleted += 1
                stripped = raw_line[1:].strip()
                if stripped.startswith(("def ", "class ", "return ")):
                    current_file.diff_touches_signature_or_return = True
                if re.match(r"^[A-Z][A-Z0-9_]+\s*[:=]", stripped):
                    current_file.diff_touches_constants = True
                old_line += 1
            else:
                old_line += 1
                new_line += 1

    if current_hunk and current_file:
        current_file.hunks.append(current_hunk)
    if current_file:
        changes.append(current_file)

    for fc in changes:
        changed_code_lines: List[str] = []
        for h in fc.hunks:
            for rl in h.raw_lines:
                if (rl.startswith("+") and not rl.startswith("+++")) or (
                    rl.startswith("-") and not rl.startswith("---")
                ):
                    txt = rl[1:].strip()
                    if txt:
                        changed_code_lines.append(txt)
        if changed_code_lines and all(
            line.startswith("#")
            or (line.startswith('"""') and line.endswith('"""'))
            or (line.startswith("'''") and line.endswith("'''"))
            for line in changed_code_lines
        ):
            fc.diff_is_comment_or_docstring_only = True

    return changes


def get_git_commit_diff(
    repo_root: Path,
    base_ref: str = "HEAD~1",
    target_ref: str = "HEAD",
    path_filter: Optional[str] = None,
) -> str:
    """Safely extract unified diff between two git refs in a repository."""
    safe_ref_re = re.compile(r"^[a-zA-Z0-9_./~^-]{1,64}$")
    if not safe_ref_re.match(base_ref) or not safe_ref_re.match(target_ref):
        raise ValueError("Invalid git ref format.")
    cmd = ["git", "diff", base_ref, target_ref]
    if path_filter:
        if not re.match(r"^[a-zA-Z0-9_./-]+$", path_filter) or ".." in path_filter:
            raise ValueError("Invalid path_filter.")
        cmd.extend(["--", path_filter])
    proc = subprocess.run(
        cmd,
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git diff failed: {proc.stderr.strip()}")
    return proc.stdout
