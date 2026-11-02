"""The two figures of the second entry, and the wind map behind them (P8, W2).

Usage: uv run --extra figures python scripts/help_figures.py [--reports DIR] [--out DIR]

Needs `reports/help_table.csv`, `reports/help_vectors.csv` and `reports/help_field.csv`, which
`scripts/help_wind.py` writes. Everything is drawn in the DRIVE FRAME and in shot-chart
orientation: the attacked hoop at the bottom, the baseline under it, and the ball handler's
lateral motion to the RIGHT, so left- and right-hand drives pool and "the corner side" is
always bottom right.

  1. **Does anyone else move toward the man the helper left?** The first scene of
     `reports/wind_scenes.json` (`scripts/wind_scenes.py`, chosen by rule, not by look):
     the ten players from the start to the headline horizon, named on the court rather than
     in a key, only the measure's cast in colour (the helper, the man he left, the three
     other defenders, the ball handler). Under the court, each of the three's movement
     toward the man left and toward the placebo, their difference and its mean, and where
     that mean sits among all committed near helps (`near_committed_pairs.csv`, the scope
     since 2026-10-30: the helper is the off-ball defender nearest the ball), so one drive is never
     sold as typical. The claim itself is figure 2's.

  0. **The wind map** (not one of the README's two since 2026-10-29; the memoria and the
     page keep it). The mean displacement, over the first second of every drive, of the
     four defenders who are not the ball handler's matchup: a kernel-smoothed field drawn as
     streamlines, line width by how far the defence moves. Under it, in orange, the share of
     the defenders starting at each spot who are the HELPER (the largest mover, HELP_FT or
     more toward where the ball ends up), drawn only where enough defenders start, so white
     means nobody stands there. Context, not a claim about who helps: the strip states the
     corner as occupancy, with its per-defender rate, and that most helpers start above the
     ball, where a plain sink is movement toward it (`help_base_rate.csv`). The field shows
     the whole defence sinking with the drive as well as the help, and the strip says so.

  2. **Who covers the man he left.** Where the attacker the helper was guarding stands at the
     headline horizon (1.5 s), one dot per committed near help (the defender nearest the
     ball moves 2 ft or more toward the handler and at 2 s is not back by where his man
     started), coloured and shaped by which defender is nearest to him: the helper, the ball
     handler's defender, or a third. Under the court, the three other defenders' rotation
     toward him against the placebo for the committed near helps, which is the claim (since
     the review of 2026-10-31, a measured absence bounded by its CI's top), beside the
     reference (the nearest stays home) and a dashed line at what one rotation as long as the
     helper's step would read; then the contrast, reported and not claimed, and the pooled
     every-helper contrast as context.

Every number printed on either figure is computed here from the CSVs, never typed. On the
wind map and figure 2 nothing is drawn inside the court but the court, the data and the
ball's median path: numbers, keys and legends live in a strip under it, where no streamline
can cross them. Figure 1 draws one drive, sparse enough to name its players where they stand.

Needs `reports/help_base_rate.csv` from the same script, `second_help_contrast.csv` from
`scripts/second_help.py`, `help_kinds_summary.csv` and `near_committed_*.csv` from
`scripts/help_kinds.py`, `near_rotator.csv` and `near_pass.csv` from
`scripts/near_robustness.py`, and `reports/wind_scenes.json`.

Writes {out}/wind_figure_1_one_drive.png, {out}/wind_figure_2_who_covers.png and
{out}/wind_map_league.png.
"""

from __future__ import annotations

import argparse
import json
import sys
import textwrap
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

from scbasket.court import CORNER_LINE_Y_FT, FIBA, HOOP_X, THREE_RADIUS_FT
from scbasket.frames import FPS
from scbasket.help_kinds import MOVE_FRAMES, NEAR_STAY_FT, NEAR_STEP_FT, OUTCOME_FRAMES
from scbasket.rotation import HEADLINE_HORIZON
from scbasket.wind import HELP_FT, HORIZON_S

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

INK = "#2b2b2b"
COURT = "#555555"
ORANGE = "#f0a33c"
GREY = "#9a9a9a"
PALE = "#cfcfcf"
BLUE = "#0072b2"
PURPLE = "#cc79a7"

#: Figure 2's nearest defender: colour and marker (the shape repeats the colour for readers
#: who cannot tell them apart), then the name in the key.
WHO_STYLE = {
    "helper": (ORANGE, "o", "the helper"),
    "handler_def": (BLUE, "s", "the ball handler's defender"),
    "third": (PURPLE, "^", "a third defender"),
}
#: The horizons the rotation chart is drawn at, in frames (1.0, 1.5, 2.0 s).
CHART_HORIZONS = (25, 38, 50)

#: FIBA measurements court.py does not carry, feet: the free-throw circle (1.80 m), the
#: backboard (1.20 m from the baseline, 1.80 m wide) and the rim (0.45 m across).
FT_CIRCLE_FT = 5.91
BACKBOARD_FROM_BASELINE_FT = 3.94
BACKBOARD_HALF_WIDTH_FT = 2.95
RIM_RADIUS_FT = 0.74

#: The orange's bands: the helper rate per defender (`scbasket.wind.kernel_field`, which holds
#: why the rate is drawn only where enough kernel mass started).
RATE_LEVELS = (0.0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 1.0)
RATE_ALPHA = 0.75
#: Streamline width, points, for a mean displacement of zero and of WIDTH_FULL_FT.
WIDTH_MIN, WIDTH_MAX, WIDTH_FULL_FT = 0.4, 2.8, 6.0

CORNER_Y_FT = 18.0
#: Figure 1's court is cropped this far above the hoop line (the arc's apex is 22.15 ft).
FIG1_TOP_FT = 27.0

#: Both figures are laid out top-down in inches (the strip carries paragraphs at TEXT_PT, so
#: the height follows from what it holds): width, each court's height, the side margin, the
#: line spacing and the characters per line that fit the width at TEXT_PT.
FIG2_WIDTH_IN, COURT_IN, COURT1_IN, MARGIN_IN = 7.2, 4.9, 6.2, 0.3
TEXT_PT, LINE_SPACING, WRAP_CHARS = 11, 1.4, 82


def to_plot(x, y) -> tuple[np.ndarray, np.ndarray]:
    """Drive-frame feet to plot feet: lateral across, distance from the hoop line up."""
    return np.asarray(y, float), np.asarray(x, float) - HOOP_X


def draw_court(ax, sides: bool = True) -> None:
    """The FIBA half court in plot feet: hoop at (0, 0), baseline below, half court on top.

    `sides` names the two corners under the baseline, which matters when drives are pooled
    and not when one drive is drawn.
    """
    baseline = -(FIBA.half_length_ft + HOOP_X)
    top = -HOOP_X
    half = FIBA.half_width_ft
    line = {"color": COURT, "linewidth": 1.0, "solid_capstyle": "round"}
    ax.plot([-half, half, half, -half, -half], [baseline, baseline, top, top, baseline], **line)
    pw, ft_line = FIBA.paint_half_width_ft, baseline + FIBA.paint_length_ft
    ax.plot([-pw, -pw, pw, pw], [baseline, ft_line, ft_line, baseline], **line)
    t = np.linspace(0, np.pi, 60)
    ax.plot(FT_CIRCLE_FT * np.cos(t), ft_line + FT_CIRCLE_FT * np.sin(t), **line)
    ax.plot(FIBA.ra_radius_ft * np.cos(t), FIBA.ra_radius_ft * np.sin(t), color=COURT,
            linewidth=0.8)
    y_meet = np.sqrt(THREE_RADIUS_FT**2 - CORNER_LINE_Y_FT**2)
    for side in (-1, 1):
        ax.plot([side * CORNER_LINE_Y_FT] * 2, [baseline, y_meet], **line)
    a0 = np.arctan2(y_meet, CORNER_LINE_Y_FT)
    t3 = np.linspace(a0, np.pi - a0, 120)
    ax.plot(THREE_RADIUS_FT * np.cos(t3), THREE_RADIUS_FT * np.sin(t3), **line)
    tr = np.linspace(0, 2 * np.pi, 40)
    ax.plot(RIM_RADIUS_FT * np.cos(tr), RIM_RADIUS_FT * np.sin(tr), color=COURT, linewidth=1.0)
    bb = baseline + BACKBOARD_FROM_BASELINE_FT
    ax.plot([-BACKBOARD_HALF_WIDTH_FT, BACKBOARD_HALF_WIDTH_FT], [bb, bb], color=COURT,
            linewidth=1.8)
    if sides:
        ax.text(half - 0.6, baseline - 0.8, "corner side of the drive", fontsize=7.5,
                color=COURT, ha="right", va="top", style="italic")
        ax.text(-half + 0.6, baseline - 0.8, "far corner", fontsize=7.5, color=COURT,
                ha="left", va="top", style="italic")
    ax.set_aspect("equal")
    ax.set_xlim(-half - 1.5, half + 1.5)
    ax.set_ylim(baseline - (3.0 if sides else 0.5), top + 1.0)
    ax.axis("off")


