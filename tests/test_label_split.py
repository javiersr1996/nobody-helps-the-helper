"""Tests for scripts/label_split.py: a seeded 20 / 20 split, stratified by help and doubtful."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from label_split import STRATA, split, stratum  # noqa: E402


def _labels() -> dict[str, dict]:
    """40 labels with the coach's stratum sizes: 13 help-sure, 6 help-doubtful, 19 none-sure,
    2 none-doubtful."""
    sizes = (13, 6, 19, 2)
    out, n = {}, 0
    for (kind, doubtful), size in zip(STRATA, sizes, strict=True):
        for _ in range(size):
            n += 1
            out[f"J{n:02d}"] = {"helper": 7 if kind == "help" else "none", "doubtful": doubtful}
    return out


def test_the_halves_are_twenty_and_twenty_disjoint_and_every_stratum_splits_within_one():
    labels = _labels()
    dev, held = split(labels)
    assert len(dev) == len(held) == 20 and not set(dev) & set(held)
    assert set(dev) | set(held) == set(labels)
    for s in STRATA:
        a = sum(stratum(labels[j]) == s for j in dev)
        b = sum(stratum(labels[j]) == s for j in held)
        assert abs(a - b) <= 1


def test_the_split_is_fixed_by_the_seed_and_moves_with_it():
    labels = _labels()
    assert split(labels) == split(labels)
    assert split(labels, seed=1) != split(labels)
