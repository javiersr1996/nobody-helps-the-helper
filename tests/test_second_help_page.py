"""Tests for scripts/second_help_page.py: merged data keeps the coach's labels, nothing private."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from second_help_page import build, counts, merge  # noqa: E402

COACH = json.loads((ROOT / "reports" / "label_coach3.json").read_text(encoding="utf-8"))["labels"]
COACH4 = json.loads((ROOT / "reports" / "label_coach4.json").read_text(encoding="utf-8"))["labels"]


def by_round(rnd):
    return [d for d in merge() if d["round"] == rnd]


def test_merged_data_has_38_drives_with_the_coach_labels():
    drives = by_round(3)
    assert len(drives) == 38
    for d in drives:
        for field in ("type", "second", "back", "doubtful"):
            assert d[field] == COACH[d["id"]][field]
        assert "man_left_index" in d and "handler_def_index" in d


def test_round_4_has_the_31_scored_drives_with_the_coach_labels():
    drives = by_round(4)
    assert len(drives) == 31 and len(merge()) == 69
    for d in drives:
        lab = COACH4[d["id"]]
        for field in ("type", "second", "back", "doubtful"):
            assert d[field] == lab[field]
        assert d["helper_index"] == lab["helper"] != d["handler_def_index"]
        assert "man_left_index" in d
    nobody = {i for i, lab in COACH4.items() if lab["helper"] == "none"}
    assert not {d["id"] for d in drives} & nobody


def test_no_note_no_drive_id_no_game_id():
    drives = merge()
    for d in drives:
        private = {"note", "drive_id", "game", "source", "matchup_start", "universe_position"}
        assert not private & d.keys()
    page = build()
    assert '"note"' not in page and "drive-1" not in page and '"game"' not in page
    for lab in list(COACH.values()) + list(COACH4.values()):
        assert not lab["note"] or lab["note"] not in page


def test_header_counts():
    c = counts(by_round(3))
    assert (c["last_helped"], c["last"]) == (11, 15)
    assert (c["short_helped"], c["short"]) == (2, 18)
    assert c["other"] == 5
    c4 = counts(by_round(4))
    assert (c4["last_helped"], c4["last"], c4["short_helped"], c4["short"]) == (8, 13, 4, 17)
    assert c4["other"] == 1
    page = build()
    assert "11 of 15" in page and "2 of 18" in page and "8 of 13" in page and "4 of 17" in page
    assert "__" not in page.split("<script")[0]


def test_counts_must_equal_the_score_csv(monkeypatch):
    import pytest
    import second_help_page

    monkeypatch.setattr(second_help_page, "csv_counts", lambda name: (9, 13, 4, 17))
    with pytest.raises(SystemExit):
        build()


def test_one_dark_theme_in_the_videos_colours_and_the_drives_to_watch():
    page = build()
    assert "prefers-color-scheme" not in page and "data-theme" not in page
    for token in ("#0B0F0D", "#32FE6B", "#FF8A3D", "Chakra+Petch", "The drives to watch"):
        assert token in page


def test_the_showcase_is_the_coachs_four_drives_each_checked_against_its_case(monkeypatch):
    import pytest
    import second_help_page

    cases, say = second_help_page.showcase(merge())
    assert [(c["case"], c["id"]) for c in cases] == [
        ("last_beaten", "M45"), ("last_third", "L12"), ("short_back", "M05"),
        ("last_nobody", "L02")]
    page = build()
    assert say in page and all(c["title"] in page for c in cases)
    assert "All 69 labelled helps" in page
    real = second_help_page._load

    def with_first(drive_id):
        def load(name):
            doc = real(name)
            if name == "showcase.json":
                doc["drives"][0]["id"] = drive_id
            return doc
        return load

    monkeypatch.setattr(second_help_page, "_load", with_first("L02"))
    with pytest.raises(SystemExit, match="L02 is not a last_beaten"):
        build()
    monkeypatch.setattr(second_help_page, "_load", with_first("M01"))
    with pytest.raises(SystemExit, match="M01 is not a drive of the page"):
        build()