def width_of(displacement_ft) -> np.ndarray:
    """Streamline width for a mean displacement, clipped at WIDTH_FULL_FT."""
    share = np.clip(np.asarray(displacement_ft, float) / WIDTH_FULL_FT, 0.0, 1.0)
    return WIDTH_MIN + (WIDTH_MAX - WIDTH_MIN) * share


def headline(table: pd.DataFrame) -> dict:
    """The numbers both figures print, each from the table and nowhere else."""
    ok = table[table["status"] == "ok"]
    helped = ok[ok["has_helper"]]
    return {
        "n_drives": len(table),
        "n_resolved": len(ok),
        "n_helped": len(helped),
        "share_helped": len(helped) / len(ok),
        "helper_start_dist": helped["helper_start_dist"].median(),
    }


def figure_1(scenes: dict, pairs: pd.DataFrame, path: Path) -> None:
    scene, t = scenes["scenes"][0], scenes["headline_frame"]
    # Every helped drive's mean over the three others of toward him minus placebo, at t: the
    # distribution this one drive is placed in, checked against what the scene recorded.
    at_t = pairs[pairs["helped"] & (pairs["horizon"] == t)]
    per_drive = (at_t["to_left"] - at_t["placebo"]).groupby(at_t["drive_id"]).mean()
    xy = np.array(scene["xy"], dtype=float)[: t + 1]  # frames, slots 0-4 attack 5-9 defence
    roles = scene["roles"]
    others = roles["others"]
    to_left = np.array([row[t] for row in scene["to_left"]])
    placebo = np.array([row[t] for row in scene["placebo"]])
    mean_diff = float((to_left - placebo).mean())
    if abs(mean_diff - scene["paired_mean_1_5s"]) > 0.01:
        raise ValueError(f"the scene's projections give {mean_diff:+.2f} ft, its record "
                         f"{scene['paired_mean_1_5s']:+.2f}: rerun scripts/wind_scenes.py")
    among = scene["paired_mean_1_5s_among_helped"]
    if (len(per_drive) != among["n_helped"]
            or abs(per_drive[scene["drive_id"]] - mean_diff) > 0.01
            or abs(per_drive.median() - among["median"]) > 0.01):
        raise ValueError("near_committed_pairs.csv and wind_scenes.json disagree on the helped "
                         "drives at the headline horizon: rerun help_kinds.py, wind_scenes.py")
    seconds = t / scenes["fps"]
    window = (scenes["n_frames"] - 1) / scenes["fps"]
    clear = scene["clearance_ft"][f"{seconds:.1f}s"]
    placebo_men = [a for a in roles["off_ball"] if a != roles["left"]]
    #: Who is drawn how: slot -> colour, line width. Only the measure's cast is coloured; the
    #: other attackers are the placebo's grey, the ball handler's defender paler still.
    style = {roles["handler_def"]: (PALE, 1.2),
             **{s: (GREY, 1.2) for s in placebo_men},
             roles["handler"]: (INK, 2.2),
             roles["left"]: (INK, 1.6),
             **{s: (PURPLE, 1.8) for s in others},
             roles["helper"]: (ORANGE, 3.0)}
    on_court = {"fontsize": TEXT_PT, "zorder": 7,
                "bbox": {"boxstyle": "round,pad=0.15", "facecolor": "white", "edgecolor": "none",
                         "alpha": 0.85}}

    def fmt(v: float, d: int = 1) -> str:
        return f"{0:.{d}f}" if round(v, d) == 0 else f"{v:+.{d}f}".replace("-", "−")

    nb = " "  # a number and its unit never split across lines

    def build(height: float, out: Path | None) -> float:
        """Draw top-down on a figure `height` inches tall; return the inches used."""
        fig = plt.figure(figsize=(FIG2_WIDTH_IN, height))
        inches = fig.dpi_scale_trans
        used = [0.2]

        def put(text: str, gap: float = 0.14, **style_) -> None:
            wrapped = textwrap.fill(text, WRAP_CHARS)
            fig.text(MARGIN_IN, height - used[0], wrapped, transform=inches, va="top",
                     fontsize=TEXT_PT, color=INK, linespacing=LINE_SPACING, **style_)
            used[0] += (wrapped.count("\n") + 1) * TEXT_PT * LINE_SPACING / 72 + gap

        def frac(left, top, width, tall):  # inches from the top-left -> figure fractions
            return [left / FIG2_WIDTH_IN, 1 - (top + tall) / height, width / FIG2_WIDTH_IN,
                    tall / height]

        put("Does anyone else move toward the man the helper left?", gap=0.06, weight="bold")
        put(f"One drive, chosen by rule, to show the measure. The helper steps toward the ball "
            f"handler; {seconds:.1f}{nb}s later the man he was guarding is {clear:.1f}{nb}ft "
            f"from the nearest defender. For each of the three other defenders: how far he "
            f"moves toward that man, against how far toward the other attackers off the "
            f"ball.", gap=0.1)
        ax = fig.add_axes(frac(0.1, used[0], FIG2_WIDTH_IN - 0.2, COURT_IN))
        draw_court(ax, sides=False)
        # One drive fills the court near the hoop only: crop above it so the drive is drawn
        # larger, never closer than 2 ft above the highest point of any trail.
        reach = float(to_plot(xy[..., 0], xy[..., 1])[1].max()) + 2.0
        ax.set_ylim(ax.get_ylim()[0], max(FIG1_TOP_FT, reach))
        # Equal aspect: the court's own height at this width, so no blank band is left.
        (x0, x1), (y0, y1) = ax.get_xlim(), ax.get_ylim()
        court_h = (FIG2_WIDTH_IN - 0.2) * (y1 - y0) / (x1 - x0)
        ax.set_position(frac(0.1, used[0], FIG2_WIDTH_IN - 0.2, court_h))
        for slot, (colour, width) in style.items():
            px, py = to_plot(xy[:, slot, 0], xy[:, slot, 1])
            ax.plot(px, py, color=colour, linewidth=width, solid_capstyle="round", zorder=3)
            ax.scatter(px[:1], py[:1], s=28, facecolor="white", edgecolor=colour, linewidth=1.4,
                       zorder=4)
            if np.hypot(px[-1] - px[0], py[-1] - py[0]) < 1.5:  # stayed: the hollow says it
                continue
            # The arrow's direction from the last foot of the trail, not the last frame's jitter.
            back = np.hypot(px - px[-1], py - py[-1])
            tail = int(np.nonzero(back >= 1.0)[0][-1]) if (back >= 1.0).any() else 0
            ax.annotate("", xy=(px[-1], py[-1]), xytext=(px[tail], py[tail]), zorder=5,
                        arrowprops={"arrowstyle": "-|>", "color": colour, "linewidth": width,
                                    "mutation_scale": 14, "shrinkA": 0, "shrinkB": 0})
        # Named where they stand, not in a key: labels sit by each start, away from the
        # collapse into the paint where the trails end.
        start = {slot: to_plot(*xy[0, slot]) for slot in style}
        end = {slot: to_plot(*xy[-1, slot]) for slot in style}
        hx, hy = start[roles["handler"]]
        ax.text(hx, hy + 1.2, "ball handler", color=INK, ha="center", va="bottom", **on_court)
        (hx, hy), (gx, gy) = start[roles["helper"]], end[roles["helper"]]
        back = np.hypot(hx - gx, hy - gy)  # behind where he steps, off his trail
        ax.text(hx + 2.2 * (hx - gx) / back, hy + 2.2 * (hy - gy) / back, "helper",
                color=ORANGE, weight="bold", ha="center", va="center", **on_court)
        lx, ly = end[roles["left"]]
        ax.text(lx + 0.6, ly - 1.2, "the man\nhe left", color=INK, weight="bold", ha="left",
                va="top", linespacing=1.1, **on_court)
        for n, slot in enumerate(others, start=1):  # behind where he moves, off his trail
            (ox, oy), (ex, ey) = start[slot], end[slot]
            back = np.hypot(ox - ex, oy - ey)
            ax.text(ox + 1.6 * (ox - ex) / back, oy + 1.6 * (oy - ey) / back, str(n),
                    color=PURPLE, weight="bold", ha="center", va="center", **on_court)
        used[0] += court_h + 0.15

        put(f"Hollow: where each player starts; arrows: where he is {seconds:.1f}{nb}s later. "
            f"Purple, 1 to 3: the three other defenders. Grey: the other attackers off the "
            f"ball; pale: the ball handler's defender.", gap=0.2)

        put(f"Feet each of the three moves in {seconds:.1f}{nb}s toward a target: his own "
            f"movement along the line from his start to where the target is then (negative: "
            f"away). The whole defence sinks with a drive, so the test is the difference "
            f"against the other attackers off the ball, his own man excepted (the placebo).",
            gap=0.05)
        chart_h = 1.25
        chart = fig.add_axes(frac(0.75, used[0] + 0.6, 4.2, chart_h))
        rows = np.arange(len(others))
        chart.barh(rows - 0.18, to_left, height=0.34, color=INK,
                   label="toward the man he left")
        chart.barh(rows + 0.18, placebo, height=0.34, color=GREY,
                   label="toward the other attackers, on average")
        chart.axvline(0, color=COURT, linewidth=1.0)
        span = max(abs(to_left).max(), abs(placebo).max())
        chart.set_xlim(-span - 2.5, span + 2.5)
        for row, a, b in zip(rows, to_left, placebo, strict=True):
            for value, shift in ((a, -0.18), (b, 0.18)):
                chart.text(value + (0.3 if value >= 0 else -0.3), row + shift, fmt(value),
                           fontsize=TEXT_PT - 1, va="center",
                           ha="left" if value >= 0 else "right")
            # The difference per defender, then their mean: the number the strip places.
            chart.text(1.22, row, fmt(a - b), transform=chart.get_yaxis_transform(),
                       fontsize=TEXT_PT, va="center", ha="right")
        chart.text(1.22, -0.6, "black − grey", transform=chart.get_yaxis_transform(),
                   fontsize=TEXT_PT - 1, va="bottom", ha="right", color=COURT)
        chart.text(1.22, len(others) - 0.15, f"mean {fmt(mean_diff, 2)}",
                   transform=chart.get_yaxis_transform(), fontsize=TEXT_PT, va="top",
                   ha="right", color=PURPLE, weight="bold")
        chart.set_yticks(rows, [str(n) for n in range(1, len(others) + 1)])
        chart.set_ylim(len(others) - 0.5, -0.5)
        chart.tick_params(labelsize=TEXT_PT, length=3)
        chart.tick_params(axis="y", colors=PURPLE)
        chart.set_xlabel("feet", fontsize=TEXT_PT, labelpad=2)
        for spine in ("top", "right"):
            chart.spines[spine].set_visible(False)
        chart.legend(loc="lower left", bbox_to_anchor=(0.0, 1.04), frameon=False,
                     fontsize=TEXT_PT - 1, handlelength=1.2, borderaxespad=0)
        used[0] += 0.6 + chart_h + 0.55

        put(f"That mean, for each of the {len(per_drive)} drives where the defender nearest the "
            f"ball helps and 2{nb}s later is not back by where his man started. Left of 0, "
            f"the three moved less toward the man he left than toward the other attackers.",
            gap=0.05)
        strip_h = 1.1
        strip = fig.add_axes(frac(0.75, used[0] + 0.45, FIG2_WIDTH_IN - 1.2, strip_h))
        edges = np.arange(np.floor(per_drive.min()), np.ceil(per_drive.max()) + 0.5, 0.5)
        strip.hist(per_drive, bins=edges, color=GREY, edgecolor="white", linewidth=0.5)
        strip.axvline(0, color=COURT, linewidth=1.0)
        strip.axvline(per_drive.median(), color=INK, linewidth=1.4, linestyle="--")
        strip.axvline(mean_diff, color=PURPLE, linewidth=2.4)
        top = strip.get_ylim()[1]
        strip.text(mean_diff - 0.25, top * 1.04, f"this drive {fmt(mean_diff, 2)}, percentile "
                   f"{among['percentile']:.0f}", color=PURPLE, fontsize=TEXT_PT - 1,
                   ha="right", va="bottom", weight="bold")
        strip.text(per_drive.median() + 0.25, top * 1.04,
                   f"median {fmt(per_drive.median(), 2)}", color=INK, fontsize=TEXT_PT - 1,
                   ha="left", va="bottom")
        strip.tick_params(labelsize=TEXT_PT, length=3)
        strip.set_xlabel("feet", fontsize=TEXT_PT, labelpad=2)
        strip.set_ylabel("drives", fontsize=TEXT_PT, labelpad=4)
        for spine in ("top", "right"):
            strip.spines[spine].set_visible(False)
        used[0] += 0.45 + strip_h + 0.55

        put(f"Chosen by rule, not by look: the first such drive, in the first game, "
            f"with all ten players detected for its whole {window:.0f}{nb}s window. Figure 2 "
            f"has the result over all of them.", gap=0.1)
        if out is not None:
            fig.savefig(out, dpi=200)
        plt.close(fig)
        return used[0]

    build(build(40.0, None), path)  # the first pass only measures the height it needs


