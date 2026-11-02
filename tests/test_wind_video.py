"""Tests for scripts/wind_video.py (D2): the cut's scene windows come from the script and add up
to a minute, and a number typed on a slide must be a cell of its CSV. Each guard is shown failing
on a spoiled input, because a check that cannot fail has checked nothing (lesson 4)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from wind_video import (  # noqa: E402
    BOUND_AT,
    FIGURE_2,
    INTERVAL_AT,
    README,
    ROTATION_AT,
    SCRIPT,
    caption_cells,
    caption_text,
    check_against_readme,
    check_slide_numbers,
    clearance_cells,
    figure_geometry,
    lerp_row,
    parse_script,
    plan_crops,
)

TEXT = SCRIPT.read_text(encoding="utf-8")


def test_real_script_windows_are_contiguous_and_a_minute() -> None:
    scenes = parse_script(TEXT)
    assert [s.n for s in scenes] == [1, 2, 3, 4, 5, 6]
    assert scenes[0].start == 0
    assert all(a.end == b.start for a, b in zip(scenes, scenes[1:], strict=False))
    assert 59 <= scenes[-1].end <= 60
    assert all(s.line for s in scenes)


def test_a_gap_between_windows_is_refused() -> None:
    spoiled = TEXT.replace("[0:03-0:08]", "[0:04-0:08]")
    assert spoiled != TEXT
    with pytest.raises(ValueError, match="starts at 4"):
        parse_script(spoiled)


def test_a_cut_of_the_wrong_length_is_refused() -> None:
    spoiled = TEXT.replace("[0:42-1:00]", "[0:42-1:20]")
    assert spoiled != TEXT
    with pytest.raises(ValueError, match="add up to 80"):
        parse_script(spoiled)


def test_caption_numbers_are_cells_of_the_csv() -> None:
    text = caption_text()
    assert check_slide_numbers(text, caption_cells()) == ["246", "618", "-0.22", "-0.58", "0.13"]
    assert "(CI -0.58 to +0.13)" in text  # both bounds carry their sign, like the README's


@pytest.mark.parametrize(
    "bad", ["247 of 618 drives", "246 of 618 drives, -0.23 ft", "CI -0.58 to +0.30"]
)
def test_a_number_not_in_the_csv_is_refused(bad: str) -> None:
    with pytest.raises(ValueError, match="no cell"):
        check_slide_numbers(bad, caption_cells())


def test_the_old_61_second_headers_are_refused() -> None:
    spoiled = TEXT.replace("[0:42-1:00]", "[0:42-1:01]")
    assert spoiled != TEXT
    with pytest.raises(ValueError, match="add up to 61"):
        parse_script(spoiled)


def test_scene_5_beats_follow_the_voice_in_order() -> None:
    # v12 guide voice: "the three move" 3.92 s, "One rotation" 8.18 s, "the data rule out" 12.95 s
    assert 3.0 < INTERVAL_AT < 3.92 < ROTATION_AT < 8.18 < BOUND_AT < 12.95


def test_the_voice_says_what_the_readme_says() -> None:
    check_against_readme(parse_script(TEXT), README.read_text(encoding="utf-8"))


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
        check_against_readme(parse_script(spoiled), README.read_text(encoding="utf-8"))


def test_the_rotation_value_is_a_cell_and_a_stale_one_is_refused() -> None:
    cells = caption_cells()
    assert check_slide_numbers(f"one rotation {cells['one rotation']:+.2f} ft", cells) == ["1.35"]
    with pytest.raises(ValueError, match="no cell"):
        check_slide_numbers("one rotation +1.53 ft", cells)


def test_figure_2_pixels_agree_with_the_csv_and_a_spoiled_cell_is_refused() -> None:
    Image = pytest.importorskip("PIL.Image", reason="Pillow ships with the `figures` extra")

    fig = Image.open(FIGURE_2).convert("RGB")
    cells = caption_cells()
    geo = figure_geometry(fig, cells)
    assert abs(geo["scale"] * cells["one rotation"] - (geo["dash"] - geo["zero"])) < 1e-6
    with pytest.raises(ValueError, match="CI top"):
        figure_geometry(fig, {**cells, "ci high": cells["ci high"] + 0.1})


def test_the_bars_interpolate_between_tracking_frames() -> None:
    row = [0.0, 1.0, 3.0]
    assert lerp_row(row, 0.0) == 0.0
    assert lerp_row(row, 0.04) == 1.0
    assert abs(lerp_row(row, 0.06) - 2.0) < 1e-9
    assert lerp_row(row, 9.0) == 3.0


def test_crops_contain_what_they_must_and_never_zoom_past_2x() -> None:
    boxes = [(800.0, 300.0, 1100.0, 600.0)] * 40 + [(100.0, 200.0, 1700.0, 1000.0)] * 40
    crops = plan_crops(boxes)
    assert (1920 / crops[:, 2]).max() <= 2.0 + 1e-9
    for (x0, y0, w), b in zip(crops, boxes, strict=True):
        h = w * 9 / 16
        assert x0 <= b[0] and y0 <= b[1] and x0 + w >= b[2] and y0 + h >= b[3]
        assert x0 >= -1e-6 and y0 >= -1e-6 and x0 + w <= 1920 + 1e-6 and y0 + h <= 1080 + 1e-6
    assert (crops[1:, 2] - crops[:-1, 2]).max() < 60  # no jump when the need changes


def test_the_caption_follows_the_csv_and_a_stale_one_is_refused(tmp_path, monkeypatch) -> None:
    import pandas as pd
    import wind_video

    real = caption_text()
    df = pd.read_csv(wind_video.SUMMARY)
    row = (df.measure == "paired_diff") & (df.kind == "near_committed") & (df.variant == "primary")
    df.loc[row & (df.horizon.round(2) == 1.52), "mean"] += 0.5
    spoiled = tmp_path / "help_kinds_summary.csv"
    df.to_csv(spoiled, index=False)
    monkeypatch.setattr(wind_video, "SUMMARY", spoiled)
    assert caption_text() != real  # the bar reads the file
    with pytest.raises(ValueError, match="no cell"):
        check_slide_numbers(real, caption_cells())  # and the old text no longer matches it


def test_the_clearance_card_types_only_its_csv_cells() -> None:
    cells = clearance_cells()
    text = f"{cells['level']:+.2f} ft (CI {cells['ci low']:+.2f} to {cells['ci high']:+.2f})"
    assert check_slide_numbers(text, cells) == ["0.46", "-0.13", "1.06"]
    with pytest.raises(ValueError, match="no cell"):
        check_slide_numbers("+0.82 ft", cells)  # the gain is README line 25's, not the card's
