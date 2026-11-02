"""Tests for scripts/near_help_effect.py: the reading of a primary, the per-drive rows (first
shot of the chance, the passes before it, points, the drive's depth), the summary, and the
shipped CSVs against help_kinds and against a fresh run on one real game."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from conftest import REAL_DATASET_ROOT, requires_real_dataset
from test_wind import CACHE_DIR

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from near_help_effect import (  # noqa: E402
    MEASURES,
    PRIMARY,
    drive_rows,
    effect_rows,
    reading,
    summarise,
)

from scbasket.io import Dataset  # noqa: E402
from scbasket.wind import HOOP  # noqa: E402

REPORTS = ROOT / "reports"
START = 1000


def test_a_primary_reads_supports_only_when_its_interval_clears_zero_the_expected_way():
    assert reading(0.05, 0.33, 1) == "SUPPORTS"
    assert reading(0.05, 0.33, -1) == "AGAINST"
    assert reading(-1.2, -0.3, -1) == "SUPPORTS"
    assert reading(-1.2, -0.3, 1) == "AGAINST"
    assert reading(-0.25, 1.27, -1) == "OPEN"
    assert reading(0.0, 0.5, 1) == "OPEN"  # touching zero is not clearing it
    assert PRIMARY == {"passes": 1, "secs": 1, "clock": -1}
    assert "open" in MEASURES and "open" not in PRIMARY  # seen before: reported, not read


def _frames(n: int = 300) -> SimpleNamespace:
    """The handler (slot 0) walks 10 ft straight at the hoop over rows 0-38; the frame-level
    chance changes at row 170, so a drive starting at row 150 never reaches 1.5 s."""
    xy = np.zeros((n, 10, 2), np.float32)
    xy[:, 0] = HOOP + [40.0, 0.0]
    xy[:39, 0, 0] = HOOP[0] + 40.0 - np.linspace(0.0, 10.0, 39)
    xy[39:100, 0, 0] = HOOP[0] + 30.0
    chance = np.where(np.arange(n) < 170, 0, 1)
    return SimpleNamespace(frame_idx=np.arange(START, START + n), chance_idx=chance, xy=xy)


def _events() -> dict:
    drives = pd.DataFrame({
        "id": ["d1", "d2", "d3", "d4", "d5"],
        "chanceId": ["c1", "c2", "c3", "c4", "c5"],
        "startFrame": [START, START + 150, START + 200, START + 210, START + 220],
        "endType": ["pass", "shotNearBasket", "pass", "pass", "pass"],
        "shotClock": [18.0, np.nan, 9.0, 9.0, 9.0],
    })
    shots = pd.DataFrame([
        # chanceId, startFrame, outcome, three, shotQuality, shotClock, closestDefDist
        ("c1", START - 5, True, False, 70.0, 20.0, 1.0),     # before the drive: out of everything
        ("c9", START + 10, True, False, 70.0, 20.0, 2.0),    # another chance: out
        ("c1", START + 50, True, True, 40.0, 6.0, 4.5),      # the first shot
        ("c1", START + 80, True, False, 60.0, 3.0, 9.0),     # the second: its points only
        ("c3", START + 230, False, False, 50.0, 4.0, 2.5),   # on the late threshold
        ("c4", START + 230, False, True, np.nan, np.nan, np.nan),  # no score, no clock, no distance
    ], columns=["chanceId", "startFrame", "outcome", "three", "shotQuality", "shotClock",
                "closestDefDist"])
    fts = pd.DataFrame([("c1", START + 90, True), ("c1", START + 91, False),
                        ("c1", START - 1, True), ("c9", START + 90, True)],
                       columns=["chanceId", "frame", "outcome"])
    passes = pd.DataFrame([("c1", START - 3), ("c1", START), ("c1", START + 20),
                           ("c1", START + 50), ("c9", START + 30),
                           ("c2", START + 160), ("c2", START + 400)],
                          columns=["chanceId", "startFrame"])
    return {"drives": drives, "shots": shots, "free_throws": fts, "passes": passes}


def _kinds() -> pd.DataFrame:
    return pd.DataFrame({
        "drive_id": ["d1", "d2", "d3", "d4", "d5"],
        "handler_slot": [0, 0, 0, 0, 0],
        "near_committed": [True, False, True, False, False],
        "near_ref": [False, True, False, True, False],  # d5: a stunt, in neither group
    })


def _rows() -> pd.DataFrame:
    return pd.DataFrame(effect_rows(_frames(), _events(), _kinds(), 7)).set_index("drive_id")


def test_the_first_shot_of_the_chance_from_the_drives_start_sets_the_outcomes():
    d1 = _rows().loc["d1"]
    assert (d1["group"], d1["game"]) == ("committed", 7)
    assert d1["secs"] == pytest.approx(50 / 25)
    assert (d1["clock"], d1["quality"], d1["three"], d1["late"]) == (6.0, 40.0, 1.0, 0.0)
    assert d1["xpts"] == pytest.approx(0.40 * 3)
    assert d1["rim"] == 0.0 and d1["drive_clock"] == 18.0


def test_open_is_the_first_shots_nearest_defender_distance_at_release():
    rows = _rows()
    assert rows.loc["d1", "open"] == 4.5  # not the earlier shot (1.0), another chance's (2.0)
    assert rows.loc["d3", "open"] == 2.5  # nor the chance's second shot (9.0)
    assert np.isnan(rows.loc["d2", "open"])  # no shot: no distance
    assert np.isnan(rows.loc["d4", "open"])  # a shot with no distance recorded


def test_passes_count_from_the_drives_start_to_the_first_shot_in_the_same_chance():
    rows = _rows()
    assert rows.loc["d1", "passes"] == 2  # on the start frame and at +20; not on the shot frame
    assert rows.loc["d2", "passes"] == 2  # no shot: every pass of the chance after the start


def test_points_add_every_made_shot_and_free_throw_of_the_chance_after_the_start():
    assert _rows().loc["d1", "points"] == 3 + 2 + 1


def test_progress_is_the_handlers_gain_on_the_hoop_over_the_headline_horizon():
    rows = _rows()
    assert rows.loc["d1", "progress"] == pytest.approx(10.0, abs=1e-4)
    assert np.isnan(rows.loc["d2", "progress"])  # the chance changes before 1.5 s


def test_a_drive_with_no_shot_has_no_shot_outcomes_and_zero_expected_points():
    d2 = _rows().loc["d2"]
    assert d2["group"] == "ref" and d2["rim"] == 1.0 and d2["points"] == 0
    assert np.isnan([d2["secs"], d2["clock"], d2["quality"], d2["three"], d2["late"],
                     d2["drive_clock"]]).all()
    assert d2["xpts"] == 0.0


def test_four_seconds_is_late_and_a_shot_with_no_score_has_no_expected_points():
    rows = _rows()
    assert rows.loc["d3", "late"] == 1.0 and rows.loc["d3", "xpts"] == pytest.approx(1.0)
    d4 = rows.loc["d4"]
    assert d4["three"] == 1.0
    assert np.isnan([d4["quality"], d4["clock"], d4["late"], d4["xpts"]]).all()


def test_a_drive_in_neither_group_or_missing_from_the_kinds_is_left_out():
    assert sorted(_rows().index) == ["d1", "d2", "d3", "d4"]
    kinds = _kinds().iloc[:2]
    rows = effect_rows(_frames(), _events(), kinds, 7)
    assert [r["drive_id"] for r in rows] == ["d1", "d2"]


def _table(n_games: int = 6, per_group: int = 6) -> pd.DataFrame:
    """Every game: committed passes 2, reference 1; clock 10 against 8; secs the same mean,
    above in even games and below in odd ones; progress spread so each tercile holds both."""
    rows = []
    for g in range(n_games):
        for group in ("committed", "ref"):
            for i in range(per_group):
                c = group == "committed"
                secs = 3.0 + (0.5 if (g % 2 == 0) == c else -0.5)
                rows.append({"drive_id": f"{g}-{group}-{i}", "game": g, "group": group,
                             "progress": float(i + (0.5 if c else 0.0)),
                             "passes": 2.0 if c else 1.0, "secs": secs,
                             "clock": 10.0 if c else 8.0, "rim": float(i % 2),
                             "quality": 40.0, "three": 0.0, "points": 2.0, "late": 0.0,
                             "xpts": 0.8, "drive_clock": 12.0, "open": 4.0})
    return pd.DataFrame(rows)


def test_the_summary_reads_the_primaries_on_all_rows_only():
    s = summarise(_table()).set_index(["stratum", "measure"])
    assert len(s) == 4 * len(MEASURES)
    assert s.loc[("all", "passes"), "reading"] == "SUPPORTS"
    assert s.loc[("all", "clock"), "reading"] == "AGAINST"
    assert s.loc[("all", "secs"), "reading"] == "OPEN"
    others = s.drop(index=[("all", m) for m in PRIMARY])
    assert (others["reading"] == "").all()


def test_the_summary_counts_games_in_the_expected_direction_with_the_clocks_sign():
    s = summarise(_table()).set_index(["stratum", "measure"])
    assert s.loc[("all", "passes"), "games_expected_dir"] == 6
    assert s.loc[("all", "clock"), "games_expected_dir"] == 0  # 10 > 8, expected less
    assert s.loc[("all", "secs"), "games_expected_dir"] == 3   # the even games
    assert s.loc[("all", "open"), "games_expected_dir"] == 0  # flat 4 = 4: none LESS open
    row = s.loc[("all", "passes")]
    assert (row["committed"], row["ref"], row["diff"]) == (2.0, 1.0, 1.0)
    assert (row["ci_low"], row["ci_high"]) == (1.0, 1.0)


def _shipped() -> tuple[pd.DataFrame, pd.DataFrame]:
    rows_path = REPORTS / "near_help_effect.csv"
    summary_path = REPORTS / "near_help_effect_summary.csv"
    if not (rows_path.exists() and summary_path.exists()):
        pytest.skip("near_help_effect CSVs not written yet")
    return pd.read_csv(rows_path), pd.read_csv(summary_path)


def test_the_shipped_groups_are_the_near_committed_drives_and_their_reference():
    rows, summary = _shipped()
    counts = pd.read_csv(REPORTS / "help_kinds_summary.csv")
    flags = counts[(counts["measure"] == "count") & (counts["kind"] == "flag")]
    want = dict(zip(flags["variant"], flags["n"], strict=True))
    assert rows["drive_id"].is_unique
    assert rows["group"].value_counts().to_dict() == {"committed": want["near_committed"],
                                                      "ref": want["near_ref"]}
    passes = summary[(summary["stratum"] == "all") & (summary["measure"] == "passes")]
    assert (passes["n_committed"].iloc[0], passes["n_ref"].iloc[0]) == (
        want["near_committed"], want["near_ref"])


def test_the_shipped_summary_means_and_readings_are_the_rows():
    rows, summary = _shipped()
    for s in summary[summary["stratum"] == "all"].itertuples(index=False):
        for group, n, mean in (("committed", s.n_committed, s.committed),
                               ("ref", s.n_ref, s.ref)):
            v = rows[rows["group"] == group][s.measure].dropna()
            assert (len(v), v.mean()) == (n, pytest.approx(mean)), (s.measure, group)
        want = reading(s.ci_low, s.ci_high, PRIMARY[s.measure]) if s.measure in PRIMARY else ""
        assert (s.reading if isinstance(s.reading, str) else "") == want, s.measure


@pytest.mark.data
@requires_real_dataset
def test_one_real_game_rebuilds_its_shipped_rows():
    rows, _ = _shipped()
    game = 114086
    fresh = pd.DataFrame(drive_rows(Dataset(REAL_DATASET_ROOT), game, CACHE_DIR))
    shipped = rows[rows["game"] == game].reset_index(drop=True)
    assert len(shipped) > 0
    pd.testing.assert_frame_equal(fresh, shipped, check_dtype=False)