def wind_map(table: pd.DataFrame, vectors: pd.DataFrame, field: pd.DataFrame,
             rates: pd.DataFrame, numbers: dict, path: Path) -> None:
    # help_field.csv is in the drive frame, x outer and y inner; plot feet are (y, x - HOOP_X).
    grid_x, grid_y = to_plot(np.sort(field["x"].unique()), np.sort(field["y"].unique()))
    cells = lambda column: np.ma.masked_invalid(  # noqa: E731
        field.pivot(index="x", columns="y", values=column).to_numpy())
    U, V = cells("mean_dy"), cells("mean_dx")  # lateral, along
    magnitude = np.ma.filled(np.hypot(U, V), 0.0)

    # Which vector is the helper: help_table's (help_wind.py refuses to run if the vectors
    # disagree), checked here against the per-defender counts the strip prints.
    helper_slot = vectors["drive_id"].map(
        table[table["has_helper"]].set_index("drive_id")["helper_def_slot"])
    flag = (vectors["def_slot"] == helper_slot).to_numpy(float)
    by_y = rates[(rates["grouping"] == "y_band")
                 & (rates["standardised_by"] == "none")].set_index("group")
    bearing = rates[rates["grouping"] == "bearing_band"]
    if int(flag.sum()) != int(by_y["n_helpers"].sum()) or len(flag) != by_y["n_defenders"].sum():
        raise ValueError("help_table, help_vectors and help_base_rate disagree: rerun help_wind.py")
    rate = cells("helper_rate")  # the share of the defenders starting nearby who are the helper
    colours = plt.get_cmap("Oranges")(np.linspace(0.12, 0.85, len(RATE_LEVELS) - 1))
    corner, middle = by_y.iloc[-1], by_y.iloc[0]  # the |y| bands run from the middle out
    if not str(corner.name).startswith(f"{CORNER_Y_FT:g}-"):
        raise ValueError(f"the last |y| band is {corner.name}, not the corner side")
    above = (vectors.loc[flag == 1, "target_bearing_x"] < 0).mean()
    ok = table[table["status"] == "ok"]
    start = to_plot(ok["handler_x0"].median(), ok["handler_y0"].median())
    end = to_plot(ok["handler_x1"].median(), ok["handler_y1"].median())
    pct = lambda v, d=0: f"{100 * v:.{d}f}%"  # noqa: E731

    def build(height: float, out: Path | None) -> float:
        """Draw top-down on a figure `height` inches tall; return the inches used."""
        fig = plt.figure(figsize=(FIG2_WIDTH_IN, height))
        inches = fig.dpi_scale_trans
        used = [0.2]

        def put(text: str, gap: float = 0.14, **style) -> None:
            wrapped = textwrap.fill(text, WRAP_CHARS)
            fig.text(MARGIN_IN, height - used[0], wrapped, transform=inches, va="top",
                     fontsize=TEXT_PT, color=INK, linespacing=LINE_SPACING, **style)
            used[0] += (wrapped.count("\n") + 1) * TEXT_PT * LINE_SPACING / 72 + gap

        def frac(left, top, width, tall):  # inches from the top-left -> figure fractions
            return [left / FIG2_WIDTH_IN, 1 - (top + tall) / height, width / FIG2_WIDTH_IN,
                    tall / height]

        put("Where the defence goes in the first second of a drive", gap=0.06, weight="bold")
        put(f"Almost no defender starts in the corner, so almost no help comes from there. Of "
            f"the helpers, {pct(above)} start above the ball, where sinking is moving toward it.",
            gap=0.1)
        ax = fig.add_axes(frac(0.1, used[0], FIG2_WIDTH_IN - 0.2, COURT1_IN))
        draw_court(ax)
        ax.contourf(grid_x, grid_y, rate, levels=RATE_LEVELS, colors=colours, alpha=RATE_ALPHA)
        ax.streamplot(grid_x, grid_y, U, V, density=1.2, color=INK,
                      linewidth=width_of(magnitude), arrowsize=0.9, arrowstyle="-|>", zorder=3)
        ax.annotate("", xy=end, xytext=start, zorder=5,
                    arrowprops={"arrowstyle": "-|>", "color": "black", "linewidth": 2.4,
                                "shrinkA": 0, "shrinkB": 0})
        ax.scatter([start[0]], [start[1]], s=70, color="white", edgecolor="black",
                   linewidth=1.6, zorder=6)
        ax.text(start[0] - 1.4, start[1] + 0.6, "the ball:\nmedian start,\none second later",
                fontsize=TEXT_PT - 1, color="black", ha="right", va="bottom", zorder=6,
                linespacing=1.3,
                bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.9, "pad": 1.5})
        used[0] += COURT1_IN + 0.15

        # Two keys side by side: line width, and the orange bands (white: too few defenders).
        widths = fig.add_axes(frac(MARGIN_IN, used[0], 2.6, 0.9))
        widths.axis("off")
        widths.set_xlim(0, 1)
        widths.set_ylim(0, 1)
        widths.text(0.0, 1.0, "line width: mean displacement", fontsize=TEXT_PT, va="top")
        for i, feet in enumerate((1.0, 3.0, 6.0)):
            y = 0.62 - 0.27 * i
            widths.plot([0.0, 0.25], [y, y], color=INK, linewidth=width_of(feet),
                        solid_capstyle="butt")
            widths.text(0.3, y, f"{feet:.0f} ft in {HORIZON_S:.0f} s", fontsize=TEXT_PT,
                        va="center")
        bands = fig.add_axes(frac(3.3, used[0], FIG2_WIDTH_IN - 3.3 - MARGIN_IN, 0.9))
        bands.axis("off")
        bands.set_xlim(0, len(colours) + 0.4)
        bands.set_ylim(0, 1)
        bands.text(0.0, 1.0, "orange: % of the defenders starting there\nwho are the helper "
                   "(white: too few for a rate)", fontsize=TEXT_PT, va="top", linespacing=1.2)
        for i, colour in enumerate(colours):
            bands.add_patch(plt.Rectangle((i, 0.12), 1, 0.2, color=colour, alpha=RATE_ALPHA))
            bands.text(i, 0.07, f"{100 * RATE_LEVELS[i]:.0f}", fontsize=TEXT_PT - 2,
                       ha="center", va="top")
        used[0] += 0.9 + 0.25

        put(f"{numbers['n_resolved']} drives, ten ACB games, the first {HORIZON_S:.0f} s of each. "
            f"Streamlines: where the four defenders off the ball move, all of them, so the field "
            f"carries the whole defence sinking with the drive as well as the help.")
        put(f"Helper: the defender who moves most toward where the ball will be, "
            f"{HELP_FT:.0f} ft or more, in {numbers['n_helped']} drives "
            f"({pct(numbers['share_helped'])}). Of the {len(flag):,} defenders off the ball, "
            f"{pct(flag.mean(), 1)} are one.")
        put(f"The corner: {corner['n_defenders']} defenders ({pct(corner['defender_share'], 1)}) "
            f"start more than {CORNER_Y_FT:.0f} ft from the middle, and {corner['n_helpers']} "
            f"helpers ({pct(corner['helper_share'], 1)}) come from there. Each is the helper "
            f"{pct(corner['rate'])} of the time (95% CI {pct(corner['rate_low'])} to "
            f"{pct(corner['rate_high'])}), against {pct(middle['rate'])} in the middle: the "
            f"corner is empty, and too few stand there to say whether it helps less.")
        put(f"Above the ball: {pct(above)} of helpers start farther from the hoop line than "
            f"where the ball goes, where a plain sink counts as movement toward it. A defender "
            f"is the helper {pct(bearing['rate'].iloc[0])} of the time when that spot lies "
            f"mostly toward the hoop from him, {pct(bearing['rate'].iloc[-1])} when it lies "
            f"mostly away.", gap=0.1)
        if out is not None:
            fig.savefig(out, dpi=200)
        plt.close(fig)
        return used[0]

    build(build(40.0, None), path)  # the first pass only measures the height it needs


