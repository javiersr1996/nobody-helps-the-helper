"""The page's two drives, as tracking: the hook and its contrast (20.q, step 2).

Usage: uv run --extra figures python scripts/help_scenes.py [--root DIR] [--cache DIR]
                                                           [--effect FILE] [--out FILE]

Sibling of `scripts/wind_scenes.py` (which stays, for the old figure 1 and the memoria), for
the README's own story. Two drives, each chosen by a rule and never by look, each from its
drive's start to the first shot of its chance, in the DRIVE FRAME (the attacking frame mirrored
in y by `help_table`'s `flip`, so the handler's lateral motion goes to +y; x is never mirrored):

  hook      figure 2's rule, imported from `help_figures.kickout_three_candidates`: the first
            committed near help, in game order, whose first shot is a three after a kick-out
            pass from the handler to the shooter. Plus D2 below. It must be
            drive-114243-2-7, figure 2's drive; the rule is not tuned to make it so.
  contrast  games in `game_ids` order, drives in the game's order: the first `near_ref` drive
            (the nearest defender stays home) that ends shotNearBasket and whose chance's first
            shot from the drive's start is the handler's own. Plus D2 below.

D2 (decided 2026-11-02): only the STORY players have to be DETECTED on every frame from the
drive's start to the shot: the handler, his defender, the helper (the off-ball defender
nearest the ball at the start), the shooter and the shooter's nearest defender (the provider's
`closestDefId`). The others may be extrapolated; each frame says which players are detected so
the page can draw the rest pale. On top of D2 the window must be contiguous inside one chance
with the same ten players, and it reaches at least to 1.0 s (the help moment), so a shot sooner
than that still ships the frames the help step is read from; `shot_index` says where the shot is.

Per frame: x, y of the ten (slots 0-4 attack, 5-9 defence), the ball (x, y, z) and a detected
flag per slot. Roles: handler, handler_def, helper, left (the helper's raw man), shooter,
shooter_def, others. The help, pass and shot are frame indices into the scene. No player id
is written.

Refused (ValueError) unless, recomputed off the scene's own arrays:
  - the help step equals `near_committed_table`'s `helper_help_move` (TOLERANCE_FT);
  - the group is the rule's (committed for the hook, the near reference for the contrast), as
    `near_help_effect.csv` has it;
  - seconds to the shot and the shot clock at it equal `near_help_effect.csv`'s `secs` and
    `clock` for that drive;
  - the tracked distance between the shooter and his nearest defender at the shot is within
    OPEN_TOLERANCE_FT of the CSV's `open`.

Prints the first ten candidates of each rule and the per-game counts of each condition.
Writes {out} (default `reports/help_scenes.json`).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from help_figures import KICKOUT_END, kickout_three_candidates
from wind_scenes import ROUND_DECIMALS, TOLERANCE_FT, _round, helper_move, near_committed_table

from scbasket.court import HOOP_X
from scbasket.frames import N_SIDE, GameFrames, get_or_build
from scbasket.help_kinds import MOVE_FRAMES, drive_kinds, kind_help_table
from scbasket.io import Dataset
from scbasket.rotation import _window_end
from scbasket.wind import FPS, _row_of, help_table

#: How far the tracked shooter-to-defender distance may be from the CSV's `open`, in feet.
OPEN_TOLERANCE_FT = 0.05
#: How far a seconds or shot-clock value may be from the CSV's (both are written at full precision).
SECS_TOLERANCE = 1e-6
CONTRAST_END = "shotNearBasket"
STORY = ("handler", "handler_def", "helper", "shooter", "shooter_def")
HOOK_CONDITIONS = ("committed", "candidate", "window", "story_detected", "all")
CONTRAST_CONDITIONS = ("near_ref", "rim", "handlers_shot", "window", "story_detected", "all")


def first_shot(ev: dict, d) -> pd.Series | None:
    """The chance's first shot at or after the drive's start frame, or None."""
    mine = ev["shots"][(ev["shots"]["chanceId"] == d.chanceId)
                       & (ev["shots"]["startFrame"] >= d.startFrame)]
    return None if not len(mine) else mine.sort_values("startFrame").iloc[0]


def contrast_candidates(ev: dict, near: pd.DataFrame, game: int) -> list[dict]:
    """Near-reference drives (the nearest defender stays home), in the game's drive order,
    ending shotNearBasket, whose chance's first shot from the drive's start is the handler's."""
    ref = set(near.loc[~near["has_helper"].astype(bool), "drive_id"])
    found = []
    for d in ev["drives"].itertuples(index=False):
        if d.id not in ref or d.endType != CONTRAST_END:
            continue
        s = first_shot(ev, d)
        if s is None or int(s["shooterId"]) != int(d.ballhandlerId):
            continue
        found.append({"game": int(game), "drive_id": d.id, "start_frame": int(d.startFrame),
                      "shot_frame": int(s["startFrame"]), "shooter_id": int(s["shooterId"]),
                      "handler_id": int(d.ballhandlerId), "pass_frame": None,
                      "closest_def_dist": float(s["closestDefDist"]),
                      "closest_def_id": int(s["closestDefId"]), "made": bool(s["outcome"]),
                      "shot_clock": float(s["shotClock"]), "three": bool(s["three"])})
    return found


