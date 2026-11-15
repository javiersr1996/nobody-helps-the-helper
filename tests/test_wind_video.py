"""Tests for scripts/wind_video.py (D2, 20q step 5): the cut's scene windows come from the script
and add up to a minute; the voice says the README's words; each overlay comes in LEAD before the
words the guide voice says; every card number is a cell of near_help_effect_summary.csv and every
card line stands in the README; figure 1's rows are cut at chain_links.py's geometry and draw the
summary's estimates; the frame plan runs the page's hook. Each guard is shown failing on a spoiled
input, because a check that cannot fail has checked nothing (lesson 4)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import wind_video  # noqa: E402
from wind_video import (  # noqa: E402
    COMMIT,
    FADE_F,
    FPS,
    LEAD,
    README,
    SCENES_JSON,
    SCRIPT,
    SUMMARY,
    VOICE,
    Hook,
    alpha,
    card_lines,
    check_against_readme,
    check_cards,
    check_slide_numbers,
    check_voice,
    cue_frames,
    help_centre,
    parse_script,
    plan_frames,
    slow_centres,
    summary_cells,
    tag_cut,
)

TEXT = SCRIPT.read_text(encoding="utf-8")
README_TEXT = README.read_text(encoding="utf-8")
GUIDE_WORDS = ROOT / "data" / "processed" / "voice" / "guia_v16" / "words.json"


# ---------------------------------------------------------------- the script's windows


def test_real_script_windows_are_contiguous_and_a_minute() -> None:
    scenes = parse_script(TEXT)
    assert [s.n for s in scenes] == [1, 2, 3, 4, 5, 6]
    assert scenes[0].start == 0
    assert all(a.end == b.start for a, b in zip(scenes, scenes[1:], strict=False))
    assert 59 <= scenes[-1].end <= 60
    assert sum(s.frames for s in scenes) == 1500
    assert all(s.line for s in scenes)


@pytest.mark.parametrize(("old", "new", "named"), [("[0:03-0:08]", "[0:04-0:08]", "starts at 4"),
                                                   ("[0:42-1:00]", "[0:42-3:20]", "add up to 200"),
                                                   ("[0:42-1:00]", "[0:42-3:01]", "add up to 181")])
def test_a_gap_or_a_cut_of_the_wrong_length_is_refused(old: str, new: str, named: str) -> None:
    spoiled = TEXT.replace(old, new)
    assert spoiled != TEXT
    with pytest.raises(ValueError, match=named):
        parse_script(spoiled)


# ---------------------------------------------------------------- the voice and the README


def test_the_voice_says_what_the_readme_says() -> None:
    check_against_readme(parse_script(TEXT), README_TEXT)


@pytest.mark.parametrize(
    ("old", "new", "named"),
    [("can step in", "steps in", "can step in"),
     ("Liga ACB: 246 drives", "Liga ACB: 247 drives", "247"),
     ("take away the easy shot", "take away the open shot", "easy shot"),
     ("drives with a shot,", "drives with shots,", "drives with a shot"),
     ("the rim attempt turns", "the rim shot turns", "rim attempt turns"),
     ("recomputes every number", "recounts every number", "recomputes every number"),
     ("ten SkillCorner games", "ten games", "ten skillcorner games"),
     ("We fixed that expectation", "We set that expectation", "fixed that expectation")],
)
def test_a_voice_that_leaves_the_readme_is_refused(old: str, new: str, named: str) -> None:
    spoiled = TEXT.replace(old, new)
    assert spoiled != TEXT
    with pytest.raises(ValueError, match=named):
        check_against_readme(parse_script(spoiled), README_TEXT)


# ---------------------------------------------------------------- the cues


def test_each_cue_comes_lead_before_its_words_and_never_before_its_scene() -> None:
    scenes = parse_script(TEXT)
    by = {s.n: s for s in scenes}
    cues = cue_frames(scenes)
    assert set(cues) == set(VOICE)
    for name, (n, _, offset) in VOICE.items():
        k, g = cues[name]
        assert k / FPS <= max(0.0, offset - LEAD) + 1 / FPS - 1e-9  # the first frame at or after
        assert k / FPS >= max(0.0, offset - LEAD) - 1e-9
        assert g == by[n].start * FPS + k
    assert cues["close"][1] == 1370  # "Run it", 0.2 s early: 54.80 s
    assert cues["row1"][1] < cues["row2"][1] < cues["row3"][1] < cues["row5"][1] < cues["shares"][1]


def test_a_cue_whose_words_the_line_no_longer_says_is_refused() -> None:
    spoiled = TEXT.replace("Run it:", "Try it:")
    assert spoiled != TEXT
    with pytest.raises(ValueError, match="no longer says 'Run it'"):
        cue_frames(parse_script(spoiled))


def test_cues_out_of_the_voice_order_are_refused(monkeypatch) -> None:
    swapped = {k: VOICE[k] for k in ("row2", "row1")}
    monkeypatch.setattr(wind_video, "VOICE", swapped)
    with pytest.raises(ValueError, match="comes before the previous cue"):
        cue_frames(parse_script(TEXT))


def fake_voice(scenes, offsets: dict[str, float]) -> list[dict]:
    """A words.json as guide_voice.py writes it, each cue's first word at the given offset."""
    out = []
    for s in scenes:
        toks = s.line.split()
        words = [[w, 0.05 * i, 0.05 * i + 0.04] for i, w in enumerate(toks)]
        low = [wind_video._words(w)[0] for w in toks]
        for name, (n, phrase, _) in VOICE.items():
            if n == s.n:
                p = wind_video._words(phrase)
                i = next(i for i in range(len(low)) if low[i: i + len(p)] == p)
                words[i][1] = offsets[name]
        out.append({"n": s.n, "start": s.start, "end": s.end, "words": words})
    return out


