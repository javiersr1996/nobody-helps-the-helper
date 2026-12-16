"""docs/HARD.md prints the numbers scripts/hard_cases.py computes from the committed labels."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from hard_cases import facts  # noqa: E402

DOC = " ".join((ROOT / "docs" / "HARD.md").read_text(encoding="utf-8").split())


def test_every_fact_is_printed_as_computed():
    got = facts()
    assert got == {"labels": "188 labels", "screen_notes": "18 of my notes",
                   "doubtful": "18 as doubtful", "estimated": "2.8 %",
                   "estimated_end": "2 of the 31 helps"}
    for text in got.values():
        assert text in DOC, text