def scene_end(r0: int, r1: int) -> int:
    """Last row of the scene: the shot, or the help moment (1.0 s) if the shot comes sooner."""
    return max(r1, r0 + MOVE_FRAMES)


def window_ok(frames: GameFrames, r0: int, r1: int) -> bool:
    """The scene's rows are contiguous, in one chance, with the same ten players throughout."""
    if r0 < 0 or r1 < r0:
        return False
    end = scene_end(r0, r1)
    if _window_end(frames, r0, end - r0) < end:
        return False
    same = slice(r0, end + 1)
    return bool((frames.off_ids[same] == frames.off_ids[r0]).all()
                and (frames.def_ids[same] == frames.def_ids[r0]).all())


def story_roles(frames: GameFrames, row: pd.Series, cand: dict, r0: int, r1: int) -> dict | None:
    """The five story players' slots (0-9), or None when the shooter or his defender is not
    on the floor. The handler, his defender and the helper are the table row's."""
    shooter = np.flatnonzero(frames.off_ids[r1] == cand["shooter_id"])
    shooter_def = np.flatnonzero(frames.def_ids[r1] == cand["closest_def_id"])
    if not len(shooter) or not len(shooter_def):
        return None
    handler = int(row["handler_slot"])
    if int(frames.off_ids[r0][handler]) != cand["handler_id"]:
        return None
    return {"handler": handler, "handler_def": N_SIDE + int(row["handler_def_slot"]),
            "helper": N_SIDE + int(row["helper_def_slot"]), "left": int(row["left_slot"]),
            "shooter": int(shooter[0]), "shooter_def": N_SIDE + int(shooter_def[0])}


def story_detected(frames: GameFrames, roles: dict, r0: int, r1: int) -> bool:
    """D2: the story players are DETECTED on every frame from the drive's start to the shot."""
    slots = sorted({roles[k] for k in STORY})
    return bool(frames.detected[r0:r1 + 1][:, slots].all())


def judge(frames: GameFrames, row: pd.Series, cand: dict) -> dict:
    """Which conditions after the candidate rule one candidate meets, and its roles."""
    r0 = _row_of(frames.frame_idx, cand["start_frame"])
    r1 = _row_of(frames.frame_idx, cand["shot_frame"])
    window = window_ok(frames, r0, r1)
    roles = story_roles(frames, row, cand, r0, r1) if window else None
    detected = bool(roles is not None and story_detected(frames, roles, r0, r1))
    return {"window": window and roles is not None, "story_detected": detected,
            "roles": roles, "r0": r0, "r1": r1}


