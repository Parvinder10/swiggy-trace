"""Configuration constants and paths for SWIGGY TRACE."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SYNTHETIC_REPO_PATH = PROJECT_ROOT / "synthetic_repo"
ML_ARTIFACTS_DIR = PROJECT_ROOT / "ml_artifacts"
AUDIT_LOG_DIR = PROJECT_ROOT / "audit_logs"
FRONTEND_DIST_DIR = PROJECT_ROOT / "frontend" / "dist"

ALLOWED_SERVICES = (
    "orders",
    "payments",
    "restaurants",
    "pricing",
    "delivery",
    "notifications",
    "common",
)

MAX_DIFF_BYTES = 200_000
MAX_EXECUTION_SECONDS = 15
MAX_APPROVED_TESTS = 50
