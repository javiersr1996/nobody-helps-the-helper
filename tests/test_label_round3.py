"""Tests for scripts/label_round3.py: the drives are the coach's consistent first helps, the page
carries his helper and nothing measured, and each score counts what its docstring says."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from label_round3 import (  # noqa: E402
    fisher_greater,
    man_left,
    rotation,
    scores,
    select,
    sign_test,
)

REPORTS = ROOT / "reports"


def load(name: str) -> dict:
    return json.loads((REPORTS / name).read_text(encoding="utf-8"))


KEY3 = load("label_sample3_key.json")
PAGE3 = load("label_sample3.json")


def test_select_keeps_consistent_helps_and_drops_the_matchup_and_second_copies():
    chosen = select(load("label_sample_key.json"), load("label_coach.json")["labels"],
                    load("label_sample2_key.json"), load("label_coach2.json")["labels"])
    sources = [c["source"] for c in chosen]
    assert len(sources) == len(set(sources)) == len(KEY3["drives"]) == 38
    assert not {"J06", "J07", "J34"} & set(sources)  # helper changed when labelled again
    assert all(not s.startswith("K") or s not in {"K04", "K05", "K13", "K14", "K23", "K24",
                                                   "K25", "K39", "K46", "K47"} for s in sources)
    assert all(c["helper_index"] != c["handler_def_index"] for c in chosen)


def test_page_has_his_helper_and_no_measure():
    text = (REPORTS / "label_sample3.json").read_text(encoding="utf-8")
    for word in ("rotation", "man_left", "source", "drive_id", "v2"):
        assert word not in text
    by = {d["id"]: d for d in KEY3["drives"]}
    for d in PAGE3["drives"]:
        assert d["helper_index"] == by[d["id"]]["helper_index"]
        assert 5 <= d["helper_index"] <= 9


def test_fisher_one_sided_matches_known_tables():
    assert fisher_greater(5, 0, 1, 9) == pytest.approx(0.001998, abs=1e-6)
    assert fisher_greater(7, 3, 4, 20) == pytest.approx(0.004785, abs=1e-6)
    assert fisher_greater(0, 5, 0, 10) == 1.0
    assert fisher_greater(0, 0, 3, 3) == 1.0


def test_sign_test():
    assert sign_test(0, 0) == 1.0
    assert sign_test(5, 0) == pytest.approx(1 / 32)
    assert sign_test(10, 7) == pytest.approx(0.3145, abs=1e-4)


def test_man_left_and_rotation_read_the_target_not_the_mover():
    matchup0 = np.array([0, 1, 2, 3, 4], dtype=np.int8)
    assert man_left(matchup0, 2, handler=0) == 2
    assert man_left(np.array([0, 1, 1, 3, 4]), 2, handler=0) is None
    xy = np.zeros((3, 10, 2))
    xy[:, 1] = [10.0, 0.0]          # attacker 1, the man left
    xy[:, 3] = [0.0, 10.0]          # attacker 3, a placebo target
    xy[:, 4] = [0.0, -10.0]         # attacker 4, a placebo target
    xy[1:, 5 + 3] = [4.0, 0.0]      # defender slot 3 moves 4 ft toward the man left
    r = rotation(xy, 0, 2, slot=3, left=1, handler=0, matchup0=matchup0)
    assert r == pytest.approx(4.0)  # +4 toward him, 0 on average toward attackers 2 and 4
    xy[1:, 5 + 3] = [0.0, -4.0]     # the same 4 ft toward attacker 4, a placebo, instead
    assert rotation(xy, 0, 2, slot=3, left=1, handler=0, matchup0=matchup0) == pytest.approx(-2.0)
    xy[1:, 5 + 3] = [0.0, 4.0]      # toward his own man (3): not a placebo target
    assert rotation(xy, 0, 2, slot=3, left=1, handler=0, matchup0=matchup0) == pytest.approx(2.0)


def fake_labels(rule) -> dict:
    return {d["id"]: rule(d) for d in KEY3["drives"]}


def test_primary_counts_second_helps_by_type():
    ids = [d["id"] for d in KEY3["drives"]]
    half = set(ids[: len(ids) // 2])
    labs = fake_labels(lambda d: {
        "type": "last" if d["id"] in half else "corta",
        "second": next(int(i) for i in d["rotation"]) if d["id"] in half and d["rotation"]
        else "none",
        "back": d["id"] not in half, "doubtful": False, "note": ""})
    res = {(r["test"], r["sample"]): r for r in scores(KEY3, labs)}
    prim = res[("second_after_last_vs_corta", "with_doubtful")]
    assert prim["n1"] == len(half) and prim["n2"] == len(ids) - len(half)
    assert prim["k2"] == 0 and prim["reading"] == "SUPPORTS"
    back = res[("back_after_corta_vs_last", "with_doubtful")]
    assert back["k1"] == back["n1"] and back["k2"] == 0


def test_tracking_check_reads_the_named_defender_against_his_mates():
    def label(d):
        rot = {int(i): v["clip_end"] for i, v in d["rotation"].items()
               if int(i) != d["handler_def_index"] and v["clip_end"] is not None}
        best = max(rot, key=rot.get) if len(rot) >= 2 else None
        return {"type": "otra", "second": best if best is not None else "none", "back": False,
                "doubtful": False, "note": ""}
    res = {r["test"]: r for r in scores(KEY3, fake_labels(label))}
    top = res["tracking_sees_second_clip_end"]
    assert top["k2"] == 0 and top["k1"] > 10 and top["reading"] == "SEES"
    worst = {r["test"]: r for r in scores(KEY3, fake_labels(lambda d: {
        **label(d), "second": (min(
            {int(i): v["clip_end"] for i, v in d["rotation"].items()
             if int(i) != d["handler_def_index"] and v["clip_end"] is not None}.items(),
            key=lambda kv: kv[1], default=(None,))[0] or "none")}))}
    assert worst["tracking_sees_second_clip_end"]["reading"] == "OPEN"


def test_a_missing_label_stops_the_score(tmp_path):
    from label_round3 import run_score
    (tmp_path / "label_sample3_key.json").write_text(json.dumps(KEY3), encoding="utf-8")
    (tmp_path / "label_coach3.json").write_text(json.dumps({"labels": {}}), encoding="utf-8")
    with pytest.raises(SystemExit):
        run_score(tmp_path)


def test_rotation_values_are_finite_or_null():
    for d in KEY3["drives"]:
        for v in d["rotation"].values():
            assert all(x is None or math.isfinite(x) for x in v.values())
