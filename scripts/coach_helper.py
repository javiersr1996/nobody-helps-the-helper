"""The coach's helper, revised on his blind labels: who gets into the driver's path (21c).

Usage: uv run python scripts/coach_helper.py {dev,held_out,all} [--root D] [--cache D] [--out D]

Why (2026-11-03): Javier labelled 40 drives blind (reports/label_coach.json). His definition:
the helper is the defender who positions himself in the ball handler's path to the rim to stop
the penetration; pick-and-roll coverage (hedge, show, drop, switch) is not a help; when two
help, the first. No pre-label rule beats "always nobody" on exact agreement
(`label_agreement.py`). The rule below was written by looking at the DEV half only
(reports/label_split.json); its definition, parameters, tests and dev scores were committed
before `held_out` was run once.

The rule itself lives in `scbasket.helper` (`coach_helper_table`); this script scores it.

Definition (positions and distances, plus the provider's pick events; no outcome column):

- **Window.** From the drive's start frame to the first pass or shot of the chance from the
  start (the ball leaves the driver: there is no penetration left to stop), capped at
  CAP_FRAMES and cut where the cache stops being contiguous inside the chance. No minimum
  length; the length is written (`window_s`).
- **Eligible.** The four defenders who are not the handler's matchup at the start (with
  fallback, as in `help_kinds`), minus the SCREENER'S DEFENDER of every pick of the chance
  whose ball handler is the driver, from PICK_BEFORE_FRAMES before the start to the window's
  end: his move is the coverage of the screen, not a help.
- **In the path.** `helper.in_path`: in front of the handler on his segment to the hoop,
  within WIDTH_FT of the segment and within WIDTH_FT of the handler (PATH_FT, no new width).
- **Gets in.** Not in the path at the start frame, in it at a later frame of the window. With
  STEP_FT > 0 he must also have moved at least STEP_FT toward the handler (the near help's
  `_projection`, best frame up to his entry) by the frame he gets in.
- **The helper.** Among those who get in, CHOICE: "closest", the one who comes closest to the
  segment while in the path (`path_help`'s pick); "first", the earliest to get in (ties by
  the closest). `status` "helper"; "occupied" when an eligible defender is in the path from the
  start and nobody gets in; "none" otherwise.

Parameters, declared before the grid was scored: CAP_FRAMES in (2.0 s, 5.0 s), STEP_FT in
(0, NEAR_STEP_FT), CHOICE in ("first", "closest"); WIDTH_FT fixed at PATH_FT, with 5 and 8 ft
printed as a sensitivity of the frozen cell only. Frozen (`FROZEN`): the dev's best cell,
5.0 s, no step, closest (dev exact 16/20; next 15/20 at 2.0 s), written down in the commit
that adds this file, before `held_out` existed as a result. Read against his words on dev:
"first" takes, on J15 and J28, a defender the driver brushes past at the lane's edge before the
real help gets in (14/20); the 2 ft step, his "steps out to stop the penetration", removes the
standing defenders he rejected (J18, J24) but also three helps he was sure of (J08, J33, J35,
helpers who barely move toward the driver), so it is not required (14/20). Dev disagreements of
the frozen cell: J17, J18 (a defender ends up in the path, the coach sees no help), J23 (his
doubtful helper is a screener's defender), J24 (doubtful none, a defender waiting at the rim).

Modes. `dev`: the grid and the frozen cell on the 20 dev drives (reports/coach_helper_dev*.csv);
it never computes a held-out drive. `held_out`: the frozen cell on the 20 held-out drives, run
once (reports/coach_helper_held_out*.csv). `all`: the frozen cell on every drive of
`help_kinds.drive_kinds` (the 618 `label_sample.py` drew from), how many get a helper and the
agreement with the old rules (reports/coach_helper.csv), and since v2 the on-time / late split
of the helpers (`helper.timing`). No outcome is computed (21d).
"""

from __future__ import annotations

import argparse
import itertools
import json
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
import pandas as pd
from label_agreement import coach_pick, permutation, score, wilson
from path_help import path_kinds

