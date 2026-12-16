"""Tests for scripts/second_help_video.py: the script's sections, the README check and the plan."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from second_help_page import merge  # noqa: E402
from second_help_video import (  # noqa: E402
    CARDS,
    FPS,
    GAP,
    LEAD,
    SHOTS,
    TAIL,
    check_against_readme,
    drive_frame,
    figure_captions,
    parse_script,
    pick_drives,
    plan,
)

SCRIPT = (ROOT / "tasks" / "video_script_3min.md").read_text(encoding="utf-8")
README = (ROOT / "README.md").read_text(encoding="utf-8")


def test_draft_v2_has_the_four_sections_with_their_words():
    secs = parse_script(SCRIPT, "v2")
    assert [(s.n, s.title) for s in secs] == [
        (1, "Why this problem"), (2, "What I did"),
        (3, "How I solved it"), (4, "Implications and open source")]
    assert secs[0].text.startswith("When a defender steps out to stop a drive")
    assert secs[3].text.endswith("check whether your rotations happen.")
    assert "**" not in " ".join(s.text for s in secs)  # stops before draft v1


def test_unknown_draft_or_missing_section_is_refused():
    with pytest.raises(ValueError, match="no '## DRAFT v9'"):
        parse_script(SCRIPT, "v9")
    short = SCRIPT.replace("**4. Implications and open source (2:10-3:00)**", "")
    with pytest.raises(ValueError, match="not 1 to 4"):
        parse_script(short, "v2")


def test_the_spoken_words_and_the_cards_pass_against_the_readme():
    texts = [s.text for s in parse_script(SCRIPT, "v2")]
    check_against_readme(texts + [ln for c in CARDS.values() for ln in c]
                         + list(figure_captions(README).values()), README)


@pytest.mark.parametrize("spoken, why", [
    ("somebody helped the helper in 12 of 15 drives", "12"),  # a number the README never says
    ("somebody helped the helper in 11 of 18 drives", "11 of 18"),  # known numbers, not the pair
    ("in 8 of those 15 the helper went back", "8 of 15"),
])
def test_a_number_or_a_pair_the_readme_does_not_say_is_refused(spoken, why):
    with pytest.raises(ValueError, match=why):
        check_against_readme([spoken], README)


def test_the_plan_lasts_what_the_takes_last_and_shots_follow_the_words():
    secs = parse_script(SCRIPT, "v2")
    durs = [30.0, 30.0, 40.0, 28.0]
    p = plan(secs, durs)
    want = sum(durs) + len(durs) * (LEAD + GAP) + TAIL
    assert abs(p["frames"] / FPS - want) <= len(durs) / FPS
    starts = [s["start"] for s in p["sections"]]
    assert starts[0] == 0 and starts == sorted(starts)
    assert [s["what"] for s in p["shots"]] == [w for n in sorted(SHOTS) for _, w in SHOTS[n]]
    for a, b in zip(p["shots"], p["shots"][1:], strict=False):
        assert a["end"] == b["start"] and a["start"] < a["end"]
    assert p["shots"][-1]["end"] == p["frames"]
    # "Then tracking" is about half-way through section 3's words
    fig2 = next(s for s in p["shots"] if s["what"] == "fig2")
    s3 = p["sections"][2]
    assert 0.4 < (fig2["start"] - s3["start"]) / s3["frames"] < 0.7


def test_a_cut_longer_than_three_minutes_is_refused():
    secs = parse_script(SCRIPT, "v2")
    with pytest.raises(ValueError, match="more than 180"):
        plan(secs, [45.0, 45.0, 45.0, 45.0])


def test_a_shot_whose_words_are_gone_is_refused():
    secs = parse_script(SCRIPT.replace("Then tracking:", "Next, the tracking:"), "v2")
    with pytest.raises(ValueError, match="Then tracking"):
        plan(secs, [30.0, 30.0, 40.0, 28.0])


def test_drives_are_picked_by_rule():
    picks = pick_drives(merge())
    assert picks["figure"] == "L17"  # figure 2's drive
    by = {d["id"]: d for d in merge()}
    assert by[picks["short_back"]]["type"] == "corta" and by[picks["short_back"]]["back"]
    nr = by[picks["no_rotation"]]
    assert nr["type"] == "last" and nr["second"] == "none"
    assert not any(by[i]["doubtful"] for i in picks.values())


def test_drive_frame_plays_at_half_speed_holds_then_starts_again():
    n = 51  # 2 s of drive at 25 fps: 100 video frames at 0.5x, then 25 held
    seq = [drive_frame(j, n) for j in range(130)]
    assert seq[:4] == [0, 0, 1, 1]
    assert seq[99] == 49 and seq[100:125] == [50] * 25
    assert seq[125] == 0
