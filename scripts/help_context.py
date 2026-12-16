"""What the provider's events say around each labelled drive: screens before it and how it ends.

Usage: uv run python scripts/help_context.py [--root D] [--out D]

Descriptive, written on 2026-12-16 AFTER every score; nothing here was fixed before the labels.
For each drive of rounds 1, 2 (new drives) and 4 (first-help labels, 140 drives) and each scored
help of rounds 3 and 4 (69: `scored`, round 3's drives and round 4's helps as
`label_round4.helped_rows` keeps them), from the provider's tables of the drive's chance:
- `screen_before`: a pick, handoff or off-ball screen in the SCREEN_S seconds before the drive's
  start or during the labelled clip, and the pick's coverage types as the provider names them;
- how the chance ends: its `outcome`, the points scored (`ptsScored`), whether a shot was taken
  in the chance after the drive's start, made or missed, a foul, a turnover.
Writes reports/help_context.csv (one row per drive and round, no game or drive id) and prints
its tables. `screens_around` and `points_by_help` read that CSV back: they are what the README's
numbers are held to (scripts/check_readme.py).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from label_round4 import helped_rows  # noqa: E402

DATA = ROOT / "data" / "raw" / "opendata-basketball"
REPORTS = ROOT / "reports"
SCREEN_S = 3.0
FPS = 25


def read(name: str) -> dict:
    return json.loads((REPORTS / name).read_text(encoding="utf-8"))


def labelled() -> list[dict]:
    """One row per labelled drive: round, id, the provider's drive id and game, the label."""
    rows = []
    for n, key_name, lab_name in ((1, "label_sample_key.json", "label_coach.json"),
                                  (2, "label_sample2_key.json", "label_coach2.json"),
                                  (4, "label_sample4_key.json", "label_coach4.json")):
        labels = read(lab_name)["labels"]
        scored = {r["id"] for r in helped_rows(read(key_name), labels)} if n == 4 else set()
        for d in read(key_name)["drives"]:
            if d.get("repeat_of"):
                continue
            lab = labels[d["id"]]
            rows.append({"round": n, "id": d["id"], "drive_id": d["drive_id"], "game": d["game"],
                         "helper": lab["helper"] != "none", "type": lab.get("type") or "",
                         "second": lab.get("second") not in (None, "none"),
                         "back": bool(lab.get("back")), "scored": d["id"] in scored})
    key3, lab3 = read("label_sample3_key.json"), read("label_coach3.json")["labels"]
    for d in key3["drives"]:
        lab = lab3[d["id"]]
        rows.append({"round": 3, "id": d["id"], "drive_id": d["drive_id"], "game": d["game"],
                     "helper": True, "type": lab["type"], "second": lab["second"] != "none",
                     "back": bool(lab["back"]), "scored": True})
    return rows


def context(ds, rows: list[dict]) -> pd.DataFrame:
    out, events = [], {}
    for r in rows:
        g = r["game"]
        ev = events.setdefault(g, ds.events(g))
        d = ev["drives"].set_index("id").loc[r["drive_id"]]
        ch = ev["chances"].set_index("id").loc[d.chanceId]
        start, lo = int(d.startFrame), int(d.startFrame) - int(SCREEN_S * FPS)
        hi = int(d.endFrame) if pd.notna(d.endFrame) else start

        picks, obs, hand = (
            ev[t][(ev[t]["chanceId"] == d.chanceId) & ev[t]["frame"].between(lo, hi)]
            for t in ("picks", "off_ball_screens", "handoffs"))
        shots = ev["shots"][(ev["shots"]["chanceId"] == d.chanceId)
                            & (ev["shots"]["startFrame"] >= start)]
        fouls = ev["fouls"][(ev["fouls"]["chanceId"] == d.chanceId)
                            & (ev["fouls"]["frame"] >= start)]
        tos = ev["turnovers"][(ev["turnovers"]["chanceId"] == d.chanceId)
                              & (ev["turnovers"]["frame"] >= start)]
        first = shots.sort_values("startFrame").iloc[0] if len(shots) else None
        out.append({
            "round": r["round"], "id": r["id"], "helper": r["helper"], "type": r["type"],
            "second": r["second"], "back": r["back"], "scored": r["scored"],
            "pick": len(picks) > 0, "off_ball_screen": len(obs) > 0, "handoff": len(hand) > 0,
            "pick_coverage": "; ".join(sorted({f"{a} / {b}" for a, b in zip(
                picks["bhrDefType"].astype(str), picks["scrDefType"].astype(str), strict=True)})),
            "transition": bool(ch.transition), "chance_outcome": str(ch.outcome),
            "points": int(ch.ptsScored) if pd.notna(ch.ptsScored) else 0,
            "shot": first is not None,
            "shot_made": bool(first is not None and str(first.outcome).lower() in
                              ("made", "true", "1")),
            "shot_outcome": "" if first is None else str(first.outcome),
            "three": bool(first is not None and first.three),
            "foul": len(fouls) > 0, "turnover": len(tos) > 0,
        })
    return pd.DataFrame(out)


