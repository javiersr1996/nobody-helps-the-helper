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
        ("last_nobody", "L02"), ("unlisted", "N30")]
    extra = second_help_page.unlisted()  # drawn as a fifth card, never counted among the 69
    assert extra["id"] == "N30" and extra["round"] == 5
    assert extra["id"] not in {d["id"] for d in merge()}
    assert extra["type"] == "last" and extra["second"] != "none"
    first, rot = extra["helps"]  # his note: no. 1 takes the helper's man, no. 3 takes no. 1's man
    assert (first["h"], first["cover"]) == (6, 5)
    assert (rot["h"], rot["cover"], rot["rot"]) == (5, 7, True)
    assert rot["left"] is not None and rot["left"] != first["left"]
    assert all(e["kind"] != "drive" for e in extra["events"])  # the provider names no drive on it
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


def test_every_help_of_a_second_look_is_in_the_page_and_his_words_are_not():
    text = (ROOT / "reports" / "help_chains.json").read_text(encoding="utf-8")
    chains = json.loads(text)["drives"]
    drives = {d["id"]: d for d in merge()}
    page = build()
    for did, entry in chains.items():
        d = drives[did]
        assert d["chain"] and len(d["helps"]) == len(entry["helps"])
        for got, want in zip(d["helps"], entry["helps"], strict=True):
            assert got["h"] == 4 + want["helper_no"] and got["type"] == want["type"]
            cover = want["covered_by_no"]
            assert got["cover"] == (None if cover is None else 4 + cover)
            assert got["left"] is None or 0 <= got["left"] <= 4
        assert entry["his_words"] not in page and entry["his_words"][:30] not in page
    several = sorted(i for i, d in drives.items() if len(d["helps"]) > 1)
    assert several == ["L21", "M21", "M38", "M41"]
    single = [d for d in drives.values() if not d["chain"]]
    assert len(single) == 60 and all(len(d["helps"]) == 1 for d in single)
    assert all(d["helps"][0]["h"] == d["helper_index"] for d in single)
    assert all(d["helps"][0]["left"] == d["man_left_index"] for d in single)
    assert "More than one help" in page


def test_a_chain_naming_a_defender_outside_1_to_5_stops_the_build(monkeypatch):
    import pytest
    import second_help_page

    real = second_help_page._load

    def load(name):
        doc = real(name)
        if name == "help_chains.json":
            doc["drives"]["M41"]["helps"][1]["helper_no"] = 6
        return doc

    monkeypatch.setattr(second_help_page, "_load", load)
    with pytest.raises(SystemExit, match="M41 names a defender outside 1-5"):
        build()


def test_the_labelled_window_is_inside_the_long_clip_and_events_are_in_it():
    for d in merge():
        a, b = d["win"]
        assert 0 <= a <= d["drive_start_index"] <= b < d["n_frames"] == len(d["players_xy"])
        assert all(0 <= e["frame"] < d["n_frames"] and e["text"] for e in d["events"])
        assert sum(e["kind"] == "drive" for e in d["events"]) == 1


def test_the_subpages_print_the_documents_and_the_landing_leads_to_them():
    import html as html_lib
    import re

    import notes_page
    from hard_cases import facts as hard_facts
    from label_round5 import facts as round5_facts
    from second_help_page import md_html

    def words(page: str) -> str:
        body = page[page.index("<body>"):]
        return " ".join(html_lib.unescape(re.sub(r"<[^>]+>", " ", body)).split())

    notes, run, landing = words(notes_page.build()), words(notes_page.build_run()), build()
    for fact in list(hard_facts().values()) + list(round5_facts().values()):
        assert fact in notes, fact
    n = notes_page.numbers()
    got = (n["missed"], n["candidates"], n["pooled"], n["pooled_n"], n["far"], n["far_n"])
    assert got == (87, 380, 23, 25, 0, 5) and "23 of the 25" in landing
    assert "87 of 380" in notes and "ends in a pass 17 of 97" in notes
    assert "Run it yourself" in notes
    assert "uv run python scripts/reproduce.py" in run and "label_round5.py count" in run
    assert "Earlier work" not in run and "Screen defence" not in run
    assert 'href="notes/"' in landing and 'href="run/"' in landing
    assert "<b>87</b> of <b>380</b>" in landing and not re.search(r"__[A-Z0-9_]+__", landing)
    got = md_html("# T\n\n## A `b`\n\ntext **bold**\nmore [x](RUN.md)\n\n- one\n  two\n- three\n\n"
                  "```bash\na < b\n```\n")
    assert got == ('<h3>A <code>b</code></h3>\n<p>text <b>bold</b> more <a href="https://github.com/'
                   'javiersr1996/nobody-helps-the-helper/blob/main/docs/RUN.md">x</a></p>\n'
                   "<ul><li>one two</li><li>three</li></ul>\n<pre><code>a &lt; b</code></pre>")
