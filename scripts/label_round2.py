"""Round 2 of the coach's blind labels: 40 new drives and 10 repeats, and how v2 is scored (21c2).

Usage: uv run python scripts/label_round2.py {sample,score} [--root D] [--cache D] [--out D]

Why (2026-11-15): the frozen rule scored 13 of 20 on the held-out half of round 1, against 11
for "nobody ever helps", and one labeller labelled once, so nothing said how consistent the
labels themselves are. Round 2 scores v2 (`scbasket.helper`, frozen in b9c3c58: the same
helper, plus on time or late by the FIBA key) once, on drives no rule was written against, and
measures the labeller against himself. Everything below is fixed in the commit that adds this
file, before any round-2 label exists.

`sample` (seed SEED):
- **Universe.** The 618 drives of `label_sample.py`, in its order.
- **New.** N_NEW drawn uniformly without replacement among the drives NOT in round 1.
- **Repeats.** N_REPEAT of round 1's drives, half among those he labelled a help and half
  among those he labelled none (reports/label_coach.json), each half drawn from its sorted ids.
- **Order and ids.** The 50 are shuffled together and named K01..K50, so the page cannot tell
  a repeat from a new drive. The page file (`label_sample2.json`) has `label_sample.py`'s format
  and nothing from any rule; the key (`label_sample2_key.json`) holds, per id, the drive, the
  round-1 id it repeats (or null) and v2's row (`helper.drive_rows`, the frozen cell).

`score` (run ONCE, after the labels are stored in reports/label_coach2.json: per id `helper`
(player index 5-9 or "none"), `late` (bool), `doubtful` (bool), `note`):
- **Primary, on the 40 new drives.** Exact agreement (same defender, or both none), whatever
  the timing, with its Wilson interval, "always none" and the shuffled-label baseline, as in
  round 1; with and without the doubtful labels (the primary reading keeps them).
- **The cut: does v2 clearly beat "nobody ever helps"?** The two only differ on the drives
  where one is right and the other wrong: `wins`, he names a helper and v2 names the same one;
  `losses`, he says none and v2 names a helper. Clearly = the one-sided exact sign test on those
  drives, P(X >= wins | wins + losses, 1/2), is under ALPHA. Anything else is "does not".
- **Timing.** On the drives where both name the same defender: his `late` against v2's.
  And the on-time reading: a late help counted as none on both sides (round 1's convention
  on J39), exact agreement again. Reported, never part of the cut.
- **The labeller against himself.** On the 10 repeats: the same answer as in round 1 (same
  defender, or both none), k of 10. It never scores the rule.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

import numpy as np
from label_agreement import coach_pick, permutation, score, wilson
from label_sample import META, page_drive

from scbasket.frames import N_SIDE, get_or_build
from scbasket.help_kinds import drive_kinds
from scbasket.helper import FROZEN, drive_rows
from scbasket.io import Dataset
from scbasket.wind import help_table

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "raw" / "opendata-basketball"
REPORTS = ROOT / "reports"
SEED = 20261115
N_NEW = 40
N_REPEAT = 10
ALPHA = 0.05
V2_FIELDS = ("status", "defender_index", "entry_s", "key_s", "timing", "window_s",
             "screener_defs")


def draw(n_universe: int, round1: list[int], helps: list[str], nones: list[str],
         seed: int = SEED) -> tuple[list[int], list[str], list[int]]:
    """(new universe positions, repeated round-1 ids, the shuffled order of the 50)."""
    rng = np.random.default_rng(seed)
    rest = [i for i in range(n_universe) if i not in set(round1)]
    new = [int(i) for i in rng.choice(rest, N_NEW, replace=False)]
    half = N_REPEAT // 2
    repeats = ([sorted(helps)[i] for i in rng.permutation(len(helps))[:half]]
               + [sorted(nones)[i] for i in rng.permutation(len(nones))[:N_REPEAT - half]])
    return new, repeats, [int(i) for i in rng.permutation(N_NEW + N_REPEAT)]


def sign_test(wins: int, losses: int) -> float:
    """One-sided exact P(X >= wins) for X ~ Binomial(wins + losses, 1/2); 1.0 on no drive."""
    n = wins + losses
    return sum(math.comb(n, k) for k in range(wins, n + 1)) / 2 ** n if n else 1.0


def cut(picks: dict, coach: dict, ids: list[str]) -> dict:
    """The comparison of the rule with "always none" on `ids` (see the module docstring)."""
    wins = sum(coach[j] is not None and picks[j] == coach[j] for j in ids)
    losses = sum(coach[j] is None and picks[j] is not None for j in ids)
    p = sign_test(wins, losses)
    return {"wins": wins, "losses": losses, "p": p, "clearly": p < ALPHA}


def build(ds: Dataset, cache: Path) -> tuple[dict, dict]:
    key1 = json.loads((REPORTS / "label_sample_key.json").read_text(encoding="utf-8"))
    labels1 = json.loads((REPORTS / "label_coach.json").read_text(encoding="utf-8"))["labels"]
    universe, context = [], {}
    for g in ds.game_ids:
        frames = get_or_build(ds, g, cache)
        ev = ds.events(g)
        kinds = drive_kinds(frames, ev["drives"], help_table(frames, ev["drives"]))
        v2 = {r["drive_id"]: r for r in drive_rows(frames, ev, kinds, (FROZEN,))}
        context[g] = (frames, ev)
        universe += [(g, k, v2[k.drive_id]) for k in kinds.itertuples(index=False)]
    if len(universe) != key1["n_universe"]:
        raise SystemExit(f"universe of {len(universe)} drives, round 1 drew from "
                         f"{key1['n_universe']}")
    by_j = {d["id"]: p for d, p in zip(key1["drives"], key1["universe_positions"], strict=True)}
    helps = [j for j, lab in labels1.items() if coach_pick(lab) is not None]
    nones = [j for j, lab in labels1.items() if coach_pick(lab) is None]
    new, repeats, order = draw(len(universe), key1["universe_positions"], helps, nones)
    items = [(i, None) for i in new] + [(by_j[j], j) for j in repeats]
    page = {"meta": {**META, "n_drives": len(order)}, "drives": []}
    key = {"seed": SEED, "n_universe": len(universe), "rule": "scbasket.helper FROZEN (v2)",
           "drives": []}
    for n, o in enumerate(order, start=1):
        pos, repeat_of = items[o]
        g, k, row = universe[pos]
        frames, ev = context[g]
        d = ev["drives"].set_index("id").loc[k.drive_id]
        d.name = k.drive_id
        pid = f"K{n:02d}"
        drive, _ = page_drive(frames, ev, d, int(k.handler_slot), pid)
        page["drives"].append(drive)
        key["drives"].append({"id": pid, "drive_id": k.drive_id, "game": int(g),
                              "universe_position": pos, "repeat_of": repeat_of,
                              "start_frame": int(k.start_frame),
                              "handler_index": int(k.handler_slot),
                              "handler_def_index": N_SIDE + int(k.handler_def_slot),
                              "v2": {f: row[f] for f in V2_FIELDS}})
    return page, key


def run_sample(ds: Dataset, cache: Path, out: Path) -> None:
    page, key = build(ds, cache)
    (out / "label_sample2.json").write_text(json.dumps(page, separators=(",", ":")),
                                            encoding="utf-8")
    (out / "label_sample2_key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
    new = [d for d in key["drives"] if d["repeat_of"] is None]
    st = [d["v2"]["status"] for d in new]
    tm = [d["v2"]["timing"] for d in new]
    print(f"{len(key['drives'])} drives: {len(new)} new, {len(key['drives']) - len(new)} "
          f"repeats ({', '.join(sorted(d['repeat_of'] for d in key['drives'] if d['repeat_of']))})")
    print(f"v2 on the new drives: helper {st.count('helper')} (on time {tm.count('on_time')}, "
          f"late {tm.count('late')}), occupied {st.count('occupied')}, none {st.count('none')}")


def _line(tag: str, s: dict, mean: float, pval: float) -> str:
    def pct(m: str, n: str) -> str:
        lo, hi = wilson(s[m], s[n])
        return (f"{s[m]}/{s[n]} [{100 * lo:.0f},{100 * hi:.0f}]" if s[n] else "-/0")
    return (f"  {tag:18s} exact {pct('exact', 'n')} (always none {s['n_none']}/{s['n']}, "
            f"shuffled {mean:.1f}, p {pval:.3f}) | sens {pct('sens', 'n_help')} | spec "
            f"{pct('spec', 'n_none')} | ident {pct('ident', 'n_both')}")


def run_score(out: Path) -> None:
    key = {d["id"]: d for d in json.loads(
        (out / "label_sample2_key.json").read_text(encoding="utf-8"))["drives"]}
    labels = json.loads((out / "label_coach2.json").read_text(encoding="utf-8"))["labels"]
    labels1 = json.loads((out / "label_coach.json").read_text(encoding="utf-8"))["labels"]
    missing = sorted(set(key) - set(labels))
    if missing:
        raise SystemExit(f"no label for {', '.join(missing)}")
    new = sorted(j for j, d in key.items() if d["repeat_of"] is None)
    coach = {j: coach_pick(labels[j]) for j in key}
    picks = {j: key[j]["v2"]["defender_index"] for j in key}
    rng = np.random.default_rng(SEED)
    rows = []
    print(f"v2 on the {len(new)} new drives of round 2")
    for tag in ("with_doubtful", "without_doubtful"):
        ids = [j for j in new if tag == "with_doubtful" or not labels[j]["doubtful"]]
        s = score(picks, coach, ids)
        print(_line(tag, s, *permutation(picks, coach, ids, rng, s["exact"])))
        c = cut(picks, coach, ids)
        rows.append({"sample": tag, "n": s["n"], "exact": s["exact"], "always_none": s["n_none"],
                     "wins": c["wins"], "losses": c["losses"], "p": c["p"]})
        print(f"  {'':18s} against always none: wins {c['wins']}, losses {c['losses']}, "
              f"one-sided sign test p {c['p']:.3f}"
              + (f" -> {'CLEARLY BEATS' if c['clearly'] else 'DOES NOT clearly beat'} it "
                 f"(alpha {ALPHA})" if tag == "with_doubtful" else ""))
    same = [j for j in new if coach[j] is not None and picks[j] == coach[j]]
    agree = sum(bool(labels[j].get("late")) == (key[j]["v2"]["timing"] == "late") for j in same)
    print(f"timing, on the {len(same)} drives with the same helper: same on-time / late "
          f"{agree}/{len(same)}; he says late on "
          f"{sum(bool(labels[j].get('late')) for j in same)}, v2 on "
          f"{sum(key[j]['v2']['timing'] == 'late' for j in same)}")
    on_coach = {j: None if labels[j].get("late") else coach[j] for j in new}
    on_picks = {j: None if key[j]["v2"]["timing"] == "late" else picks[j] for j in new}
    s = score(on_picks, on_coach, new)
    print(_line("on-time reading", s, *permutation(on_picks, on_coach, new, rng, s["exact"])))
    reps = sorted(j for j, d in key.items() if d["repeat_of"])
    then = {j: coach_pick(labels1[key[j]["repeat_of"]]) for j in reps}
    print(f"the labeller against himself, {len(reps)} repeats: same answer "
          f"{sum(then[j] == coach[j] for j in reps)}/{len(reps)}; differs on "
          + (", ".join(f"{j} ({key[j]['repeat_of']}: {then[j] or 'none'} then, "
                       f"{coach[j] or 'none'} now)" for j in reps if then[j] != coach[j])
             or "none"))
    rows.append({"sample": "repeats", "n": len(reps),
                 "exact": sum(then[j] == coach[j] for j in reps), "always_none": "",
                 "wins": "", "losses": "", "p": ""})
    with (out / "label_round2_scores.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("mode", choices=("sample", "score"))
    parser.add_argument("--root", type=Path, default=DATA)
    parser.add_argument("--cache", type=Path, default=ROOT / "data" / "interim")
    parser.add_argument("--out", type=Path, default=REPORTS)
    args = parser.parse_args()
    if args.mode == "sample":
        run_sample(Dataset(args.root), args.cache, args.out)
    else:
        run_score(args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
