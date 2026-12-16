"""The two README figures of the second-help entry, on rounds 3 and 4.

Usage: uv run --extra figures python scripts/second_help_figures.py [--out DIR]

  1. second_help_bars.png: what happens to the man the helper left, by type of help, in round 3
     (the discovery) and round 4 (the replication). Every count is read from
     reports/label_round3_scores.csv and label_round4_scores.csv (`outcomes`).
  2. second_help_one_drive.png: the position measure. Left, one round-4 drive chosen by a rule
     (`pick_drive`), with the two distances of `label_round3.cover_gap` drawn at the clip's
     end. Right, that gap for every scored drive of both rounds against his label (`gaps`),
     with each round's AUC read from its scores CSV.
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
from label_round3 import _dist, cover_gap, nearest_other  # noqa: E402
from label_round4 import helped_rows  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

REPORTS = ROOT / "reports"
GREEN, PALE, BLUE, ORANGE = "#009e73", "#d4d4d4", "#0072b2", "#d55e00"
DPI = 200
RULE = ("the first round-4 drive in label order typed \"last\", not doubtful, whose second "
        "helper is the driver's own defender")
#: The four exclusive outcomes for the man left, in bar order: key, colour, legend.
OUTCOMES = (
    ("beaten", ORANGE, "the beaten defender takes him"),
    ("third", PURPLE, "a third defender rotates"),
    ("back", BLUE, "the helper goes back himself"),
    ("nobody", PALE, "nobody, and the helper does not go back"),
)
ROUNDS = (
    (3, "Round 3, the discovery: 38 drives where I had named the helper"),
    (4, "Round 4, the replication: 60 drives I had never seen"),
)


def read(name: str) -> dict:
    return json.loads((REPORTS / name).read_text(encoding="utf-8"))


def outcomes(scores: pd.DataFrame, third: str) -> dict[str, dict[str, float]]:
    """Per type of help ("last", "corta"): n, the four exclusive outcomes and the primary's p,
    read from one scores CSV; `third` is that CSV's name for the third-defender row."""
    rows = scores[scores["sample"] == "with_doubtful"].set_index("test")
    prim, back = rows.loc["second_after_last_vs_corta"], rows.loc["back_after_corta_vs_last"]
    beaten, nobody = (rows.loc["after_score_beaten_defender"],
                      rows.loc["after_score_nobody_and_not_back"])
    both, thirds = rows.loc["after_score_second_and_back"], rows.loc[third]
    out = {
        "last": {"n": int(prim.n1), "second": int(prim.k1), "beaten": int(beaten.k1),
                 "third": int(thirds.k1), "back": int(back.k2), "nobody": int(nobody.k1)},
        "corta": {"n": int(prim.n2), "second": int(prim.k2), "beaten": int(beaten.k2),
                  "third": int(thirds.k2), "back": int(back.k1), "nobody": int(nobody.k2)},
    }
    assert int(both.k1) == int(both.k2) == 0, "second help and going back overlap"
    for v in out.values():
        assert v["beaten"] + v["third"] == v["second"], v
        assert v["second"] + v["back"] + v["nobody"] == v["n"], v
    out["p"] = float(prim.p)
    return out


def round_outcomes(n: int) -> dict:
    scores = pd.read_csv(REPORTS / f"label_round{n}_scores.csv")
    return outcomes(scores, "after_score_third_defender" if n == 3 else "third_defender")


def round_rows(n: int) -> tuple[list[dict], dict[str, dict]]:
    """The scored drives of round `n` in `label_round4.helped_rows`' format, and its page drives."""
    key, labels = read(f"label_sample{n}_key.json"), read(f"label_coach{n}.json")["labels"]
    drives = {d["id"]: d for d in read(f"label_sample{n}.json")["drives"]}
    if n == 4:
        return helped_rows(key, labels), drives
    rows = []
    for d in key["drives"]:
        lab = labels[d["id"]]
        second = None if lab["second"] == "none" else int(lab["second"])
        rows.append({"id": d["id"], "type": lab["type"], "helper": d["helper_index"],
                     "second": second, "has_second": second is not None,
                     "doubtful": bool(lab["doubtful"]), "hdef": d["handler_def_index"],
                     "left": d["man_left_index"]})
    return rows, drives


def gaps(n: int) -> list[tuple[str, bool, float]]:
    """(id, he marked a second help, cover gap in ft) for round `n`'s drives with a man left."""
    rows, drives = round_rows(n)
    return [(r["id"], r["has_second"], cover_gap(drives[r["id"]], r["helper"], r["left"]))
            for r in rows if r["left"] is not None]


def pick_drive(rows: list[dict]) -> dict:
    """See RULE."""
    for r in sorted(rows, key=lambda r: r["id"]):
        if r["type"] == "last" and not r["doubtful"] and r["second"] == r["hdef"]:
            return r
    raise ValueError("no drive satisfies the rule")


