"""The coach's helper: the defender who steps into the handler's path to the rim (20.r, probe).

Usage: uv run python scripts/path_help.py [--root DIR] [--cache DIR] [--out DIR]

Why (2026-11-03): Javier, watching the hook drive drive-114243-2-7, read the near helper as a
defender who goes with his own man cutting behind the ball, and named the shooter's defender,
who crosses in front of the handler, as the helper. `help_kinds` calls the nearest off-ball
defender the helper when he moves toward the handler; this script writes the coach's reading
as a DEFINITION, under the same ruling (positions and distances, never decisions), and
compares the two. It reads no outcome: no endType, shot, pass or clock column.

Definitions, fixed before any outcome was computed under them (commit of this file):

- **Window.** [r0, r0 + WINDOW_FRAMES], 2.0 s from the drive's start frame, contiguous in one
  chance: the horizon `help_kinds` already reads a near help's commitment at. Drives without
  it are counted (`path_status` "no_window").
- **Off-ball defenders.** The four who are not the handler's matchup (with fallback), as in
  `help_kinds`.
- **The path.** At frame t, a defender is in the handler's path when he is IN FRONT of the
  handler on the segment from the handler to the hoop (the closest point's parameter u in
  (0, 1), 0 at the handler, 1 at the hoop), within LANE_FT of that segment, and within
  REACH_FT of the handler. Both are `help_kinds.PATH_FT` (6 ft), the long help's "in the
  drive's path" reach, so no new width is introduced. The reach keeps the definition local
  to the driver: without it a 6 ft band from a handler 30 ft out to the rim holds an off-ball
  defender (often a big under the basket) at some frame of 571 of 584 drives, so it would
  separate nothing (the probe of 2026-11-03, reported in todo 20.r).
- **The path helper.** Among the off-ball defenders NOT in the path at r0 who are in it at some
  later frame of the window ("gets into the path"), the one who comes closest to the segment
  while in the path. `path_status`: "helper"; "none" when no off-ball defender is in the path
  at any frame of the window; "occupied" when one is in it from r0 and nobody else steps in.
- **Committed.** `help_kinds`' own rule on the path helper and his RAW provider matchup at r0:
  at 2.0 s farther from where that man STARTED than his start distance plus RECOVER_FT.
  `path_committed` vs `path_none` is the near analysis' committed vs stays-home, rewritten.
- **Follower** (descriptive, on the current near helper): over the near-help window (1.0 s) his
  distance to his raw man never exceeds OPEN_FT, the man moves at least NEAR_STEP_FT, and that
  move is toward the ball (positive along the line from the man's start to the handler at
  1.0 s) or ends behind it (no nearer the hoop than the handler).

Prints the cross-tab of the current near helper against the path helper and the follower
count. Writes {out}/path_help.csv (one row per drive of `drive_kinds`).

OUTCOMES (added after the definitions were committed in e4b700c; expectation unchanged from
63ffcb2): `near_help_effect`'s own `effect_rows` and `summarise` (same measures, same game
bootstrap and readings) on three comparisons, written to {out}/path_help_effect_summary.csv:

  current  near_committed vs near_ref: must reproduce near_help_effect_summary.csv (a check)
  path     path_committed vs path_none: the coach's helper, over every drive with the window
  agree    near_committed whose path helper is the same player vs near_ref with nobody in
           the path: the drives where both rules say the same
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from near_help_effect import effect_rows, summarise

from scbasket.frames import N_SIDE, GameFrames, get_or_build
from scbasket.help_kinds import (
    MOVE_FRAMES,
    NEAR_STEP_FT,
    OUTCOME_FRAMES,
    PATH_FT,
    _distances,
    _man,
    _stance,
    _status,
    drive_kinds,
)
from scbasket.io import Dataset
from scbasket.rotation import _window_end
from scbasket.wind import HOOP, OPEN_FT, _row_of, help_table

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "raw" / "opendata-basketball"
WINDOW_FRAMES = OUTCOME_FRAMES
LANE_FT = PATH_FT
REACH_FT = PATH_FT
PATH_STATUSES = ("helper", "none", "occupied", "no_window")
COMPARISONS = ("current", "path", "agree")
SHOWN = ("rim", "passes", "secs", "xpts", "clock", "three", "quality")


def in_path(xy: np.ndarray, r0: int, handler: int, defenders: list[int], n: int,
            lane_ft: float = LANE_FT, reach_ft: float = REACH_FT
            ) -> tuple[np.ndarray, np.ndarray]:
    """For frames r0..r0+n and each of `defenders` (slots 0-4): in the handler's path (bool)
    and the distance to the handler-to-hoop segment (feet), both shaped (n + 1, len)."""
    h = xy[r0:r0 + n + 1, handler]
    d = xy[r0:r0 + n + 1][:, [N_SIDE + k for k in defenders]]
    ab = HOOP - h
    length2 = np.maximum((ab ** 2).sum(-1), 1e-9)
    u = ((d - h[:, None]) * ab[:, None]).sum(-1) / length2[:, None]
    closest = h[:, None] + np.clip(u, 0.0, 1.0)[..., None] * ab[:, None]
    seg = np.linalg.norm(d - closest, axis=-1)
    reach = np.linalg.norm(d - h[:, None], axis=-1)
    return (u > 0) & (u < 1) & (seg <= lane_ft) & (reach <= reach_ft), seg


def path_helper(frames: GameFrames, r0: int, handler: int, handler_def: int,
                n: int = WINDOW_FRAMES) -> tuple[str, int]:
    """(`path_status`, defender slot or -1) of one drive; see the module docstring."""
    if _window_end(frames, r0, n) - r0 < n:
        return "no_window", -1
    off = [k for k in range(N_SIDE) if k != handler_def]
    inside, seg = in_path(frames.xy.astype(np.float64), r0, handler, off, n)
    if not inside.any():
        return "none", -1
    enters = inside[1:].any(axis=0) & ~inside[0]
    if not enters.any():
        return "occupied", -1
    best = np.where(inside, seg, np.inf).min(axis=0)
    best[~enters] = np.inf
    return "helper", off[int(best.argmin())]


def follows_own_man(xy: np.ndarray, r0: int, defender: int, man: int, handler: int) -> bool:
    """The follower condition of the module docstring, over [r0, r0 + MOVE_FRAMES]."""
    r1 = r0 + MOVE_FRAMES
    sep = np.linalg.norm(xy[r0:r1 + 1, N_SIDE + defender] - xy[r0:r1 + 1, man], axis=1)
    move = xy[r1, man] - xy[r0, man]
    to_ball = xy[r1, handler] - xy[r0, man]
    toward = float(move @ to_ball) / max(float(np.linalg.norm(to_ball)), 1e-9) > 0
    behind = np.linalg.norm(xy[r1, man] - HOOP) >= np.linalg.norm(xy[r1, handler] - HOOP)
    return bool(sep.max() <= OPEN_FT and np.linalg.norm(move) >= NEAR_STEP_FT
                and (toward or behind))


def path_kinds(frames: GameFrames, kinds: pd.DataFrame) -> pd.DataFrame:
    """`drive_kinds` rows of one game with the path helper, his stance and the follower flag."""
    xy = frames.xy.astype(np.float64)
    out = []
    for k in kinds.itertuples(index=False):
        r0 = _row_of(frames.frame_idx, int(k.start_frame))
        s, hd = int(k.handler_slot), int(k.handler_def_slot)
        status, slot = path_helper(frames, r0, s, hd)
        row = {"drive_id": k.drive_id, "game": int(k.game), "handler_slot": s,
               "near_slot": int(k.near_slot), "near_committed": bool(k.near_committed),
               "near_stunt": bool(k.near_stunt), "near_ref": bool(k.near_ref),
               "path_status": status, "path_slot": slot, "path_man": -1, "path_man_status": "",
               "path_stance": "", "near_follower": False}
        if status == "helper":
            man = _man(frames.matchup[r0], slot)
            row["path_man"] = man
            row["path_man_status"] = _status(man, s, WINDOW_FRAMES, WINDOW_FRAMES)
            if row["path_man_status"] == "ok":
                start, back, _ = _distances(xy, r0, slot, man)
                row["path_stance"] = _stance(start, back)
        if k.near_status == "ok":
            row["near_follower"] = follows_own_man(xy, r0, int(k.near_slot), int(k.near_man), s)
        out.append(row)
    df = pd.DataFrame(out)
    df["path_committed"] = (df["path_status"] == "helper") & (df["path_stance"] == "committed")
    df["path_none"] = df["path_status"] == "none"
    return df


def comparisons(pk: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Each comparison as the `kinds` frame `effect_rows` reads: its two groups as
    `near_committed` (the help) and `near_ref` (the reference), and `handler_slot`."""
    same = (pk["path_status"] == "helper") & (pk["path_slot"] == pk["near_slot"])
    groups = {"current": (pk["near_committed"], pk["near_ref"]),
              "path": (pk["path_committed"], pk["path_none"]),
              "agree": (pk["near_committed"] & same, pk["near_ref"] & pk["path_none"])}
    return {name: pd.DataFrame({"drive_id": pk["drive_id"], "handler_slot": pk["handler_slot"],
                                "near_committed": a.to_numpy(), "near_ref": b.to_numpy()})
            for name, (a, b) in groups.items()}


