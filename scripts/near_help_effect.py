"""What a committed near help does to the rest of the chance, against the near reference (20.k).

Usage: uv run python scripts/near_help_effect.py [--root DIR] [--cache DIR] [--out DIR]

Javier's expectation as a coach (2026-11-02), fixed in git BEFORE this script was first run:
a short help should deny the easy shot and make the attack harder: the ball has to keep moving,
the possession burns seconds, and the shot that comes is worse. Groups from
`help_kinds.drive_kinds`: `near_committed` (246) against `near_ref` (199). For each drive, the
first shot of the same chance at or after the drive's start frame, and:

PRIMARY (not looked at before this commit; expected direction in brackets)
  passes      completed or not, started in the chance between the drive's start and the first
              shot (or the chance's end if no shot)                              [committed more]
  secs        seconds from the drive's start to the first shot's start frame     [committed more]
  clock       the provider's shot clock at the first shot                        [committed less]
SEEN BEFORE (2026-11-02 probe, reported, not read): rim (endType shotNearBasket), quality (the
  provider's shotQuality, "a 0-100 score" per its dictionary), three, points, open (the first
  shot's closestDefDist: nearest defender at release, feet; its games_expected_dir counts games
  where committed is LESS open, the coach's expectation, so more open is the AGAINST side).
SECONDARY
  late        first shot with 4 s or less on the shot clock                      [committed more]
  xpts        quality / 100 x the shot's value, 0 when the chance has no shot. ASSUMES the score
              reads as a make probability in percent, which the dictionary does not say;
              checked after the run by shot_quality_calibration.py (1433 shots: mean 0.432
              against 0.417 made, slope 1.00)
  drive_clock the shot clock when the drive starts: a balance check, not an outcome

Reading of each PRIMARY at 95 % (games resampled, `man_left_outcome.cluster_ci`, 4000 draws,
seed 0): SUPPORTS if the interval excludes 0 in the expected direction, AGAINST if it excludes
0 the other way, OPEN otherwise. Observational: a help comes on drives that already differ (they
go deeper), so a reading is an association; the depth terciles (handler's progress toward the
hoop over 1.5 s, pooled) are a sensitivity.

Writes {out}/near_help_effect.csv (one row per drive) and near_help_effect_summary.csv.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from man_left_outcome import cluster_ci

from scbasket.frames import get_or_build
from scbasket.help_kinds import drive_kinds
from scbasket.io import Dataset
from scbasket.rotation import HEADLINE_HORIZON, _window_end
from scbasket.wind import FPS, HOOP, _row_of, help_table

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "raw" / "opendata-basketball"
LATE_S = 4.0
PRIMARY = {"passes": 1, "secs": 1, "clock": -1}  # expected sign of committed minus reference
SEEN_SIGN = {"open": -1}  # seen-before measures are not read; only the games count has a sign
MEASURES = ["passes", "secs", "clock", "rim", "quality", "three", "points", "late", "xpts",
            "drive_clock", "open"]


def reading(low: float, high: float, sign: int) -> str:
    if low > 0 or high < 0:
        return "SUPPORTS" if (low > 0) == (sign > 0) else "AGAINST"
    return "OPEN"


def drive_rows(ds: Dataset, game: int, cache: Path) -> list[dict]:
    frames = get_or_build(ds, game, cache)
    ev = ds.events(game)
    return effect_rows(frames, ev, drive_kinds(frames, ev["drives"],
                                               help_table(frames, ev["drives"])), game)


def effect_rows(frames, ev: dict, kinds: pd.DataFrame, game: int) -> list[dict]:
    """One row per drive of `kinds` in either group; `ev` holds the game's event tables."""
    drives, shots, fts, passes = ev["drives"], ev["shots"], ev["free_throws"], ev["passes"]
    kinds = kinds.set_index("drive_id")
    xy = frames.xy.astype(np.float64)
    rows = []
    for d in drives.itertuples(index=False):
        if d.id not in kinds.index:
            continue
        k = kinds.loc[d.id]
        group = "committed" if k["near_committed"] else "ref" if k["near_ref"] else None
        if group is None:
            continue
        chance_shots = shots[(shots["chanceId"] == d.chanceId)
                             & (shots["startFrame"] >= d.startFrame)]
        first = chance_shots.sort_values("startFrame").head(1)
        end = int(first["startFrame"].iloc[0]) if len(first) else np.inf
        in_chance = passes[(passes["chanceId"] == d.chanceId)
                           & (passes["startFrame"] >= d.startFrame) & (passes["startFrame"] < end)]
        made = chance_shots[chance_shots["outcome"] == True]  # noqa: E712 (a boolean column)
        ft = fts[(fts["chanceId"] == d.chanceId) & (fts["frame"] >= d.startFrame)]
        points = (sum(3 if t else 2 for t in made["three"])
                  + (ft["outcome"] == True).sum())  # noqa: E712
        r0 = _row_of(frames.frame_idx, int(d.startFrame))
        h = int(k["handler_slot"])
        reach = _window_end(frames, r0, HEADLINE_HORIZON) - r0 >= HEADLINE_HORIZON
        row = {"drive_id": d.id, "game": int(game), "group": group,
               "passes": float(len(in_chance)), "rim": float(d.endType == "shotNearBasket"),
               "points": float(points),
               "drive_clock": float(d.shotClock) if pd.notna(d.shotClock) else np.nan,
               "progress": (float(np.linalg.norm(xy[r0, h] - HOOP)
                                  - np.linalg.norm(xy[r0 + HEADLINE_HORIZON, h] - HOOP))
                            if reach else np.nan),
               "secs": np.nan, "clock": np.nan, "quality": np.nan, "three": np.nan,
               "late": np.nan, "xpts": 0.0, "open": np.nan}
        if len(first):
            f = first.iloc[0]
            q = float(f["shotQuality"]) if pd.notna(f["shotQuality"]) else np.nan
            clock = float(f["shotClock"]) if pd.notna(f["shotClock"]) else np.nan
            dist = float(f["closestDefDist"]) if pd.notna(f["closestDefDist"]) else np.nan
            row.update(open=dist, clock=clock, quality=q,
                       secs=(int(f["startFrame"]) - int(d.startFrame)) / FPS,
                       three=float(bool(f["three"])),
                       late=float(clock <= LATE_S) if not np.isnan(clock) else np.nan,
                       xpts=q / 100 * (3 if bool(f["three"]) else 2))
        rows.append(row)
    return rows


