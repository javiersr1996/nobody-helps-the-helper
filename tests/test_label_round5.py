"""Tests for scripts/label_round5.py: the geometry is the docstring's, the draw takes what it
says and nothing he has seen, the page does not say which kind a clip is, and each score counts
what its line says."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from label_round5 import (  # noqa: E402
    EVENT_KINDS,
    N_CONTROL,
    N_MISSED,
    draw,
    exact_interval,
    hoop_dist,
    looks_like_drive,
    scores,
    seen_drives,
)

REPORTS = ROOT / "reports"
KEY = json.loads((REPORTS / "label_sample5_key.json").read_text(encoding="utf-8"))
PAGE = json.loads((REPORTS / "label_sample5.json").read_text(encoding="utf-8"))


def test_the_geometry_is_start_gain_and_end():
    assert looks_like_drive(25.0, 8.0)
    assert not looks_like_drive(36.0, 8.0)   # starts too far
    assert not looks_like_drive(20.0, 11.0)  # gains 9 ft
    assert not looks_like_drive(30.0, 13.0)  # ends too far
    assert hoop_dist([40.76, 0.0]) == pytest.approx(0.0)
    assert hoop_dist([-37.76, 4.0]) == pytest.approx(5.0)


def test_the_draw_takes_twenty_missed_and_ten_unseen_controls():
    rows = ([{"showable": True, "drive_id": None}] * 50
            + [{"showable": False, "drive_id": None}] * 5
            + [{"showable": True, "drive_id": f"d{i}"} for i in range(40)])
    seen = {f"d{i}" for i in range(0, 40, 2)}
    got = draw(rows, seen)
    assert got == draw(rows, seen) and len(set(got)) == N_MISSED + N_CONTROL
    assert sum(rows[i]["drive_id"] is None for i in got) == N_MISSED
    assert all(rows[i]["showable"] and rows[i]["drive_id"] not in seen for i in got)
    kinds = ["m" if rows[i]["drive_id"] is None else "c" for i in got]
    assert kinds != sorted(kinds) and kinds != sorted(kinds, reverse=True)  # shuffled


def test_the_committed_sample_is_the_docstrings():
    kinds = [d["kind"] for d in KEY["drives"]]
    assert kinds.count("missed") == N_MISSED and kinds.count("control") == N_CONTROL
    seen = seen_drives() - {d["drive_id"] for d in KEY["drives"]}
    assert all((d["drive_id"] is None) == (d["kind"] == "missed") for d in KEY["drives"])
    assert not {d["drive_id"] for d in KEY["drives"]} & seen
    assert [d["id"] for d in PAGE["drives"]] == [f"N{n:02d}" for n in range(1, 31)]


def test_the_page_does_not_say_which_kind_a_clip_is():
    allowed = {"id", "fps", "n_frames", "drive_start_index", "pass_index", "shot_index",
               "players", "ball_xy", "players_xy", "detected", "events"}
    for d in PAGE["drives"]:
        assert set(d) == allowed
        assert sum(p["handler"] for p in d["players"]) == 1
        for e in d["events"]:
            assert set(e) <= {"frame", "kind", "who", "end"} and e["kind"] in EVENT_KINDS
            assert -75 <= e["frame"] < d["n_frames"] and all(0 <= w <= 9 for w in e["who"])
            assert e["frame"] >= 0 or e["kind"] in ("pick", "off_ball_screen", "handoff")


def test_an_ending_is_the_first_that_fits():
    from label_round5 import ending_of

    assert ending_of(["FGM", "PASS"]) == "shot" and ending_of(["FOUL", "FOU_S", "TO"]) == "foul"
    assert ending_of(["PASS", "TO"]) == "turnover" and ending_of(["AST", "PASS"]) == "pass"
    assert ending_of([]) == "other"


def test_exact_interval_matches_known_values():
    lo, hi = exact_interval(10, 20)
    assert lo == pytest.approx(0.272, abs=0.001) and hi == pytest.approx(0.728, abs=0.001)
    assert exact_interval(0, 20)[0] == 0.0 and exact_interval(20, 20)[1] == 1.0


def test_scores_count_what_each_line_says():
    def lab(is_drive: bool, helper=None) -> dict:
        return {"is_drive": is_drive, "helper": helper}

    key = {"counts": {"not_a_drive": 80, "not_a_drive_plain": 50},
           "drives": [{"id": "a", "kind": "missed", "posts": False, "transition": False},
                      {"id": "b", "kind": "missed", "posts": True, "transition": False},
                      {"id": "c", "kind": "missed", "posts": False, "transition": True},
                      {"id": "d", "kind": "missed", "posts": False, "transition": False},
                      {"id": "e", "kind": "control", "posts": False, "transition": False},
                      {"id": "f", "kind": "control", "posts": False, "transition": False}]}
    labels = {"a": lab(True, 7), "b": lab(False), "c": lab(True, "none"), "d": lab(False),
              "e": lab(True, 6), "f": lab(True, "none")}
    res = {r["test"]: r for r in scores(key, labels)}
    assert (res["missed_is_drive"]["k"], res["missed_is_drive"]["n"]) == (2, 4)
    assert res["missed_is_drive"]["estimate"] == 40.0
    assert (res["control_is_drive"]["k"], res["control_is_drive"]["n"]) == (2, 2)
    plain = res["missed_without_post_or_transition"]
    assert (plain["k"], plain["n"], plain["estimate"]) == (1, 2, 25.0)
    assert (res["help_named_missed"]["k"], res["help_named_missed"]["n"]) == (1, 2)
    assert (res["help_named_control"]["k"], res["help_named_control"]["n"]) == (1, 2)


def test_hard_md_prints_round_5_as_computed():
    from label_round5 import facts

    doc = " ".join((ROOT / "docs" / "HARD.md").read_text(encoding="utf-8").split())
    got = facts()
    assert got["missed"] == "all 20 of the 20" and got["floor"] == "at least 72 of the 87"
    for text in got.values():
        assert text in doc, text


def test_the_list_of_drive_like_touches_is_the_counts():
    import csv

    with (REPORTS / "drive_like_touches.csv").open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    count = json.loads((REPORTS / "drive_like_touches.json").read_text(encoding="utf-8"))
    assert len(rows) == count["candidates"] == KEY["counts"]["candidates"]
    assert sum(r["drive_id"] == "" for r in rows) == count["not_a_drive"] == 87
    ends = count["not_a_drive_by_ending"]
    assert sum(k for k, _ in ends.values()) == 87 and sum(n for _, n in ends.values()) == len(rows)
    assert ends["pass"] == [sum(r["ending"] == "pass" and r["drive_id"] == "" for r in rows),
                            sum(r["ending"] == "pass" for r in rows)]
    listed = {r["touch_id"] for r in rows}
    assert all(d["touch_id"] in listed for d in KEY["drives"])
