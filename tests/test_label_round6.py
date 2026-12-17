"""Tests for scripts/label_round6.py: the bands are the docstring's, the committed sample has
five clips a band none of them seen in round 5, the page does not say the band, and the score
counts the yeses of each band."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from label_round6 import BANDS, N_BAND, band_of, scores, seen_touches  # noqa: E402

REPORTS = ROOT / "reports"
KEY = json.loads((REPORTS / "label_sample6_key.json").read_text(encoding="utf-8"))
PAGE = json.loads((REPORTS / "label_sample6.json").read_text(encoding="utf-8"))


def test_the_bands_are_far_near_and_inside():
    assert band_of(25.0, 8.0) == "inside"
    assert band_of(25.0, 24.0) == "far" and band_of(20.0, 26.0) == "far"
    assert band_of(25.0, 18.0) == "near"   # gains 7 ft
    assert band_of(30.0, 16.0) == "near"   # gains 14 ft, ends 16 ft out
    assert band_of(25.0, 21.0) is None     # gains 4 ft: between far and near
    assert band_of(40.0, 5.0) is None      # starts too far


def test_the_committed_sample_is_five_a_band_unseen_and_unmarked():
    bands = [d["band"] for d in KEY["drives"]]
    assert all(bands.count(b) == N_BAND for b in BANDS)
    assert bands != sorted(bands) and not {d["touch_id"] for d in KEY["drives"]} & seen_touches()
    assert all(band_of(d["start_ft"], d["end_ft"]) == d["band"] for d in KEY["drives"])
    assert [d["id"] for d in PAGE["drives"]] == [f"P{n:02d}" for n in range(1, 16)]
    allowed = {"id", "fps", "n_frames", "drive_start_index", "pass_index", "shot_index",
               "players", "ball_xy", "players_xy", "detected", "events"}
    assert all(set(d) == allowed for d in PAGE["drives"])


def test_scores_count_the_yeses_of_each_band():
    key = {"drives": [{"id": "a", "band": "far"}, {"id": "b", "band": "far"},
                      {"id": "c", "band": "near"}, {"id": "d", "band": "inside"}]}
    labels = {"a": {"is_drive": False}, "b": {"is_drive": True}, "c": {"is_drive": True},
              "d": {"is_drive": True}}
    got = {r["band"]: (r["k"], r["n"], r["said_yes"]) for r in scores(key, labels)}
    assert got == {"far": (1, 2, "b"), "near": (1, 1, "c"), "inside": (1, 1, "d")}


def test_hard_md_prints_round_6_as_computed():
    from label_round6 import facts, pooled_inside

    doc = " ".join((ROOT / "docs" / "HARD.md").read_text(encoding="utf-8").split())
    got = facts()
    assert got["far"] == "none of the 5 far from the three numbers" and pooled_inside() == (23, 25)
    for text in got.values():
        assert text in doc, text