def figure_2(drives: pd.DataFrame, kinds: pd.DataFrame, pooled: pd.DataFrame,
             rot: pd.DataFrame, passed: pd.DataFrame, path: Path) -> None:
    """Committed near help against the near reference, from `help_kinds_summary.csv` (the
    numbers) and `near_committed_drives.csv` (the dots). `pooled` is `second_help_contrast.csv`,
    the earlier every-helper result, printed as context. `rot` and `passed` are
    `near_rotator.csv` and `near_pass.csv` (13 a2, pre-registered): the claim is refused if a
    designated rotator's reading is ROTATION or the pass reading is not the stated limit."""
    primary = kinds[kinds["variant"] == "primary"]
    rotators = {r: rot[(rot["rotator"] == r) & (rot["group"] == "committed")
                       & np.isclose(rot["horizon"], HEADLINE_HORIZON / FPS)].iloc[0]
                for r in ("R1", "R2")}
    for r, row in rotators.items():
        if row["reading"] != "ABSENCE":
            raise ValueError(f"{r}'s pre-registered reading is {row['reading']}: the claim must "
                             "say a rotation exists by him")
    count_p = passed[passed["measure"] == "count"].set_index(["who", "group"])["n"]
    after = passed[(passed["measure"] == "after_pass") & (passed["who"] == "three")
                   & (passed["group"] == "committed")].iloc[0]
    if after["reading"] != "LIMIT":
        raise ValueError(f"the pass reading is {after['reading']}: figure 2 calls it a limit")

    def cell(frames: int, committed: bool) -> pd.Series:
        kind = "near_committed" if committed else "near_committed_ref"
        got = primary[(primary["measure"] == "paired_diff") & (primary["kind"] == kind)
                      & np.isclose(primary["horizon"], frames / FPS)]
        return got.iloc[0]

    def count(kind: str, variant: str) -> int:
        got = kinds[(kinds["measure"] == "count") & (kinds["kind"] == kind)
                    & (kinds["variant"] == variant)]
        return int(got["n"].iloc[0])

    contrast = {h: primary[(primary["measure"] == "contrast")
                           & (primary["kind"] == "near_committed")
                           & np.isclose(primary["horizon"], h / FPS)].iloc[0]
                for h in CHART_HORIZONS}
    for h in CHART_HORIZONS:  # the figure says "no more than toward the others": fail if not
        c = cell(h, True)
        if c["ci_low"] > 0:
            raise ValueError(f"the committed near help's interval lies above 0 at {h} frames "
                             f"(95% CI {c['ci_low']:+.2f} to {c['ci_high']:+.2f}): "
                             "'no more than' is false")
        if c["ci_high"] < 0:
            raise ValueError(f"the committed near help's interval lies below 0 at {h} frames: "
                             "'so does the black one' (holds 0) is false")
    for h in CHART_HORIZONS:  # and "the reference sits on 0": fail if its interval excludes 0
        r = cell(h, False)
        if not r["ci_low"] <= 0 <= r["ci_high"]:
            raise ValueError(f"the reference excludes 0 at {h} frames: 'sits on 0' is false")
    head, base = cell(HEADLINE_HORIZON, True), cell(HEADLINE_HORIZON, False)
    if head["reading"] != "ABSENCE":
        raise ValueError(f"the reading of the committed near help at the headline horizon is "
                         f"{head['reading']}, not ABSENCE")
    scale = kinds[(kinds["measure"] == "scale") & (kinds["kind"] == "near_committed")]
    step = scale[scale["variant"] == "helper_step"].iloc[0]
    one = scale[(scale["variant"] == "one_rotates")
                & np.isclose(scale["horizon"], HEADLINE_HORIZON / FPS)].iloc[0]
    if not head["ci_high"] < one["mean"]:
        raise ValueError(f"the bound {head['ci_high']:+.2f} does not rule out one rotation as "
                         f"long as the helper's step ({one['mean']:+.2f})")
    long_c = kinds[(kinds["measure"] == "contrast") & (kinds["kind"] == "long")
                   & (kinds["variant"] == "primary")
                   & np.isclose(kinds["horizon"], HEADLINE_HORIZON / FPS)].iloc[0]

    seconds = f"{HEADLINE_HORIZON / FPS:.1f} s"
    committed = drives[drives["helped"]]
    dots = committed.dropna(subset=[f"left_x_{HEADLINE_HORIZON}",
                                    f"nearest_who_{HEADLINE_HORIZON}"])
    n_cut = len(committed) - len(dots)
    pooled_head = pooled[pooled["horizon"] == HEADLINE_HORIZON].iloc[0]
    pct = lambda v: f"{100 * v:.0f}%"  # noqa: E731

    def build(height: float, out: Path | None) -> float:
        """Draw top-down on a figure `height` inches tall; return the inches used."""
        fig = plt.figure(figsize=(FIG2_WIDTH_IN, height))
        inches = fig.dpi_scale_trans
        used = [0.2]

        def put(text: str, gap: float = 0.14, **style) -> None:
            wrapped = textwrap.fill(text, WRAP_CHARS)
            fig.text(MARGIN_IN, height - used[0], wrapped, transform=inches, va="top",
                     fontsize=TEXT_PT, color=INK, linespacing=LINE_SPACING, **style)
            used[0] += (wrapped.count("\n") + 1) * TEXT_PT * LINE_SPACING / 72 + gap

        def frac(left, top, width, tall):  # inches from the top-left -> figure fractions
            return [left / FIG2_WIDTH_IN, 1 - (top + tall) / height, width / FIG2_WIDTH_IN,
                    tall / height]

        put("Nobody moves toward the man the helper left more than toward anyone else",
            gap=0.06, weight="bold")
        put(f"{seconds} into the drive, when the off-ball defender nearest the ball helps and does "
            f"not go back to where his man started, the three other defenders move toward the "
            f"man he left no more than toward the other attackers, on average over "
            f"{int(head['n'])} drives: {head['mean']:+.2f} ft (95% CI {head['ci_low']:+.2f} to "
            f"{head['ci_high']:+.2f}).", gap=0.1)
        ax = fig.add_axes(frac(0.1, used[0], FIG2_WIDTH_IN - 0.2, COURT_IN))
        draw_court(ax)
        for z, (who, (color, marker, _)) in enumerate(WHO_STYLE.items()):
            mine = dots[dots[f"nearest_who_{HEADLINE_HORIZON}"] == who]  # the rarer on top
            px, py = to_plot(mine[f"left_x_{HEADLINE_HORIZON}"],
                             mine[f"left_y_{HEADLINE_HORIZON}"])
            ax.scatter(px, py, s=34, marker=marker, color=color, edgecolor="white",
                       linewidth=0.5, zorder=4 + z)
        used[0] += COURT_IN + 0.1

        shares = {"helper": (f"{pct(head['nearest_helper'])} (when the nearest stays home, his "
                             f"own defender: {pct(base['nearest_helper'])})"),
                  "handler_def": f"{pct(head['nearest_handler_def'])} "
                                 f"({pct(base['nearest_handler_def'])})",
                  "third": f"{pct(head['nearest_third'])} ({pct(base['nearest_third'])})"}
        key = fig.legend(
            handles=[Line2D([], [], marker=m, linestyle="none", markersize=8, color=c,
                            label=f"{n} {shares[who]}") for who, (c, m, n) in WHO_STYLE.items()],
            title=f"Nearest defender to the man he left at {seconds}\n"
                  f"{len(dots)} near helps that commit"
                  + (f" of {len(committed)}; {n_cut} end sooner" if n_cut else ""),
            loc="upper left", bbox_to_anchor=(MARGIN_IN / FIG2_WIDTH_IN - 0.01,
                                              1 - used[0] / height),
            frameon=False, fontsize=TEXT_PT, title_fontsize=TEXT_PT, handletextpad=0.3,
            labelspacing=0.5, borderaxespad=0)
        key._legend_box.align = "left"
        used[0] += 5 * TEXT_PT * LINE_SPACING / 72 + 0.25
        put("Rotation toward him minus toward the placebo (the other off-ball attackers, not "
            "his own man): mean over drives, 95% CI.", gap=0.04)
        fig.legend(handles=[Line2D([], [], marker="o", color=c, markersize=8, linewidth=1.6,
                                   label=n) for c, n in ((INK, "the nearest helps and does "
                                                               "not go back"),
                                                         (GREY, "reference: the nearest "
                                                                "stays home"))],
                   loc="upper left", bbox_to_anchor=(MARGIN_IN / FIG2_WIDTH_IN - 0.01,
                                                     1 - used[0] / height),
                   ncol=1, frameon=False, fontsize=TEXT_PT, handletextpad=0.3,
                   labelspacing=0.3, borderaxespad=0)
        used[0] += 0.75
        chart_h = 1.4
        chart = fig.add_axes(frac(0.85, used[0] + 0.3, 3.5, chart_h))
        rows = np.arange(len(CHART_HORIZONS))
        for is_committed, color, shift in ((True, INK, -0.16), (False, GREY, 0.16)):
            cells = [cell(h, is_committed) for h in CHART_HORIZONS]
            mean = np.array([c["mean"] for c in cells])
            low, high = (np.array([c["ci_low"] for c in cells]),
                         np.array([c["ci_high"] for c in cells]))
            chart.errorbar(mean, rows + shift, xerr=[mean - low, high - mean], fmt="o",
                           color=color, markersize=8, capsize=4, linewidth=1.8)
        chart.axvline(0, color=COURT, linewidth=1.0)
        chart.axvline(one["mean"], color=INK, linewidth=1.2, linestyle="--")
        chart.text(one["mean"] - 0.04, len(CHART_HORIZONS) - 0.55, "one rotation",
                   fontsize=TEXT_PT - 1, color=INK, ha="right", va="bottom")
        chart.set_yticks(rows, [f"{h / FPS:.1f} s" for h in CHART_HORIZONS])
        chart.set_ylim(len(CHART_HORIZONS) - 0.5, -0.5)
        chart.tick_params(labelsize=TEXT_PT, length=3)
        chart.set_xlabel("feet", fontsize=TEXT_PT, labelpad=2)
        for spine in ("top", "right"):
            chart.spines[spine].set_visible(False)
        columns = (0.15 / 3.5, 0.95 / 3.5, 1.8 / 3.5)  # inches from the chart, over its width
        for x, label in zip(columns, ("mean", "median", "pairs > 0"), strict=True):
            chart.text(1.0 + x, 1.05, label, transform=chart.transAxes, fontsize=TEXT_PT,
                       color=INK, ha="left", va="bottom")
        for row, h in zip(rows, CHART_HORIZONS, strict=True):
            c = cell(h, True)
            for x, value in zip(columns, (f"{c['mean']:+.2f}", f"{c['median']:+.2f}",
                                          pct(c["share_pos"])), strict=True):
                chart.text(1.0 + x, row, value, transform=chart.get_yaxis_transform(),
                           fontsize=TEXT_PT, color=INK, ha="left", va="center")
        used[0] += 0.3 + chart_h + 0.5
        put(f"A pair = one drive and one of the three others; the columns are for the black "
            f"series. The grey series, the reference ({count('flag', 'near_ref')} drives where "
            f"the nearest moves less than {NEAR_STAY_FT:.0f} ft toward the handler), sits on 0: "
            f"its intervals hold 0 at every horizon. So does the black one.", gap=0.1)
        put(f"The bound: at {seconds} the data rule out more than {head['ci_high']:+.2f} ft "
            f"toward him. Dashed: what the black mean would read had one of the three moved "
            f"toward him as far as his own helper stepped toward the ball (the helpers' mean "
            f"step is {step['mean']:.1f} ft): {one['mean']:+.2f} ft. The absence is an average; "
            f"in {pct(head['share_mover_left'])} of these drives one of the three moves "
            f"{HELP_FT:.0f} ft or more toward him, in {pct(head['share_mover_placebo'])} toward "
            f"the others on average ({pct(base['share_mover_left'])} and "
            f"{pct(base['share_mover_placebo'])} in the reference).", gap=0.1)
        r1, r2 = rotators["R1"], rotators["R2"]
        put(f"Coaches give the rotation to one defender. Measured alone, with readings fixed "
            f"before the run: the low man (the other defender nearest the hoop) "
            f"{r2['mean']:+.2f} ft ({r2['ci_low']:+.2f} to {r2['ci_high']:+.2f}), the one nearest "
            f"the man left {r1['mean']:+.2f} ({r1['ci_low']:+.2f} to {r1['ci_high']:+.2f}): "
            f"neither moves toward him more than toward the others. They teach it on the pass; "
            f"a pass starts within {seconds} in "
            f"{count_p[('pass_in_window', 'committed')]} of "
            f"{count_p[('drives', 'committed')]} drives, too few to measure after it.", gap=0.1)
        put("Commits minus stays home, reported, not the claim: " + "; ".join(
            f"{h / FPS:.1f} s {c['mean']:+.2f} ({c['ci_low']:+.2f} to {c['ci_high']:+.2f})"
            for h, c in contrast.items()) + ". This reading was written after these numbers "
            "were seen, and the commits/stays split was redrawn after a review: not "
            "pre-registered.", gap=0.1)
        put(f"Over every helper, the earlier definition (4 ft or more toward where the ball "
            f"ends up), the same contrast at {seconds} is {pooled_head['contrast_mean']:+.2f} "
            f"({pooled_head['contrast_ci_low']:+.2f} to {pooled_head['contrast_ci_high']:+.2f})."
            f" Long help by the farthest defender is not tested: {count('flag', 'long')} of "
            f"{count('drives', 'resolved')} resolved drives qualify (against the drives where "
            f"he stays home, {long_c['mean']:+.2f}, {long_c['ci_low']:+.2f} to "
            f"{long_c['ci_high']:+.2f}).", gap=0.1)
        if out is not None:
            fig.savefig(out, dpi=200)
        plt.close(fig)
        return used[0]

    build(build(40.0, None), path)  # the first pass only measures the height it needs