def test_a_typed_cue_off_the_guide_voice_is_refused() -> None:
    scenes = parse_script(TEXT)
    typed = {k: v[2] for k, v in VOICE.items()}
    check_voice(fake_voice(scenes, typed), scenes)
    with pytest.raises(ValueError, match="cue row5"):
        check_voice(fake_voice(scenes, {**typed, "row5": typed["row5"] + 0.3}), scenes)


@pytest.mark.skipif(not GUIDE_WORDS.exists(), reason="the v16 guide voice is data (git-ignored)")
def test_the_typed_cues_are_the_guide_voices() -> None:
    scenes = parse_script(TEXT)
    words = json.loads(GUIDE_WORDS.read_text(encoding="utf-8"))
    assert [w["start"] for w in words] == [s.start for s in scenes]
    got = check_voice(words, scenes, tol=0.02)
    assert len(got) == len(VOICE)


# ---------------------------------------------------------------- the cards


def test_the_cells_are_the_summarys() -> None:
    c = summary_cells()
    df = pd.read_csv(SUMMARY)
    rim = df[(df.stratum == "all") & (df.measure == "rim")].iloc[0]
    drives = (c["near help drives"], c["stays home drives"])
    assert drives == (rim.n_committed, rim.n_ref) == (246, 199)
    assert round(c["rim, near help"]) == 33 and round(c["rim, stays home"]) == 44
    assert round(c["three, near help"]) == 25 and round(c["three, stays home"]) == 13


def test_every_card_line_stands_in_the_readme_and_types_only_cells() -> None:
    c = summary_cells()
    lines = card_lines(c)
    check_cards(lines, c, README_TEXT)
    typed = [t for card in ("count", "shares") for line, _ in lines[card]
             for t in check_slide_numbers(line, c)]
    assert typed == ["246", "199", "33", "44", "25", "13"]


@pytest.mark.parametrize(("measure", "column", "delta"),
                         [("rim", "committed", 0.03), ("rim", "n_committed", 1),
                          ("three", "ref", -0.02)])
def test_a_spoiled_summary_cell_is_refused(tmp_path, measure: str, column: str,
                                           delta: float) -> None:
    df = pd.read_csv(SUMMARY)
    df.loc[(df.stratum == "all") & (df.measure == measure), column] += delta
    spoiled = tmp_path / SUMMARY.name
    df.to_csv(spoiled, index=False)
    c = summary_cells(spoiled)
    assert c != summary_cells()
    with pytest.raises(ValueError, match="which the README does not"):
        check_cards(card_lines(c), c, README_TEXT)


def test_a_typed_card_number_is_refused() -> None:
    c = summary_cells()
    lines = card_lines(c)
    lines["shares"][0] = ("34 % of those drives end at the basket, against 44 %", ())
    with pytest.raises(ValueError, match="types 34"):
        check_cards(lines, c, README_TEXT)


def test_a_card_line_the_readme_does_not_say_is_refused() -> None:
    c = summary_cells()
    lines = card_lines(c)
    lines["band"] = [("An association, not a proven effect", ())]
    with pytest.raises(ValueError, match="band card"):
        check_cards(lines, c, README_TEXT)


def test_the_commit_on_the_cards_is_a_commit_of_this_repository() -> None:
    done = subprocess.run(["git", "cat-file", "-e", f"{COMMIT}^{{commit}}"], cwd=ROOT,
                          capture_output=True)
    assert done.returncode == 0


# ---------------------------------------------------------------- figure 1, cut by its rows


def test_figure_1_rows_are_cut_at_the_geometry_and_draw_the_summary() -> None:
    pytest.importorskip("PIL.Image", reason="Pillow ships with the `figures` extra")
    png = wind_video.chain_png()
    boxes = wind_video.row_boxes(png)
    dpi = png.width / wind_video.CHAIN_WIDTH_IN
    assert len(boxes) == 5
    assert all(b[3] - b[1] == round(wind_video.CHAIN_ROW_IN * dpi) for b in boxes)
    assert boxes[0][1] == round(wind_video.CHAIN_HEADER_IN * dpi)
    crops, rows = wind_video.figure_rows()
    assert [r["measure"] for r in rows] == ["rim", "passes", "secs", "clock", "xpts"]
    assert [c.size for c in crops] == [(png.width, boxes[0][3] - boxes[0][1])] * 5


