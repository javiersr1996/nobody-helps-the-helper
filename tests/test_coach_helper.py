"""Tests for scripts/coach_helper.py: the defender who gets into the driver's path to the rim.

One hand-built scene in the attacking frame (hoop at (-40.76, 0)), keyframed, 80 frames. The
handler (attacker 0, row 0) drives from (-16, 0) to (-30, 0) in 2.4 s with his own defender
(slot 0, row 5) in front of him all the way. Slot 1 (row 6) steps from (-30, 12) into the lane
in front of him, at (-28, 2), by 1.6 s. Slot 3 (row 8) stands still at (-24, 5.5): the handler
brushes past him at the edge of the path before slot 1 gets in. Slots 2 and 4 stay far away.
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
from test_wind import _frames

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import coach_helper  # noqa: E402
from coach_helper import (  # noqa: E402
    FROZEN,
    Params,
    drive_rows,
    helper_in_window,
    screener_defenders,
    window_frames,
)

N = 80
FIRST = 100
START = np.array([
    [-16.0, 0.0], [-14.0, -12.0], [-10.0, 20.0], [-12.0, 18.0], [-38.0, -10.0],
    [-19.0, 0.0], [-30.0, 12.0], [-12.0, 22.0], [-24.0, 5.5], [-36.0, -14.0],
])
KEYS = {0: [(0, (-16.0, 0.0)), (60, (-30.0, 0.0)), (N, (-30.0, 0.0))],
        5: [(0, (-19.0, 0.0)), (60, (-33.0, 0.0)), (N, (-33.0, 0.0))],
        6: [(0, (-30.0, 12.0)), (40, (-28.0, 2.0)), (N, (-28.0, 2.0))]}
ALL = [1, 2, 3, 4]


def _xy(extra: dict | None = None) -> np.ndarray:
    keys = {**KEYS, **(extra or {})}
    xy = np.repeat(START[None], N, axis=0)
    t = np.arange(N)
    for row, points in keys.items():
        f, p = zip(*points, strict=True)
        xy[:, row] = np.stack([np.interp(t, f, [q[0] for q in p]),
                               np.interp(t, f, [q[1] for q in p])], axis=1)
    return xy


def _ev(pass_frame: int | None = None, picks: list[dict] | None = None) -> dict:
    passes = pd.DataFrame({"chanceId": ["c1"] if pass_frame else [],
                           "startFrame": [pass_frame] if pass_frame else []})
    cols = ["chanceId", "ballhandlerId", "screenerDefId", "frame"]
    return {"drives": pd.DataFrame({"id": ["d1"], "startFrame": [FIRST], "chanceId": ["c1"]}),
            "passes": passes, "shots": pd.DataFrame({"chanceId": [], "startFrame": []}),
            "picks": pd.DataFrame(picks or [], columns=cols)}


KINDS = pd.DataFrame({"drive_id": ["d1"], "game": [1], "start_frame": [FIRST],
                      "handler_slot": [0], "handler_def_slot": [0]})
DRIVE = SimpleNamespace(startFrame=FIRST, chanceId="c1")


def test_the_defender_who_gets_squarely_in_front_is_the_helper():
    status, slot, entry = helper_in_window(_xy(), 0, N - 1, 0, ALL)
    assert (status, slot) == ("helper", 1)
    assert 25 < entry <= 40


def test_closest_skips_an_earlier_brush_at_the_edge_and_first_takes_it():
    # slot 3 never moves; the handler passes him 5.5 ft off his line before slot 1 gets in
    _, _, entry1 = helper_in_window(_xy(), 0, N - 1, 0, [1])
    status, slot, entry3 = helper_in_window(_xy(), 0, N - 1, 0, [3])
    assert (status, slot) == ("helper", 3) and entry3 < entry1
    assert helper_in_window(_xy(), 0, N - 1, 0, ALL, Params(125, 0.0, "first"))[1] == 3
    assert helper_in_window(_xy(), 0, N - 1, 0, ALL, FROZEN)[1] == 1


def test_a_step_rule_drops_the_standing_defender_and_keeps_the_one_who_steps_in():
    p = Params(125, 2.0, "first")
    assert helper_in_window(_xy(), 0, N - 1, 0, [3], p)[0] == "none"
    assert helper_in_window(_xy(), 0, N - 1, 0, ALL, p)[1] == 1


def test_with_only_the_handlers_own_defender_in_front_nobody_helps():
    still = {6: [(0, (-30.0, 12.0)), (N, (-30.0, 12.0))], 8: [(0, (-24.0, 15.0)),
                                                              (N, (-24.0, 15.0))]}
    assert helper_in_window(_xy(still), 0, N - 1, 0, ALL) == ("none", -1, -1)
    # the handler's own defender (slot 0) is in the path all along, and is never eligible
    assert helper_in_window(_xy(still), 0, N - 1, 0, [0])[0] == "occupied"


def test_a_defender_in_the_path_from_the_start_is_occupied_not_a_helper():
    xy = _xy({6: [(0, (-30.0, 12.0)), (N, (-30.0, 12.0))], 8: [(0, (-24.0, 15.0)),
                                                               (N, (-24.0, 15.0))],
              7: [(0, (-20.0, 1.0)), (N, (-20.0, 1.0))]})
    assert helper_in_window(xy, 0, N - 1, 0, ALL) == ("occupied", -1, -1)


def test_the_window_ends_at_the_first_pass_and_a_later_entry_does_not_count():
    frames = _frames(_xy(), np.arange(FIRST, FIRST + N))
    assert window_frames(frames, _ev(), DRIVE, 0, 125) == N - 1  # the cache ends first
    assert window_frames(frames, _ev(FIRST + 20), DRIVE, 0, 125) == 20
    assert window_frames(frames, _ev(FIRST + 20), DRIVE, 0, 10) == 10  # the cap
    status, slot, _ = helper_in_window(_xy(), 0, 20, 0, [1])
    assert status == "none" and slot == -1


def test_only_the_screeners_defender_on_the_drivers_own_recent_pick_is_excluded():
    frames = _frames(_xy(), np.arange(FIRST, FIRST + N))
    pick = {"chanceId": "c1", "ballhandlerId": 5001, "screenerDefId": 6002, "frame": FIRST - 10}
    assert screener_defenders(frames, _ev(picks=[pick])["picks"], DRIVE, 0, 60, 0) == [1]
    other = {**pick, "ballhandlerId": 5003}
    assert screener_defenders(frames, _ev(picks=[other])["picks"], DRIVE, 0, 60, 0) == []
    old = {**pick, "frame": FIRST - 50}
    assert screener_defenders(frames, _ev(picks=[old])["picks"], DRIVE, 0, 60, 0) == []
    late = {**pick, "frame": FIRST + 61}
    assert screener_defenders(frames, _ev(picks=[late])["picks"], DRIVE, 0, 60, 0) == []


def _helper(ev: dict) -> int:
    frames = _frames(_xy(), np.arange(FIRST, FIRST + N))
    return drive_rows(frames, ev, KINDS, (FROZEN,))[0]["slot"]


def test_the_screeners_defender_stepping_in_is_coverage_and_the_mutation_shows_it(monkeypatch):
    pick = {"chanceId": "c1", "ballhandlerId": 5001, "screenerDefId": 6002, "frame": FIRST}
    assert _helper(_ev()) == 1
    assert _helper(_ev(picks=[pick])) == 3  # slot 1 is the screener's defender
    # mutation: without the exclusion the hedge is read as the help, so the line above fails
    monkeypatch.setattr(coach_helper, "screener_defenders", lambda *a, **k: [])
    assert _helper(_ev(picks=[pick])) == 1


def test_the_window_end_at_the_pass_is_load_bearing(monkeypatch):
    assert _helper(_ev(FIRST + 20)) == -1
    # mutation: without the cut at the first pass the late entry becomes a helper
    monkeypatch.setattr(coach_helper, "first_frames", lambda ev, d: (None, None))
    assert _helper(_ev(FIRST + 20)) == 1
