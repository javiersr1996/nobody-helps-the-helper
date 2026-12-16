# ruff: noqa: E501  (figure layout calls keep their lines long)
"""The two README figures of the second-help entry, on rounds 3 and 4, in the look of its video.

Usage: uv run --extra figures python scripts/second_help_figures.py [--out DIR]

  1. second_help_bars.png: what happens to the man the helper left, by type of help. Round 4
     (the replication) leads, with its two counts as numerals; round 3 (the discovery) sits
     smaller under it. Every count is read from reports/label_round3_scores.csv and
     label_round4_scores.csv (`outcomes`).
  2. second_help_one_drive.png: the position measure. Left, one round-4 drive chosen by a rule
     (`pick_drive`), with the two distances of `label_round3.cover_gap` drawn where its clip
     ends. Right, that gap for every scored drive of both rounds against his label (`gaps`),
     with each round's AUC read from its scores CSV.

The look: a dark card with its own ground (it reads on GitHub's light and dark pages), green for
whoever takes the man left, orange for the helper, Chakra Petch (OFL) for titles and numerals and
Roboto (Apache 2.0) for text. The faces are fetched once into build/fonts (never committed) from
pinned commits and checked by sha256, as the football entry's video does; offline, the figures
fall back to matplotlib's own face and say so.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from help_figures import draw_court, to_plot  # noqa: E402
from label_round3 import _dist, cover_gap, nearest_other  # noqa: E402
from label_round4 import helped_rows  # noqa: E402
from matplotlib.font_manager import FontProperties  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

from scbasket.court import FIBA, HOOP_X  # noqa: E402

REPORTS = ROOT / "reports"
BG, FLOOR, PAINT = "#0B0F0D", "#0F1913", "#17251C"
TEXT, MUTED, FAINT, AXES = "#DDE5DF", "#AAB7AF", "#7D8C83", "#5F6E65"
GREEN, GREEN_2, ORANGE, GREY = "#32FE6B", "#1E9A45", "#FF8A3D", "#333E38"
DPI = 200
RULE = ("the first round-4 drive in label order typed \"last\", not doubtful, whose second "
        "helper is the driver's own defender")
#: The four exclusive outcomes for the man left, in bar order: key, colour, its number's colour, legend.
OUTCOMES = (
    ("beaten", GREEN, BG, "the beaten defender takes him"),
    ("third", GREEN_2, BG, "a third defender rotates"),
    ("back", ORANGE, BG, "the helper goes back himself"),
    ("nobody", GREY, TEXT, "nobody does"),
)
KINDS = (("last", "after the last man's help", GREEN), ("corta", "after a short help", ORANGE))
GOOGLE_FONTS = "https://raw.githubusercontent.com/google/fonts/e7db6ca603fd4862010383ff17ffd6cc4ffac1c0"
ROBOTO = "https://raw.githubusercontent.com/googlefonts/roboto/38062f4b4a0be4346d07a928408da21602545e9e"
FONTS = {  # face: (url, sha256), the football entry's pins
    "head": (f"{GOOGLE_FONTS}/ofl/chakrapetch/ChakraPetch-Bold.ttf",
             "65fbf76d95651697275e19db4d717c0e95a789ddd3476478b05292104db278a0"),
    "label": (f"{GOOGLE_FONTS}/ofl/chakrapetch/ChakraPetch-Regular.ttf",
              "98fcd638baa5c81ff0316b7538ce330ee3b23b1302726de3526d5933a8ecf986"),
    "body": (f"{ROBOTO}/src/hinted/Roboto-Regular.ttf",
             "56a45233d29f11b4dfb86d248e921939d115778f87325e7ae8cc108383d6664d"),
}


def faces(build: Path = ROOT / "build" / "fonts") -> dict[str, FontProperties]:
    """The three faces of FONTS, downloaded once and checked by sha256; a face that cannot be
    had falls back to matplotlib's own, with a warning."""
    out = {}
    for name, (url, digest) in FONTS.items():
        path = build / url.rsplit("/", 1)[1]
        try:
            if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                with urllib.request.urlopen(url, timeout=30) as response:
                    data = response.read()
                if hashlib.sha256(data).hexdigest() != digest:
                    raise ValueError("does not match its sha256 in FONTS")
                build.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            out[name] = FontProperties(fname=str(path))
        except (OSError, ValueError) as e:
            print(f"warning: {path.name} not available ({e}); the figures use matplotlib's own face")
            out[name] = FontProperties(family="DejaVu Sans", weight="bold" if name == "head" else "normal")
    return out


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


