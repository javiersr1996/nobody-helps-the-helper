"""Tests for scripts/label_agreement.py: the three agreement metrics and their baselines."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from label_agreement import permutation, score, wilson  # noqa: E402

COACH = {"A": 7, "B": None, "C": 8, "D": None}


def test_exact_counts_same_defender_or_both_none_and_identity_reads_only_both_help():
    s = score({"A": 7, "B": None, "C": 6, "D": 9}, COACH, list(COACH))
    assert s["exact"] == 2  # A same defender, B both none; C wrong man, D false help
    assert (s["sens"], s["n_help"]) == (2, 2)
    assert (s["spec"], s["n_none"]) == (1, 2)
    assert (s["ident"], s["n_both"]) == (1, 2)


def test_always_none_scores_the_share_of_none_and_no_sensitivity():
    s = score(dict.fromkeys(COACH), COACH, list(COACH))
    assert s["exact"] == 2 and s["sens"] == 0 and s["spec"] == 2 and s["n_both"] == 0


def test_wilson_matches_the_textbook_values_and_stays_inside_zero_one():
    lo, hi = wilson(0, 10)
    assert lo == 0.0 and hi == pytest.approx(0.2775, abs=1e-3)
    lo, hi = wilson(5, 10)
    assert (lo, hi) == pytest.approx((0.2366, 0.7634), abs=1e-3)


def test_a_rule_copying_the_labels_beats_its_shuffles_and_a_constant_rule_cannot():
    rng = np.random.default_rng(0)
    ids = [f"X{i}" for i in range(12)]
    coach = {j: (5 + i % 5 if i % 2 else None) for i, j in enumerate(ids)}
    mean, p = permutation(coach, coach, ids, rng, observed=12)
    assert mean < 12 and p < 0.01
    none = dict.fromkeys(ids)
    mean, p = permutation(none, coach, ids, rng, observed=score(none, coach, ids)["exact"])
    assert mean == 6 and p == 1.0