def summarise(df: pd.DataFrame) -> pd.DataFrame:
    terciles = pd.qcut(df["progress"], 3, labels=["shallow", "middle", "deep"])
    out = []
    for stratum, sub in [("all", df)] + [(f"depth_{t}", df[terciles == t]) for t in
                                         ("shallow", "middle", "deep")]:
        a = (sub["group"] == "committed").to_numpy()
        for m in MEASURES:
            v = sub[m].to_numpy(float)
            g = cluster_ci(v, sub["game"].to_numpy(), a, ~a)
            dr = cluster_ci(v, sub["drive_id"].to_numpy(), a, ~a)
            row = {"stratum": stratum, "measure": m, "n_committed": g["n_a"], "n_ref": g["n_b"],
                   "committed": g["mean_a"], "ref": g["mean_b"], "diff": g["diff"],
                   "ci_low": g["ci_low_diff"], "ci_high": g["ci_high_diff"],
                   "ci_low_drives": dr["ci_low_diff"], "ci_high_drives": dr["ci_high_diff"],
                   "reading": ""}
            if stratum == "all" and m in PRIMARY:
                row["reading"] = reading(row["ci_low"], row["ci_high"], PRIMARY[m])
            per_game = sub.groupby(["game", "group"])[m].mean().unstack()
            sign = PRIMARY.get(m, SEEN_SIGN.get(m, 1))
            row["games_expected_dir"] = int((np.sign(per_game["committed"] - per_game["ref"])
                                             == sign).sum())
            out.append(row)
    return pd.DataFrame(out)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--root", type=Path, default=DATA)
    parser.add_argument("--cache", type=Path, default=ROOT / "data" / "interim")
    parser.add_argument("--out", type=Path, default=ROOT / "reports")
    args = parser.parse_args()
    ds = Dataset(args.root)
    df = pd.DataFrame([r for g in ds.game_ids for r in drive_rows(ds, g, args.cache)])
    df.to_csv(args.out / "near_help_effect.csv", index=False)
    summary = summarise(df)
    summary.to_csv(args.out / "near_help_effect_summary.csv", index=False)
    with pd.option_context("display.width", 200, "display.float_format", "{:+.3f}".format):
        print(summary.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