def figure_bars(path: Path) -> None:
    fig, axes = plt.subplots(2, 1, figsize=(8, 6.3), sharex=True)
    names = {"last": "after the last man's help", "corta": "after a short help"}
    for ax, (n, title) in zip(axes, ROUNDS, strict=True):
        res = round_outcomes(n)
        for y, kind in enumerate(("last", "corta")):
            v, x = res[kind], 0.0
            for key, colour, _ in OUTCOMES:
                w = v[key] / v["n"]
                ax.barh(y, w, left=x, height=0.5, color=colour, edgecolor="white", linewidth=1.5)
                if v[key]:
                    ax.text(x + w / 2, y, str(v[key]), ha="center", va="center", fontsize=12,
                            fontweight="bold", color=INK if key == "nobody" else "white")
                x += w
            ax.text(0.0, y - 0.31, f"{names[kind]}: {v['n']} drives", va="bottom", fontsize=11,
                    color=INK)
            ax.text(1.02, y, f"somebody helps\nin {v['second']} of {v['n']}", va="center",
                    fontsize=11, color=INK, linespacing=1.15)
        p = f"{res['p']:.4f}" if res["p"] < 0.001 else f"{res['p']:.3f}"
        ax.set_title(f"{title}  (Fisher p {p})", loc="left", fontsize=11.5, fontweight="bold",
                     color=INK, pad=14)
        ax.set_ylim(1.45, -0.6)
        ax.set_yticks([])
        ax.set_xlim(0, 1.3)
        ax.set_xticks([0, 0.25, 0.5, 0.75, 1.0], ["0 %", "25 %", "50 %", "75 %", "100 %"])
        ax.tick_params(labelsize=10, colors=INK)
        for s in ("top", "right", "left"):
            ax.spines[s].set_visible(False)
        ax.spines["bottom"].set_bounds(0, 1)
    fig.suptitle("After the last man's help somebody takes his man, most often\n"
                 "the beaten defender; after a short help the helper goes back", x=0.02,
                 ha="left", fontsize=13.5, fontweight="bold", color=INK)
    fig.legend(handles=[Patch(color=c, label=text) for _, c, text in OUTCOMES], loc="lower left",
               bbox_to_anchor=(0.02, 0.09), ncol=2, frameon=False, fontsize=10.5,
               handlelength=1.2, columnspacing=1.6)
    fig.text(0.02, 0.012, "What happens to the man the helper left: one coach's labels on "
             "SkillCorner's open Liga ACB tracking;\nexpectation and test in git before each "
             "round's labels. In round 3 \"goes back\" was marked only from halfway:\nits grey "
             "short-help segment is a ceiling.", fontsize=8.5, color=COURT, va="bottom")
    fig.tight_layout(rect=(0, 0.19, 1, 0.92), h_pad=2.0)
    fig.savefig(path, dpi=DPI)
    plt.close(fig)