#: The coach's chain (20.k), in his order. measure, the row's label, the factor to the unit
#: drawn, the unit, the sign the coach expects of committed minus reference, how he says it,
#: the plain reading when the interval clears 0 the expected way / does not clear it / clears
#: it the other way, what is quietly said about when the measure was fixed, then the decimals
#: and the unit written after the estimate.
CHAIN = (
    ("rim", "Shots at the rim", 100.0, "percentage points of drives ending at the rim", -1, "fewer",
     ("Rim shot taken away", "Rim shot stays", "More rim shots"),
     "seen in an earlier look", 0, " % points"),
    ("passes", "Passes before the first shot", 1.0, "passes per drive", 1, "more",
     ("One pass more", "No extra pass", "A pass fewer"), "written down before the data", 2, ""),
    ("secs", "Seconds to the first shot", 1.0, "seconds from drive start", 1, "more",
     ("Seconds burned", "No seconds burned", "Shot comes sooner"),
     "written down before the data", 2, " s"),
    ("clock", "Shot clock left at the shot", 1.0, "seconds left on the clock", -1, "less",
     ("Shot clock taken", "No shot clock taken", "More shot clock left"),
     "written down before the data", 2, " s"),
    ("xpts", "Expected points per drive", 1.0, "points per drive", -1, "fewer",
     ("A worse shot", "Same expected points", "A better shot"), "secondary", 2, ""),
)
VERDICT = ("as the coach expected", "not as the coach expected",
           "against what the coach expected")
