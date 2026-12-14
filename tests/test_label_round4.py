"""Tests for scripts/label_round4.py and the position-only measures of label_round3.py: the draw
never takes a drive he has seen, the page carries nothing measured, and each score counts what
its docstring says."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from label_round3 import auc_greater, cover_gap, last_by_position, nearest_to  # noqa: E402
from label_round4 import (  # noqa: E402
    N_DRIVES,
    ball_side,
    draw,
    man_left,
    run_score,
    scores,
    seen_drives,
)

REPORTS = ROOT / "reports"
KEY4 = json.loads((REPORTS / "label_sample4_key.json").read_text(encoding="utf-8"))
PAGE4 = json.loads((REPORTS / "label_sample4.json").read_text(encoding="utf-8"))


def toy_drive(start: list, end: list, ball=(0.0, 5.0)) -> dict:
    """A two-frame page drive: frame 0 is the start, frame 1 the clip's end."""
    return {"drive_start_index": 0, "players_xy": [start, end], "ball_xy": [list(ball), None],
            "players": [{"index": p, "handler": p == 0} for p in range(10)]}


def test_the_draw_is_the_seeds_and_skips_every_drive_seen():
    ids = [f"d{i}" for i in range(618)]
    seen = {f"d{i}" for i in range(0, 164, 2)}
    got = draw(ids, seen)
    assert got == draw(ids, seen) and len(set(got)) == N_DRIVES
    assert not {ids[i] for i in got} & seen
    assert draw(ids, seen, seed=1) != got


def test_the_committed_sample_has_no_drive_of_rounds_1_to_3_nor_the_old_page():
    seen = seen_drives()
    assert len(seen) == 82
    r3 = json.loads((REPORTS / "label_sample3_key.json").read_text(encoding="utf-8"))
    drawn = {d["drive_id"] for d in KEY4["drives"]}
    assert len(drawn) == N_DRIVES and not drawn & seen
    assert not drawn & {d["drive_id"] for d in r3["drives"]}


def test_page_has_nothing_measured_and_no_helper():
    text = (REPORTS / "label_sample4.json").read_text(encoding="utf-8")
    for word in ("matchup", "helper_index", "drive_id", "rotation", "v2"):
        assert word not in text
    assert [d["id"] for d in PAGE4["drives"]] == [d["id"] for d in KEY4["drives"]]


def test_man_left_never_returns_the_handler():
    kd = {"handler_index": 0, "matchup_start": [7, 5, 7, None, 9]}
    assert man_left(kd, 7) == 2
    assert man_left(kd, 6) is None


def test_position_measures_read_the_right_frame():
    start = [[0, 0]] * 5 + [[-25, 0], [-40, 0], [-35, 10], [-20, -10], [-10, 0]]
    end = [[0, 0], [-30, 15], [0, 0], [0, 0], [0, 0],
           [-30, 14], [-29, 15.5], [0, 0], [0, 0], [0, 0]]
    d = toy_drive(start, end)
    assert last_by_position(d, handler_def=6) == 7  # 6 is nearest the rim but is the matchup
    assert last_by_position(d, handler_def=9) == 6
    assert nearest_to(d, 1) == 5                    # 1.0 ft, against 1.1 ft for 6
    assert cover_gap(d, helper=5, left=1) == pytest.approx(1.0 - 1.118, abs=1e-3)
    assert cover_gap(d, helper=8, left=1) > 0


def test_ball_side_uses_the_sign_of_y():
    start = [[0, 5], [0, 8], [0, -8]] + [[0, 0]] * 7
    d = toy_drive(start, start, ball=(0.0, 5.0))
    assert ball_side(d, 1) and not ball_side(d, 2)


def test_auc_and_its_permutation_p():
    auc, p = auc_greater([3.0, 4.0, 5.0], [0.0, 1.0, 2.0], n_perm=2000)
    assert auc == 1.0 and p < 0.1
    auc, p = auc_greater([1.0, 1.0], [1.0, 1.0], n_perm=200)
    assert auc == 0.5 and p > 0.5


def fake_labels(rule) -> dict:
    return {d["id"]: rule(d) for d in KEY4["drives"]}


def test_primary_counts_only_helps_that_are_not_the_matchup():
    ids = [d["id"] for d in KEY4["drives"]]
    def label(d):
        n = ids.index(d["id"])
        if n % 3 == 0:
            return {"helper": "none"}
        helper = next(j for j in range(5, 10) if j != d["handler_def_index"])
        second = next(j for j in range(5, 10) if j not in (helper,))
        last = n % 3 == 1
        return {"helper": helper, "type": "last" if last else "corta",
                "second": second if last else "none", "back": not last, "doubtful": False,
                "note": ""}
    res = {r["test"]: r for r in scores(KEY4, fake_labels(label), PAGE4)
           if r["sample"] != "without_doubtful"}
    assert res["drives_with_a_helper"]["k1"] == 40 and res["drives_with_a_helper"]["k2"] == 0
    prim = res["second_after_last_vs_corta"]
    assert (prim["k1"], prim["n1"], prim["k2"], prim["n2"]) == (20, 20, 0, 20)
    assert prim["reading"] == "REPLICATES"
    back = res["back_after_corta_vs_last"]
    assert (back["k1"], back["k2"]) == (20, 0)
    matchup = fake_labels(lambda d: {"helper": d["handler_def_index"], "type": "last",
                                     "second": "none", "back": False, "doubtful": False})
    res = {r["test"]: r for r in scores(KEY4, matchup, PAGE4)
           if r["sample"] != "without_doubtful"}
    assert res["drives_with_a_helper"]["k2"] == N_DRIVES
    assert res["second_after_last_vs_corta"]["reading"] == "does not"


def test_a_missing_label_stops_the_score(tmp_path):
    (tmp_path / "label_sample4_key.json").write_text(json.dumps(KEY4), encoding="utf-8")
    (tmp_path / "label_sample4.json").write_text(json.dumps(PAGE4), encoding="utf-8")
    (tmp_path / "label_coach4.json").write_text(json.dumps({"labels": {}}), encoding="utf-8")
    with pytest.raises(SystemExit):
        run_score(tmp_path)
