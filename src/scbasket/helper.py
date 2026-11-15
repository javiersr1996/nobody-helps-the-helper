"""The coach's helper: the defender who gets into the driver's path to the rim.

The rule was written against one coach's blind labels (40 drives; `scripts/coach_helper.py`
scores it, `scripts/label_agreement.py` scores the rules it replaced). His definition: the
helper is the defender who positions himself in the ball handler's path to the rim to stop the
penetration; pick-and-roll coverage (hedge, show, drop, switch) is not a help.

    from scbasket import Dataset, coach_helper_table
    from scbasket.frames import get_or_build

    ds = Dataset("data/raw/opendata-basketball")
    game = ds.game_ids[0]
    table = coach_helper_table(get_or_build(ds, game, "data/interim"), ds.events(game))

Definition (positions and distances, plus the provider's pick events; no outcome column):

- **Window.** From the drive's start frame to the first pass or shot of the chance from the
  start (the ball leaves the driver: there is no penetration left to stop), capped at
  `cap_frames` and cut where the cache stops being contiguous inside the chance. No minimum
  length; the length is written (`window_s`).
- **Eligible.** The four defenders who are not the handler's matchup at the start (with
  fallback, as in `help_kinds`), minus the SCREENER'S DEFENDER of every pick of the chance
  whose ball handler is the driver, from PICK_BEFORE_FRAMES before the start to the window's
  end: his move is the coverage of the screen, not a help.
- **In the path.** `in_path`: in front of the handler on his segment to the hoop, within
  `width_ft` of the segment and within `width_ft` of the handler (PATH_FT, no new width).
- **Gets in.** Not in the path at the start frame, in it at a later frame of the window. With
  `step_ft` > 0 he must also have moved at least `step_ft` toward the handler (the near help's
  `_projection`, best frame up to his entry) by the frame he gets in.
- **The helper.** Among those who get in, `choice`: "closest", the one who comes closest to the
  segment while in the path; "first", the earliest to get in (ties by the closest). `status`
  "helper"; "occupied" when an eligible defender is in the path from the start and nobody gets
  in; "none" otherwise.

- **On time or late** (v2, 2026-11-15, from the coach's review of the rule's picks: "the good
  help stops the drive before the attacker steps into the key"; fixed before any round-2
  label). The driver STEPS INTO THE KEY at the first frame of the window at which his tracked
  position is inside the FIBA free-throw lane of the attacked basket (`in_key`: the 4.9 m by
  5.8 m rectangle from the baseline to the free-throw line, `court.FIBA`, lines included).
  A helper whose entry frame is AFTER that frame is "late"; otherwise, and when the driver
  never steps into the key in the window, "on_time". A driver who starts the drive inside the
  key makes every help late. The timing never changes who the helper is.

`FROZEN` is the cell fixed on the dev half of the labels before the held-out half was scored:
5.0 s, no step, closest. A definition, never a detector: it measures positions, not intentions.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from scbasket.court import FIBA
from scbasket.frames import N_SIDE, GameFrames
from scbasket.help_kinds import MOVE_FRAMES, PATH_FT, drive_kinds
from scbasket.rotation import _projection, _window_end
from scbasket.wind import FPS, HOOP, _row_of, help_table

PICK_BEFORE_FRAMES = MOVE_FRAMES
CHOICES = ("first", "closest")
STATUSES = ("helper", "occupied", "none")
TIMINGS = ("on_time", "late")


@dataclass(frozen=True)
class Params:
    cap_frames: int
    step_ft: float
    choice: str
    width_ft: float = PATH_FT


FROZEN = Params(cap_frames=int(5.0 * FPS), step_ft=0.0, choice="closest")


def name(p: Params) -> str:
    return (f"cap {p.cap_frames / FPS:.1f}s, step {p.step_ft:.0f} ft, {p.choice}"
            + ("" if p.width_ft == PATH_FT else f", width {p.width_ft:.0f} ft"))


def in_path(xy: np.ndarray, r0: int, handler: int, defenders: list[int], n: int,
            lane_ft: float = PATH_FT, reach_ft: float = PATH_FT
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


def first_frames(ev: dict, d) -> tuple[int | None, int | None]:
    """The chance's first pass and first shot start frames at or after the drive's start."""
    out = []
    for table in (ev["passes"], ev["shots"]):
        mine = table[(table["chanceId"] == d.chanceId) & (table["startFrame"] >= d.startFrame)]
        out.append(int(mine["startFrame"].min()) if len(mine) else None)
    return out[0], out[1]


def helper_in_window(xy: np.ndarray, r0: int, n: int, handler: int, eligible: list[int],
                     p: Params = FROZEN) -> tuple[str, int, int]:
    """(status, defender slot or -1, entry frame from r0 or -1) over frames r0..r0+n."""
    if n < 1 or not eligible:
        return "none", -1, -1
    inside, seg = in_path(xy, r0, handler, eligible, n, p.width_ft, p.width_ft)
    gets_in = inside[1:].any(axis=0) & ~inside[0]
    entry = np.where(gets_in, inside[1:].argmax(axis=0) + 1, -1)
    if p.step_ft > 0:
        for i, s in enumerate(eligible):
            if gets_in[i]:
                step = max(_projection(xy[r0, N_SIDE + s], xy[r0 + t, N_SIDE + s],
                                       xy[r0 + t, handler]) for t in range(1, entry[i] + 1))
                gets_in[i] = step >= p.step_ft
    if not gets_in.any():
        return ("occupied" if inside[0].any() else "none"), -1, -1
    closest = np.where(inside, seg, np.inf).min(axis=0)
    if p.choice == "closest":
        order = np.lexsort((entry, closest))
    else:
        order = np.lexsort((closest, entry))
    i = next(int(i) for i in order if gets_in[i])
    return "helper", eligible[i], int(entry[i])


def in_key(p: np.ndarray) -> np.ndarray:
    """Whether positions `p` (..., 2), in the attacking frame, are inside the FIBA key."""
    x, y = p[..., 0], p[..., 1]
    return ((x >= -FIBA.half_length_ft) & (x <= -FIBA.half_length_ft + FIBA.paint_length_ft)
            & (np.abs(y) <= FIBA.paint_half_width_ft))


def key_frame(xy: np.ndarray, r0: int, n: int, handler: int) -> int:
    """First frame from r0 (0..n) at which the handler is inside the key, or -1."""
    hit = np.flatnonzero(in_key(xy[r0:r0 + n + 1, handler]))
    return int(hit[0]) if len(hit) else -1


def timing(entry: int, key: int) -> str | None:
    """"late" when the helper gets in after the driver stepped into the key; None without a
    helper."""
    if entry < 0:
        return None
    return "late" if 0 <= key < entry else "on_time"


def window_frames(frames: GameFrames, ev: dict, d, r0: int, cap: int) -> int:
    """Frames from r0 to the window's end (see the module docstring)."""
    end = cap
    for f in first_frames(ev, d):
        if f is not None:
            end = min(end, f - int(d.startFrame))
    return max(0, min(end, _window_end(frames, r0, max(end, 0)) - r0))