def draw_drive(ax, drive: dict, row: dict, handler: int) -> tuple[float, float]:
    """One drive, basket on top as in the viewer, zoomed on where the four players that matter
    end, with `cover_gap`'s two distances drawn there; returns the two distances (ft)."""
    xy = np.array(drive["players_xy"], float)[drive["drive_start_index"]:]
    helper, left, second = row["helper"], row["left"], row["second"]
    assert nearest_other(drive, helper, left) == second, "the nearest other is not his second"
    roles = {handler: (INK, "the driver"), helper: (PURPLE, "the last man, who stepped out"),
             left: (GREEN, "his man, left"), second: (ORANGE, "the beaten defender takes him")}
    draw_court(ax, sides=False)
    for s in range(10):
        px, py = to_plot(xy[:, s, 0], xy[:, s, 1])
        col, lw, z = (roles[s][0], 2.4, 5) if s in roles else (PALE, 1.2, 2)
        ax.plot(px, py, color=col, linewidth=lw, solid_capstyle="round", zorder=z)
        ax.scatter(px[0], py[0], s=36, facecolor="white", edgecolor=col, linewidth=1.5,
                   zorder=z + 1)
        ax.scatter(px[-1], py[-1], s=110 if s in roles else 40, color=col, zorder=z + 2)
    end = {s: np.array(to_plot(*xy[-1, s])) for s in roles}
    for s, style in ((helper, (0, (4, 3))), (second, "solid")):
        ax.plot(*zip(end[s], end[left], strict=True), color=roles[s][0], linewidth=1.6,
                linestyle=style, zorder=4)
    pts = np.array(list(end.values()))
    centre, half = (pts.max(0) + pts.min(0)) / 2, float((pts.max(0) - pts.min(0)).max()) / 2 + 7
    low = max(centre[1] - half, -7.0)  # no more than a step behind the baseline
    ax.set_xlim(centre[0] + half, centre[0] - half)  # x and y flipped: the basket on top
    ax.set_ylim(low + 2 * half, low)
    ax.axis("off")
    for k, (col, text) in enumerate(roles.values()):  # a colour key: names never overlap
        ax.figure.text(0.02 + 0.15 * (k % 2), 0.725 - 0.04 * (k // 2), f"\u25cf {text}", color=col,
                       fontsize=10.5, fontweight="bold", ha="left", va="center")
    last = drive["players_xy"][-1]
    return _dist(last[helper], last[left]), _dist(last[second], last[left])


def draw_gaps(ax, picked: str) -> None:
    """The cover gap of every scored drive against his label, round 4 filled and round 3 hollow."""
    aucs = {n: pd.read_csv(REPORTS / f"label_round{n}_scores.csv").set_index("test").loc[
        "cover_gap_auc" if n == 4 else "after_score_cover_gap_auc"] for n in (3, 4)}
    lanes = {(4, True): 0.0, (4, False): 1.0, (3, True): 2.7, (3, False): 3.7}
    for (n, marked), y0 in lanes.items():
        pts = sorted(g for _, m, g in gaps(n) if m == marked)
        colour = ORANGE if marked else COURT
        ys = [y0 + 0.16 * ((k % 3) - 1) for k in range(len(pts))]
        ax.scatter(pts, ys, s=44, facecolor=colour if n == 4 else "white", edgecolor=colour,
                   linewidth=1.4, zorder=3)
        ax.text(-0.03, y0, f"{'I marked a second help' if marked else 'I marked nobody'}\n"
                f"{len(pts)} drives", transform=ax.get_yaxis_transform(), ha="right",
                va="center", fontsize=10, color=colour, fontweight="bold", linespacing=1.15)
    gap = next(g for i, _, g in gaps(4) if i == picked)
    ax.scatter([gap], [0.0], s=170, facecolor="none", edgecolor=INK, linewidth=1.4, zorder=4)
    ax.annotate("the drive on the left", (gap, 0.0), xytext=(gap - 3.5, 0.52), fontsize=9.5,
                color=INK, ha="right", va="center",
                arrowprops={"arrowstyle": "-", "color": INK, "linewidth": 0.8})
    for n, y in ((4, -0.85), (3, 1.85)):
        how = "fixed before the labels" if n == 4 else "found after its score"
        ax.text(-0.62, y, f"Round {n}: AUC {float(aucs[n].k1):.2f}", fontsize=11.5,
                fontweight="bold", color=INK, ha="left", va="center",
                transform=ax.get_yaxis_transform())
        ax.text(-0.62, y + 0.36, how, fontsize=9.5, color=COURT, ha="left", va="center",
                transform=ax.get_yaxis_transform())
    ax.axvline(0, color=INK, linewidth=1.0, zorder=1)
    ax.text(-0.8, 4.75, "the helper\nis the nearest", ha="right", va="center", fontsize=9.5,
            color=COURT)
    ax.text(0.8, 4.75, "another defender\nis nearer", ha="left", va="center", fontsize=9.5,
            color=COURT)
    ax.set_xlim(-24, 24)
    ax.set_ylim(5.3, -1.4)
    ax.set_yticks([])
    ax.set_xlabel("ft the helper is farther from the man\nleft than the nearest other "
                  "defender,\nwhere the clip ends", fontsize=10, color=INK)
    ax.tick_params(labelsize=10, colors=INK)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)


def figure_measure(path: Path) -> str:
    rows, drives = round_rows(4)
    row = pick_drive(rows)
    key = {d["id"]: d for d in read("label_sample4_key.json")["drives"]}[row["id"]]
    fig = plt.figure(figsize=(10, 5.7))
    ax = fig.add_axes((0.02, 0.10, 0.40, 0.56))
    far, near = draw_drive(ax, drives[row["id"]], row, key["handler_index"])
    fig.text(0.02, 0.80, f"Drive {row['id']}, where the clip ends: the helper is {far:.1f} ft "
             f"from his man,\nthe beaten defender {near:.1f} ft. The gap is {far - near:+.1f} ft.",
             fontsize=10.5, color=INK, ha="left", va="center")
    draw_gaps(fig.add_axes((0.68, 0.22, 0.28, 0.58)), row["id"])
    fig.suptitle("Tracking sees it: where I marked a second help, another defender is nearer\n"
                 "the man left than the helper", x=0.02, y=0.975, ha="left", fontsize=14,
                 fontweight="bold", color=INK)
    fig.text(0.02, 0.012, f"Left: {RULE}; hollow: the drive's start,\nfilled: the clip's end; "
             "grey: the other six players. Right: every drive with a named helper and a man "
             "left, round 4 filled and round 3 hollow.\nPositions from SkillCorner's open Liga "
             "ACB tracking.", fontsize=8.5, color=COURT, va="bottom")
    fig.savefig(path, dpi=DPI)
    plt.close(fig)
    return row["id"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=REPORTS / "figures")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    figure_bars(args.out / "second_help_bars.png")
    print("selected drive", figure_measure(args.out / "second_help_one_drive.png"))


if __name__ == "__main__":
    main()
