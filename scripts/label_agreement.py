"""Agreement of the helper rules with the coach's 40 blind labels (21c, step 2).

Usage: uv run python scripts/label_agreement.py [--out DIR]

The pre-existing rules were fixed in `reports/label_sample_key.json` (425943c) before any label
existed, so they are scored on all 40 drives and on each half of `reports/label_split.json`.

- **Rules** (a rule "says help" when its `defender_index` is set): `current` (the near help,
  committed or stunt), `path_2s` (`path_help.py`), and at each landmark 1.0 s and 1.5 s its
  current and path versions. A drive not alive at a landmark (it passed, shot or lost the ball
  before) gets no pick from that landmark's rules.
- **Baselines.** `always_none`; `always_nearest`: always help, by the current rule's candidate
  (the off-ball defender nearest the ball at the drive's start, the key's `candidate_index`),
  so an identity score above it is not "the nearest man" again; the chance identity of one of
  the four off-ball defenders, 1/4; and for exact agreement a permutation baseline: the coach's
  labels shuffled across the drives of the subset (N_PERM times, SEED), its mean and the share
  of shuffles at or above the rule's score.
- **Metrics.** (a) exact: same defender, or both none; (b) sensitivity (rule help | coach help)
  and specificity (rule none | coach none); (c) identity: same defender, on the drives where
  both say help. Each with its Wilson 95 % interval, with and without the doubtful labels.
- **Timing.** The coach's tap time `t_s` (seconds after the drive's start of the frame shown
  when he tapped) against each rule's firing time, on the drives where both name the same
  defender; and how many taps fall after 2.0 s or on the clip's last frame (he let it run out).

Writes {out}/label_agreement.csv (one row per rule, subset and doubtful policy) and
{out}/label_agreement_drives.csv (one row per drive: the coach, every rule, the times).
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
SEED = 20261103
N_PERM = 10000
Z = 1.96
OLD_RULES = ("current", "path_2s", "current_1.0s", "path_1.0s", "current_1.5s", "path_1.5s")
BASELINES = ("always_none", "always_nearest")


def wilson(k: int, n: int, z: float = Z) -> tuple[float, float]:
    if n == 0:
        return math.nan, math.nan
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def load() -> tuple[dict, dict, dict, dict]:
    """(coach labels, key drives by id, split, page drives by id)."""
    labels = json.loads((REPORTS / "label_coach.json").read_text(encoding="utf-8"))["labels"]
    key = json.loads((REPORTS / "label_sample_key.json").read_text(encoding="utf-8"))
    split = json.loads((REPORTS / "label_split.json").read_text(encoding="utf-8"))
    page = json.loads((REPORTS / "label_sample.json").read_text(encoding="utf-8"))
    return (labels, {d["id"]: d for d in key["drives"]}, split,
            {d["id"]: d for d in page["drives"]})


def coach_pick(label: dict) -> int | None:
    return None if label["helper"] == "none" else int(label["helper"])


def old_rules(kd: dict) -> dict[str, tuple[int | None, float | None]]:
    """(pick, firing time in s) of every old rule and baseline for one key drive."""
    r = kd["rules"]
    out = {"current": (r["current"]["defender_index"], r["current"]["fires_s"]),
           "path_2s": (r["path_2s"]["defender_index"], r["path_2s"]["fires_s"])}
    for L in ("1.0s", "1.5s"):
        lm = r[f"landmark_{L}"]
        for name in ("current", "path"):
            alive = lm["alive_status"] == "alive"
            out[f"{name}_{L}"] = ((lm[name]["defender_index"], lm[name]["fires_s"]) if alive
                                  else (None, None))
    out["always_none"] = (None, None)
    out["always_nearest"] = (r["current"]["candidate_index"], None)
    return out


def score(picks: dict[str, int | None], coach: dict[str, int | None], ids: list[str]) -> dict:
    """Counts of the three metrics on `ids`."""
    helps = [j for j in ids if coach[j] is not None]
    nones = [j for j in ids if coach[j] is None]
    both = [j for j in helps if picks[j] is not None]
    return {"n": len(ids), "exact": sum(picks[j] == coach[j] for j in ids),
            "n_help": len(helps), "sens": sum(picks[j] is not None for j in helps),
            "n_none": len(nones), "spec": sum(picks[j] is None for j in nones),
            "n_both": len(both), "ident": sum(picks[j] == coach[j] for j in both)}


def permutation(picks: dict, coach: dict, ids: list[str], rng: np.random.Generator,
                observed: int) -> tuple[float, float]:
    """(mean exact agreement with the coach's labels shuffled across `ids`, share >= observed)."""
    truth = [coach[j] for j in ids]
    mine = [picks[j] for j in ids]
    hits = np.empty(N_PERM)
    for b in range(N_PERM):
        perm = rng.permutation(len(ids))
        hits[b] = sum(mine[i] == truth[p] for i, p in enumerate(perm))
    return float(hits.mean()), float((hits >= observed).mean())


def subsets(split: dict, labels: dict) -> dict[tuple[str, str], list[str]]:
    halves = {"all": sorted(labels), "dev": split["dev"], "held_out": split["held_out"]}
    return {(h, pol): [j for j in ids if pol == "with_doubtful" or not labels[j]["doubtful"]]
            for h, ids in halves.items() for pol in ("with_doubtful", "without_doubtful")}


def rows_for(name: str, picks: dict, coach: dict, sets: dict, rng) -> list[dict]:
    rows = []
    for (half, pol), ids in sets.items():
        s = score(picks, coach, ids)
        mean, p = permutation(picks, coach, ids, rng, s["exact"])
        row = {"rule": name, "half": half, "doubtful": pol, **s, "perm_mean": mean, "perm_p": p}
        for m, n in (("exact", "n"), ("sens", "n_help"), ("spec", "n_none"), ("ident", "n_both")):
            row[f"{m}_lo"], row[f"{m}_hi"] = wilson(s[m], s[n])
        rows.append(row)
    return rows


def _cell(k: int, n: int, lo: float, hi: float) -> str:
    if n == 0:
        return "    -/0             "
    return f"{k:>2}/{n:<2} {100 * k / n:3.0f}% [{100 * lo:3.0f},{100 * hi:3.0f}]"


def table(df: pd.DataFrame) -> list[str]:
    lines = []
    for (half, pol), sub in df.groupby(["half", "doubtful"], sort=False):
        lines.append(f"\n{half}, {pol} (n = {int(sub['n'].iloc[0])}): exact | shuffled mean, "
                     f"p | sensitivity | specificity | identity (both help)")
        for r in sub.itertuples(index=False):
            lines.append(f"  {r.rule:15s} {_cell(r.exact, r.n, r.exact_lo, r.exact_hi)} | "
                         f"{r.perm_mean:4.1f}, p {r.perm_p:.3f} | "
                         f"{_cell(r.sens, r.n_help, r.sens_lo, r.sens_hi)} | "
                         f"{_cell(r.spec, r.n_none, r.spec_lo, r.spec_hi)} | "
                         f"{_cell(r.ident, r.n_both, r.ident_lo, r.ident_hi)}")
        lines.append("  chance identity (1 of the 4 off-ball defenders): 25 %")
    return lines


def timing(drives: pd.DataFrame, rules: tuple[str, ...]) -> list[str]:
    helps = drives[drives["coach"].notna()]
    late = int((helps["t_s"] > 2.0).sum())
    at_end = int(((helps["clip_end_s"] - helps["t_s"]).abs() < 0.03).sum())
    lines = [f"\ncoach taps: {len(helps)} helps; t_s median {helps['t_s'].median():.2f} s "
             f"(range {helps['t_s'].min():.2f}-{helps['t_s'].max():.2f}); after 2.0 s {late}; "
             f"on the clip's last frame {at_end}"]
    for r in rules:
        same = helps[(helps[r] == helps["coach"]) & helps[f"{r}_fires_s"].notna()]
        if not len(same):
            lines.append(f"  {r:15s} same defender with a firing time: 0")
            continue
        d = same["t_s"] - same[f"{r}_fires_s"]
        lines.append(f"  {r:15s} same defender with a firing time: {len(same)}; tap minus "
                     f"firing median {d.median():+.2f} s (range {d.min():+.2f} to {d.max():+.2f})")
    return lines


def drive_table(labels: dict, key: dict, split: dict, page: dict) -> pd.DataFrame:
    half = {j: h for h in ("dev", "held_out") for j in split[h]}
    rows = []
    for j in sorted(labels):
        p = page[j]
        row = {"id": j, "half": half[j], "drive_id": key[j]["drive_id"],
               "coach": coach_pick(labels[j]), "doubtful": bool(labels[j]["doubtful"]),
               "t_s": labels[j]["t_s"],
               "clip_end_s": (p["n_frames"] - 1 - p["drive_start_index"]) / p["fps"],
               "handler_def_index": key[j]["handler_def_index"]}
        for r, (pick, fires) in old_rules(key[j]).items():
            row[r], row[f"{r}_fires_s"] = pick, fires
        rows.append(row)
    return pd.DataFrame(rows).astype({r: "Int64" for r in ("coach", *OLD_RULES, *BASELINES)})


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--out", type=Path, default=REPORTS)
    args = parser.parse_args()
    labels, key, split, page = load()
    drives = drive_table(labels, key, split, page)
    coach = {j: coach_pick(labels[j]) for j in labels}
    sets = subsets(split, labels)
    rng = np.random.default_rng(SEED)
    rows = []
    for name in (*OLD_RULES, *BASELINES):
        picks = {j: old_rules(key[j])[name][0] for j in labels}
        rows += rows_for(name, picks, coach, sets, rng)
    df = pd.DataFrame(rows)
    df.to_csv(args.out / "label_agreement.csv", index=False)
    drives.to_csv(args.out / "label_agreement_drives.csv", index=False)
    print(f"coach: {sum(v is not None for v in coach.values())} helps, "
          f"{sum(v is None for v in coach.values())} none, "
          f"{sum(lab['doubtful'] for lab in labels.values())} doubtful; his pick is the key's "
          f"handler defender on {int((drives['coach'] == drives['handler_def_index']).sum())}")
    print("\n".join(table(df)))
    print("\n".join(timing(drives, OLD_RULES)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
