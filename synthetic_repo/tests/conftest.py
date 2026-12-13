"""Ensure synthetic_repo root is on sys.path when pytest is invoked from repository root."""

import sys
from pathlib import Path

SYNTHETIC_ROOT = str(Path(__file__).resolve().parents[1])
if SYNTHETIC_ROOT not in sys.path:
    sys.path.insert(0, SYNTHETIC_ROOT)
