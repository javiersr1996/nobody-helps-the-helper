"""Tests for scripts/viewer_clips.py: the committed file's labelled window is the labelled clip."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from viewer_clips import AFTER_CAP_S, BEFORE_CAP_S, DATA, scored, window_check  # noqa: E402

DOC = json.loads((ROOT / "reports" / "viewer_clips.json").read_text(encoding="utf-8"))
CLIPS = {c["id"]: c for c in DOC["clips"]}
TEXT = (ROOT / "reports" / "viewer_clips.json").read_text(encoding="utf-8")


def test_one_clip_for_each_scored_drive_and_its_window_is_the_labelled_clip():
    items = scored()
    assert len(items) == len(CLIPS) == 69
    for item in items:
        window_check(CLIPS[item["id"]], item["page"])


def test_a_window_that_differs_from_the_labelled_clip_is_refused():
    item = scored()[0]
    moved = copy.deepcopy(CLIPS[item["id"]])
    a = moved["label_window"][0]
    moved["players_xy"][a + 3][7][0] += 0.2
    with pytest.raises(SystemExit, match="differs from the labelled clip"):
        window_check(moved, item["page"])
    shifted = copy.deepcopy(CLIPS[item["id"]])
    shifted["label_window"] = [a, shifted["label_window"][1] - 1]
    with pytest.raises(SystemExit, match="window of"):
        window_check(shifted, item["page"])


def test_nothing_private_and_the_caps_hold():
    assert "drive-1" not in TEXT and '"game"' not in TEXT and "drive_id" not in TEXT
    for c in CLIPS.values():
        fps, start = c["fps"], c["drive_start_index"]
        a, b = c["label_window"]
        assert start <= max(BEFORE_CAP_S * fps, start - a)  # the cap, or the window if earlier
        assert c["n_frames"] - 1 - start <= max(AFTER_CAP_S * fps, b - start)
        assert len(c["matchup_start"]) == 5
        assert all(m is None or 5 <= m <= 9 for m in c["matchup_start"])
        assert [e["frame"] for e in c["events"]] == sorted(e["frame"] for e in c["events"])


def test_round_4s_matchup_is_the_keys():
    key = json.loads((ROOT / "reports" / "label_sample4_key.json").read_text(encoding="utf-8"))
    for k in key["drives"]:
        if k["id"] in CLIPS:
            assert CLIPS[k["id"]]["matchup_start"] == k["matchup_start"]


@pytest.mark.skipif(not DATA.exists(), reason="needs the dataset")
def test_the_build_is_deterministic_on_the_dataset():
    from viewer_clips import build

    from scbasket.io import Dataset
    assert build(Dataset(DATA), ROOT / "data" / "interim") == DOC
