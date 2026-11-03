"""Javier's labelling sample: 40 drives for the page, and every rule's pick, fixed before labels.

Usage: uv run python scripts/label_sample.py [--root DIR] [--cache DIR] [--out DIR]

Why (2026-11-03): the entry is rebuilt around "Who is the helper?" with Javier's labels as
ground truth. The page shows him the drives with nothing from any rule; the rules' picks go
to a separate key, written and committed BEFORE any label exists, so agreement is measured
against picks that could not have been tuned to him.

- **Universe.** The drives of `help_kinds.drive_kinds` over `ds.game_ids` in order, the same
  618 that `path_landmark.py` reads (reports/path_landmark.csv), with no exclusions.
- **Sample.** N_SAMPLE drawn uniformly without replacement by `numpy.random.default_rng(SEED)`
  `.choice`; ids "J01".."J40" in the drawn order.
- **Clip.** From 0.5 s (PRE_FRAMES) before the drive's start to the chance's first pass or shot
  from the start plus 0.4 s (POST_FRAMES), capped at 5.0 s (CAP_FRAMES) after the start, and
  cut where the cache stops being contiguous, leaves the chance or changes a player.
- **Page file** (`label_sample.json`): positions, detected flags, sides, the handler, the
  start / pass / shot indices and a meta block. Nothing from any rule, matchup or role beyond
  the handler. Player index p: 0-4 the offense, 5-9 the defense (the cache's slots).
- **Key file** (`label_sample_key.json`): per id the drive id and, by the same player index,
  the defender each rule picks and when it fires (seconds from the drive's start, and the page
  frame index): `current` (`help_kinds`' near help, stance at 2.0 s), `path_2s`
  (`path_help.py`), and at each landmark of `path_landmark.py` (1.0 and 1.5 s) its current
  and path rules read on frames up to L. "Fires": the first frame the rule's step is met (the
  near move reaches NEAR_STEP_FT; the path helper is in the path).
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from path_help import in_path, path_kinds
from path_landmark import LANDMARKS, landmark_rows

from scbasket.court import HOOP_X
from scbasket.frames import N_SIDE, GameFrames, get_or_build
from scbasket.help_kinds import MOVE_FRAMES, NEAR_STEP_FT, drive_kinds
from scbasket.io import Dataset
from scbasket.quality import COURT_LENGTH_FT, COURT_WIDTH_FT
from scbasket.rotation import _projection
from scbasket.wind import FPS, _row_of, help_table

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "raw" / "opendata-basketball"
SEED = 20261103
N_SAMPLE = 40
PRE_FRAMES = int(0.5 * FPS)
POST_FRAMES = int(0.4 * FPS)
CAP_FRAMES = int(5.0 * FPS)

META = {
    "units": "ft",
    "fps": FPS,
    "court": {"length_ft": COURT_LENGTH_FT, "width_ft": COURT_WIDTH_FT},
    "attacked_rim_xy": [HOOP_X, 0.0],
    "frame": ("origin at the centre of the court; x along the court, the attacked rim at "
              "negative x; y across it, the attacking team's left at positive y. Every drive is "
              "rotated 180 degrees about the centre when its offense attacks the other basket, "
              "so the attacked rim is always the one at (-40.76, 0); left and right are kept."),
    "players": "index 0-4 the offense, 5-9 the defense; the same index all through a drive",
    "frames": ("players_xy[frame][index] = [x, y]; ball_xy[frame] = [x, y] or null; "
               "detected[frame][index] = 1 when tracked, 0 when the provider extrapolated"),
}
PAGE_DRIVE_FIELDS = ("id", "fps", "n_frames", "drive_start_index", "pass_index", "shot_index",
                     "players", "ball_xy", "players_xy", "detected")


def sample_order(n_universe: int, seed: int = SEED, k: int = N_SAMPLE) -> list[int]:
    """Positions into the universe, in the drawn order."""
    return [int(i) for i in np.random.default_rng(seed).choice(n_universe, k, replace=False)]


def first_frames(ev: dict, d) -> tuple[int | None, int | None]:
    """The chance's first pass and first shot start frames at or after the drive's start."""
    out = []
    for table in (ev["passes"], ev["shots"]):
        mine = table[(table["chanceId"] == d.chanceId) & (table["startFrame"] >= d.startFrame)]
        out.append(int(mine["startFrame"].min()) if len(mine) else None)
    return out[0], out[1]


def clip_rows(frames: GameFrames, r0: int, end_offset: int) -> tuple[int, int]:
    """First and last cache row of the clip around r0 (see the module docstring)."""
    def same(a: int, b: int) -> bool:
        return (frames.frame_idx[b] - frames.frame_idx[a] == b - a
                and frames.chance_idx[a] == frames.chance_idx[b]
                and (frames.off_ids[a] == frames.off_ids[b]).all()
                and (frames.def_ids[a] == frames.def_ids[b]).all())
    lo = r0
    while lo - 1 >= 0 and r0 - (lo - 1) <= PRE_FRAMES and same(lo - 1, r0):
        lo -= 1
    hi = r0
    while hi + 1 < len(frames) and hi + 1 - r0 <= end_offset and same(r0, hi + 1):
        hi += 1
    return lo, hi


def _r(v: float) -> float | None:
    return None if not math.isfinite(v) else round(float(v), 1)


def page_drive(frames: GameFrames, ev: dict, d, handler: int, pid: str) -> tuple[dict, int]:
    """One drive of the page file, and its drive-start index (for the key)."""
    r0 = _row_of(frames.frame_idx, int(d.startFrame))
    first_pass, first_shot = first_frames(ev, d)
    events = [f for f in (first_pass, first_shot) if f is not None]
    end = min(min(events) - int(d.startFrame) + POST_FRAMES, CAP_FRAMES) if events else CAP_FRAMES
    lo, hi = clip_rows(frames, r0, end)
    start_i = r0 - lo

    def index(frame: int | None) -> int | None:
        if frame is None:
            return None
        i = frame - int(d.startFrame) + start_i
        return i if 0 <= i <= hi - lo else None

    xy = frames.xy[lo:hi + 1].astype(np.float64)
    ball = frames.ball[lo:hi + 1, :2].astype(np.float64)
    return {
        "id": pid, "fps": FPS, "n_frames": hi - lo + 1, "drive_start_index": start_i,
        "pass_index": index(first_pass), "shot_index": index(first_shot),
        "players": [{"index": p, "side": "offense" if p < N_SIDE else "defense",
                     "handler": p == handler} for p in range(2 * N_SIDE)],
        "ball_xy": [None if not np.isfinite(b).all() else [_r(b[0]), _r(b[1])] for b in ball],
        "players_xy": [[[_r(p[0]), _r(p[1])] for p in f] for f in xy],
        "detected": frames.detected[lo:hi + 1].astype(int).tolist(),
    }, start_i


def _pick(slot: int, fires: int | None, start_i: int, def_ids: np.ndarray, **extra) -> dict:
    if slot < 0:
        return {"defender_index": None, "def_id": None, "fires_s": None, "fires_index": None,
                **extra}
    return {"defender_index": N_SIDE + slot, "def_id": int(def_ids[slot]),
            "fires_s": None if fires is None else fires / FPS,
            "fires_index": None if fires is None else start_i + fires, **extra}


def _first_step(xy: np.ndarray, r0: int, defender: int, handler: int) -> int | None:
    """First frame (1..MOVE_FRAMES) at which the near move reaches NEAR_STEP_FT."""
    for t in range(1, MOVE_FRAMES + 1):
        if _projection(xy[r0, N_SIDE + defender], xy[r0 + t, N_SIDE + defender],
                       xy[r0 + t, handler]) >= NEAR_STEP_FT:
            return t
    return None


def _first_in_path(xy: np.ndarray, r0: int, handler: int, defender: int, n: int) -> int | None:
    inside, _ = in_path(xy, r0, handler, [defender], n)
    hit = np.flatnonzero(inside[1:, 0])
    return int(hit[0]) + 1 if len(hit) else None


def key_rules(frames: GameFrames, k, pk, lm: pd.DataFrame, start_i: int) -> dict:
    """Every rule's pick for one drive, by page player index."""
    xy = frames.xy.astype(np.float64)
    r0 = _row_of(frames.frame_idx, int(k.start_frame))
    s, near = int(k.handler_slot), int(k.near_slot)
    ids = frames.def_ids[r0]
    step = _first_step(xy, r0, near, s)
    near_class = (k.near_status if k.near_status != "ok" else "committed" if k.near_committed
                  else "stunt" if k.near_stunt else "stays_home" if k.near_ref else "between")
    out = {"current": _pick(near if near_class in ("committed", "stunt") else -1, step, start_i,
                            ids, candidate_index=N_SIDE + near, kind=near_class)}
    pslot = int(pk.path_slot) if pk.path_status == "helper" else -1
    out["path_2s"] = _pick(pslot, None if pslot < 0 else _first_in_path(xy, r0, s, pslot, 50),
                           start_i, ids, status=pk.path_status, stance=pk.path_stance or None)
    for L in LANDMARKS:
        row = lm[lm["landmark"] == L].iloc[0]
        key = f"landmark_{L / FPS:.1f}s"
        if row["alive_status"] != "alive":
            out[key] = {"alive_status": row["alive_status"]}
            continue
        moved = bool(row["near_move"] >= NEAR_STEP_FT)
        cur_class = ("committed" if row["cur_committed"] else "stunt" if moved
                     else "stays_home" if row["cur_ref"] else "between")
        lslot = int(row["path_slot"]) if row["path_status"] == "helper" else -1
        out[key] = {
            "alive_status": "alive",
            "current": _pick(near if moved else -1, step, start_i, ids,
                             candidate_index=N_SIDE + near, kind=cur_class),
            "path": _pick(lslot, None if lslot < 0 else _first_in_path(xy, r0, s, lslot, L),
                          start_i, ids, status=row["path_status"],
                          committed=bool(row["path_committed"])),
        }
    return out


