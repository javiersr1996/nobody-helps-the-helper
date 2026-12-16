"""Tests for scripts/help_context.py: the two tables the README quotes, read back from the CSV."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_readme as cr  # noqa: E402
from help_context import points_by_help, screens_around  # noqa: E402


def toy() -> pd.DataFrame:
    rows = [  # round, scored, type, second, points, pick, off_ball_screen, handoff
        (1, False, "", False, 3, True, False, False),
        (2, False, "", False, 0, False, False, False),
        (3, True, "last", True, 2, False, False, False),  # round 3 is not a first-help round
        (4, True, "last", True, 3, False, True, False),
        (4, True, "last", False, 0, False, False, True),
        (4, True, "corta", False, 2, False, False, False),
        (4, False, "corta", True, 3, True, True, False),  # named, not scored: out of the points
    ]
    return pd.DataFrame(rows, columns=["round", "scored", "type", "second", "points", "pick",
                                       "off_ball_screen", "handoff"])


def test_points_are_the_mean_of_the_scored_helps_of_each_kind():
    got = points_by_help(toy())
    assert got[("last", True)] == (2, 2.5) and got[("last", False)] == (1, 0.0)
    assert got[("corta", False)] == (1, 2.0) and got[("corta", True)][0] == 0


def test_a_screen_is_any_of_the_three_and_only_first_help_rounds_count():
    assert screens_around(toy()) == (4, 6)


def test_the_committed_table_has_the_readmes_denominators():
    df = cr.csv(cr.CONTEXT)
    got, both = points_by_help(df), cr.after_last()
    assert got[("last", True)][0] == both["second"]
    assert got[("last", False)][0] == both["n"] - both["second"]
    short = cr.rounds("second_after_last_vs_corta")  # k2 of n2: short helps with a second help
    assert got[("corta", True)][0] == sum(int(x["k2"]) for x in short)
    assert got[("corta", True)][0] + got[("corta", False)][0] == sum(int(x["n2"]) for x in short)
    assert int(df["scored"].sum()) == cr.round3_drives() + cr.round4_helps(cr.csv(cr.R4))
    assert screens_around(df)[1] == cr.first_help_drives()