def share(df: pd.DataFrame, col: str) -> str:
    return f"{int(df[col].sum())} of {len(df)}"


def screens_around(df: pd.DataFrame) -> tuple[int, int]:
    """Of the drives labelled for the first help, how many have a screen or handoff around."""
    first = df[df["round"].isin([1, 2, 4])]
    return int((first["pick"] | first["off_ball_screen"] | first["handoff"]).sum()), len(first)


def points_by_help(df: pd.DataFrame) -> dict[tuple[str, bool], tuple[int, float]]:
    """(type of help, a second help followed) -> (scored helps, the chance's mean points)."""
    helps = df[df["scored"]]
    return {(kind, sec): (len(part), float(part["points"].mean()))
            for kind in ("last", "corta") for sec in (True, False)
            for part in [helps[(helps["type"] == kind) & (helps["second"] == sec)]]}


def tables(df: pd.DataFrame) -> None:
    first = df[df["round"].isin([1, 2, 4])]
    df = df.assign(screen=df["pick"] | df["off_ball_screen"] | df["handoff"])
    first = first.assign(screen=first["pick"] | first["off_ball_screen"] | first["handoff"])
    assert screens_around(df) == (int(first["screen"].sum()), len(first))
    print(f"first-help labels: {len(first)} drives; a screen or handoff around the drive in "
          f"{share(first, 'screen')} (pick {share(first, 'pick')}, off-ball "
          f"{share(first, 'off_ball_screen')}, handoff {share(first, 'handoff')})")
    for name, part in (("he named a helper", first[first["helper"]]),
                       ("he said nobody helps", first[~first["helper"]])):
        print(f"  {name}: screen around it in {share(part, 'screen')}; transition "
              f"{share(part, 'transition')}")
    helps = df[df["scored"]]
    print(f"\nscored helps of rounds 3 and 4 ({len(helps)}):")
    print("  outcome values:", sorted(helps["chance_outcome"].unique()))
    print("  shot outcome values:", sorted(set(helps["shot_outcome"]) - {""}))
    for kind in ("last", "corta"):
        for sec in (True, False):
            part = helps[(helps["type"] == kind) & (helps["second"] == sec)]
            if len(part):
                print(f"  {kind:5s} second help {str(sec):5s}: n {len(part):2d}, points per chance "
                      f"{part['points'].mean():.2f}, shot {share(part, 'shot')}, made "
                      f"{share(part, 'shot_made')}, foul {share(part, 'foul')}, turnover "
                      f"{share(part, 'turnover')}, screen around {share(part, 'screen')}")
    back = helps[(helps["type"] == "corta") & helps["back"]]
    print(f"  corta, goes back: n {len(back)}, points per chance {back['points'].mean():.2f}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=DATA)
    ap.add_argument("--out", type=Path, default=REPORTS)
    args = ap.parse_args()
    from scbasket.io import Dataset

    df = context(Dataset(args.root), labelled())
    df.to_csv(args.out / "help_context.csv", index=False, lineterminator="\n")
    tables(df)


if __name__ == "__main__":
    main()
