"""Tests for scripts/second_look.py: the contrast read with the coach's second look."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_readme as cr  # noqa: E402
from second_help_page import merge  # noqa: E402
from second_look import looked_again, table  # noqa: E402


def drive(rnd, kind, second, helps, chain=False):
    return {"round": rnd, "type": kind, "second": second, "chain": chain,
            "helps": [{"type": t, "cover": c} for t, c in helps]}


def test_every_help_counts_each_help_and_first_help_one_a_drive():
    drives = [drive(4, "last", 7, [("corta", None), ("last", 7)], chain=True),  # two helps seen
              drive(4, "corta", "none", [("corta", None)]),
              drive(4, "last", "none", [("otra", None)], chain=True),  # no longer a last man's help
              drive(3, "last", 6, [("last", 6)])]
    got = table(drives).set_index(["round", "reading"])
    assert tuple(got.loc[(4, "scored"), ["k1", "n1", "k2", "n2"]]) == (1, 2, 0, 1)
    assert tuple(got.loc[(4, "every_help"), ["k1", "n1", "k2", "n2"]]) == (1, 1, 0, 2)
    assert tuple(got.loc[(4, "first_help"), ["k1", "n1", "k2", "n2"]]) == (0, 0, 0, 2)
    assert tuple(got.loc[(3, "every_help"), ["k1", "n1", "k2", "n2"]]) == (1, 1, 0, 0)
    assert looked_again(drives) == (2, 4)


def test_the_committed_table_is_the_build_and_its_scored_rows_are_the_scores():
    built, committed = table(merge()), cr.csv(cr.LOOK)
    pd.testing.assert_frame_equal(built, committed, check_dtype=False)
    for rnd, scores in ((3, cr.R3), (4, cr.R4)):
        want = cr.r(cr.csv(scores), "second_after_last_vs_corta")
        got = cr.row(committed, round=rnd, reading="scored")
        cells = ("k1", "n1", "k2", "n2")
        assert [int(got[k]) for k in cells] == [int(want[k]) for k in cells]
        assert abs(float(got["p"]) - float(want["p"])) < 1e-3