CHAIN_WIDTH_IN, CHAIN_ROW_IN, CHAIN_PT = 8.4, 1.35, 11.5
KICKOUT_END = "kickout"


def estimate_text(diff: float, low: float, high: float, decimals: int, suffix: str) -> str:
    """"+0.19 (+0.05 to +0.33)" the way the README writes an estimate: signed, rounded to
    `decimals`, the unit after the point estimate only; a bound that rounds to 0 reads +0."""
    def signed(v: float) -> str:
        r = round(v, decimals)
        return f"{(r if r != 0 else 0.0):+.{decimals}f}"

    return f"{signed(diff)}{suffix} ({signed(low)} to {signed(high)})"


def chain_rows(summary: pd.DataFrame) -> list[dict]:
    """The chain's five rows from the summary's `all` stratum: value, interval and n in the
    unit drawn, the reading, its words and the estimate as written on the figure."""
    from near_help_effect import reading

    rows = []
    for measure, link, scale, unit, sign, expect, words, when, dec, suffix in CHAIN:
        r = summary[(summary["stratum"] == "all") & (summary["measure"] == measure)]
        if len(r) != 1:
            raise ValueError(f"expected one 'all' row for {measure}, found {len(r)}")
        r = r.iloc[0]
        state = reading(r["ci_low"], r["ci_high"], sign)
        k = ("SUPPORTS", "OPEN", "AGAINST").index(state)
        diff, low, high = r["diff"] * scale, r["ci_low"] * scale, r["ci_high"] * scale
        rows.append({"measure": measure, "link": link, "unit": unit, "sign": sign,
                     "expect": expect, "diff": diff, "low": low, "high": high,
                     "n_committed": int(r["n_committed"]), "n_ref": int(r["n_ref"]),
                     "state": state, "when": when, "words": words[k], "verdict": VERDICT[k],
                     "estimate": estimate_text(diff, low, high, dec, suffix)})
    return rows


def nice_limit(x: float) -> float:
    """The smallest 1, 2, 2.5 or 5 times a power of ten that is at least x."""
    step = 10 ** np.floor(np.log10(x))
    return next(m * step for m in (1, 2, 2.5, 5, 10) if m * step >= x)


def chain_figure(summary: pd.DataFrame, n_games: int, n_shots: int, path: Path) -> dict:
    """Figure A: the coach's chain, one row a step, committed near help minus the reference.

    Returns what each row's dot, interval and estimate text hold, READ BACK from the drawn
    artists, in the unit drawn (the caller asserts them against the summary).
    """
    rows = chain_rows(summary)
    n_c, n_r = rows[0]["n_committed"], rows[0]["n_ref"]
    header_h, foot_h = 1.75, 1.3
    height = header_h + CHAIN_ROW_IN * len(rows) + foot_h
    fig = plt.figure(figsize=(CHAIN_WIDTH_IN, height))
    inches = fig.dpi_scale_trans
    w = CHAIN_WIDTH_IN

    def text(x, y, s, **kw):
        kw.setdefault("fontsize", CHAIN_PT)
        kw.setdefault("color", INK)
        return fig.text(x, height - y, s, transform=inches, **kw)

    text(MARGIN_IN, 0.2, "Does the help make the attack work harder for its shot?", va="top",
         weight="bold", fontsize=13.5)
    text(MARGIN_IN, 0.6, textwrap.fill(
        f"Drives where the defender nearest the ball steps in and stays ({n_c}), minus drives "
        f"where he stays home ({n_r}), in {n_games} Liga ACB games. A coach expects the help "
        f"to cost the attack in each of these five ways.", 78),
        va="top", linespacing=LINE_SPACING)
    text(MARGIN_IN, 1.3, textwrap.fill(
        "Dot: the difference. Line: 95 % interval across games. Shaded: where the coach "
        "expects the difference to fall.", 78), va="top", color=COURT, linespacing=LINE_SPACING)
    drawn = {}
    for i, r in enumerate(rows):
        top = header_h + i * CHAIN_ROW_IN
        label = textwrap.fill(f"{i + 1}. {r['link']}", 22)
        text(MARGIN_IN, top + 0.12, label, va="top", weight="bold", linespacing=1.25)
        below = top + 0.12 + (label.count("\n") + 1) * CHAIN_PT * 1.25 / 72 + 0.04
        text(MARGIN_IN, below, f"expected: {r['expect']}\n{r['n_committed']} vs {r['n_ref']} "
             + ("with a shot" if r["measure"] in ("secs", "clock") else "drives"),
             va="top", color=COURT, linespacing=1.25)
        limit = nice_limit(1.15 * max(abs(r["low"]), abs(r["high"])))
        ax = fig.add_axes([2.85 / w, 1 - (top + 0.68) / height, 2.5 / w, 0.24 / height])
        ax.set_xlim(-limit, limit)
        ax.set_ylim(-1, 1)
        ax.axvspan(*((0, limit) if r["sign"] > 0 else (-limit, 0)), color=PALE, alpha=0.55,
                   linewidth=0)
        ax.axvline(0, color=COURT, linewidth=1.0)
        (line,) = ax.plot([r["low"], r["high"]], [0, 0], color=INK, linewidth=2.2,
                          solid_capstyle="butt", gid="ci")
        (dot,) = ax.plot([r["diff"]], [0], "o", color=INK, markersize=8, gid="dot")
        ax.set_yticks([])
        ax.set_xticks([-limit, 0, limit])
        ax.set_xticklabels([f"{t:g}" for t in (-limit, 0, limit)])
        ax.tick_params(labelsize=CHAIN_PT, length=3, colors=COURT)
        ax.set_xlabel(textwrap.fill(r["unit"], 30), fontsize=CHAIN_PT, color=COURT, labelpad=2)
        for spine in ("top", "right", "left"):
            ax.spines[spine].set_visible(False)
        ax.spines["bottom"].set_color(COURT)
        shown = ax.text(0.5, 1.35, r["estimate"], transform=ax.transAxes, ha="center",
                        va="bottom", fontsize=CHAIN_PT, color=INK, gid="estimate")
        text(5.6, top + 0.12, r["words"], va="top", weight="bold")
        text(5.6, top + 0.12 + CHAIN_PT * 1.4 / 72, r["verdict"], va="top")
        text(5.6, top + 0.12 + 2 * CHAIN_PT * 1.4 / 72 + 0.04, r["when"], va="top",
             color=COURT)
        low, high = line.get_xdata()
        drawn[r["measure"]] = {"diff": float(dot.get_xdata()[0]), "low": float(low),
                               "high": float(high), "n_committed": r["n_committed"],
                               "n_ref": r["n_ref"], "estimate": shown.get_text()}
    text(MARGIN_IN, height - foot_h + 0.1, textwrap.fill(
        f"Help: the off-ball defender nearest the ball moves {NEAR_STEP_FT:g} ft or more toward "
        f"the ball handler and is not back where his man started {OUTCOME_FRAMES / FPS:g} s "
        f"later. Reference: he stays home. The first shot of the chance, counted from the "
        f"start of the drive. Expected points: the provider's shot score as a make probability "
        f"(checked on {n_shots:,} shots).", 78),
        va="top", color=COURT, linespacing=LINE_SPACING)
    fig.savefig(path, dpi=200)
    plt.close(fig)
    return drawn


