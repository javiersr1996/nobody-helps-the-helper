"""Tests for scripts/path_landmark.py: alive at L, and both helper rules read on frames up to L.

The scene is `test_path_help`'s: the nearest defender (row 6) goes with his man cutting behind
the ball, and defender 2 (row 7) steps in front of the handler between 1.0 and 1.5 s.
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
from test_path_help import FIRST, STEP_IN, N, _scene

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from path_landmark import alive_status, classify  # noqa: E402

NEAR = 1  # the follower, nearest the ball at the start
DRIVE = SimpleNamespace(startFrame=FIRST, endFrame=FIRST + N - 1, chanceId=7)
NONE = pd.DataFrame({"chanceId": [], "startFrame": []})


def _events(frame: int) -> pd.DataFrame:
    return pd.DataFrame({"chanceId": [7], "startFrame": [frame]})


def test_at_one_second_the_follower_is_committed_and_nobody_is_in_the_path():
    out = classify(_scene({7: STEP_IN}), 0, 0, 0, NEAR, 25)
    assert out["cur_committed"] and not out["cur_ref"]
    assert out["path_status"] == "none" and out["path_none"] and not out["agree_committed"]


def test_at_one_and_a_half_seconds_the_defender_stepping_in_is_the_path_helper():
    out = classify(_scene({7: STEP_IN}), 0, 0, 0, NEAR, 38)
    assert out["path_status"] == "helper" and out["path_slot"] == 2 and out["path_committed"]
    assert out["cur_committed"] and not out["agree_committed"] and not out["agree_ref"]


def test_no_frame_after_the_landmark_is_read():
    frames = _scene({7: STEP_IN})
    scrambled = _scene({7: STEP_IN})
    rng = np.random.default_rng(0)
    scrambled.xy[39:] = rng.uniform(-40, 0, scrambled.xy[39:].shape).astype(np.float32)
    assert classify(frames, 0, 0, 0, NEAR, 38) == classify(scrambled, 0, 0, 0, NEAR, 38)


def test_alive_needs_the_window_the_drive_the_ball_and_no_pass_or_shot_before_L():
    frames = _scene({7: STEP_IN})
    assert alive_status(frames, NONE, NONE, DRIVE, 0, 0, 25) == "alive"
    assert alive_status(frames, NONE, NONE, DRIVE, 40, 0, 25) == "no_window"
    ended = SimpleNamespace(startFrame=FIRST, endFrame=FIRST + 20, chanceId=7)
    assert alive_status(frames, NONE, NONE, ended, 0, 0, 25) == "drive_ended"
    assert alive_status(frames, _events(FIRST + 24), NONE, DRIVE, 0, 0, 25) == "passed"
    assert alive_status(frames, _events(FIRST + 25), NONE, DRIVE, 0, 0, 25) == "alive"
    assert alive_status(frames, NONE, _events(FIRST + 10), DRIVE, 0, 0, 25) == "shot"
    other_chance = pd.DataFrame({"chanceId": [8], "startFrame": [FIRST + 10]})
    assert alive_status(frames, other_chance, NONE, DRIVE, 0, 0, 25) == "alive"
    frames.ball_holder[25] = 3
    assert alive_status(frames, NONE, NONE, DRIVE, 0, 0, 25) == "lost_ball"


def test_the_shipped_summary_counts_only_the_alive_drives_of_each_group():
    rows = pd.read_csv(ROOT / "reports" / "path_landmark.csv")
    summary = pd.read_csv(ROOT / "reports" / "path_landmark_effect_summary.csv")
    rim = summary[(summary["stratum"] == "all") & (summary["measure"] == "rim")]
    groups = {"current": ("cur_committed", "cur_ref"), "path": ("path_committed", "path_none"),
              "agree": ("agree_committed", "agree_ref")}
    assert len(rim) == 6
    for r in rim.itertuples(index=False):
        alive = rows[(rows["landmark"] == r.landmark) & (rows["alive_status"] == "alive")]
        a, b = groups[r.comparison]
        assert r.n_committed == int((alive[a] == True).sum())  # noqa: E712
        assert r.n_ref == int((alive[b] == True).sum())  # noqa: E712
