"""Small deterministic QA helpers shared by stages."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from PIL import Image

from .models import AutoQAReport, Provenance, QACheck
from .state import utc_now


def check(name: str, passed: bool, detail: str = "", severity: str = "error") -> QACheck:
    return QACheck(name=name, passed=bool(passed), detail=detail, severity=severity)  # type: ignore[arg-type]


def file_exists(path: Path) -> bool:
    return path.exists() and path.stat().st_size > 0


def image_readable(path: Path) -> bool:
    if not file_exists(path):
        return False
    try:
        with Image.open(path) as im:
            im.verify()
        return True
    except Exception:
        return False


def make_report(
    target: str, checks: Iterable[QACheck], generator: str = "code", issues: Iterable = ()
) -> AutoQAReport:
    checks = list(checks)
    passed = all(c.passed for c in checks if c.severity == "error")
    return AutoQAReport(
        target=target,
        passed=passed,
        checks=checks,
        issues=list(issues),
        provenance=Provenance(generator=generator, provider="local", created_at=utc_now()),
    )
