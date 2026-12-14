"""Tests for scripts/second_help_page.py: merged data keeps the coach's labels, nothing private."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from second_help_page import build, counts, merge  # noqa: E402

COACH = json.loads((ROOT / "reports" / "label_coach3.json").read_text(encoding="utf-8"))["labels"]


def test_merged_data_has_38_drives_with_the_coach_labels():
    drives = merge()
    assert len(drives) == 38
    for d in drives:
        for field in ("type", "second", "back", "doubtful"):
            assert d[field] == COACH[d["id"]][field]
        assert "man_left_index" in d and "handler_def_index" in d


def test_no_note_no_drive_id_no_game_id():
    drives = merge()
    for d in drives:
        assert not {"note", "drive_id", "game", "source"} & d.keys()
    page = build()
    assert '"note"' not in page and "drive-1" not in page and '"game"' not in page


def test_header_counts():
    c = counts(merge())
    assert (c["last_helped"], c["last"]) == (11, 15)
    assert (c["short_helped"], c["short"]) == (2, 18)
    assert c["other"] == 5
    assert "11 of 15" in build() and "2 of 18" in build()
