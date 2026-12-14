"""The two README figures of the second-helper entry.

Usage: uv run --extra figures python scripts/second_help_figures.py [--out DIR]

  1. second_help_bars.png: the coach's two contrasts, read from reports/label_round3_scores.csv
     (sample "with_doubtful"), each share with its 95 % Wilson interval.
  2. second_help_one_drive.png: one drive in plan view, chosen by a rule (see `pick_drive`).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from help_figures import COURT, INK, PURPLE, draw_court, to_plot  # noqa: E402
from label_agreement import wilson  # noqa: E402

REPORTS = ROOT / "reports"
GREEN, PALE, BLUE, ORANGE = "#009e73", "#d4d4d4", "#0072b2", "#d55e00"
LAST_COL, CORTA_COL = PURPLE, BLUE
DPI = 200
RULE = ("the first drive in label-id order typed \"last\", not doubtful, whose second helper "
        "is the driver's own defender")


def bar_groups(scores: pd.DataFrame) -> list[tuple[str, list[tuple[str, int, int, str]]]]:
    """Two groups of (bar label, k, n, colour), every count read from the scores CSV."""
    rows = scores[scores["sample"] == "with_doubtful"].set_index("test")
    a = rows.loc["second_after_last_vs_corta"]
    b = rows.loc["back_after_corta_vs_last"]
    last, corta = "after the last man's help", "after a short help"
    return [
        ("Somebody helps the helper",
         [(last, int(a.k1), int(a.n1), LAST_COL), (corta, int(a.k2), int(a.n2), CORTA_COL)]),
        ("The helper goes back to his man",
         [(corta, int(b.k1), int(b.n1), CORTA_COL), (last, int(b.k2), int(b.n2), LAST_COL)]),
    ]


def pick_drive(labels: dict, key: dict) -> str:
    """See RULE."""
    for i in sorted(labels):
        lab = labels[i]
        if (lab["type"] == "last" and not lab["doubtful"]
                and lab["second"] == key[i]["handler_def_index"]):
            return i
    raise ValueError("no drive satisfies the rule")


def figure_bars(scores: pd.DataFrame, path: Path) -> None:
    groups = bar_groups(scores)
    fig, axes = plt.subplots(2, 1, figsize=(8, 5.2), sharex=True)
    for ax, (title, bars) in zip(axes, groups, strict=True):
        for y, (name, k, n, colour) in enumerate(bars):
            lo, hi = wilson(k, n)
            ax.barh(y, k / n, height=0.55, color=colour)
            ax.plot([lo, hi], [y, y], color=INK, linewidth=1.6, solid_capstyle="butt")
            ax.plot([lo, lo], [y - 0.12, y + 0.12], color=INK, linewidth=1.6)
            ax.plot([hi, hi], [y - 0.12, y + 0.12], color=INK, linewidth=1.6)
            ax.text(hi + 0.02, y, f"{k} of {n}", va="center", fontsize=12, color=INK)
            ax.text(0.01, y - 0.42, name, va="bottom", fontsize=11, color=INK)
        ax.set_title(title, loc="left", fontsize=13, fontweight="bold", color=INK, pad=6)
        ax.set_ylim(1.5, -0.7)
        ax.set_yticks([])
        ax.set_xlim(0, 1.18)
        ax.set_xticks([0, 0.25, 0.5, 0.75, 1.0], ["0 %", "25 %", "50 %", "75 %", "100 %"])
        ax.tick_params(labelsize=11, colors=INK)
        for s in ("top", "right", "left"):
            ax.spines[s].set_visible(False)
    fig.suptitle("After the last man's help somebody rotates;\nafter a short help the helper "
                 "goes back", x=0.02, ha="left", fontsize=15, fontweight="bold", color=INK)
    fig.text(0.02, 0.015, "Bars: share of drives; line: 95 % Wilson interval.  One coach's "
             "labels on 38 drives (SkillCorner tracking, Liga ACB);\nhis expectation was fixed "
             "in git before he labelled.", fontsize=9, color=COURT, va="bottom")
    fig.tight_layout(rect=(0, 0.07, 1, 0.93))
    fig.savefig(path, dpi=DPI)
    plt.close(fig)


def figure_drive(page: dict, key: dict, did: str, path: Path) -> None:
    d = next(x for x in page["drives"] if x["id"] == did)
    xy = np.array(d["players_xy"], float)[d["drive_start_index"]:]
    handler, helper = key["handler_index"], key["helper_index"]
    left, second = key["man_left_index"], key["handler_def_index"]
    roles = {handler: INK, helper: PURPLE, left: GREEN, second: ORANGE}
    fig = plt.figure(figsize=(8, 7.2))
    ax = fig.add_axes((0.02, 0.13, 0.96, 0.74))
    draw_court(ax, sides=False)
    px_all, py_all = to_plot(xy[..., 0], xy[..., 1])
    ax.set_ylim(ax.get_ylim()[0], max(27.0, float(py_all.max()) + 2.0))
    for s in range(10):
        px, py = to_plot(xy[:, s, 0], xy[:, s, 1])
        if s in (handler, helper, left, second):
            col = roles[s]
            lw, z = (2.8 if s in (helper, second, handler) else 2.0), 5
        else:
            col, lw, z = PALE, 1.2, 2
        ax.plot(px, py, color=col, linewidth=lw, solid_capstyle="round", zorder=z)
        ax.scatter(px[0], py[0], s=45, facecolor="white", edgecolor=col, linewidth=1.6,
                   zorder=z + 1)
        ax.scatter(px[-1], py[-1], s=55, color=col, zorder=z + 1)
    pos = {s: (to_plot(*xy[0, s]), to_plot(*xy[-1, s])) for s in (handler, helper, left, second)}
    box = {"boxstyle": "round,pad=0.2", "facecolor": "white", "edgecolor": "none", "alpha": 0.88}

    def label(s, text, dx, dy, at, colour, ha="center"):
        x, y = pos[s][at]
        ax.text(x + dx, y + dy, text, color=colour, fontsize=12, fontweight="bold", ha=ha,
                va="center", zorder=9, bbox=box)

    label(handler, "the driver", 0.8, 2.0, 0, INK, ha="left")
    label(helper, "the last man steps\ninto the drive", -1.6, 0.3, 0, PURPLE, ha="right")
    label(left, "his man, left", 1.2, 0.2, 1, GREEN, ha="left")
    label(second, "the driver's own defender\ntakes him", -8, -3.3, 1, ORANGE)
    fig.suptitle("After the last man's help, the beaten defender\ntakes the man left", x=0.02,
                 y=0.985, ha="left", fontsize=15, fontweight="bold", color=INK)
    fig.text(0.02, 0.015, f"Drive {did}: {RULE}.\nHollow: start of the drive; filled: end. "
             "Light grey: the other six players. Positions from SkillCorner tracking;\n"
             "paths from the drive's start to 2 s after the first pass or the shot.", fontsize=9,
             color=COURT, va="bottom")
    fig.savefig(path, dpi=DPI)
    plt.close(fig)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=REPORTS / "figures")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    scores = pd.read_csv(REPORTS / "label_round3_scores.csv")
    labels = json.loads((REPORTS / "label_coach3.json").read_text("utf-8"))["labels"]
    page = json.loads((REPORTS / "label_sample3.json").read_text("utf-8"))
    key = {x["id"]: x for x in json.loads(
        (REPORTS / "label_sample3_key.json").read_text("utf-8"))["drives"]}
    did = pick_drive(labels, key)
    assert did == "L17", did
    figure_bars(scores, args.out / "second_help_bars.png")
    figure_drive(page, key[did], did, args.out / "second_help_one_drive.png")
    print("selected drive", did)


if __name__ == "__main__":
    main()