from scbasket.frames import N_SIDE, get_or_build
from scbasket.help_kinds import NEAR_STEP_FT, drive_kinds
from scbasket.helper import CHOICES, FROZEN, STATUSES, TIMINGS, Params, drive_rows, name
from scbasket.io import Dataset
from scbasket.wind import FPS, help_table

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "raw" / "opendata-basketball"
REPORTS = ROOT / "reports"
SEED = 20261103
GRID = tuple(Params(cap, step, choice) for cap, step, choice in itertools.product(
    (int(2.0 * FPS), int(5.0 * FPS)), (0.0, NEAR_STEP_FT), CHOICES))
SENSITIVITY_WIDTH_FT = (5.0, 8.0)


def game_rows(ds: Dataset, game: int, cache: Path, params, wanted=None) -> list[dict]:
    frames = get_or_build(ds, game, cache)
    ev = ds.events(game)
    kinds = drive_kinds(frames, ev["drives"], help_table(frames, ev["drives"]))
    return drive_rows(frames, ev, kinds, params, wanted)


def labelled(ds: Dataset, cache: Path, ids: list[str], params) -> pd.DataFrame:
    """The rule's rows for the labelled drives `ids` (J-ids) only."""
    key = {d["id"]: d for d in json.loads(
        (REPORTS / "label_sample_key.json").read_text(encoding="utf-8"))["drives"]}
    by_drive = {key[j]["drive_id"]: j for j in ids}
    rows = []
    for g in sorted({key[j]["game"] for j in ids}):
        rows += game_rows(ds, g, cache, params, set(by_drive))
    df = pd.DataFrame(rows)
    df.insert(0, "id", df["drive_id"].map(by_drive))
    return df.sort_values(["cell", "id"]).reset_index(drop=True)


def scored(df: pd.DataFrame, labels: dict, ids: list[str], rng) -> list[dict]:
    """Scores of every cell of `df` on `ids`, with and without the doubtful labels."""
    coach = {j: coach_pick(labels[j]) for j in ids}
    out = []
    for cell, sub in df.groupby("cell", sort=False):
        picks = {r.id: (None if pd.isna(r.defender_index) else int(r.defender_index))
                 for r in sub.itertuples()}
        for pol in ("with_doubtful", "without_doubtful"):
            use = [j for j in ids if pol == "with_doubtful" or not labels[j]["doubtful"]]
            s = score(picks, coach, use)
            mean, pval = permutation(picks, coach, use, rng, s["exact"])
            row = {"cell": cell, "doubtful": pol, **s, "perm_mean": mean, "perm_p": pval}
            for m, n in (("exact", "n"), ("sens", "n_help"), ("spec", "n_none"),
                         ("ident", "n_both")):
                row[f"{m}_lo"], row[f"{m}_hi"] = wilson(s[m], s[n])
            out.append(row)
    return out


def _pct(k: int, n: int, lo: float, hi: float) -> str:
    if n == 0:
        return "  -/0"
    return f"{k:>2}/{n:<2} {100 * k / n:3.0f}% [{100 * lo:3.0f},{100 * hi:3.0f}]"


def score_lines(scores: list[dict]) -> list[str]:
    lines = []
    for r in scores:
        lines.append(f"  {r['cell']:32s} {r['doubtful']:16s} exact "
                     f"{_pct(r['exact'], r['n'], r['exact_lo'], r['exact_hi'])} (shuffled "
                     f"{r['perm_mean']:.1f}, p {r['perm_p']:.3f}) | sens "
                     f"{_pct(r['sens'], r['n_help'], r['sens_lo'], r['sens_hi'])} | spec "
                     f"{_pct(r['spec'], r['n_none'], r['spec_lo'], r['spec_hi'])} | ident "
                     f"{_pct(r['ident'], r['n_both'], r['ident_lo'], r['ident_hi'])}")
    return lines


def disagreements(df: pd.DataFrame, labels: dict) -> list[str]:
    lines = []
    for r in df.itertuples():
        coach = coach_pick(labels[r.id])
        mine = None if pd.isna(r.defender_index) else int(r.defender_index)
        if coach == mine:
            continue
        lab = labels[r.id]
        lines.append(f"  {r.id} coach {coach if coach is not None else 'none'}"
                     f"{' (doubtful)' if lab['doubtful'] else ''} | rule "
                     f"{mine if mine is not None else 'none'} ({r.status}"
                     f"{f', in at {r.entry_s:.2f} s' if mine is not None else ''}; window "
                     f"{r.window_s:.2f} s; screener defs [{r.screener_defs}]) | note: "
                     f"{lab['note'] or '-'}")
    return lines


