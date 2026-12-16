"""The figures' counts come from the scores CSVs and the drive is picked by rule."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from second_help_figures import gaps, outcomes, pick_drive, round_outcomes, round_rows  # noqa: E402

REPORTS = ROOT / "reports"


def test_outcomes_read_the_csvs_and_add_up():
    r3, r4 = round_outcomes(3), round_outcomes(4)
    assert r3["last"] == {"n": 15, "second": 11, "beaten": 6, "third": 5, "back": 0, "nobody": 4}
    assert r3["corta"] == {"n": 18, "second": 2, "beaten": 1, "third": 1, "back": 8, "nobody": 8}
    assert r4["last"] == {"n": 13, "second": 8, "beaten": 6, "third": 2, "back": 0, "nobody": 5}
    assert r4["corta"] == {"n": 17, "second": 4, "beaten": 1, "third": 3, "back": 10, "nobody": 3}
    assert r4["p"] == pytest.approx(0.0415, abs=1e-4)


def test_outcomes_refuse_counts_that_do_not_add_up():
    scores = pd.read_csv(REPORTS / "label_round4_scores.csv")
    scores.loc[scores["test"] == "after_score_beaten_defender", "k1"] = 9
    with pytest.raises(AssertionError):
        outcomes(scores, "third_defender")


def test_the_drive_is_picked_by_the_rule():
    rows, _ = round_rows(4)
    row = pick_drive(rows)
    assert row["id"] == "M25"
    assert row["type"] == "last" and not row["doubtful"] and row["second"] == row["hdef"]


def test_gaps_cover_every_drive_with_a_man_left():
    g3, g4 = gaps(3), gaps(4)
    assert (len(g3), sum(m for _, m, _ in g3)) == (37, 13)
    assert (len(g4), sum(m for _, m, _ in g4)) == (31, 13)
    assert dict((i, round(g, 1)) for i, _, g in g4)["M25"] == 1.8


def test_a_face_that_cannot_be_fetched_falls_back_with_a_warning(tmp_path, monkeypatch, capsys):
    import second_help_figures as m

    monkeypatch.setattr(m, "FONTS", {"head": ("http://127.0.0.1:9/ChakraPetch-Bold.ttf", "0" * 64)})
    got = m.faces(tmp_path)
    assert got["head"].get_family() == ["DejaVu Sans"]
    assert "warning: ChakraPetch-Bold.ttf not available" in capsys.readouterr().out