def _text(where, x: float, y: float, s: str, face: FontProperties, size: float, colour: str, **kw):
    fp = face.copy()
    fp.set_size(size)
    return where.text(x, y, s, fontproperties=fp, color=colour, **kw)


def _eyebrow(fig, f: dict, words: str, title: str, y: float, size: float) -> None:
    """The video's accent: a short green bar over green capitals, then the title."""
    fig.add_artist(plt.Line2D([0.04, 0.085], [y + 0.035, y + 0.035], color=GREEN, linewidth=3))
    _text(fig, 0.04, y, words.upper(), f["head"], 11, GREEN, va="center")
    _text(fig, 0.04, y - 0.035, title, f["head"], size, TEXT, va="top", linespacing=1.12)


def _bar(ax, f: dict, v: dict, y: float, h: float, size: float) -> None:
    x = 40.0
    for key, colour, ink, _ in OUTCOMES:
        w = 56.0 * v[key] / v["n"]
        if not v[key]:
            continue
        ax.add_patch(Rectangle((x, y - h / 2), w, h, facecolor=colour, edgecolor=BG, linewidth=2))
        _text(ax, x + w / 2, y, str(v[key]), f["head"], size, ink, ha="center", va="center_baseline")
        x += w


def figure_bars(path: Path) -> None:
    f, r3, r4 = faces(), round_outcomes(3), round_outcomes(4)
    fig = plt.figure(figsize=(8, 6.6), facecolor=BG)
    ax = fig.add_axes((0, 0, 1, 1), facecolor=BG)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")
    _eyebrow(fig, f, "Who takes the man the helper left?", "After the last man's help somebody does;\n"
             "after a short help the helper goes back", 0.925, 18)
    _text(ax, 4, 73.5, f"Round 4: 60 drives never seen. Fisher p {r4['p']:.3f}, fixed before the labels.",
          f["body"], 11, MUTED, va="center")
    _text(ax, 4, 68.5, "somebody takes him in", f["label"], 10.5, FAINT, va="center")
    _text(ax, 40, 68.5, "what happens to the man left", f["label"], 10.5, FAINT, va="center")
    for (kind, name, colour), y in zip(KINDS, (59, 42), strict=True):
        v = r4[kind]
        _text(ax, 4, y + 0.5, f"{v['second']} of {v['n']}", f["head"], 44, colour, va="center_baseline")
        _text(ax, 4, y - 7.5, name, f["label"], 12, TEXT, va="center")
        _bar(ax, f, v, y, 9.5, 17)
    ax.plot([4, 96], [31, 31], color=AXES, linewidth=0.8, alpha=0.6)
    p3 = f"{r3['p']:.4f}" if r3["p"] < 0.001 else f"{r3['p']:.3f}"
    _text(ax, 4, 27, f"Round 3: 38 drives seen before. Fisher p {p3}.", f["body"], 11, MUTED, va="center")
    for (kind, name, colour), y in zip(KINDS, (21, 14.5), strict=True):
        v = r3[kind]
        _text(ax, 4, y, f"{v['second']} of {v['n']}", f["head"], 17, colour, va="center_baseline")
        _text(ax, 19.5, y, name, f["label"], 9.5, MUTED, va="center")
        _bar(ax, f, v, y, 4.6, 10.5)
    for k, (_, colour, _, words) in enumerate(OUTCOMES):
        x, y = 4 + 48 * (k % 2), 7 - 4 * (k // 2)
        ax.add_patch(Rectangle((x, y - 1.1), 2.6, 2.2, facecolor=colour, edgecolor="none"))
        _text(ax, x + 3.8, y, words, f["body"], 10.5, TEXT, va="center")
    fig.savefig(path, dpi=DPI, facecolor=BG)
    plt.close(fig)


def draw_drive(ax, f: dict, drive: dict, row: dict, handler: int) -> tuple[float, float]:
    """One drive on a dark court, basket on top as in the viewer, zoomed on where the four players
    that matter end, with `cover_gap`'s two distances drawn there; returns them (ft)."""
    xy = np.array(drive["players_xy"], float)[drive["drive_start_index"]:]
    helper, left, second = row["helper"], row["left"], row["second"]
    assert nearest_other(drive, helper, left) == second, "the nearest other is not his second"
    roles = {handler: TEXT, helper: ORANGE, left: GREEN, second: GREEN}
    baseline = -(FIBA.half_length_ft + HOOP_X)
    ax.set_facecolor(FLOOR)
    ax.add_patch(Rectangle((-FIBA.paint_half_width_ft, baseline), 2 * FIBA.paint_half_width_ft,
                           FIBA.paint_length_ft, facecolor=PAINT, edgecolor="none", zorder=0))
    draw_court(ax, sides=False)
    for line in ax.lines:
        line.set_color(AXES)
    for s in range(10):
        px, py = to_plot(xy[:, s, 0], xy[:, s, 1])
        if s not in roles:
            ax.plot(px, py, color=FAINT, linewidth=1.0, alpha=0.6, solid_capstyle="round", zorder=2)
            ax.scatter(px[-1], py[-1], s=46, facecolor=FLOOR if s < 5 else MUTED, edgecolor=MUTED,
                       linewidth=1.3, zorder=3)
            continue
        col = roles[s]
        ax.plot(px, py, color=col, linewidth=8, alpha=0.16, solid_capstyle="round", zorder=4)
        ax.plot(px, py, color=col, linewidth=2.4, solid_capstyle="round", zorder=5)
        ax.scatter(px[0], py[0], s=30, facecolor=FLOOR, edgecolor=col, linewidth=1.4, zorder=6)
        hollow = s < 5  # attackers are rings, defenders discs, as in the viewer
        ax.scatter(px[-1], py[-1], s=330, color=col, alpha=0.18, zorder=6)
        ax.scatter(px[-1], py[-1], s=150, facecolor=FLOOR if hollow else col, edgecolor=col,
                   linewidth=2.6, zorder=8)
    end = {s: np.array(to_plot(*xy[-1, s])) for s in roles}
    last = drive["players_xy"][-1]
    dists = {s: _dist(last[s], last[left]) for s in (helper, second)}
    for s, style, up in ((helper, (0, (4, 3)), 30), (second, "solid", -30)):
        ax.plot(*zip(end[s], end[left], strict=True), color=roles[s], linewidth=1.8, linestyle=style,
                zorder=7)
        fp = f["head"].copy()
        fp.set_size(13)
        ax.annotate(f"{dists[s]:.1f} ft", (end[s] + end[left]) / 2, xytext=(0, up),
                    textcoords="offset points", fontproperties=fp, color=roles[s], ha="center",
                    va="center", zorder=9,
                    bbox={"boxstyle": "round,pad=0.15", "facecolor": FLOOR, "edgecolor": "none", "alpha": 0.85})
    pts = np.array(list(end.values()))
    centre, half = (pts.max(0) + pts.min(0)) / 2, float((pts.max(0) - pts.min(0)).max()) / 2 + 7
    low = max(centre[1] - half, -7.0)  # no more than a step behind the baseline
    ax.set_xlim(centre[0] + half, centre[0] - half)  # x and y flipped: the basket on top
    ax.set_ylim(low + 2 * half, low)
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_color(AXES)
        s.set_linewidth(0.8)
    return dists[helper], dists[second]


def draw_gaps(ax, f: dict, picked: str) -> None:
    """The cover gap of every scored drive against his label, round 4 filled and round 3 hollow."""
    lanes = {(4, True): 0.0, (4, False): 1.0, (3, True): 2.9, (3, False): 3.9}
    for (n, marked), y0 in lanes.items():
        pts = sorted(g for _, m, g in gaps(n) if m == marked)
        colour = GREEN if marked else MUTED
        ys = [y0 + 0.17 * ((k % 3) - 1) for k in range(len(pts))]
        ax.scatter(pts, ys, s=58 if n == 4 else 40, facecolor=colour if n == 4 else BG, edgecolor=colour,
                   linewidth=1.5, zorder=3)
        _text(ax, -0.04, y0, f"{'a second help' if marked else 'nobody'}  {len(pts)}", f["label"],
              11.5 if n == 4 else 10.5, colour, transform=ax.get_yaxis_transform(), ha="right", va="center")
    gap = next(g for i, _, g in gaps(4) if i == picked)
    ax.scatter([gap], [0.0], s=210, facecolor="none", edgecolor=TEXT, linewidth=1.5, zorder=4)
    fp = f["label"].copy()
    fp.set_size(10.5)
    ax.annotate("the drive on the left", (gap, 0.0), xytext=(gap - 4, 0.5), fontproperties=fp,
                color=TEXT, ha="right", va="center",
                arrowprops={"arrowstyle": "-", "color": TEXT, "linewidth": 0.8})
    ax.axvline(0, color=AXES, linewidth=1.2, zorder=1)
    ax.set_xlim(-24, 24)
    ax.set_ylim(5.2, -0.6)
    ax.set_yticks([])
    ax.set_facecolor(BG)
    ax.set_xticks([-20, -10, 0, 10, 20])
    for lab in ax.get_xticklabels():
        fp = f["label"].copy()
        fp.set_size(10.5)
        lab.set_fontproperties(fp)
        lab.set_color(MUTED)
    ax.tick_params(colors=AXES, length=4)
    _text(ax, -1.0, 4.85, "the helper is nearer", f["label"], 10.5, MUTED, ha="right", va="center")
    _text(ax, 1.0, 4.85, "somebody else is nearer", f["label"], 10.5, GREEN, ha="left", va="center")
    _text(ax, 0.5, -0.33, "ft the helper is farther from the man left\nthan the nearest other defender",
          f["body"], 10.5, FAINT, transform=ax.transAxes, ha="center", va="center")
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(AXES)


def figure_measure(path: Path) -> str:
    f = faces()
    rows, drives = round_rows(4)
    row = pick_drive(rows)
    key = {d["id"]: d for d in read("label_sample4_key.json")["drives"]}[row["id"]]
    aucs = {n: float(pd.read_csv(REPORTS / f"label_round{n}_scores.csv").set_index("test").loc[
        "cover_gap_auc" if n == 4 else "after_score_cover_gap_auc"].k1) for n in (3, 4)}
    fig = plt.figure(figsize=(10, 6.3), facecolor=BG)
    _eyebrow(fig, f, "Does tracking see it?", "Where I marked a second help, another defender\n"
             "is nearer the man left than the helper", 0.925, 18)
    ax = fig.add_axes((0.04, 0.085, 0.36, 0.5714))  # square: 3.6 in each way
    far, near = draw_drive(ax, f, drives[row["id"]], row, key["handler_index"])
    for k, (colour, words) in enumerate(((ORANGE, "the helper, the last man"), (GREEN, "the beaten defender"),
                                         (GREEN, "his man, left (ring)"), (TEXT, "the driver (ring)"))):
        fig.add_artist(plt.Line2D([0.046 + 0.2 * (k % 2)], [0.725 - 0.04 * (k // 2)], marker="o",
                                  color=colour, markersize=8, linestyle="none"))
        _text(fig, 0.058 + 0.2 * (k % 2), 0.725 - 0.04 * (k // 2), words, f["label"], 10.5, TEXT, va="center")
    _text(fig, 0.04, 0.04, f"Drive {row['id']}, where its clip ends: a gap of {far - near:+.1f} ft.",
          f["body"], 10.5, MUTED, va="center")
    _text(fig, 0.50, 0.70, f"AUC {aucs[4]:.2f}", f["head"], 40, GREEN, va="center_baseline")
    _text(fig, 0.758, 0.722, "Round 4, never seen", f["label"], 12, TEXT, va="center")
    _text(fig, 0.758, 0.684, "fixed before the labels", f["label"], 10.5, MUTED, va="center")
    _text(fig, 0.50, 0.425, f"AUC {aucs[3]:.2f}", f["head"], 18, MUTED, va="center_baseline")
    _text(fig, 0.61, 0.425, "Round 3, found after its score", f["label"], 10.5, MUTED, va="center")
    draw_gaps(fig.add_axes((0.64, 0.19, 0.33, 0.45)), f, row["id"])
    fig.savefig(path, dpi=DPI, facecolor=BG)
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