def run_labelled(half: str, ds: Dataset, cache: Path, out: Path) -> None:
    labels = json.loads((REPORTS / "label_coach.json").read_text(encoding="utf-8"))["labels"]
    ids = json.loads((REPORTS / "label_split.json").read_text(encoding="utf-8"))[half]
    params = (GRID + tuple(replace(FROZEN, width_ft=w) for w in SENSITIVITY_WIDTH_FT)
              if half == "dev" else (FROZEN,))
    df = labelled(ds, cache, ids, params)
    rng = np.random.default_rng(SEED)
    scores = scored(df, labels, ids, rng)
    df.to_csv(out / f"coach_helper_{half}.csv", index=False)
    pd.DataFrame(scores).to_csv(out / f"coach_helper_{half}_scores.csv", index=False)
    coach = {j: coach_pick(labels[j]) for j in ids}
    n_none = sum(v is None for v in coach.values())
    print(f"{half}: {len(ids)} drives, coach {len(ids) - n_none} helps and {n_none} none; "
          f"always-none scores {n_none}/{len(ids)}; frozen cell: {name(FROZEN)} "
          f"({json.dumps(asdict(FROZEN))})")
    print("\n".join(score_lines(scores)))
    print(f"\ndisagreements of the frozen cell on {half}:")
    print("\n".join(disagreements(df[df["cell"] == name(FROZEN)], labels)))


def run_all(ds: Dataset, cache: Path, out: Path) -> None:
    rows, old = [], []
    for g in ds.game_ids:
        frames = get_or_build(ds, g, cache)
        ev = ds.events(g)
        kinds = drive_kinds(frames, ev["drives"], help_table(frames, ev["drives"]))
        rows += drive_rows(frames, ev, kinds, (FROZEN,))
        pk = path_kinds(frames, kinds)
        cur = (kinds["near_status"] == "ok") & (kinds["near_committed"] | kinds["near_stunt"])
        old.append(pd.DataFrame({
            "drive_id": kinds["drive_id"],
            "current": np.where(cur, N_SIDE + kinds["near_slot"], -1),
            "path_2s": np.where(pk["path_status"] == "helper", N_SIDE + pk["path_slot"], -1),
            "path_2s_status": pk["path_status"]}))
    df = pd.DataFrame(rows).merge(pd.concat(old, ignore_index=True), on="drive_id")
    df.to_csv(out / "coach_helper.csv", index=False)
    st = df["status"].value_counts()
    print(f"{len(df)} drives; {name(FROZEN)}: " + ", ".join(
        f"{s} {int(st.get(s, 0))}" for s in STATUSES)
        + f"; window under 1.0 s {int((df['window_s'] < 1.0).sum())}; a screener's defender "
          f"excluded on {int((df['screener_defs'] != '').sum())}")
    tm = df["timing"].value_counts()
    print("  v2 timing of the helpers: " + ", ".join(f"{s} {int(tm.get(s, 0))}" for s in TIMINGS)
          + f"; the driver steps into the key in the window on {int(df['key_s'].notna().sum())}"
            f", starts inside it on {int((df['key_s'] == 0).sum())}")
    mine = df["defender_index"].fillna(-1).astype(int)
    for rule in ("current", "path_2s"):
        both = (mine >= 0) & (df[rule] >= 0)
        print(f"  vs {rule}: same answer (same defender or both none) "
              f"{int((mine == df[rule]).sum())} of {len(df)}; both say help {int(both.sum())}, "
              f"same defender {int((both & (mine == df[rule])).sum())}; only the new rule "
              f"{int(((mine >= 0) & (df[rule] < 0)).sum())}; only {rule} "
              f"{int(((mine < 0) & (df[rule] >= 0)).sum())}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("mode", choices=("dev", "held_out", "all"))
    parser.add_argument("--root", type=Path, default=DATA)
    parser.add_argument("--cache", type=Path, default=ROOT / "data" / "interim")
    parser.add_argument("--out", type=Path, default=REPORTS)
    args = parser.parse_args()
    ds = Dataset(args.root)
    if args.mode == "all":
        run_all(ds, args.cache, args.out)
    else:
        run_labelled(args.mode, ds, args.cache, args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
