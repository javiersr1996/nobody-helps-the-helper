"""Tests for scripts/help_model.py: the labels it joins, the features on a toy drive, the fit,
and the committed scores read back from the committed predictions."""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from help_model import (  # noqa: E402
    FEATURES_1,
    FEATURES_2,
    NONE,
    candidate_features,
    fit,
    labels,
    predict,
    second_features,
    versus,
)

from scbasket.frames import N_SIDE  # noqa: E402
from scbasket.wind import HOOP  # noqa: E402

REPORTS = ROOT / "reports"


def read(name: str) -> list[dict]:
    with (REPORTS / name).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def toy() -> tuple[np.ndarray, np.ndarray]:
    """Three frames: the driver (attacker 0) walks at the rim; defender 1 steps into his path,
    defender 2 stands far away with his man (attacker 2)."""
    xy = np.zeros((3, 2 * N_SIDE, 2))
    xy[:, :, 1] = 40.0
    for t in range(3):
        xy[t, 0] = HOOP + np.array([30.0 - 5 * t, 0.0])
        xy[t, N_SIDE + 1] = HOOP + np.array([16.0, 12.0 - 6 * t])
        xy[t, 1] = HOOP + np.array([16.0, 14.0])
        xy[t, N_SIDE + 2] = HOOP + np.array([25.0, -30.0])
        xy[t, 2] = HOOP + np.array([26.0, -31.0])
    return xy, np.array([0, 1, 2, -1, -1])


def test_the_defender_who_steps_into_the_path_reads_as_one():
    xy, matchup0 = toy()
    x = candidate_features(xy, 0, 2, 0, [1, 2], matchup0, screeners=[2])
    row = {f: dict(zip(FEATURES_1, r, strict=True)) for f, r in zip("ab", x, strict=True)}
    assert row["a"]["gets_in"] == 1.0 and row["b"]["gets_in"] == 0.0
    assert row["a"]["path_min"] == 0.0 and row["a"]["reach_min"] == 4.0
    assert row["a"]["leaves_man"] > 10 and row["b"]["leaves_man"] == 0.0
    assert row["a"]["nearest_driver"] == 1.0 and row["b"]["screener_def"] == 1.0
    assert row["a"]["driver_gain"] == 10.0 and row["a"]["window_s"] == 2 / 25


def test_the_cover_gap_is_positive_when_another_defender_is_nearer_the_man_left():
    xy, matchup0 = toy()
    xy[2, N_SIDE + 2] = xy[2, 1] + np.array([1.0, 0.0])
    x = dict(zip(FEATURES_2, second_features(xy, 0, 2, 0, 1, [1, 2], matchup0), strict=True))
    assert x["other"] == 1.0 and x["gap"] == x["helper_far"] - 1.0 > 0
    assert x["has_man"] == 1.0 and x["step_to_left"] > 30


def test_the_fit_finds_the_option_that_was_chosen_and_says_none_otherwise():
    rng = np.random.default_rng(1)
    x = rng.normal(size=(200, 4, 2))
    best = x[:, :, 0].argmax(axis=1)
    y = np.where(x[:, :, 0].max(axis=1) > 0.5, best, NONE)
    said = predict(fit(x, y, l2=0.01), x).argmax(axis=1)
    assert (said == y).mean() > 0.9


def test_versus_counts_only_the_drives_where_they_differ():
    assert versus([True, True, False, True], [True, False, True, False])[:2] == (2, 1)


def test_the_labels_are_the_140_drives_of_rounds_1_2_and_4():
    lab = list(labels().values())
    assert len(lab) == 140
    assert sum(v["helper"] is not None for v in lab) == 72
    assert [sum(v["type"] == t for v in lab) for t in ("corta", "last", "otra")] == [35, 28, 6]
    assert sum(bool(v["second"]) for v in lab) == 27
    assert not any(v["id"].startswith(("N", "P")) for v in lab)


def test_the_scores_are_the_predictions_counted():
    pred, score = read("help_model_predictions.csv"), {r["test"]: r for r in
                                                       read("help_model_scores.csv")}
    seen = [r for r in pred if r["label_id"]]
    rest = [r for r in pred if not r["label_id"]]
    assert (len(pred), len(seen), len(rest)) == (618, 140, 478)
    assert {r["reading"] for r in seen} == {"left out of the fit (its game)"}
    exact = sum(r["helper"] == r["his_helper"] for r in seen)
    yes_no = sum((r["helper"] == "") == (r["his_helper"] == "") for r in seen)
    assert (exact, yes_no) == (85, 93)
    assert int(score["exact_model"]["k"]) == exact
    assert int(score["help_yes_no_model"]["k"]) == yes_no
    assert int(score["exact_always_none"]["k"]) == sum(r["his_helper"] == "" for r in seen) == 68
    assert score["exact_model"]["reading"] == "BEATS always none"
    assert float(score["exact_model"]["p"]) < 0.05
    for what, hit in (("help", lambda r: r["helper"] != ""),
                      ("corta", lambda r: r["type"] == "corta"),
                      ("last", lambda r: r["type"] == "last"),
                      ("second", lambda r: r["second"] == "1")):
        assert score[f"unseen_{what}"]["reading"].endswith(
            f"the model names {sum(hit(r) for r in rest)}")
        assert int(score[f"count_{what}_model_cv"]["k"]) == sum(hit(r) for r in seen)


def test_the_second_help_end_to_end_does_not_beat_never():
    score = {r["test"]: r for r in read("help_model_scores.csv")}
    e2e = score["second_end_to_end"]
    assert int(e2e["wins"]) < int(e2e["losses"])
    assert (int(e2e["k"]), int(e2e["n"])) == (97, 137)


def test_the_notes_print_the_scores():
    doc = " ".join((ROOT / "docs" / "HARD.md").read_text(encoding="utf-8").split())
    s = {r["test"]: r for r in read("help_model_scores.csv")}
    for what in ("help", "corta", "last", "second"):
        said = s[f"unseen_{what}"]["reading"].split("sample ")[1].split(";")[0]
        est, interval = said.split(" ", 1)
        assert f"{est} {interval}" in doc or f"{est} of them {interval}" in doc, said
    assert (f"on {s['exact_model']['k']} of {s['exact_model']['n']} drives; \"nobody ever "
            f"helps\" gets {s['exact_always_none']['k']} (sign test p "
            f"{float(s['exact_model']['p']):.3f}) and my frozen rule {s['exact_rule_v2']['k']}"
            ) in doc
    assert f"{s['type_on_his_helper']['k']} of {s['type_on_his_helper']['n']}." in doc
    given, never, e2e = s["second_given_his_helper"], s["second_never"], s["second_end_to_end"]
    assert (f"on {given['k']} of {given['n']} drives (\"never\" gets {never['k']}; AUC "
            f"{float(given['reading'].split('AUC ')[1].split(',')[0]):.2f})") in doc
    assert f"{e2e['k']} of {e2e['n']} against {int(e2e['n']) - 27}" in doc
