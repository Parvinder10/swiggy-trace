"""Registry and Git metadata reader for real open-source repositories and the synthetic demo repo."""

import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

from swiggy_trace.config import PROJECT_ROOT, SYNTHETIC_REPO_PATH
from swiggy_trace.git_diff import get_git_commit_diff

REAL_REPOS_DIR = PROJECT_ROOT / "data" / "real_repos"
REAL_DATASET_DIR = PROJECT_ROOT / "data" / "real_dataset"
_CUSTOM_LOCAL_REPOS: Dict[str, "RepoDescriptor"] = {}


@dataclass(frozen=True)
class RepoDescriptor:
    repo_id: str
    display_name: str
    path: Path
    dataset_source: str  # "real_oss" | "synthetic"
    license_name: str
    upstream_url: str
    source_subdir: str
    test_subdir: str
    rationale: str


def register_local_repo(
    repo_id: str,
    repo_path: Path,
    display_name: Optional[str] = None,
    source_subdir: str = "src",
    test_subdir: str = "tests",
    license_name: str = "Local Git Repository",
) -> RepoDescriptor:
    """Safely register a local Git repository for live diff & AST impact analysis."""
    import re

    if not re.match(r"^[a-zA-Z0-9_-]{3,48}$", repo_id):
        raise ValueError("repo_id must be 3-48 alphanumeric, underscore, or hyphen characters.")
    resolved = repo_path.resolve()
    if not resolved.exists() or not resolved.is_dir():
        raise ValueError(f"Repository path does not exist: {repo_path}")
    if not (resolved / ".git").exists():
        raise ValueError(f"Directory is not a Git repository (missing .git): {repo_path}")

    desc = RepoDescriptor(
        repo_id=repo_id,
        display_name=display_name or f"{resolved.name} (Local Git)",
        path=resolved,
        dataset_source="real_oss",
        license_name=license_name,
        upstream_url=f"local://{resolved.name}",
        source_subdir=source_subdir,
        test_subdir=test_subdir,
        rationale="User-registered local Git repository for real diff and AST/coverage analysis.",
    )
    _CUSTOM_LOCAL_REPOS[repo_id] = desc
    return desc


def get_registered_repos() -> Dict[str, RepoDescriptor]:
    """Return all configured repositories (real OSS, registered local Git, and synthetic demo)."""
    candidates = [
        RepoDescriptor(
            repo_id="real-pluggy",
            display_name="pytest-dev/pluggy (Real OSS)",
            path=REAL_REPOS_DIR / "pluggy",
            dataset_source="real_oss",
            license_name="MIT",
            upstream_url="https://github.com/pytest-dev/pluggy",
            source_subdir="src",
            test_subdir="testing",
            rationale="Pure-Python plugin/hook framework with multi-module src/ layout, 229 fast pytest tests, and rich Git history.",
        ),
        RepoDescriptor(
            repo_id="real-itsdangerous",
            display_name="pallets/itsdangerous (Real OSS)",
            path=REAL_REPOS_DIR / "itsdangerous",
            dataset_source="real_oss",
            license_name="BSD-3-Clause",
            upstream_url="https://github.com/pallets/itsdangerous",
            source_subdir="src",
            test_subdir="tests",
            rationale="Cryptographic signing library with clean cross-module inheritance (Signer, TimedSerializer, URLSafeSerializer) and 297 pytest tests.",
        ),
        RepoDescriptor(
            repo_id="real-click",
            display_name="pallets/click (Real OSS)",
            path=REAL_REPOS_DIR / "click",
            dataset_source="real_oss",
            license_name="BSD-3-Clause",
            upstream_url="https://github.com/pallets/click",
            source_subdir="src",
            test_subdir="tests",
            rationale="Large multi-module CLI framework (core, parser, decorators, formatting, types, termui) with 2,597 pytest tests.",
        ),
        RepoDescriptor(
            repo_id="synthetic-swiggy-demo",
            display_name="Synthetic 6-Service Delivery Demo",
            path=SYNTHETIC_REPO_PATH,
            dataset_source="synthetic",
            license_name="Synthetic Demo Only",
            upstream_url="local://synthetic_repo",
            source_subdir="services",
            test_subdir="tests",
            rationale="Synthetic 6-service food-delivery demo retained for edge cases, controlled demos, and unit/integration testing.",
        ),
    ]
    out = {r.repo_id: r for r in candidates if r.path.exists()}
    for rid, desc in _CUSTOM_LOCAL_REPOS.items():
        if desc.path.exists():
            out[rid] = desc
    return out


def get_repo_descriptor(repo_id: str) -> RepoDescriptor:
    repos = get_registered_repos()
    if repo_id not in repos:
        raise ValueError(f"Unknown or unavailable repository: {repo_id}")
    return repos[repo_id]


def list_repo_commits(
    repo: RepoDescriptor,
    limit: int = 40,
    source_only: bool = True,
) -> List[Dict[str, str]]:
    """List recent non-merge Git commits for a repository."""
    cmd = [
        "git",
        "log",
        "--no-merges",
        f"-n{limit}",
        "--pretty=format:%H|%h|%cI|%an|%s",
    ]
    if source_only and repo.source_subdir:
        cmd.extend(["--", repo.source_subdir])
    proc = subprocess.run(
        cmd,
        cwd=str(repo.path),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
        check=False,
    )
    if proc.returncode != 0:
        return []
    commits: List[Dict[str, str]] = []
    for line in proc.stdout.splitlines():
        parts = line.split("|", 4)
        if len(parts) == 5:
            commits.append(
                {
                    "sha": parts[0],
                    "short_sha": parts[1],
                    "committed_at": parts[2],
                    "author": parts[3],
                    "subject": parts[4],
                }
            )
    return commits


def get_commit_parent_sha(repo_path: Path, commit_sha: str) -> Optional[str]:
    """Return the first parent SHA of a commit, or None if root/shallow boundary."""
    proc = subprocess.run(
        ["git", "rev-parse", "--verify", f"{commit_sha}^"],
        cwd=str(repo_path),
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    if proc.returncode != 0:
        return None
    return proc.stdout.strip()


def extract_commit_source_diff(
    repo: RepoDescriptor, commit_sha: str, source_only: bool = True
) -> tuple[str, str]:
    """Extract (parent_sha, unified_diff) for a commit."""
    parent_sha = get_commit_parent_sha(repo.path, commit_sha)
    if not parent_sha:
        raise ValueError(f"Commit {commit_sha} has no accessible parent commit in shallow clone.")
    path_filter = repo.source_subdir if source_only else None
    diff_text = get_git_commit_diff(
        repo.path, base_ref=parent_sha, target_ref=commit_sha, path_filter=path_filter
    )
    return parent_sha, diff_text