def build(ds: Dataset, cache: Path) -> tuple[dict, dict]:
    """Both files' payloads."""
    universe = []  # (game, drive_kinds row, path_kinds row, landmark rows)
    context = {}
    for g in ds.game_ids:
        frames = get_or_build(ds, g, cache)
        ev = ds.events(g)
        kinds = drive_kinds(frames, ev["drives"], help_table(frames, ev["drives"]))
        pk = path_kinds(frames, kinds).set_index("drive_id")
        lm = pd.DataFrame(landmark_rows(frames, ev, kinds))
        context[g] = (frames, ev)
        for k in kinds.itertuples(index=False):
            universe.append((g, k, pk.loc[k.drive_id], lm[lm["drive_id"] == k.drive_id]))
    order = sample_order(len(universe))
    page = {"meta": {**META, "n_drives": len(order)}, "drives": []}
    key = {"seed": SEED, "n_universe": len(universe), "universe_positions": order, "drives": []}
    for n, i in enumerate(order, start=1):
        g, k, pkr, lm = universe[i]
        frames, ev = context[g]
        d = ev["drives"].set_index("id").loc[k.drive_id]
        d.name = k.drive_id
        pid = f"J{n:02d}"
        drive, start_i = page_drive(frames, ev, d, int(k.handler_slot), pid)
        page["drives"].append(drive)
        key["drives"].append({"id": pid, "drive_id": k.drive_id, "game": int(g),
                              "start_frame": int(k.start_frame),
                              "handler_index": int(k.handler_slot),
                              "handler_def_index": N_SIDE + int(k.handler_def_slot),
                              "rules": key_rules(frames, k, pkr, lm, start_i)})
    return page, key


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--root", type=Path, default=DATA)
    parser.add_argument("--cache", type=Path, default=ROOT / "data" / "interim")
    parser.add_argument("--out", type=Path, default=ROOT / "reports")
    args = parser.parse_args()
    page, key = build(Dataset(args.root), args.cache)
    page_path, key_path = args.out / "label_sample.json", args.out / "label_sample_key.json"
    page_path.write_text(json.dumps(page, separators=(",", ":")), encoding="utf-8")
    key_path.write_text(json.dumps(key, indent=1), encoding="utf-8")
    drives = page["drives"]
    n_pass = sum(x["pass_index"] is not None for x in drives)
    n_shot = sum(x["shot_index"] is not None for x in drives)
    n_neither = sum(x["pass_index"] is None and x["shot_index"] is None for x in drives)
    n_undet = sum(any(0 in f for f in x["detected"]) for x in drives)
    lengths = [x["n_frames"] for x in drives]
    print(f"wrote {page_path} ({page_path.stat().st_size / 1e6:.2f} MB) and {key_path}")
    print(f"{len(drives)} drives; a pass in the clip {n_pass}, a shot {n_shot}, neither "
          f"{n_neither}; an undetected player on some frame {n_undet}; frames "
          f"{min(lengths)}-{max(lengths)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
