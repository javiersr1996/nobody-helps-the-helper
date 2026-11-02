"""Tests for scripts/man_left_clearance.py: the committed-minus-reference clearance, its gain from
the start, the nearest-defender counts, and the shipped CSV against an independent recount."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from man_left_clearance import clearance_rows  # noqa: E402

REPORTS = ROOT / "reports"


def _drives(helped_gain: float) -> pd.DataFrame:
    """Two games, four drives per group: every man starts 4 ft clear; the reference gains 1 ft by
    each horizon, the committed group 1 ft plus `helped_gain`."""
    rows = []
    for game in (1, 2):
        for k in range(8):
            helped = k < 4
            gain = 1.0 + (helped_gain if helped else 0.0)
            rows.append({"drive_id": f"d{game}-{k}", "game": game, "helped": helped,
                         "left_clear_0": 4.0, "left_clear_25": 4.0 + gain,
                         "left_clear_38": 4.0 + gain, "left_clear_50": 4.0 + gain,
                         "nearest_who_38": "helper" if k % 2 else "third"})
    return pd.DataFrame(rows)


def _row(rows: pd.DataFrame, quantity: str, horizon: float, who: str = "") -> pd.Series:
    hit = rows[(rows["quantity"] == quantity) & np.isclose(rows["horizon"], horizon)
               & (rows["who"] == who)]
    assert len(hit) == 1
    return hit.iloc[0]


def test_a_known_gain_is_read_as_level_and_gain_and_not_at_the_start() -> None:
    rows = clearance_rows(_drives(helped_gain=0.5))
    assert _row(rows, "start", 0.0)["diff"] == pytest.approx(0.0)
    for sec in (1.0, 1.52, 2.0):
        assert _row(rows, "level", sec)["diff"] == pytest.approx(0.5)
        assert _row(rows, "gain", sec)["diff"] == pytest.approx(0.5)
    assert _row(rows, "gain", 1.52)["n_a"] == 8 and _row(rows, "gain", 1.52)["n_b"] == 8


def test_no_gain_reads_zero_and_a_flipped_split_flips_the_sign() -> None:
    assert _row(clearance_rows(_drives(0.0)), "level", 1.52)["diff"] == pytest.approx(0.0)
    flipped = _drives(helped_gain=0.5).assign(helped=lambda d: ~d["helped"])
    assert _row(clearance_rows(flipped), "level", 1.52)["diff"] == pytest.approx(-0.5)


def test_a_missing_clearance_is_left_out_not_read_as_zero() -> None:
    d = _drives(helped_gain=0.5)
    d.loc[0, "left_clear_38"] = np.nan
    row = _row(clearance_rows(d), "level", 1.52)
    assert row["n_a"] == 7 and row["diff"] == pytest.approx(0.5)


def test_nearest_counts_add_up_per_group() -> None:
    rows = clearance_rows(_drives(0.0))
    near = rows[rows["quantity"] == "nearest"]
    assert near["n_a"].sum() == 8 and near["n_b"].sum() == 8
    assert _row(rows, "nearest", 1.52, "helper")["n_a"] == 4


def test_the_shipped_csv_matches_a_recount_of_its_input() -> None:
    drives = pd.read_csv(REPORTS / "near_committed_drives.csv")
    shipped = pd.read_csv(REPORTS / "man_left_clearance.csv", keep_default_na=False)
    shipped["horizon"] = shipped["horizon"].astype(float)
    a, b = drives[drives["helped"]], drives[~drives["helped"]]
    level = _row(shipped, "level", 1.52)
    assert (int(level["n_a"]), int(level["n_b"])) == (246, 199)
    level_ab = a["left_clear_38"].mean() - b["left_clear_38"].mean()
    assert float(level["diff"]) == pytest.approx(level_ab)
    gain_a = (a["left_clear_38"] - a["left_clear_0"]).mean()
    gain_b = (b["left_clear_38"] - b["left_clear_0"]).mean()
    assert float(_row(shipped, "gain", 1.52)["diff"]) == pytest.approx(gain_a - gain_b)
    helpers = int((a["nearest_who_38"] == "helper").sum())
    assert int(_row(shipped, "nearest", 1.52, "helper")["n_a"]) == helpers