def kickout_three_candidates(ev: dict, kinds: pd.DataFrame, game: int) -> list[dict]:
    """Committed near helps, in the game's drive order, whose first shot is a three after a
    kick-out: the drive ends in a kick-out and the chance's first shot from its start is a
    three taken by the man the handler passed to, after a pass from the handler to him."""
    committed = set(kinds.loc[kinds["near_committed"], "drive_id"])
    shots, passes = ev["shots"], ev["passes"]
    found = []
    for d in ev["drives"].itertuples(index=False):
        if d.id not in committed or d.endType != KICKOUT_END:
            continue
        mine = shots[(shots["chanceId"] == d.chanceId) & (shots["startFrame"] >= d.startFrame)]
        if not len(mine):
            continue
        s = mine.sort_values("startFrame").iloc[0]
        if not bool(s["three"]):
            continue
        p = passes[(passes["chanceId"] == d.chanceId) & (passes["startFrame"] >= d.startFrame)
                   & (passes["startFrame"] < s["startFrame"])
                   & (passes["passerId"] == d.ballhandlerId)
                   & (passes["receiverId"] == s["shooterId"])]
        if not len(p):
            continue
        found.append({"game": int(game), "drive_id": d.id, "start_frame": int(d.startFrame),
                      "shot_frame": int(s["startFrame"]), "shooter_id": int(s["shooterId"]),
                      "handler_id": int(d.ballhandlerId),
                      "pass_frame": int(p.sort_values("startFrame").iloc[0]["startFrame"]),
                      "closest_def_dist": float(s["closestDefDist"]),
                      "closest_def_id": int(s["closestDefId"]),
                      "made": bool(s["outcome"]), "shot_clock": float(s["shotClock"])})
    return found


def first_candidates(ds, cache: Path, n: int = 10) -> tuple[list[dict], dict]:
    """The first `n` candidates over `ds.game_ids` in order, and each candidate's game frames
    and `near_committed_table` (keyed by game) so the chosen one can be drawn."""
    from wind_scenes import near_committed_table

    from scbasket.frames import get_or_build
    from scbasket.help_kinds import drive_kinds
    from scbasket.wind import help_table

    out, context = [], {}
    for game in ds.game_ids:
        frames = get_or_build(ds, game, cache)
        ev = ds.events(game)
        table = help_table(frames, ev["drives"])
        kinds = drive_kinds(frames, ev["drives"], table)
        for c in kickout_three_candidates(ev, kinds, game):
            out.append(c)
            context[game] = (frames, near_committed_table(frames, ev["drives"], table))
            if len(out) == n:
                return out, context
    return out, context


def drive_figure(frames, near: pd.DataFrame, cand: dict, effect: pd.DataFrame,
                 path: Path) -> dict:
    """Figure B: one drive drawn top-down from the drive's start to the shot, in the drive
    frame: the help step, the man left, the kick-out pass, the shooter's nearest defender at the
    shot with the distance (read from `near_help_effect.csv`). Returns the numbers drawn."""
    from scbasket.frames import N_SIDE
    from scbasket.wind import _row_of

    row = near[near["drive_id"] == cand["drive_id"]].iloc[0]
    e = effect[effect["drive_id"] == cand["drive_id"]].iloc[0]
    r0 = _row_of(frames.frame_idx, cand["start_frame"])
    r1 = _row_of(frames.frame_idx, cand["shot_frame"])
    rp = _row_of(frames.frame_idx, cand["pass_frame"])
    if frames.frame_idx[r1] - frames.frame_idx[r0] != r1 - r0:
        raise ValueError("the drive's window is not contiguous in the frames")
    mirror = np.array([1.0, float(row["flip"])])
    xy = frames.xy[r0:r1 + 1].astype(np.float64) * mirror
    handler, left = int(row["handler_slot"]), int(row["left_slot"])
    helper = N_SIDE + int(row["helper_def_slot"])
    off_ids, def_ids = frames.off_ids[r1], frames.def_ids[r1]
    shooter = int(np.flatnonzero(off_ids == cand["shooter_id"])[0])
    shooter_def = N_SIDE + int(np.flatnonzero(def_ids == cand["closest_def_id"])[0])
    seconds = (r1 - r0) / FPS
    track_ft = float(np.linalg.norm(xy[-1, shooter] - xy[-1, shooter_def]))
    drawn = {"open_ft": float(e["open"]), "help_step_ft": float(row["helper_help_move"]),
             "seconds_to_shot": seconds, "shot_clock": cand["shot_clock"],
             "tracking_ft": track_ft, "help_s": MOVE_FRAMES / FPS}
    cast = {handler: (INK, 2.2), left: (INK, 1.6), shooter: (BLUE, 2.4),
            shooter_def: (PURPLE, 1.8), helper: (ORANGE, 3.0)}  # a slot keeps its last role
    fig_h = 9.0
    fig = plt.figure(figsize=(FIG2_WIDTH_IN, fig_h))
    inches = fig.dpi_scale_trans
    ax = fig.add_axes([0.1 / FIG2_WIDTH_IN, 0.2 / fig_h, (FIG2_WIDTH_IN - 0.2) / FIG2_WIDTH_IN,
                       0.8])
    draw_court(ax, sides=False)
    allx, ally = to_plot(xy[..., 0], xy[..., 1])
    ax.set_ylim(ax.get_ylim()[0], max(FIG1_TOP_FT, float(ally.max()) + 2.0))
    on_court = {"fontsize": TEXT_PT, "zorder": 7,
                "bbox": {"boxstyle": "round,pad=0.15", "facecolor": "white", "edgecolor": "none",
                         "alpha": 0.85}}
    for slot in range(2 * N_SIDE):
        if slot in cast:
            continue
        px, py = to_plot(xy[:, slot, 0], xy[:, slot, 1])  # the others: start and end only
        ax.scatter(px[:1], py[:1], s=55, facecolor="white", edgecolor=PALE, linewidth=1.6,
                   zorder=2)
        ax.scatter(px[-1:], py[-1:], s=55, color=PALE, zorder=2)
    for slot, (colour, width) in cast.items():
        px, py = to_plot(xy[:, slot, 0], xy[:, slot, 1])
        ax.plot(px, py, color=colour, linewidth=width, solid_capstyle="round", zorder=3)
        ax.scatter(px[:1], py[:1], s=95, facecolor="white", edgecolor=colour, linewidth=2.0,
                   zorder=4)
        ax.scatter(px[-1:], py[-1:], s=110, color=colour, zorder=4)
    # The help moment the definition uses (1.0 s): a diamond on the helper and on the handler.
    for slot in (helper, handler):
        hx_, hy_ = to_plot(*xy[MOVE_FRAMES, slot])
        ax.scatter([hx_], [hy_], marker="D", s=120, facecolor=cast[slot][0], edgecolor=INK,
                   linewidth=1.6, zorder=6)
    (x0, x1), (y0, y1) = ax.get_xlim(), ax.get_ylim()
    court_h = (FIG2_WIDTH_IN - 0.2) * (y1 - y0) / (x1 - x0)
    top = 1.3
    height = top + court_h + 1.2
    fig.set_size_inches(FIG2_WIDTH_IN, height)
    ax.set_position([0.1 / FIG2_WIDTH_IN, 1.05 / height, (FIG2_WIDTH_IN - 0.2) / FIG2_WIDTH_IN,
                     court_h / height])

    def numbered(x, y, n, s, **kw):
        """Text at (x, y) with its sequence number in a dark disc just left of its first line."""
        t = ax.text(x, y, s, color=INK, ha="left", va="center", **on_court, **kw)
        fig.canvas.draw()
        box = t.get_window_extent()
        bx, by = ax.transData.inverted().transform((box.x0, (box.y0 + box.y1) / 2))
        ax.text(bx - 1.1, by, str(n), color="white", weight="bold", ha="center", va="center",
                fontsize=TEXT_PT, zorder=8,
                bbox={"boxstyle": "circle,pad=0.25", "facecolor": INK, "edgecolor": "none"})
        return t

    # The kick-out: from the handler to the shooter, both where they are as the pass starts.
    (hx, hy), (sx, sy) = (to_plot(*xy[rp - r0, s]) for s in (handler, shooter))
    ax.annotate("", xy=(sx, sy), xytext=(hx, hy), zorder=5,
                arrowprops={"arrowstyle": "-|>", "color": INK, "linewidth": 1.4,
                            "mutation_scale": 14, "shrinkA": 4, "shrinkB": 4})
    # The shooter's nearest defender at the shot, and the distance the provider records.
    (ax_, ay_), (dx, dy) = (to_plot(*xy[-1, s]) for s in (shooter, shooter_def))
    dcol = cast[shooter_def][0]
    ax.plot([ax_, dx], [ay_, dy], color=dcol, linewidth=1.4, linestyle="--", zorder=4)
    who = "helper" if helper == shooter_def else "his nearest defender"
    numbered(ax_ - 9.8, (ay_ + dy) / 2 - 1.9, 3,
             textwrap.fill(f"shot: {who} {drawn['open_ft']:.1f} ft away", 14), weight="bold")
    numbered((hx + sx) / 2 + 1.6, (hy + sy) / 2 - 1.2, 2, "kick-out pass")
    for slot, name, n in ((helper, "helper", 1), (handler, "handler", None)):
        hx_, hy_ = to_plot(*xy[MOVE_FRAMES, slot])
        label = f"{name} at {drawn['help_s']:.1f} s"
        if n:
            numbered(hx_ + 2.6, hy_ - 0.9, n, label, weight="bold")
        else:
            ax.text(hx_ + 1.2, hy_ - 0.9, label, color=INK, ha="left", va="center", **on_court)
    ends = {s: to_plot(*xy[-1, s]) for s in cast}
    starts = {s: to_plot(*xy[0, s]) for s in cast}
    ax.text(starts[handler][0] + 1.0, starts[handler][1], "ball handler", color=INK, ha="left",
            va="center", **on_court)
    ax.text(starts[helper][0] - 1.0, starts[helper][1] - 0.6, "helper",
            color=ORANGE, weight="bold", ha="right", va="top", linespacing=1.1, **on_court)
    if shooter == left:
        ax.text(ends[left][0] + 0.8, ends[left][1] - 1.4, "the man he left,\nshoots", color=BLUE,
                weight="bold", ha="left", va="top", linespacing=1.1, **on_court)
    else:
        ax.text(starts[left][0] - 1.0, starts[left][1] + 0.8, "the man\nhe left", color=INK,
                weight="bold", ha="right", va="bottom", linespacing=1.1, **on_court)
        ax.text(starts[shooter][0], starts[shooter][1] + 1.3, "shooter", color=BLUE,
                weight="bold", ha="center", va="bottom", **on_court)
    if shooter_def != helper:
        ax.text(ends[shooter_def][0] - 0.8, ends[shooter_def][1] + 1.2, "his nearest defender",
                color=PURPLE, ha="right", va="bottom", **on_court)

    def put(y, s, **kw):
        kw.setdefault("fontsize", TEXT_PT)
        kw.setdefault("color", INK)
        fig.text(MARGIN_IN, height - y, textwrap.fill(s, WRAP_CHARS), transform=inches,
                 va="top", linespacing=LINE_SPACING, **kw)

    put(0.2, "One drive, chosen by rule: the help, the kick-out, the three", weight="bold",
        fontsize=12.5)
    put(0.55, f"1 help, 2 kick-out, 3 three. The helper steps {drawn['help_step_ft']:.1f} ft "
        f"toward the ball handler, who kicks the ball out; the three goes up {seconds:.1f} s "
        f"after the drive starts, with {cand['shot_clock']:.1f} s on the shot clock. Hollow: "
        f"start; filled: the shot; pale: the other four.")
    put(height - 0.95, f"Chosen by rule, not by look: the first committed near help, in game "
        f"order, whose first shot is a three after a kick-out. Drive {cand['drive_id']}; the "
        f"shooter's nearest defender"
        + (", the helper himself," if helper == shooter_def else "")
        + f" is {drawn['open_ft']:.1f} ft away when he shoots.",
        color=COURT)
    fig.savefig(path, dpi=200)
    plt.close(fig)
    return drawn


