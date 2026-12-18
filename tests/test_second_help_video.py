# ruff: noqa: E501
"""Tests for scripts/second_help_video.py and second_help_panels.py: the script's sections, the
README check over every word on screen, the plan, the captions and the checks that can fail."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import second_help_panels as panels  # noqa: E402
from second_help_page import merge, unlisted  # noqa: E402
from second_help_video import (  # noqa: E402
    FPS,
    GAP,
    LEAD,
    SHOTS,
    STILL_S,
    TAIL,
    check_against_readme,
    film_drives,
    group_length,
    labelled_clip,
    pace_durations,
    parse_script,
    pick_drives,
    pick_hard,
    plan,
    reviewed,
    stage_times,
    still_runs,
)

SCRIPT = (ROOT / "tasks" / "video_script_3min.md").read_text(encoding="utf-8")
README = (ROOT / "README.md").read_text(encoding="utf-8")
DURS = [36.0, 35.0, 53.0, 42.0]


def test_draft_v4_is_the_default_and_has_the_four_sections():
    secs = parse_script(SCRIPT)
    assert [(s.n, s.title) for s in secs] == [
        (1, "Why this problem"), (2, "What I did"),
        (3, "How I solved it"), (4, "Implications and open source")]
    assert secs[0].text.startswith("When a defender steps out to stop a drive")
    assert "A third defender rotating did not replicate." in secs[2].text  # v4, not v3
    assert secs[3].text.endswith("check whether your rotations happen.")
    assert "**" not in " ".join(s.text for s in secs)  # stops before draft v3
    assert parse_script(SCRIPT, "v3")[2].text != secs[2].text


def test_unknown_draft_or_missing_section_is_refused():
    with pytest.raises(ValueError, match="no '## DRAFT v9'"):
        parse_script(SCRIPT, "v9")
    lines = [ln for ln in SCRIPT.splitlines() if not ln.startswith("**4. Implications and open source")]
    with pytest.raises(ValueError, match="not 1 to 4"):
        parse_script("\n".join(lines), "v4")


def test_every_word_spoken_or_on_screen_passes_against_the_readme():
    strs = panels.strings(README, len(merge()))
    texts = panels.flat(strs)
    assert len(texts) > 60 and all(isinstance(t, str) for t in texts)
    check_against_readme([s.text for s in parse_script(SCRIPT)] + texts, README)


@pytest.mark.parametrize("spoken, why", [
    ("somebody took his man in 7 of 13 drives", "7 of 13"),  # known numbers, not the pair
    ("after a short help, in 8 of 17", "8 of 17"),  # round 4's counts crossed
    ("9 times in 31 the last man stepped out", "9 of 31"),
    ("my 60 took 35 minutes", "35"),  # a number the README never says
])
def test_a_number_or_a_pair_the_readme_does_not_say_is_refused(spoken, why):
    with pytest.raises(ValueError, match=why):
        check_against_readme([spoken], README)


def test_the_strings_come_from_the_readme_and_the_scores():
    s = panels.strings(README, len(merge()))
    assert s["expect"] == [
        "What I expected, in git before the labels",
        "A short help shows and goes back, so nobody needs to help the helper.",
        "The last man's help leaves the basket, so somebody rotates."]
    assert all(sentence in README for sentence in s["expect"][1:])
    assert s["bars"]["second"] == ["8 of 13", "4 of 17"] and s["bars"]["back"] == ["0 of 13", "10 of 17"]
    assert list(panels.OUTCOME) == ["beaten", "third", "back", "nobody"]
    assert panels.OUTCOME["beaten"] == panels.GREEN and panels.OUTCOME["back"] == panels.ORANGE  # the figure's colours
    import check_readme as cr

    both = cr.after_last()  # both rounds' last-man helps: the counts move if a label is corrected
    assert s["bars"]["who"] == f"{both['beaten']} of {both['second']}" and f"{both['beaten']} of the {both['second']}" in README
    assert s["alone"][1:3] == [str(both["n"] - both["second"]), f"times in {both['n']}"]
    assert s["strip"]["auc"] == "0.97" and "8 of 12 against 8 of 19" in s["strip"]["alone"]
    assert any(f"Watch the {len(merge())} drives" in text for _, text in s["close"])
    with pytest.raises(ValueError, match="71"):  # a count the README does not say is refused
        check_against_readme(panels.flat(panels.strings(README, 71)), README)
    assert ("code", "uv run python scripts/reproduce.py") in s["open"]
    assert (ROOT / "scripts" / "reproduce.py").exists() and (ROOT / "scripts" / "label_kit.py").exists()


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
    measure = next(s for s in p["shots"] if s["what"] == "meas:0")
    s3 = p["sections"][2]
    assert 0.5 < (measure["start"] - s3["start"]) / s3["frames"] < 0.72


def test_a_stage_adds_to_its_group_and_a_new_group_is_a_cut():
    p = plan(parse_script(SCRIPT), DURS)
    two = next(s for s in p["shots"] if s["what"] == "bars:2")
    shot, st, opened = stage_times(p["shots"], two["start"] + FPS)
    assert shot is two and not opened
    assert list(st) == ["0", "1", "2"] and st["2"] == 1.0 and st["0"] > st["1"] > st["2"]
    back = next(s for s in p["shots"] if s["what"] == "back:0")
    _, st, opened = stage_times(p["shots"], back["start"])
    assert opened and st == {"0": 0.0}


def test_the_title_card_is_short_and_a_switch_is_long_enough():
    secs = parse_script(SCRIPT)
    p = plan(secs, pace_durations(secs, 2.2))
    lasts = {s["what"]: (s["end"] - s["start"]) / FPS for s in p["shots"]}
    assert lasts["open:title"] <= 5.0
    assert lasts["hard2:0"] >= 2.5


def test_the_draft_fits_three_minutes_at_javiers_pace():
    secs = parse_script(SCRIPT)
    durs = pace_durations(secs, 2.2)
    assert durs[0] == pytest.approx(len(secs[0].text.split()) / 2.2, rel=0.03)
    assert plan(secs, durs)["frames"] / FPS <= 180.0


def test_a_cut_longer_than_three_minutes_is_refused():
    with pytest.raises(ValueError, match="more than 180"):
        plan(parse_script(SCRIPT), [45.0, 45.0, 45.0, 45.0])


def test_a_shot_whose_words_are_gone_is_refused():
    secs = parse_script(SCRIPT.replace("Then tracking:", "Next, the tracking:"))
    with pytest.raises(ValueError, match="Then tracking"):
        plan(secs, DURS)


def test_the_example_drives_are_the_four_the_coach_chose():
    import json

    picks = pick_drives(merge())
    by = {d["id"]: d for d in merge() + [unlisted()]}
    show = json.loads((ROOT / "reports" / "showcase.json").read_text(encoding="utf-8"))
    assert {k: picks[k] for k in ("beaten", "third", "back", "nobody")} == {
        d["case"].split("_")[1]: d["id"] for d in show["drives"]} | {"third": show["film"]["third"]}
    # each is what its case says, by the committed labels
    beaten, third, back, nobody = (by[picks[k]] for k in ("beaten", "third", "back", "nobody"))
    assert beaten["type"] == "last" and beaten["second"] == beaten["handler_def_index"]
    assert third["type"] == "last" and third["second"] not in ("none", third["handler_def_index"])
    assert back["type"] == "corta" and back["back"] and back["second"] == "none"
    assert nobody["type"] == "last" and nobody["second"] == "none"
    # the labelling shot: by rule, round 4, not doubtful, not one of the four
    lab = by[picks["labelled"]]
    assert lab["round"] == 4 and not lab["doubtful"] and picks["labelled"] not in list(picks.values())[:4]
    s = panels.strings(README, len(merge()))["showcase"]
    assert s["say"] == show["meta"]["say"] and s["ids"] == {d["id"] for d in show["drives"]}
    assert s["titles"]["beaten"] == ["The last man steps out", "the beaten defender takes his man"]
    assert s["titles"]["back"][0] == "A short help"


def test_the_court_view_holds_every_role_player_and_zooms_when_it_can():
    drives = merge()
    picks = pick_drives(drives)
    painter = panels.Painter(panels.strings(README, len(drives)), film_drives(drives, picks), picks, {})
    assert panels.CW / panels.W >= 0.55
    for key in ("beaten", "third", "back", "nobody", "labelled"):
        drive = painter.drive_of(key)
        whole = "win" in drive  # a whole chance: the view follows it, on every frame
        assert whole == (key != "labelled")
        handler = next(p["index"] for p in drive["players"] if p["handler"])
        second = None if drive["second"] == "none" else int(drive["second"])
        for k, frame in enumerate(drive["players_xy"]):
            x_top, y_left, scale = painter.camera(drive, k) if whole else painter.view(drive)
            for slot in (handler, drive["helper_index"], drive["man_left_index"], second):
                if slot is None:
                    continue
                px, py = (y_left - frame[slot][1]) * scale, (frame[slot][0] - x_top) * scale
                assert 20 <= px <= panels.CW - 20 and 20 <= py <= panels.CH - 20, (key, slot, k)
            assert scale >= panels.FULL_VIEW[2] * 0.6  # never much wider than the whole half court
    back = painter.drive_of("back")  # a play in one half of the half court is zoomed on as its labelled part starts
    assert painter.camera(back, 0) == painter.view(back) and painter.camera(back, back["win"][0]) == painter.view(back, back["win"][0])
    assert painter.view(back, back["win"][0])[2] > painter.view(back)[2]


def test_the_drive_clock_runs_slows_holds_and_starts_again():
    n, fps = 51, 25  # 2 s of drive: 38 frames at half speed, the last 12 at a quarter, then held
    t_fast, t_slow = 38 / fps / panels.SPEED, 12 / fps / panels.SLOW
    assert panels.drive_clock(0.0, n) == 0.0
    assert panels.drive_clock(1.0, n) == pytest.approx(12.5)  # half speed: fluid between frames
    assert panels.drive_clock(t_fast + 1.0, n) == pytest.approx(38 + 6.25)
    assert panels.drive_clock(t_fast + t_slow + 0.5, n) == 50.0
    assert panels.drive_clock(t_fast + t_slow + panels.HOLD_S + 0.2, n) == pytest.approx(2.5)


def test_a_whole_chance_is_fitted_once_to_its_shot_slowest_on_the_labelled_part():
    n, win = 301, (150, 250)  # 6 s before the labelled part, 4 s of it, 2 s after
    length = 11.0  # 10 s of play and the last frame held 1 s: (150/3 + 100 + 50/1.5) / 10 = 18.33 frames a second
    v = (150 / panels.PRE + 100 + 50 / panels.POST) / 10
    at = lambda t: panels.chance_clock(t, length, n, win)  # noqa: E731
    assert at(0.0) == 0.0 and at(1.0) == pytest.approx(v * panels.PRE)
    t_win = 150 / (v * panels.PRE)
    assert at(t_win + 1.0) == pytest.approx(150 + v) and v < 25  # slower than real time on what he labelled
    assert at(9.99) < 300 and at(10.0) == 300.0 and at(10.9) == 300.0  # the end, held: it never starts again
    frames = [at(k / 25) for k in range(int(length * 25))]
    assert frames == sorted(frames)
    # a shot too short to hold it all at real time or slower leaves out the part before
    short = lambda t: panels.chance_clock(t, 4.0, n, win)  # noqa: E731
    assert short(0.0) == 150.0 and short(3.9) == 300.0


def test_the_events_the_film_names_are_the_providers_screens_pass_shot_and_end():
    by = {d["id"]: d for d in merge()}
    back = panels.chance_events(by["M05"])  # two ball screens and two off-ball ones before the labelled part
    before = [(kind, text) for frame, kind, text in back if frame < by["M05"]["win"][0]]
    assert before == [("off_ball_screen", "Off-ball screen")] * 2 + [("pick", "Ball screen")] * 2
    assert [text for frame, _, text in back if frame >= by["M05"]["win"][0]] == [
        "Pass", "Three-point shot, missed", "The chance ends: a missed three"]
    assert [text for *_, text in panels.chance_events(by["M45"])] == [
        "Pass", "Three-point shot, made", "The chance ends: a three-point basket"]
    for did in ("M45", "L12", "M05", "L02"):  # the words are the viewer's, never the provider's own terms
        want = [e for e in by[did]["events"] if e["kind"] not in ("drive", "rebound")
                and (e["kind"] in panels.SCREENS or e["frame"] >= by[did]["win"][0])]
        assert [(f, k) for f, k, _ in panels.chance_events(by[did])] == [(e["frame"], e["kind"]) for e in want]
        assert all("provider" not in text and "(" not in text and not any(c.isdigit() for c in text)
                   for *_, text in panels.chance_events(by[did]))


def test_a_group_lasts_all_its_stages():
    p = plan(parse_script(SCRIPT), DURS)
    rule, _, eye = (s for s in p["shots"] if s["what"].startswith("court1:"))
    assert group_length(p["shots"], rule["start"]) == group_length(p["shots"], eye["end"] - 1) == (eye["end"] - rule["start"]) / FPS
    back = next(s for s in p["shots"] if s["what"] == "back:0")
    assert group_length(p["shots"], back["start"]) == (back["end"] - back["start"]) / FPS


def test_a_role_name_takes_the_first_clear_side_and_says_when_there_is_none():
    bounds = (0, 0, 1000, 1000)
    side, box = panels.place_label((100, 30), (500, 500), 20, [], bounds)
    assert side == 0 and box[0] > 520  # to the right of its dot
    blocked = [(box[0], box[1], box[2], box[3])]
    side2, box2 = panels.place_label((100, 30), (500, 500), 20, blocked, bounds)
    assert side2 == 1 and not panels.boxes_meet(box2, blocked[0])
    kept, _ = panels.place_label((100, 30), (500, 500), 20, [], bounds, prefer=3)
    assert kept == 3  # it keeps the side it had while that side is clear
    none, _ = panels.place_label((100, 30), (500, 500), 20, [(0, 0, 1000, 1000)], bounds)
    assert none is None


def test_a_caption_that_does_not_fit_two_lines_is_refused():
    from PIL import ImageFont

    face = ImageFont.load_default(size=panels.CAPTION_SIZE)
    assert len(panels.wrap("It replicated, narrowly.", face)) == 1
    two = panels.wrap("On 38 drives the gap was large, 11 of 15 against 2 of 18, but I had seen those clips "
                      "before writing my expectation.", face)
    assert len(two) == 2 and all(face.getlength(line) <= panels.CAPTION_WIDTH for line in two)
    with pytest.raises(ValueError, match="does not fit"):
        panels.wrap("word " * 80, face)
    sents = panels.sentences(parse_script(SCRIPT)[0].text)
    assert sents[1] == "Who covers that man?" and len(sents) == 8


def test_a_still_stretch_is_found_and_a_moving_one_is_not():
    moving = [5000, 30, 30, 30, 30, 30, 900, 30]
    assert still_runs(moving) == []  # five still seconds: under STILL_S
    still = [5000] + [30] * STILL_S + [900]
    assert still_runs(still) == [(1, STILL_S)]
    assert still_runs([30] * 9) == [(0, 9)]  # still to the end


def test_a_drive_under_review_is_never_the_one_picked_by_rule(monkeypatch, tmp_path):
    import json

    import second_help_video as video

    picks = pick_drives(merge())
    assert picks["labelled"] not in reviewed()  # the committed file: only its "reviews" key skips
    fake = tmp_path / "review.json"
    fake.write_text(json.dumps({"reviews": {picks["labelled"]: {}}}), encoding="utf-8")
    monkeypatch.setattr(video, "REVIEW", fake)
    assert pick_drives(merge())["labelled"] != picks["labelled"]
    # a corrected label is usable again: only "reviews" keeps a drive out
    fake.write_text(json.dumps({"reviews": {}, "corrected": {picks["labelled"]: {}}}), encoding="utf-8")
    assert pick_drives(merge()) == picks


def test_the_three_hard_drives_are_the_coachs_example_and_two_from_his_notes():
    import json

    hard = pick_hard()
    show = json.loads((ROOT / "reports" / "showcase.json").read_text(encoding="utf-8"))["hard_example"]
    assert {k: d["id"] for k, d in hard.items()} == {"coverage": show["id"], "switch": "K17", "fake": "K08"}
    assert hard["coverage"]["helper_index"] is None and hard["switch"]["helper_index"] is None
    assert hard["fake"]["helper_index"] == 9  # the helper he named there: ringed in orange
    # the provider's two screens of the chosen clip, inside the clip he labelled, in order
    marks = hard["coverage"]["marks"]
    assert [kind for _, kind in marks] == ["pick", "off_ball_screen"]
    assert all(0 <= at < hard["coverage"]["n_frames"] for at, _ in marks) and marks[0][0] < marks[1][0]
    s = panels.strings(README, len(merge()))["hard"]
    assert s["coverage_sub"] and s["coverage_sub"] in show["title"] and not s["coverage_sub"].startswith("it is")
    shown = " ".join(panels.flat(panels.strings(README, len(merge()))))
    assert "bloqueo" not in shown and "finta" not in shown  # his notes never reach the screen



def test_the_four_chosen_drives_play_whole_and_the_labelling_shot_is_the_clip_he_labelled():
    import json

    drives = merge()
    picks = pick_drives(drives)
    film, by = film_drives(drives, picks), {d["id"]: d for d in drives + [unlisted()]}
    for key in ("beaten", "third", "back", "nobody"):
        assert film[picks[key]] == by[picks[key]] and film[picks[key]]["events"]
        assert panels.clip_end(film[picks[key]]) == by[picks[key]]["win"][1] < by[picks[key]]["n_frames"] - 1
    lab = film[picks["labelled"]]
    assert "win" not in lab and "events" not in lab and panels.clip_end(lab) == lab["n_frames"] - 1
    page = {d["id"]: d for d in json.loads((ROOT / "reports" / "label_sample4.json").read_text(encoding="utf-8"))["drives"]}
    for d in merge():
        if d["id"] in ("M45", "M05", "M04"):
            clip = labelled_clip(d)
            assert clip["n_frames"] == page[d["id"]]["n_frames"] == len(clip["players_xy"])
            assert clip["players_xy"] == page[d["id"]]["players_xy"]
            assert clip["drive_start_index"] == page[d["id"]]["drive_start_index"]