def build_scene(frames: GameFrames, row: pd.Series, cand: dict, met: dict, kind: str) -> dict:
    """One drive as a replayable clip in the drive frame, from the cache rows of its window."""
    r0, r1, roles = met["r0"], met["r1"], met["roles"]
    rows = slice(r0, scene_end(r0, r1) + 1)
    mirror = np.array([1.0, float(row["flip"])])
    xy = frames.xy[rows].astype(np.float64) * mirror
    ball = frames.ball[rows].astype(np.float64) * np.array([*mirror, 1.0])
    detected = frames.detected[rows]
    story = sorted({roles[k] for k in STORY})
    others = [s for s in range(2 * N_SIDE) if s not in story]
    return {
        "kind": kind,
        "game": cand["game"],
        "drive_id": cand["drive_id"],
        "group": "committed" if bool(row["has_helper"]) else "ref",
        "end_type": row["end_type"],
        "flip": float(row["flip"]),
        "start_frame": cand["start_frame"],
        "shot_frame": cand["shot_frame"],
        "n_frames": len(xy),
        "shot_index": r1 - r0,
        "help_index": MOVE_FRAMES,
        "pass_index": (None if cand["pass_frame"] is None
                       else cand["pass_frame"] - cand["start_frame"]),
        "seconds_to_shot": (r1 - r0) / FPS,
        "shot_clock": cand["shot_clock"],
        "three": cand.get("three", True),  # the hook rule is a three
        "made": cand["made"],
        "open_ft": cand["closest_def_dist"],
        "help_step_ft": float(row["helper_help_move"]),
        "roles": {**roles, "story": story, "others": others},
        "undetected_frames": {
            "story": int((~detected[:r1 - r0 + 1][:, story]).any(axis=1).sum()),
            "others": int((~detected[:r1 - r0 + 1][:, others]).any(axis=1).sum()),
        },
        "xy": _round(xy),
        "ball": _round(ball),
        "detected": detected.astype(int).tolist(),
    }


def check_scene(scene: dict, row: pd.Series, effect: pd.Series, kind: str) -> None:
    """Refuse a scene that disagrees with the tables it is held to, recomputed off its arrays."""
    xy = np.asarray(scene["xy"], dtype=float)
    roles = scene["roles"]
    shot = scene["shot_index"]
    bad = []
    want_group = "committed" if kind == "hook" else "ref"
    if bool(row["has_helper"]) != (kind == "hook"):
        bad.append(f"near_committed_table says has_helper {bool(row['has_helper'])}")
    if effect["group"] != want_group:
        bad.append(f"near_help_effect.csv group {effect['group']!r}, the rule's {want_group!r}")
    step = helper_move(xy, roles["helper"], roles["handler"])
    if abs(step - float(row["helper_help_move"])) > TOLERANCE_FT:
        bad.append(f"helper_help_move: scene {step:.3f} vs near_committed_table "
                   f"{float(row['helper_help_move']):.3f}")
    secs = shot / FPS
    if abs(secs - float(effect["secs"])) > SECS_TOLERANCE:
        bad.append(f"secs: scene {secs} vs near_help_effect.csv {effect['secs']}")
    if abs(scene["shot_clock"] - float(effect["clock"])) > SECS_TOLERANCE:
        bad.append(f"clock: scene {scene['shot_clock']} vs near_help_effect.csv {effect['clock']}")
    tracked = float(np.linalg.norm(xy[shot, roles["shooter"]] - xy[shot, roles["shooter_def"]]))
    if abs(tracked - float(effect["open"])) > OPEN_TOLERANCE_FT:
        bad.append(f"open: tracked {tracked:.3f} ft vs near_help_effect.csv {effect['open']:.3f}")
    if bad:
        raise ValueError(f"scene {scene['drive_id']} disagrees with its tables: " + "; ".join(bad))


