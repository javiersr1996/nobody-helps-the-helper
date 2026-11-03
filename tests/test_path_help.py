"""Tests for scripts/path_help.py: the coach's helper is who steps into the handler's path.

One hand-built scene, keyframed, in the attacking frame (hoop at (HOOP_X, 0)); the raw matchup
is the identity (attacker j guarded by defender j, xy row 5 + j). The handler (attacker 0)
drives from (-16, 0) to (-26, 0) in 2.0 s with his defender (row 5) in front of him. Attacker 1
cuts BEHIND the ball, from (-14, -12) to (-6, -4) in 1.0 s, and his defender (row 6) goes with
him 1.5 ft away: he is the nearest off-ball defender, and `help_kinds` reads him as a
committed near helper. Defender 2 (row 7) starts at (-30, 12) by his man in the corner and,
in the full scene, steps in front of the handler at (-28, 1.5) by 1.5 s.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from test_wind import _drives, _frames

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from path_help import comparisons, in_path, path_helper, path_kinds  # noqa: E402

from scbasket.help_kinds import drive_kinds  # noqa: E402
from scbasket.wind import help_table  # noqa: E402

N = 60
FIRST = 100
START = np.array([
    [-16.0, 0.0], [-14.0, -12.0], [-30.0, 15.0], [-10.0, 20.0], [-38.0, -10.0],
    [-19.0, 0.0], [-15.5, -12.0], [-30.0, 12.0], [-12.0, 18.0], [-36.0, -8.0],
])
DRIVE = {0: [(0, (-16.0, 0.0)), (50, (-26.0, 0.0)), (N, (-26.0, 0.0))],
         5: [(0, (-19.0, 0.0)), (50, (-29.0, 0.0)), (N, (-29.0, 0.0))],
         1: [(0, (-14.0, -12.0)), (25, (-6.0, -4.0)), (N, (-6.0, -4.0))],
         6: [(0, (-15.5, -12.0)), (25, (-7.5, -4.0)), (N, (-7.5, -4.0))]}
STEP_IN = [(0, (-30.0, 12.0)), (38, (-28.0, 1.5)), (N, (-28.0, 1.5))]


def _scene(extra: dict | None = None):
    keys = {**DRIVE, **(extra or {})}
    xy = np.repeat(START[None], N, axis=0)
    t = np.arange(N)
    for row, points in keys.items():
        f, p = zip(*points, strict=True)
        xy[:, row] = np.stack([np.interp(t, f, [q[0] for q in p]),
                               np.interp(t, f, [q[1] for q in p])], axis=1)
    return _frames(xy, np.arange(FIRST, FIRST + N))


def _rows(frames) -> pd.Series:
    drives = _drives().assign(blowby=False)
    return path_kinds(frames, drive_kinds(frames, drives, help_table(frames, drives))).iloc[0]


def test_a_follower_of_a_cutter_is_not_the_helper_and_a_defender_stepping_in_is():
    row = _rows(_scene({7: STEP_IN}))
    # the current rule's reading, the failure this script exists for
    assert row["near_slot"] == 1 and row["near_committed"] and row["near_follower"]
    assert row["path_status"] == "helper" and row["path_slot"] == 2
    assert row["path_man"] == 2 and row["path_stance"] == "committed" and row["path_committed"]
    assert not row["path_none"]


def test_with_only_the_follower_moving_nobody_is_in_the_path():
    row = _rows(_scene())
    assert row["near_committed"] and row["near_follower"]
    # the handler's own defender is in front all the way and never counts
    assert row["path_status"] == "none" and row["path_slot"] == -1
    assert row["path_none"] and not row["path_committed"]


def test_a_defender_in_the_path_from_the_start_is_occupied_not_a_helper():
    row = _rows(_scene({7: [(0, (-20.0, 1.0)), (N, (-20.0, 1.0))]}))
    assert row["path_status"] == "occupied" and row["path_slot"] == -1
    assert not row["path_none"] and not row["path_committed"]


def test_a_path_helper_back_by_his_man_at_two_seconds_is_recovered():
    back = [(0, (-30.0, 12.0)), (25, (-25.0, 1.0)), (50, (-30.0, 12.0)), (N, (-30.0, 12.0))]
    row = _rows(_scene({7: back}))
    assert row["path_status"] == "helper" and row["path_slot"] == 2
    assert row["path_stance"] == "recovered" and not row["path_committed"]


def test_in_path_needs_front_lane_and_reach():
    frames = _scene({7: STEP_IN})
    xy = frames.xy.astype(np.float64)
    inside, seg = in_path(xy, 0, 0, [1, 2], 50)
    assert not inside[:, 0].any()  # the follower is behind the handler (u < 0) throughout
    assert not inside[0, 1] and inside[38:, 1].all()
    assert abs(seg[50, 1] - 1.5) < 0.05  # 1.5 ft beside the line, 2 ft in front of the handler


def test_without_the_window_the_drive_is_counted_not_classified():
    frames = _scene({7: STEP_IN})
    assert path_helper(frames, 20, 0, 0) == ("no_window", -1)


def test_agree_keeps_only_the_drives_where_both_rules_say_the_same():
    pk = pd.DataFrame({
        "drive_id": ["a", "b", "c", "d"], "handler_slot": [0, 0, 0, 0],
        "near_slot": [1, 1, 1, 1], "path_slot": [1, 2, -1, -1],
        "path_status": ["helper", "helper", "none", "occupied"],
        "near_committed": [True, True, False, False], "near_ref": [False, False, True, True],
        "path_committed": [True, True, False, False], "path_none": [False, False, True, False]})
    c = comparisons(pk)
    assert c["agree"]["near_committed"].tolist() == [True, False, False, False]
    assert c["agree"]["near_ref"].tolist() == [False, False, True, False]
    assert c["path"]["near_committed"].tolist() == [True, True, False, False]
    assert c["current"]["near_ref"].tolist() == [False, False, True, True]


def test_the_shipped_current_comparison_reproduces_near_help_effect():
    ours = pd.read_csv(ROOT / "reports" / "path_help_effect_summary.csv")
    ours = ours[ours["comparison"] == "current"].drop(columns="comparison").reset_index(drop=True)
    theirs = pd.read_csv(ROOT / "reports" / "near_help_effect_summary.csv")
    pd.testing.assert_frame_equal(ours, theirs, check_dtype=False)
    hook = pd.read_csv(ROOT / "reports" / "path_help.csv").set_index("drive_id")
    row = hook.loc["drive-114243-2-7"]
    assert row["near_slot"] == 3 and row["path_slot"] == 4 and row["path_man"] == 0