def game_rows(ds: Dataset, game: int, cache: Path) -> tuple[pd.DataFrame, list[dict]]:
    """One game's `path_kinds` rows and its `effect_rows` under every comparison."""
    frames = get_or_build(ds, game, cache)
    ev = ds.events(game)
    drives = ev["drives"]
    pk = path_kinds(frames, drive_kinds(frames, drives, help_table(frames, drives)))
    effects = [{**r, "comparison": name} for name, k in comparisons(pk).items()
               for r in effect_rows(frames, ev, k, game)]
    return pk, effects


def crosstab(df: pd.DataFrame) -> list[str]:
    """The current near helper against the path helper, per near group, with denominators."""
    lines = []
    for group in ("near_committed", "near_stunt", "near_ref"):
        sub = df[df[group]]
        st = sub["path_status"]
        helper = st == "helper"
        same = int((helper & (sub["path_slot"] == sub["near_slot"])).sum())
        lines.append(f"{group} ({len(sub)}): same player {same}, different player "
                     f"{int((helper & (sub['path_slot'] != sub['near_slot'])).sum())}, nobody in "
                     f"the path {int((st == 'none').sum())}, occupied from the start "
                     f"{int((st == 'occupied').sum())}, no 2.0 s window "
                     f"{int((st == 'no_window').sum())}")
    c = df[df["near_committed"]]
    f = c[c["near_follower"]]
    f_same = int(((f["path_status"] == "helper") & (f["path_slot"] == f["near_slot"])).sum())
    lines.append(f"followers among the near_committed helpers: {len(f)} of {len(c)}; of them the "
                 f"path helper is the same player in {f_same}")
    ok = df[df["path_status"] != "no_window"]
    n = {key: int((ok["path_status"] == key).sum()) for key in ("helper", "none", "occupied")}
    lines.append(f"all drives with the window: {len(ok)}; path helper {n['helper']} (committed "
                 f"{int(ok['path_committed'].sum())}, recovered "
                 f"{int((ok['path_stance'] == 'recovered').sum())}, no raw man "
                 f"{int((ok['path_man_status'] == 'no_man').sum())}), nobody {n['none']}, "
                 f"occupied {n['occupied']}")
    return lines


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--root", type=Path, default=DATA)
    parser.add_argument("--cache", type=Path, default=ROOT / "data" / "interim")
    parser.add_argument("--out", type=Path, default=ROOT / "reports")
    args = parser.parse_args()
    ds = Dataset(args.root)
    per_game = [game_rows(ds, g, args.cache) for g in ds.game_ids]
    df = pd.concat([pk for pk, _ in per_game], ignore_index=True)
    df.to_csv(args.out / "path_help.csv", index=False)
    print("\n".join(crosstab(df)))
    effects = pd.DataFrame([r for _, rows in per_game for r in rows])
    summary = pd.concat([summarise(effects[effects["comparison"] == name].drop(
        columns="comparison")).assign(comparison=name) for name in COMPARISONS],
        ignore_index=True)
    summary.to_csv(args.out / "path_help_effect_summary.csv", index=False)
    show = summary[(summary["stratum"] == "all") & summary["measure"].isin(SHOWN)]
    with pd.option_context("display.width", 200, "display.float_format", "{:+.3f}".format):
        print(show[["comparison", "measure", "n_committed", "n_ref", "committed", "ref", "diff",
                    "ci_low", "ci_high", "reading", "games_expected_dir"]].to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
