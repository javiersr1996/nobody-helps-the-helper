"""Landmark check of both helper rules: classify up to L, read outcomes only after L (20.r).

Usage: uv run python scripts/path_landmark.py [--root DIR] [--cache DIR] [--out DIR]

Why (2026-11-03, review of `path_help.py`): "in the handler's path within 2.0 s" is met almost
by construction on a drive that reaches the rim inside 2.0 s, and an early kick-out falls into
"nobody", so a rule read over 2.0 s may be the outcome classifying itself (lesson: a split that
reads the outcome's own quantity compares it with itself). The current rule's stance reads
2.0 s too. A landmark design cuts that link: the help is read on frames up to L, the outcome
on events after L, on the drives still alive at L.

Definitions, fixed before any outcome was computed under them (commit of this file):

- **Landmarks.** L = 1.0 s (25 frames, `help_kinds.MOVE_FRAMES`) and L = 1.5 s (38 frames,
  `rotation.HEADLINE_HORIZON`) from the drive's start frame. No others.
- **Alive at L** (`alive_status`, first failing test in this order): "no_window" (the cache is
  not contiguous inside one chance from the start to L), "drive_ended" (the drive's endFrame is
  before L), "passed" (a pass of the chance starts in [start, L)), "shot" (a shot of the chance
  starts in [start, L)), "lost_ball" (the tracking ball holder at L is not the handler); else
  "alive". Only alive drives enter a comparison.
- **The current rule up to L.** `help_kinds`' nearest (off-ball defender nearest the ball at
  r0) with his raw man at r0 (not the handler), his near move over frames 1 to 25 (1.0 s, so
  it is already inside both landmarks), committed if he moved at least NEAR_STEP_FT and at L
  is farther from where his man started than his start distance plus RECOVER_FT, reference if
  he moved under NEAR_STAY_FT. The published rule reads the stance at 2.0 s, after both
  landmarks, so it cannot be computed up to L as it stands; this is the same rule with the
  stance read at L.
- **The coach's rule up to L.** `path_help.path_helper` with its window cut to [r0, r0 + L]
  (in front, LANE_FT of the handler-to-hoop segment, REACH_FT of the handler, entering after
  r0), committed by the same stance at L; reference: nobody in the path up to L.
- **Agree.** Committed under both with the same player, against reference under both.

Prints the alive counts per landmark and per group. Writes {out}/path_landmark.csv.

OUTCOMES (added after the definitions were committed in 2908988): `near_help_effect`'s own
`effect_rows` and `summarise` (same measures, game bootstrap, readings) on the alive drives
of each group, with each drive's start moved to its landmark, so the first shot, the passes,
the free throws and the seconds are all counted from L. `rim` is the drive's endType, which
on an alive drive can only come after L (no shot before L). `drive_clock` stays the shot
clock at the drive's start (a balance check); the depth terciles read the handler from L to
L + 1.5 s (a sensitivity, not reported). Writes {out}/path_landmark_effect_summary.csv.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from near_help_effect import effect_rows, summarise
from path_help import SHOWN, path_helper

from scbasket.frames import N_SIDE, GameFrames, get_or_build
from scbasket.help_kinds import (
    MOVE_FRAMES,
    NEAR_STAY_FT,
    NEAR_STEP_FT,
    RECOVER_FT,
    _man,
    drive_kinds,
)
from scbasket.io import Dataset
from scbasket.rotation import HEADLINE_HORIZON, _projection, _window_end
from scbasket.wind import _row_of, help_table

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "raw" / "opendata-basketball"
LANDMARKS = (MOVE_FRAMES, HEADLINE_HORIZON)
ALIVE_STATUSES = ("alive", "no_window", "drive_ended", "passed", "shot", "lost_ball")
GROUPS = {"current": ("cur_committed", "cur_ref"), "path": ("path_committed", "path_none"),
          "agree": ("agree_committed", "agree_ref")}


def alive_status(frames: GameFrames, passes: pd.DataFrame, shots: pd.DataFrame, d,
                 r0: int, handler: int, L: int) -> str:
    """Whether the drive `d` (startFrame, endFrame, chanceId) is still alive L frames in."""
    if _window_end(frames, r0, L) - r0 < L:
        return "no_window"
    start, at = int(d.startFrame), int(d.startFrame) + L
    if int(d.endFrame) < at:
        return "drive_ended"
    for name, table in (("passed", passes), ("shot", shots)):
        mine = table[(table["chanceId"] == d.chanceId) & (table["startFrame"] >= start)
                     & (table["startFrame"] < at)]
        if len(mine):
            return name
    return "alive" if int(frames.ball_holder[r0 + L]) == handler else "lost_ball"


def _committed_at(xy: np.ndarray, r0: int, defender: int, man: int, L: int) -> bool:
    """At L farther from where his man started than at r0, plus RECOVER_FT."""
    start = float(np.linalg.norm(xy[r0, N_SIDE + defender] - xy[r0, man]))
    return float(np.linalg.norm(xy[r0 + L, N_SIDE + defender] - xy[r0, man])) > start + RECOVER_FT


def classify(frames: GameFrames, r0: int, handler: int, handler_def: int, near: int,
             L: int) -> dict:
    """Both rules on frames r0..r0+L only (the caller has checked the window reaches L)."""
    xy = frames.xy.astype(np.float64)
    raw = frames.matchup[r0]
    out = {"cur_committed": False, "cur_ref": False, "path_committed": False,
           "path_none": False, "near_move": np.nan, "path_status": "", "path_slot": -1}
    man = _man(raw, near)
    if man >= 0 and man != handler:
        move = max(_projection(xy[r0, N_SIDE + near], xy[r0 + t, N_SIDE + near],
                               xy[r0 + t, handler]) for t in range(1, min(MOVE_FRAMES, L) + 1))
        out["near_move"] = move
        out["cur_committed"] = bool(move >= NEAR_STEP_FT and _committed_at(xy, r0, near, man, L))
        out["cur_ref"] = bool(move < NEAR_STAY_FT)
    status, slot = path_helper(frames.take(slice(r0, r0 + L + 1)), 0, handler, handler_def, n=L)
    out["path_status"], out["path_slot"] = status, slot
    out["path_none"] = status == "none"
    if status == "helper":
        pman = _man(raw, slot)
        out["path_committed"] = bool(pman >= 0 and pman != handler
                                     and _committed_at(xy, r0, slot, pman, L))
    out["agree_committed"] = bool(out["cur_committed"] and out["path_committed"]
                                  and slot == near)
    out["agree_ref"] = bool(out["cur_ref"] and out["path_none"])
    return out


def landmark_rows(frames: GameFrames, ev: dict, kinds: pd.DataFrame) -> list[dict]:
    """One row per (drive of `kinds`, landmark): alive status and, when alive, both rules."""
    drives = ev["drives"].set_index("id")
    rows = []
    for k in kinds.itertuples(index=False):
        d = drives.loc[k.drive_id]
        r0 = _row_of(frames.frame_idx, int(k.start_frame))
        s, hd = int(k.handler_slot), int(k.handler_def_slot)
        for L in LANDMARKS:
            status = alive_status(frames, ev["passes"], ev["shots"], d, r0, s, L)
            row = {"drive_id": k.drive_id, "game": int(k.game), "landmark": L,
                   "handler_slot": s, "alive_status": status}
            if status == "alive":
                row.update(classify(frames, r0, s, hd, int(k.near_slot), L))
            rows.append(row)
    return rows


def landmark_effects(frames: GameFrames, ev: dict, rows: list[dict], game: int) -> list[dict]:
    """`effect_rows` of every (landmark, comparison) on its alive drives, starts moved to L."""
    df = pd.DataFrame(rows)
    out = []
    for L in LANDMARKS:
        alive = df[(df["landmark"] == L) & (df["alive_status"] == "alive")]
        shifted = {**ev, "drives": ev["drives"].assign(startFrame=ev["drives"]["startFrame"] + L)}
        for name, (a, b) in GROUPS.items():
            k = pd.DataFrame({"drive_id": alive["drive_id"], "handler_slot": alive["handler_slot"],
                              "near_committed": alive[a].astype(bool),
                              "near_ref": alive[b].astype(bool)})
            out += [{**r, "landmark": L, "comparison": name}
                    for r in effect_rows(frames, shifted, k, game)]
    return out


def game_rows(ds: Dataset, game: int, cache: Path) -> tuple[list[dict], list[dict]]:
    frames = get_or_build(ds, game, cache)
    ev = ds.events(game)
    kinds = drive_kinds(frames, ev["drives"], help_table(frames, ev["drives"]))
    rows = landmark_rows(frames, ev, kinds)
    return rows, landmark_effects(frames, ev, rows, game)


def counts(df: pd.DataFrame) -> list[str]:
    lines = []
    for L in LANDMARKS:
        sub = df[df["landmark"] == L]
        st = sub["alive_status"].value_counts()
        lines.append(f"L = {L / 25:.2f} s: {len(sub)} drives; "
                     + ", ".join(f"{s} {int(st.get(s, 0))}" for s in ALIVE_STATUSES))
        alive = sub[sub["alive_status"] == "alive"].fillna({c: False for g in GROUPS.values()
                                                            for c in g})
        lines.append("  alive per group: " + "; ".join(
            f"{name} {int(alive[a].astype(bool).sum())} vs {int(alive[b].astype(bool).sum())}"
            for name, (a, b) in GROUPS.items()))
    return lines


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--root", type=Path, default=DATA)
    parser.add_argument("--cache", type=Path, default=ROOT / "data" / "interim")
    parser.add_argument("--out", type=Path, default=ROOT / "reports")
    args = parser.parse_args()
    ds = Dataset(args.root)
    per_game = [game_rows(ds, g, args.cache) for g in ds.game_ids]
    df = pd.DataFrame([r for rows, _ in per_game for r in rows])
    df.to_csv(args.out / "path_landmark.csv", index=False)
    print("\n".join(counts(df)))
    effects = pd.DataFrame([r for _, eff in per_game for r in eff])
    summary = pd.concat(
        [summarise(sub.drop(columns=["landmark", "comparison"])).assign(landmark=L, comparison=c)
         for (L, c), sub in effects.groupby(["landmark", "comparison"], sort=False)],
        ignore_index=True)
    summary.to_csv(args.out / "path_landmark_effect_summary.csv", index=False)
    show = summary[(summary["stratum"] == "all") & summary["measure"].isin(SHOWN)]
    with pd.option_context("display.width", 200, "display.float_format", "{:+.3f}".format):
        print(show[["landmark", "comparison", "measure", "n_committed", "n_ref", "committed",
                    "ref", "diff", "ci_low", "ci_high", "reading"]].to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