def check_chain(drawn: dict, summary: pd.DataFrame) -> None:
    """Refuse a chain figure whose drawn dots, intervals or n differ from the summary's `all`
    rows (the values come back off the drawn lines, not off the rows that fed them)."""
    for measure, _, scale, _, _, _, _, _, dec, suffix in CHAIN:
        r = summary[(summary["stratum"] == "all") & (summary["measure"] == measure)].iloc[0]
        text = estimate_text(r["diff"] * scale, r["ci_low"] * scale, r["ci_high"] * scale, dec,
                             suffix)
        if drawn[measure]["estimate"] != text:
            raise ValueError(f"{measure} estimate: drawn {drawn[measure]['estimate']!r}, "
                             f"summary {text!r}")
        want = {"diff": r["diff"] * scale, "low": r["ci_low"] * scale,
                "high": r["ci_high"] * scale}
        for key, value in want.items():
            if abs(drawn[measure][key] - value) > 1e-9:
                raise ValueError(f"{measure} {key}: drawn {drawn[measure][key]}, summary {value}")
        if (drawn[measure]["n_committed"], drawn[measure]["n_ref"]) != (
                int(r["n_committed"]), int(r["n_ref"])):
            raise ValueError(f"{measure}: denominators differ from the summary")


def new_figures(args) -> int:
    """The coach's chain and the one-drive figure, under new names (20.p, steps 2 and 3)."""
    from scbasket.io import Dataset

    root = Path(__file__).resolve().parents[1]
    summary = pd.read_csv(args.reports / "near_help_effect_summary.csv")
    effect = pd.read_csv(args.reports / "near_help_effect.csv")
    args.out.mkdir(parents=True, exist_ok=True)
    calibration = pd.read_csv(args.reports / "shot_quality_calibration.csv")
    n_shots = int(calibration.loc[calibration["group"].str.startswith("decile"), "n"].sum())
    drawn = chain_figure(summary, int(effect["game"].nunique()), n_shots,
                         args.out / "help_chain_links.png")
    check_chain(drawn, summary)
    print("chain figure, read back off the drawn lines (unit drawn):")
    for measure, d in drawn.items():
        print(f"  {measure:7s} {d['diff']:+.4f} ({d['low']:+.4f} to {d['high']:+.4f}) "
              f"n {d['n_committed']}/{d['n_ref']}")
    ds = Dataset(root / "data" / "raw" / "opendata-basketball")
    cands, context = first_candidates(ds, root / "data" / "interim")
    print("first ten candidates (committed near help, first shot a three after a kick-out):")
    for i, c in enumerate(cands, start=1):
        print(f"  {i:2d} {c['drive_id']} shooter {c['shooter_id']} open {c['closest_def_dist']:.2f}"
              f" ft, {(c['shot_frame'] - c['start_frame']) / FPS:.1f} s")
    chosen = cands[0]
    frames, near = context[chosen["game"]]
    d = drive_figure(frames, near, chosen, effect, args.out / "help_one_drive_kickout_three.png")
    if abs(d["open_ft"] - chosen["closest_def_dist"]) > 1e-9:
        raise ValueError("the distance drawn is not the shot event's closestDefDist")
    print(f"drive figure: {chosen['drive_id']}, {d['open_ft']:.3f} ft drawn (tracking "
          f"{d['tracking_ft']:.2f} ft), help step {d['help_step_ft']:.2f} ft, "
          f"{d['seconds_to_shot']:.2f} s, shot clock {d['shot_clock']:.2f}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports", type=Path, default=Path("reports"))
    parser.add_argument("--out", type=Path, default=Path("reports/figures"))
    parser.add_argument("--new", action="store_true",
                        help="only the coach's chain and the one-drive figure of 20.p")
    args = parser.parse_args()
    if args.new:
        return new_figures(args)
    for name, script in (("help_table.csv", "help_wind"), ("help_vectors.csv", "help_wind"),
                         ("help_base_rate.csv", "help_wind"), ("help_field.csv", "help_wind"),
                         ("second_help_contrast.csv", "second_help"),
                         ("help_kinds_summary.csv", "help_kinds"),
                         ("near_committed_drives.csv", "help_kinds"),
                         ("near_committed_pairs.csv", "help_kinds"),
                         ("near_rotator.csv", "near_robustness"),
                         ("near_pass.csv", "near_robustness"),
                         ("wind_scenes.json", "wind_scenes")):
        if not (args.reports / name).exists():
            print(f"no {args.reports / name}; run scripts/{script}.py first", file=sys.stderr)
            return 1
    table = pd.read_csv(args.reports / "help_table.csv")
    vectors = pd.read_csv(args.reports / "help_vectors.csv")
    rates = pd.read_csv(args.reports / "help_base_rate.csv")
    field = pd.read_csv(args.reports / "help_field.csv")
    pooled = pd.read_csv(args.reports / "second_help_contrast.csv")
    kinds = pd.read_csv(args.reports / "help_kinds_summary.csv")
    near_drives = pd.read_csv(args.reports / "near_committed_drives.csv")
    scenes = json.loads((args.reports / "wind_scenes.json").read_text(encoding="utf-8"))
    pairs = pd.read_csv(args.reports / "near_committed_pairs.csv")
    numbers = headline(table)
    print("numbers printed on the figures (from help_table.csv):")
    for key, value in numbers.items():
        print(f"  {key:18s} {value:.3f}" if isinstance(value, float) else f"  {key:18s} {value}")
    print(f"vectors in the field: {len(vectors)}; helper threshold {HELP_FT} ft in {HORIZON_S} s")

    args.out.mkdir(parents=True, exist_ok=True)
    figure_1(scenes, pairs, args.out / "wind_figure_1_one_drive.png")
    figure_2(near_drives, kinds, pooled, pd.read_csv(args.reports / "near_rotator.csv"),
             pd.read_csv(args.reports / "near_pass.csv"),
             args.out / "wind_figure_2_who_covers.png")
    wind_map(table, vectors, field, rates, numbers, args.out / "wind_map_league.png")
    print(f"wrote {args.out / 'wind_figure_1_one_drive.png'}, "
          f"{args.out / 'wind_figure_2_who_covers.png'} and {args.out / 'wind_map_league.png'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