def screener_defenders(frames: GameFrames, picks: pd.DataFrame, d, r0: int, n: int,
                       handler: int) -> list[int]:
    """Slots of the screeners' defenders on the driver's picks of the chance in the window."""
    sf = int(d.startFrame)
    mine = picks[(picks["chanceId"] == d.chanceId)
                 & (picks["ballhandlerId"] == frames.off_ids[r0, handler])
                 & (picks["frame"] >= sf - PICK_BEFORE_FRAMES) & (picks["frame"] <= sf + n)]
    ids = [int(x) for x in frames.def_ids[r0]]
    return sorted({ids.index(int(x)) for x in mine["screenerDefId"].dropna() if int(x) in ids})


def drive_rows(frames: GameFrames, ev: dict, kinds: pd.DataFrame,
               params: tuple[Params, ...], wanted: set[str] | None = None) -> list[dict]:
    """One row per (drive of `kinds` in `wanted`, parameter cell)."""
    xy = frames.xy.astype(np.float64)
    drives = ev["drives"].set_index("id")
    rows = []
    for k in kinds.itertuples(index=False):
        if wanted is not None and k.drive_id not in wanted:
            continue
        d = drives.loc[k.drive_id]
        r0 = _row_of(frames.frame_idx, int(k.start_frame))
        s, hd = int(k.handler_slot), int(k.handler_def_slot)
        for p in params:
            n = window_frames(frames, ev, d, r0, p.cap_frames)
            scr = screener_defenders(frames, ev["picks"], d, r0, n, s)
            eligible = [x for x in range(N_SIDE) if x != hd and x not in scr]
            status, slot, entry = helper_in_window(xy, r0, n, s, eligible, p)
            key = key_frame(xy, r0, n, s)
            rows.append({"drive_id": k.drive_id, "game": int(k.game), "cell": name(p),
                         "handler_slot": s, "handler_def_slot": hd, "window_s": n / FPS,
                         "screener_defs": " ".join(str(N_SIDE + x) for x in scr),
                         "status": status, "slot": slot,
                         "defender_index": N_SIDE + slot if slot >= 0 else None,
                         "entry_s": entry / FPS if entry >= 0 else None,
                         "key_s": key / FPS if key >= 0 else None,
                         "timing": timing(entry, key)})
    return rows


def coach_helper_table(frames: GameFrames, ev: dict, params: Params = FROZEN) -> pd.DataFrame:
    """One row per drive of one game: who gets into the driver's path, under `params`.

    `frames` is the game's cache (`scbasket.frames.get_or_build`), `ev` its events
    (`Dataset.events`). Columns: `drive_id`, `game`, `cell` (the parameters' name),
    `handler_slot` and `handler_def_slot` (0-4), `window_s`, `screener_defs` (the excluded
    defenders, as player indices 5-9), `status` ("helper", "occupied" or "none"), `slot` (the
    helper's defender slot 0-4, or -1), `defender_index` (5 + slot, or None), `entry_s`
    (seconds from the drive's start to the frame he gets in, or None), `key_s` (seconds to the
    frame the driver steps into the key, or None) and `timing` ("on_time", "late" or None).
    """
    kinds = drive_kinds(frames, ev["drives"], help_table(frames, ev["drives"]))
    return pd.DataFrame(drive_rows(frames, ev, kinds, (params,)))
