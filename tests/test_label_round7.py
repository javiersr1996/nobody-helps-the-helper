"""Tests for scripts/label_round7.py: the sample is every yes-or-no disagreement plus a seeded
draw of the rest, the page says nothing of either look, and the shares are weighted."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from label_round7 import N_AGREE, draw, pick, readings, scores, share, strata  # noqa: E402

REPORTS = ROOT / "reports"
KEY = json.loads((REPORTS / "label_sample7_key.json").read_text(encoding="utf-8"))
PAGE = json.loads((REPORTS / "label_sample7.json").read_text(encoding="utf-8"))


def test_the_sample_is_every_disagreement_and_a_seeded_draw_of_the_rest():
    differ, same = strata(readings())
    assert (len(differ), len(same)) == (47, 93)
    drawn = draw(differ, same)
    assert drawn == draw(differ, same)
    assert drawn == [(d["source"], d["stratum"]) for d in KEY["drives"]]
    assert sorted(s for s, st in drawn if st == "disagree") == sorted(differ)
    agree = [s for s, st in drawn if st == "agree"]
    assert len(agree) == len(set(agree)) == N_AGREE and set(agree) <= set(same)
    assert [st for _, st in drawn] != sorted(st for _, st in drawn)  # shuffled, not in blocks


def test_the_page_shows_the_first_clip_and_nothing_of_either_look():
    assert [d["id"] for d in PAGE["drives"]] == [f"Q{n:02d}" for n in range(1, 91)]
    assert set(PAGE["drives"][0]) == {"id", "fps", "n_frames", "drive_start_index", "pass_index",
                                      "shot_index", "players", "ball_xy", "players_xy",
                                      "detected"}
    text = (REPORTS / "label_sample7.json").read_text(encoding="utf-8")
    assert not any(w in text for w in ("stratum", "disagree", "source", "helper", "drive-"))
    first = json.loads((REPORTS / "label_sample4.json").read_text(encoding="utf-8"))
    k = next(d for d in KEY["drives"] if d["source"].startswith("M"))
    old = next(d for d in first["drives"] if d["id"] == k["source"])
    new = next(d for d in PAGE["drives"] if d["id"] == k["id"])
    assert {**old, "id": k["id"]} == new


def test_the_handlers_own_defender_reads_as_none():
    assert pick({"helper": 7}, 7) == "" and pick({"helper": "none"}, 7) == ""
    assert pick({"helper": 8}, 7) == "8"


def test_shares_weigh_the_agreeing_drives_for_the_ones_not_drawn():
    rows = [{"w": 1.0, "hit": True}, {"w": 1.0, "hit": False}, {"w": 2.0, "hit": True}]
    assert share(rows, lambda r: r["hit"]) == (2, 3, 0.75)


def test_a_coach_who_repeats_himself_puts_the_model_below_the_ceiling():
    by_label = {r["label_id"]: r for r in readings()}
    labels = {d["id"]: {"helper": by_label[d["source"]]["his_helper"] or "none"}
              for d in KEY["drives"]}
    res = {(r["test"], r["sample"]): r for r in scores(KEY, labels)}
    assert res[("against_second_look_exact", "first")]["weighted_share"] == 1.0
    assert res[("same_answer_yes_no", "disagree")]["k"] == 47
    model = res[("against_second_look_exact", "model")]
    # an estimate from the 43 drawn: near the 85 and the 68 of 140, not equal to them
    assert abs(model["weighted_share"] - 85 / 140) < 0.05 and model["reading"] == "BELOW IT"
    assert abs(res[("on_stable_exact", "none")]["weighted_share"] - 68 / 140) < 0.05
