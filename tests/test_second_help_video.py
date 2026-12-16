"""Tests for scripts/second_help_video.py: the script's sections, the README check and the plan."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from second_help_page import merge  # noqa: E402
from second_help_video import (  # noqa: E402
    FPS,
    GAP,
    LEAD,
    SHOTS,
    TAIL,
    cards,
    check_against_readme,
    drive_frame,
    expectation,
    figure_captions,
    pace_durations,
    parse_script,
    pick_drives,
    plan,
    still_html,
)

SCRIPT = (ROOT / "tasks" / "video_script_3min.md").read_text(encoding="utf-8")
README = (ROOT / "README.md").read_text(encoding="utf-8")
DURS = [42.0, 31.0, 55.0, 44.0]


def test_draft_v3_is_the_default_and_has_the_four_sections():
    secs = parse_script(SCRIPT)
    assert [(s.n, s.title) for s in secs] == [
        (1, "Why this problem"), (2, "What I did"),
        (3, "How I solved it"), (4, "Implications and open source")]
    assert secs[0].text.startswith("When a defender steps out to stop a drive")
    assert "It replicated, narrowly." in secs[2].text
    assert secs[3].text.endswith("check whether your rotations happen.")
    assert "**" not in " ".join(s.text for s in secs)  # stops before draft v2
    assert parse_script(SCRIPT, "v2")[2].text != secs[2].text  # v2 is still there, and is not v3


def test_unknown_draft_or_missing_section_is_refused():
    with pytest.raises(ValueError, match="no '## DRAFT v9'"):
        parse_script(SCRIPT, "v9")
    short = SCRIPT.replace("**4. Implications and open source (2:05-2:50)**", "")
    with pytest.raises(ValueError, match="not 1 to 4"):
        parse_script(short, "v3")


def test_the_spoken_words_and_the_cards_pass_against_the_readme():
    texts = [s.text for s in parse_script(SCRIPT)]
    lines = cards(README, len(merge()))
    check_against_readme(texts + [ln for c in lines.values() for ln in c]
                         + list(figure_captions(README).values()), README)


@pytest.mark.parametrize("spoken, why", [
    ("somebody took his man in 7 of 13 drives", "7 of 13"),  # known numbers, not the pair
    ("after a short help, in 8 of 17", "8 of 17"),  # round 4's counts crossed
    ("9 times in 31 the last man stepped out", "9 of 31"),
    ("my 60 took 35 minutes", "35"),  # a number the README never says
])
def test_a_number_or_a_pair_the_readme_does_not_say_is_refused(spoken, why):
    with pytest.raises(ValueError, match=why):
        check_against_readme([spoken], README)


def test_the_cards_say_the_readme_and_count_the_viewer():
    lines = cards(README, len(merge()))
    assert lines["expect"] == expectation(README) == [
        "What I expected, in git before the labels",
        "A short help shows and goes back, so nobody needs to help the helper.",
        "The last man's help leaves the basket, so somebody rotates."]
    for sentence in lines["expect"][1:]:
        assert sentence in README
    assert lines["close"][1] == f"Watch the {len(merge())} drives"
    assert f"[{lines['close'][1]}]" in README  # the README's own link text
    with pytest.raises(ValueError, match="71"):  # a count the README does not say is refused
        check_against_readme(cards(README, 71)["close"], README)
    assert "uv run python scripts/reproduce.py" in lines["open"]
    assert (ROOT / "scripts" / "reproduce.py").exists()


def test_a_card_shows_only_its_first_lines():
    lines, caps = cards(README, len(merge())), figure_captions(README)
    assert still_html("expect:1", "c", lines, caps).count(' off"') == 1
    assert still_html("expect:2", "c", lines, caps).count(' off"') == 0
    assert still_html("open:1", "c", lines, caps).count(' off"') == 4
    assert still_html("open:3", "c", lines, caps).count(' off"') == 0


def test_the_plan_lasts_what_the_takes_last_and_shots_follow_the_words():
    secs = parse_script(SCRIPT)
    p = plan(secs, DURS)
    want = sum(DURS) + len(DURS) * (LEAD + GAP) + TAIL
    assert abs(p["frames"] / FPS - want) <= len(DURS) / FPS
    starts = [s["start"] for s in p["sections"]]
    assert starts[0] == 0 and starts == sorted(starts)
    assert [s["what"] for s in p["shots"]] == [w for n in sorted(SHOTS) for _, w in SHOTS[n]]
    for a, b in zip(p["shots"], p["shots"][1:], strict=False):
        assert a["end"] == b["start"] and a["start"] < a["end"]
    assert p["shots"][-1]["end"] == p["frames"]
    # "Then tracking" is a little past half-way through section 3's words
    fig2 = next(s for s in p["shots"] if s["what"] == "fig2")
    s3 = p["sections"][2]
    assert 0.5 < (fig2["start"] - s3["start"]) / s3["frames"] < 0.65
    # nothing that does not move stays much longer than 15 s
    for s in p["shots"]:
        if not s["what"].startswith("drive:"):
            assert (s["end"] - s["start"]) / FPS <= 16.0, s


def test_the_draft_fits_three_minutes_at_javiers_pace():
    secs = parse_script(SCRIPT)
    durs = pace_durations(secs, 2.2)
    assert durs[0] == pytest.approx(len(secs[0].text.split()) / 2.2, rel=0.03)
    assert plan(secs, durs)["frames"] / FPS <= 180.0


def test_a_cut_longer_than_three_minutes_is_refused():
    with pytest.raises(ValueError, match="more than 180"):
        plan(parse_script(SCRIPT), [45.0, 45.0, 45.0, 45.0])


def test_a_shot_whose_words_are_gone_is_refused():
    secs = parse_script(SCRIPT.replace("Then tracking.", "Next, the tracking."), "v3")
    with pytest.raises(ValueError, match="Then tracking"):
        plan(secs, DURS)


def test_drives_are_picked_by_rule_from_round_4():
    picks = pick_drives(merge())
    by = {d["id"]: d for d in merge()}
    assert picks["figure"] == "M25"  # the README figure 2's drive
    assert len(set(picks.values())) == len(picks)
    assert all(by[i]["round"] == 4 and not by[i]["doubtful"] for i in picks.values())
    helped = by[picks["last_helped"]]
    assert helped["type"] == "last" and helped["second"] != "none"
    assert by[picks["short_back"]]["type"] == "corta" and by[picks["short_back"]]["back"]
    alone = by[picks["alone"]]
    assert alone["type"] == "last" and alone["second"] == "none"
    firsts = sorted(i for i, d in by.items() if d["round"] == 4 and not d["doubtful"])
    assert picks["labelled"] == firsts[0]


def test_drive_frame_plays_at_half_speed_holds_then_starts_again():
    n = 51  # 2 s of drive at 25 fps: 100 video frames at 0.5x, then 25 held
    seq = [drive_frame(j, n) for j in range(130)]
    assert seq[:4] == [0, 0, 1, 1]
    assert seq[99] == 49 and seq[100:125] == [50] * 25
    assert seq[125] == 0
