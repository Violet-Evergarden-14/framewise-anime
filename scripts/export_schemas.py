"""Regenerate ``schemas/*.schema.json`` from the pydantic models.

Usage: python scripts/export_schemas.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sakuga.schemas import export_schemas  # noqa: E402


def main() -> int:
    written = export_schemas(ROOT / "schemas")
    print(f"wrote {len(written)} schema files to {ROOT / 'schemas'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
