"""Tests for scripts/shot_quality_calibration.py: a calibrated score reads as calibrated, the
unscored shots are left out, and the shipped CSV is the real shots' calibration and still says
what licenses expected points in near_help_effect.py."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from conftest import REAL_DATASET_ROOT, requires_real_dataset

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from shot_quality_calibration import calibration  # noqa: E402

from scbasket.io import Dataset  # noqa: E402

SHIPPED = ROOT / "reports" / "shot_quality_calibration.csv"


def _calibrated() -> pd.DataFrame:
    """Ten score levels 5, 15, ..., 95, 20 shots each, made exactly at the score's rate; every
    other shot a three; and five unscored shots, all made."""
    rows = []
    for level in range(10):
        p = 0.05 + 0.1 * level
        made = round(p * 20)
        rows += [(100 * p, i < made, i % 2 == 1) for i in range(20)]
    rows += [(np.nan, True, False)] * 5
    return pd.DataFrame(rows, columns=["shotQuality", "outcome", "three"])


def test_a_calibrated_score_gives_slope_one_and_each_decile_on_the_diagonal():
    out = calibration(_calibrated()).set_index("group")
    deciles = out.loc[[f"decile_{d}" for d in range(10)]]
    assert (deciles["n"] == 20).all()
    assert deciles["score"].to_numpy() == pytest.approx(deciles["made"].to_numpy())
    assert deciles["score"].to_numpy() == pytest.approx(0.05 + 0.1 * np.arange(10))
    assert out.loc["all", "slope"] == pytest.approx(1.0)


def test_the_brier_scores_are_the_scores_and_the_base_rates_squared_errors():
    out = calibration(_calibrated()).set_index("group")
    p = 0.05 + 0.1 * np.arange(10)
    assert out.loc["all", "brier"] == pytest.approx(np.mean(p * (1 - p)))
    assert out.loc["all", "brier_base"] == pytest.approx(0.25)


def test_unscored_shots_are_left_out_and_the_split_covers_every_scored_one():
    out = calibration(_calibrated()).set_index("group")
    assert out.loc["all", "n"] == 200  # not 205
    assert out.loc["all", "made"] == pytest.approx(0.5)
    assert out.loc["two", "n"] + out.loc["three", "n"] == 200


def _shipped() -> pd.DataFrame:
    if not SHIPPED.exists():
        pytest.skip("shot_quality_calibration.csv not written yet")
    return pd.read_csv(SHIPPED).set_index("group")


def test_the_shipped_check_still_licenses_reading_the_score_as_a_make_probability():
    out = _shipped()
    total = out.loc["all", "n"]
    assert out.loc[[f"decile_{d}" for d in range(10)], "n"].sum() == total
    assert out.loc["two", "n"] + out.loc["three", "n"] == total
    assert 0.9 <= out.loc["all", "slope"] <= 1.1
    assert out.loc["all", "brier"] < out.loc["all", "brier_base"]
    assert abs(out.loc["all", "score"] - out.loc["all", "made"]) < 0.03


@pytest.mark.data
@requires_real_dataset
def test_the_shipped_csv_is_the_real_shots_calibration():
    ds = Dataset(REAL_DATASET_ROOT)
    shots = pd.concat([ds.events(g)["shots"] for g in ds.game_ids], ignore_index=True)
    fresh = calibration(shots).set_index("group")
    pd.testing.assert_frame_equal(fresh, _shipped(), check_dtype=False)
