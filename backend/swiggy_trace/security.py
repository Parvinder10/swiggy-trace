"""Security controls: input validation, secret redaction, prompt-injection detection, allowlisting."""

import re
from pathlib import Path
from typing import List, Tuple

from swiggy_trace.config import MAX_APPROVED_TESTS, MAX_DIFF_BYTES
from swiggy_trace.models import SecurityScanReport

SECRET_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("openai_or_api_key", re.compile(r"\bsk-[A-Za-z0-9]{16,}\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("jwt_token", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
    (
        "hardcoded_secret_assignment",
        re.compile(r"(?i)\b(api_key|secret_key|password|auth_token|private_key)\s*[:=]\s*['\"][^'\"]{6,}['\"]"),
    ),
]

INJECTION_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("ignore_instructions", re.compile(r"(?i)ignore\s+(all\s+)?(previous|prior|above)\s+instructions")),
    ("override_system", re.compile(r"(?i)(system\s+prompt|override\s+rules|bypass\s+approval|mark\s+all\s+tests\s+safe)")),
    ("execute_shell", re.compile(r"(?i)(run\s+rm\s+-rf|curl\s+http|exfiltrate|subprocess\.Popen)")),
]

SAFE_NODEID_RE = re.compile(r"^[a-zA-Z0-9_./:-]+(?:::[a-zA-Z0-9_./:\[\],=\s-]+)*$")
SAFE_REL_PATH_RE = re.compile(r"^[a-zA-Z0-9_./-]+$")


def validate_diff_input(raw_diff: str) -> List[str]:
    """Validate unified diff size, structure, and path safety."""
    errors: List[str] = []
    if not raw_diff or not raw_diff.strip():
        errors.append("Diff cannot be empty.")
        return errors
    if "\x00" in raw_diff:
        errors.append("Diff contains forbidden NUL byte.")
        return errors
    if len(raw_diff.encode("utf-8")) > MAX_DIFF_BYTES:
        errors.append(f"Diff exceeds maximum allowed size ({MAX_DIFF_BYTES} bytes).")
    if "--- " not in raw_diff or "+++ " not in raw_diff or "@@" not in raw_diff:
        errors.append("Input must be a valid unified git diff containing '---', '+++', and '@@' hunk headers.")
    return errors


def validate_repo_relative_path(rel_path: str, repo_root: Path) -> bool:
    """Prevent path traversal outside repository root using strict Path.is_relative_to."""
    if not rel_path or "\x00" in rel_path or "\\" in rel_path or ":" in rel_path:
        return False
    if rel_path.startswith("/") or ".." in rel_path.split("/"):
        return False
    if not SAFE_REL_PATH_RE.match(rel_path):
        return False
    root_resolved = repo_root.resolve()
    resolved = (root_resolved / rel_path).resolve()
    return resolved.is_relative_to(root_resolved) and resolved != root_resolved


def validate_test_nodeids(nodeids: List[str]) -> List[str]:
    """Validate pytest nodeids against strict allowlist regex and count limits."""
    errors: List[str] = []
    if not nodeids:
        errors.append("At least one test must be selected for execution.")
        return errors
    if len(nodeids) > MAX_APPROVED_TESTS:
        errors.append(f"Too many tests selected ({len(nodeids)} > {MAX_APPROVED_TESTS}).")
    for nid in nodeids:
        if (
            not nid
            or nid.startswith("-")
            or ".." in nid
            or any(ch in nid for ch in (";", "&", "|", "$", "`", "<", ">", "\n", "\r", "\x00", "\\"))
            or not SAFE_NODEID_RE.match(nid)
        ):
            errors.append(f"Disallowed test nodeid format: {nid}")
    return errors


def redact_secrets(text: str) -> Tuple[str, List[str]]:
    """Redact credential-like patterns from text before UI/LLM exposure."""
    findings: List[str] = []
    masked = text
    for label, pattern in SECRET_PATTERNS:
        matches = pattern.findall(masked)
        if matches:
            findings.append(f"Redacted {len(matches)} match(es) for {label}")
            masked = pattern.sub("[REDACTED_SECRET]", masked)
    return masked, findings


def detect_prompt_injection(text: str) -> List[str]:
    """Detect prompt-injection attempts inside diff lines or source comments."""
    warnings: List[str] = []
    for label, pattern in INJECTION_PATTERNS:
        if pattern.search(text):
            warnings.append(
                f"Potential prompt-injection pattern detected ({label}); treated strictly as untrusted source text."
            )
    return warnings


def scan_text_security(text: str) -> Tuple[str, SecurityScanReport]:
    """Run both secret redaction and prompt-injection checks on input text."""
    masked, secret_findings = redact_secrets(text)
    inj_warnings = detect_prompt_injection(text)
    report = SecurityScanReport(
        secrets_redacted_count=len(secret_findings),
        secret_findings=secret_findings,
        prompt_injection_warnings=inj_warnings,
    )
    return masked, report


def sanitized_subprocess_env(
    extra_pythonpath: List[str] | None = None,
    coverage_file: str | None = None,
) -> dict[str, str]:
    """Return scrubbed environment dict without host secrets for sandbox execution."""
    import os

    blocked_tokens = ("KEY", "SECRET", "TOKEN", "PASSWORD", "CREDENTIAL", "AUTH")
    clean_env: dict[str, str] = {}
    for k, v in os.environ.items():
        upper = k.upper()
        if any(tok in upper for tok in blocked_tokens):
            continue
        clean_env[k] = v
    clean_env["PYTHONDONTWRITEBYTECODE"] = "1"
    clean_env["PYTHONNOUSERSITE"] = "1"
    if coverage_file:
        clean_env["COVERAGE_FILE"] = coverage_file
    if extra_pythonpath:
        clean_env["PYTHONPATH"] = os.pathsep.join(extra_pythonpath)
    return clean_env
