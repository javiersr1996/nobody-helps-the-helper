"""Tests for scripts/help_scenes.py: the two rules that pick the page's drives, D2, and a scene
that must agree with `near_help_effect.csv` and the near-help table or not ship."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from conftest import requires_real_dataset

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from help_figures import kickout_three_candidates  # noqa: E402
from help_scenes import (  # noqa: E402
    OPEN_TOLERANCE_FT,
    build_scene,
    check_scene,
    contrast_candidates,
    judge,
    run,
)

from scbasket.io import Dataset  # noqa: E402

SCENES = ROOT / "reports" / "help_scenes.json"
EFFECT = ROOT / "reports" / "near_help_effect.csv"
KINDS = ROOT / "reports" / "help_kinds.csv"
DATA = ROOT / "data" / "raw" / "opendata-basketball"
CACHE = ROOT / "data" / "interim"

# --- hand-built events: drive d1 starts at frame 100, handler 11, shooter 12, shot at 160 ---


def _events(three: bool = True, passer: int = 11, end: str = "kickout", shooter: int = 12,
            with_pass: bool = True) -> dict:
    drives = pd.DataFrame({"id": ["d1"], "chanceId": [1], "startFrame": [100], "endType": [end],
                           "ballhandlerId": [11]})
    shots = pd.DataFrame({"chanceId": [1], "startFrame": [160], "three": [three],
                          "shooterId": [shooter], "closestDefDist": [3.5], "closestDefId": [23],
                          "outcome": [True], "shotClock": [14.0]})
    passes = pd.DataFrame({"chanceId": [1] if with_pass else [], "startFrame": [140] * with_pass,
                           "passerId": [passer] * with_pass, "receiverId": [12] * with_pass})
    return {"drives": drives, "shots": shots, "passes": passes}


def _kinds(committed: bool = True) -> pd.DataFrame:
    return pd.DataFrame({"drive_id": ["d1"], "near_committed": [committed]})


def test_the_hook_rule_takes_a_committed_help_ending_in_a_kickout_three():
    (c,) = kickout_three_candidates(_events(), _kinds(), 1)
    assert c["drive_id"] == "d1" and c["pass_frame"] == 140 and c["shot_frame"] == 160


@pytest.mark.parametrize("spoil", [
    {"events": {"three": False}},  # a two instead of a three
    {"events": {"passer": 15}},  # the pass comes from another player
    {"events": {"with_pass": False}},  # no pass at all
    {"events": {"end": "shotNearBasket"}},  # the drive does not end in a kick-out
    {"kinds": {"committed": False}},  # the help is not committed
])
def test_the_hook_rule_refuses_what_figure_2_refuses(spoil):
    ev = _events(**spoil.get("events", {}))
    assert kickout_three_candidates(ev, _kinds(**spoil.get("kinds", {})), 1) == []


def _near(has_helper: bool) -> pd.DataFrame:
    return pd.DataFrame({"drive_id": ["d1"], "has_helper": [has_helper]})


def test_the_contrast_rule_takes_a_stay_home_rim_drive_the_handler_shoots():
    ev = _events(end="shotNearBasket", shooter=11, with_pass=False, three=False)
    (c,) = contrast_candidates(ev, _near(False), 1)
    assert c["drive_id"] == "d1" and c["pass_frame"] is None and c["shooter_id"] == 11


@pytest.mark.parametrize("spoil", [
    {"has_helper": True},  # the help commits: that is the hook's group
    {"end": "kickout"},  # not a rim drive
    {"shooter": 12},  # another player takes the first shot
])
def test_the_contrast_rule_refuses_what_it_is_not(spoil):
    has_helper = spoil.get("has_helper", False)
    ev = _events(end=spoil.get("end", "shotNearBasket"), shooter=spoil.get("shooter", 11),
                 with_pass=False, three=False)
    assert contrast_candidates(ev, _near(has_helper), 1) == []


# --- D2 and the scene checks on a hand-built game: 100 frames, drive at row 0, shot at row 60 ---

N, SHOT = 100, 60
ROW = pd.Series({"drive_id": "d1", "handler_slot": 0, "handler_def_slot": 0, "helper_def_slot": 1,
                 "left_slot": 1, "flip": 1.0, "has_helper": True, "end_type": "kickout",
                 "helper_help_move": 4.0})
CAND = {"game": 1, "drive_id": "d1", "start_frame": 1000, "shot_frame": 1000 + SHOT,
        "shooter_id": 102, "handler_id": 100, "pass_frame": 1040, "closest_def_dist": 3.5,
        "closest_def_id": 203, "made": True, "shot_clock": 14.0}


def _frames(undetected: tuple[int, int] | None = None) -> SimpleNamespace:
    """Handler (slot 0) still at the origin, the helper (slot 6) walking 4 ft toward him in the
    first second, the shooter (2) at (20, 20) with his defender (8) 3.5 ft above him."""
    xy = np.zeros((N, 10, 2))
    for slot in range(10):
        xy[:, slot] = (slot * 3.0, -8.0)  # everybody else out of the way
    xy[:, 0] = (0.0, 0.0)
    xy[:, 6] = (10.0, 0.0)
    xy[:26, 6, 0] = 10.0 - 4.0 * np.arange(26) / 25
    xy[26:, 6, 0] = 6.0
    xy[:, 2] = (20.0, 20.0)
    xy[:, 8] = (20.0, 23.5)
    detected = np.ones((N, 10), dtype=bool)
    if undetected is not None:
        detected[undetected[0]:, undetected[1]] = False
    return SimpleNamespace(frame_idx=np.arange(1000, 1000 + N), chance_idx=np.zeros(N, int),
                           off_ids=np.tile(np.arange(100, 105), (N, 1)),
                           def_ids=np.tile(np.arange(200, 205), (N, 1)), xy=xy, detected=detected,
                           ball=np.zeros((N, 3)))


EFFECT_ROW = pd.Series({"group": "committed", "secs": SHOT / 25, "clock": 14.0, "open": 3.5})


def _scene(frames=None, kind="hook") -> dict:
    frames = frames or _frames()
    return build_scene(frames, ROW, CAND, judge(frames, ROW, CAND), kind)


def test_the_hand_built_scene_passes_every_check():
    scene = _scene()
    check_scene(scene, ROW, EFFECT_ROW, "hook")
    assert scene["shot_index"] == SHOT and scene["pass_index"] == 40
    assert scene["roles"]["story"] == [0, 2, 5, 6, 8]


@pytest.mark.parametrize("slot", [0, 5, 6, 2, 8])
def test_a_story_player_undetected_is_refused(slot):
    met = judge(_frames(undetected=(30, slot)), ROW, CAND)  # lost from row 30 to the shot
    assert met["window"] and not met["story_detected"]


def test_a_player_outside_the_story_may_be_undetected():
    frames = _frames(undetected=(30, 9))
    met = judge(frames, ROW, CAND)
    assert met["story_detected"]
    scene = build_scene(frames, ROW, CAND, met, "hook")
    assert scene["undetected_frames"] == {"story": 0, "others": SHOT + 1 - 30}
    assert np.asarray(scene["detected"])[SHOT, 9] == 0  # the page can draw him pale


def test_a_lineup_change_inside_the_window_is_not_a_scene():
    frames = _frames()
    frames.off_ids[50:, 3] = 999
    assert not judge(frames, ROW, CAND)["window"]


def test_a_gap_in_the_frames_is_not_a_scene():
    frames = _frames()
    frames.frame_idx[40:] += 1
    assert not judge(frames, ROW, CAND)["window"]


@pytest.mark.parametrize("change, match", [
    ({"secs": 2.5}, "secs"),
    ({"clock": 13.9}, "clock"),
    ({"open": 3.5 + OPEN_TOLERANCE_FT + 0.01}, "open"),
    ({"group": "ref"}, "group"),
])
def test_a_scene_that_disagrees_with_the_effect_csv_is_refused(change, match):
    with pytest.raises(ValueError, match=match):
        check_scene(_scene(), ROW, pd.Series({**EFFECT_ROW.to_dict(), **change}), "hook")


def test_a_help_step_that_is_not_the_tables_is_refused():
    row = ROW.copy()
    row["helper_help_move"] = 3.0
    with pytest.raises(ValueError, match="helper_help_move"):
        check_scene(_scene(), row, EFFECT_ROW, "hook")


def test_a_committed_help_cannot_be_the_contrast_and_the_reverse():
    with pytest.raises(ValueError, match="has_helper"):
        check_scene(_scene(kind="contrast"), ROW, EFFECT_ROW, "contrast")


# --- the shipped file, held to a fresh run of the rules ---


@pytest.fixture(scope="module")
def shipped() -> dict:
    return json.loads(SCENES.read_text(encoding="utf-8"))


@pytest.mark.data
@requires_real_dataset
def test_the_shipped_file_is_what_a_fresh_run_writes(shipped):
    payload, _ = run(Dataset(DATA), CACHE, pd.read_csv(EFFECT))
    assert json.loads(json.dumps(payload)) == shipped


@pytest.mark.data
@requires_real_dataset
def test_the_hook_is_figure_2s_drive_and_every_story_player_is_detected(shipped):
    hook, contrast = shipped["hook"], shipped["contrast"]
    assert hook["drive_id"] == "drive-114243-2-7"
    assert contrast["group"] == "ref" and contrast["end_type"] == "shotNearBasket"
    for scene in (hook, contrast):
        detected = np.asarray(scene["detected"], dtype=bool)
        story = scene["roles"]["story"]
        assert detected[:scene["shot_index"] + 1][:, story].all()
        check_scene(copy.deepcopy(scene), _row_of_scene(scene), _effect_of(scene),
                    scene["kind"])
    assert hook["undetected_frames"]["others"] > 0  # the reason D2 exists


def _effect_of(scene: dict) -> pd.Series:
    return pd.read_csv(EFFECT).set_index("drive_id").loc[scene["drive_id"]]


def _row_of_scene(scene: dict) -> pd.Series:
    """The near-help table's two fields, from the published `help_kinds.csv` (a second route)."""
    kind = pd.read_csv(KINDS).set_index("drive_id").loc[scene["drive_id"]]
    return pd.Series({"has_helper": bool(kind["near_committed"]),
                      "helper_help_move": float(kind["near_move"])})