def run(ds: Dataset, cache: Path, effect: pd.DataFrame) -> tuple[dict, list[str]]:
    """Both scenes and the lines to print, over `ds.game_ids` in order."""
    effect = effect.set_index("drive_id")
    chosen: dict[str, dict | None] = {"hook": None, "contrast": None}
    listed: dict[str, list[str]] = {"hook": [], "contrast": []}
    counts: dict[str, list[dict]] = {"hook": [], "contrast": []}
    for game in ds.game_ids:
        frames = get_or_build(ds, game, cache)
        ev = ds.events(game)
        table = help_table(frames, ev["drives"])
        kinds = drive_kinds(frames, ev["drives"], table)
        # committed rows as the page's analysis has them; the stay-home reference beside them
        reference = kind_help_table(frames, table, kinds, "near_committed", "near_ref", "near")
        near = pd.concat([near_committed_table(frames, ev["drives"], table),
                          reference[~reference["has_helper"].astype(bool)]], ignore_index=True)
        by_id = near.set_index("drive_id")
        pools = {"hook": kickout_three_candidates(ev, kinds, game),
                 "contrast": contrast_candidates(ev, near, game)}
        n_drives = {"hook": int(near["has_helper"].astype(bool).sum()),
                    "contrast": int((~near["has_helper"].astype(bool)).sum())}
        for kind, cands in pools.items():
            tally = {"game": int(game), "pool": n_drives[kind], "candidates": len(cands),
                     "window": 0, "story_detected": 0}
            for cand in cands:
                row = by_id.loc[cand["drive_id"]].copy()
                row["drive_id"] = cand["drive_id"]
                met = judge(frames, row, cand)
                tally["window"] += met["window"]
                tally["story_detected"] += met["story_detected"]
                if len(listed[kind]) < 10:
                    listed[kind].append(
                        f"{cand['drive_id']} {(cand['shot_frame'] - cand['start_frame']) / FPS:.2f}"
                        f" s, window {'yes' if met['window'] else 'no'}, story detected "
                        f"{'yes' if met['story_detected'] else 'no'}")
                if chosen[kind] is None and met["story_detected"]:
                    scene = build_scene(frames, row, cand, met, kind)
                    check_scene(scene, row, effect.loc[cand["drive_id"]], kind)
                    chosen[kind] = scene
            counts[kind].append(tally)
    lines = []
    for kind, title in (("hook", "hook (figure 2's rule + D2)"),
                        ("contrast", "contrast (near_ref, rim, the handler's own shot + D2)")):
        lines.append(f"first ten candidates, {title}:")
        lines += [f"  {i:2d} {s}" for i, s in enumerate(listed[kind], start=1)]
        lines.append(f"per game, {kind}: pool = "
                     f"{'committed near helps' if kind == 'hook' else 'near_ref drives'}")
        lines += ["  " + ", ".join(f"{k} {v}" for k, v in t.items()) for t in counts[kind]]
        scene = chosen[kind]
        lines.append(f"{kind} picks: " + ("NOTHING" if scene is None else
                     f"{scene['drive_id']}, {scene['seconds_to_shot']:.2f} s, ends "
                     f"{scene['end_type']}, shot clock {scene['shot_clock']:.2f}, open "
                     f"{scene['open_ft']:.2f} ft, help step {scene['help_step_ft']:.2f} ft, "
                     f"undetected frames story/others {scene['undetected_frames']['story']}/"
                     f"{scene['undetected_frames']['others']}"))
    payload = {"hoop_x": HOOP_X, "fps": FPS, "round_decimals": ROUND_DECIMALS,
               "hook_end": KICKOUT_END, "contrast_end": CONTRAST_END,
               "selection": counts, "hook": chosen["hook"], "contrast": chosen["contrast"]}
    return payload, lines


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--root", type=Path, default=Path("data/raw/opendata-basketball"))
    parser.add_argument("--cache", type=Path, default=Path("data/interim"))
    parser.add_argument("--effect", type=Path, default=Path("reports/near_help_effect.csv"))
    parser.add_argument("--out", type=Path, default=Path("reports/help_scenes.json"))
    args = parser.parse_args()
    payload, lines = run(Dataset(args.root), args.cache, pd.read_csv(args.effect))
    print("\n".join(lines))
    if payload["hook"] is None or payload["contrast"] is None:
        print("a rule found no drive; nothing written", file=sys.stderr)
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload), encoding="utf-8")
    print(f"wrote {args.out} ({args.out.stat().st_size / 1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
