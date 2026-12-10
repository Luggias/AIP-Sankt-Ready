"""Checks of the shared types and test helpers (CS 1). Module tests belong to BWL 1-3."""

import ast
import dataclasses
from datetime import UTC, timedelta
from pathlib import Path

import pytest

from domain.testing import utc, zurich
from domain.types import DURATIONS, POINTS, Format, Reason, Slot

DOMAIN = Path(__file__).resolve().parents[2] / "domain"
ALLOWED_TOP_LEVEL = {
    "domain",
    "dataclasses",
    "datetime",
    "enum",
    "zoneinfo",
    "typing",
    "collections",
    "itertools",
    "functools",
    "math",
    "statistics",
    "re",
    "unicodedata",
    "__future__",
}


def test_points_per_reason():
    assert POINTS == {Reason.LATE_CANCELLATION: 1, Reason.NO_SHOW: 2}


def test_durations_per_format():
    """Session 2: case study 90 min, technical at least 60, personal fit at least 30; case study
    and technical also 120 since CS 1, 10.12.2026."""
    assert DURATIONS == {
        Format.CASE: (90, 120),
        Format.TECHNICAL: (60, 90, 120),
        Format.FIT: (30, 45, 60, 90),
    }


def test_types_are_immutable():
    slot = Slot(
        1, 2, utc(2026, 12, 10, 13), timedelta(hours=1), Format.TECHNICAL, online=True, booked=False
    )
    with pytest.raises(dataclasses.FrozenInstanceError):
        slot.booked = True  # type: ignore[misc]


def test_zurich_helper_converts_to_utc():
    assert zurich(2026, 12, 10, 14) == utc(2026, 12, 10, 13)  # winter: UTC+1
    assert zurich(2026, 7, 1, 14) == utc(2026, 7, 1, 12)  # summer: UTC+2
    assert zurich(2026, 12, 10, 14).tzinfo == UTC


@pytest.mark.parametrize("path", sorted(DOMAIN.glob("*.py")), ids=lambda p: p.name)
def test_domain_imports_only_stdlib(path: Path):
    """Rule from Session 1: domain modules import no database or web framework."""
    tree = ast.parse(path.read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""]
        else:
            continue
        for name in names:
            assert name.split(".")[0] in ALLOWED_TOP_LEVEL, f"{path.name} imports {name}"