def test_a_png_of_another_height_is_refused() -> None:
    pytest.importorskip("PIL.Image", reason="Pillow ships with the `figures` extra")
    png = wind_video.chain_png()
    with pytest.raises(ValueError, match="px high"):
        wind_video.row_boxes(png.crop((0, 0, png.width, png.height - 20)))


@pytest.mark.parametrize(("measure", "column", "delta", "named"),
                         [("rim", "ci_low", 0.03, "low"), ("passes", "diff", 0.05, "diff"),
                          ("xpts", "ci_high", 0.03, "high")])
def test_a_row_that_no_longer_draws_the_summary_is_refused(measure: str, column: str, delta: float,
                                                           named: str) -> None:
    pytest.importorskip("PIL.Image", reason="Pillow ships with the `figures` extra")
    df = pd.read_csv(SUMMARY)
    df.loc[(df.stratum == "all") & (df.measure == measure), column] += delta
    with pytest.raises(ValueError, match=f"draws its {named}"):
        wind_video.figure_rows(df)


# ---------------------------------------------------------------- the frame plan


def test_the_slow_windows_are_found_where_the_clock_slows() -> None:
    ws = np.linspace(0, 6, 6001)
    speed = 0.8 - 0.5 * np.exp(-((ws - 1.0) / 0.3) ** 2) - 0.5 * np.exp(-((ws - 4.5) / 0.3) ** 2)
    ts = np.concatenate([[0.0], np.cumsum(speed[1:] * np.diff(ws))])
    got = slow_centres(ws, ts)
    want = [float(np.interp(w, ws, ts)) for w in (1.0, 4.5)]
    assert len(got) == 2 and max(abs(a - b) for a, b in zip(got, want, strict=True)) < 0.01


def test_the_help_window_is_the_pages_rule_on_the_hook() -> None:
    hj = json.loads(SCENES_JSON.read_text(encoding="utf-8"))["hook"]
    assert help_centre(hj) == pytest.approx(0.48)  # wind_page.md 3', the page's clockOf


def fake_hook(flight: float = 1.5) -> Hook:
    T, rate = 4.2, 0.7
    return Hook(T=T, hold=0.5, flight=flight, centres=(0.48, 3.08), t_help=1.0, w_help=1.0 / rate,
                w_end=T / rate, time=lambda w: min(T, max(0.0, w * rate)))


def test_the_frame_plan_runs_the_hook_to_the_help_holds_then_lands_in_plan() -> None:
    scenes = parse_script(TEXT)
    by = {s.n: s for s in scenes}
    cues = cue_frames(scenes)
    plan = plan_frames(scenes, fake_hook(), cues)
    assert sorted(plan) == [1, 2, 3, 4, 6]
    assert all(len(plan[n]) == by[n].frames for n in plan)
    run = [s["t"] for s in plan[1] + plan[2]]
    assert run[0] == 0.0 and run[-1] == 1.0
    assert all(b >= a for a, b in zip(run, run[1:], strict=False))
    assert {s["t"] for s in plan[3]} == {1.0}
    k = cues["rim"][0]
    assert plan[3][k - 1]["rim"] == 0.0 and plan[3][k + FADE_F - 1]["rim"] == 1.0
    assert plan[4][0]["rim"] < 1.0 and plan[4][FADE_F - 1]["rim"] == 0.0  # gone as scene 4 starts
    views = [s["expect"] for s in plan[4]]
    assert views[0] == "broadcast" and views[-1] == "plan"
    order = {"broadcast": 0, "rising": 1, "plan": 2}
    assert all(order[b] >= order[a] for a, b in zip(views, views[1:], strict=False))
    assert max(s["t"] for s in plan[4]) == 4.2
    assert all(s["panel"] == 0.0 and s["expect"] == "plan" for s in plan[6])
    assert all(s["panel"] == 1.0 for n in (1, 2, 3, 4) for s in plan[n])


def test_a_scene_4_too_short_to_land_is_refused() -> None:
    scenes = parse_script(TEXT)
    with pytest.raises(ValueError, match="scene 4 needs"):
        plan_frames(scenes, fake_hook(flight=9.0), cue_frames(scenes))


def test_an_overlay_fades_in_over_fade_f_frames() -> None:
    assert alpha(9, 10) == 0.0
    assert 0 < alpha(10, 10) < 1
    assert alpha(10 + FADE_F - 1, 10) == 1.0


def test_a_tag_cut_by_a_cards_edge_is_found() -> None:
    cards = [(100, 40, 1800, 314), (100, 314, 1800, 588)]
    assert tag_cut([(200, 100, 300, 130)], cards) is None  # under a card
    assert tag_cut([(200, 300, 300, 330)], cards) is None  # across two cards that meet
    assert tag_cut([(200, 700, 300, 730)], cards) is None  # clear of them
    assert tag_cut([(200, 570, 300, 610)], cards) == (200, 570, 300, 610)  # half under row 5
    assert tag_cut([(1780, 100, 1880, 130)], cards) == (1780, 100, 1880, 130)  # off the right edge
