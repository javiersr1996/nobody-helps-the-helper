"""Round 4: does it replicate on drives the coach has never seen? (item 24)

Usage: uv run python scripts/label_round4.py {sample,score} [--root D] [--cache D] [--out D]

Why (2026-12-14): round 3 found the second help after the last man's help in 11 of 15 drives
and after a short help in 2 of 18 (`label_round3.py`), but his expectation was written after he
had seen those clips in rounds 1 and 2, and he marked the type of help and the second help
together (the audit of 2026-12-14). Round 4 asks the same question on drives he has never
seen, and fixes, before any label, the four measures that read positions only and that the
audit found on round 3 after its score. Everything below is fixed in the commit that adds this
file, before any round-4 label exists. One labeller, who knows his expectation: that stays.

**His words (2026-12-14), the definitions he labels with:**
- The help: "ayudar es salir a parar una penetración, ya sea con el defensor del last o con el
  defensor más cercano (ayuda corta)"; "defensas de bloqueo directo e indirecto no son ayudas".
- The short help ("corta"), said after round 3: "la del defensor a un pase del balón,
  normalmente en lado fuerte (lado donde está el balón)". The last man's ("last"): the defender
  guarding the basket.
- The second help: the defender who covers the man the helper left. On a pick, sinking in drop
  or flat coverage is screen defence, not a second help.
- **His expectation, the same as round 3's:** after a short help nobody helps the helper ("lo
  normal de la ayuda corta es aparecer y volver"); after the last man's help somebody rotates.

`sample` (seed SEED):
- **Universe.** The 618 drives of `label_sample.py`, in its order.
- **Never seen.** Out: every drive of rounds 1 and 2 (reports/label_sample_key.json,
  label_sample2_key.json; round 3 drew only from those), and SEEN_BEFORE, the two drives the
  old page and film showed (reports/help_scenes.json).
- **Drives.** N_DRIVES drawn uniformly without replacement among the rest; ids M01..M60 in the
  drawn order.
- **The clip.** Round 3's (`label_round3.clip_end`): from 0.5 s before the drive's start to
  the first of its first shot or 2.0 s after its first pass, plus 0.4 s, at most 7.0 s after
  the start, cut at the chance's end or a gap in the cache.
- **The page file** (`label_sample4.json`) has `label_sample.py`'s format and nothing from any
  rule. The **key** (`label_sample4_key.json`) holds, per id, the drive, the handler, the
  handler's matchup and `matchup_start`: for each attacker 0-4, the page index of the defender
  the provider's raw matchup gives him at the drive's start (or null).

`score` (run ONCE, after the labels are stored in reports/label_coach4.json; per id `helper`
(page index 5-9 or "none"); when there is a helper also `type` ("corta", "last", "otra"),
`second` (page index 5-9 other than the helper, or "none"), `back` (bool, asked on every drive
with a helper), `doubtful` (bool), `note`):
- **Which drives.** Those where he names a helper who is not the handler's matchup (round 3's
  rule). The man left is the attacker the raw matchup gives the helper at the drive's start
  (the first one, never the handler), or none.
- **Primary, the replication.** Share of drives with a second helper after "last" against after
  "corta"; one-sided Fisher exact test (last higher); REPLICATES if p < ALPHA, else "does not".
  The primary reading keeps the doubtful labels; without them, reported. "otra" reported.
- **Secondary, each one-sided at ALPHA, no correction; position-only measures found on round 3
  after its score (`label_round3.position_rows`, the same code):**
  S1 `position_type`: the helper is the off-ball defender nearest the rim at the drive's start;
     second-help share for those against the rest (any type).
  S2 `back_after_corta_vs_last`: his `back`, after "corta" against after "last".
  S3 `back_by_position`: at the clip's last frame the helper is the defender nearest the man
     left; after "corta" against after "last" (drives with a man left).
  S4 `cover_gap_auc`: at the clip's last frame, the helper's distance to the man left minus the
     nearest other defender's; drives with a second helper against without; AUC above 0.5 by a
     one-sided permutation test (label_round3.PERMUTATIONS draws).
- **Reported, never tested:** `third_defender` (the primary with only second helpers who are not
  the handler's matchup), the second helper who is the handler's matchup (k of n), his "last"
  against the last man by position (agreement), the share of "corta" and of "last" whose man
  left is on the ball's side at the drive's start (the sign of y, the ball's or else the
  handler's), and the primary on rounds 3 and 4 pooled.
- Nothing here is tuned after the labels; a review after the score fixes words, never scores.

ADDED ON 2026-12-16, AFTER THE ONE SCORE (NOT fixed before the labels, said as such): the six
`after_score_*` rows of `label_round3.outcome_rows` (see its docstring): who the second helper
is, what happens when nobody is, and how far positions alone go once the helper is named.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np
from label_round3 import (
    ALPHA,
    TYPES,
    clip_end,
    fisher_greater,
    last_by_position,
    outcome_rows,
    position_rows,
    print_rows,
    share,
)
from label_sample import META, page_drive

from scbasket.frames import N_SIDE, get_or_build
from scbasket.help_kinds import drive_kinds
from scbasket.io import Dataset
from scbasket.wind import _row_of, help_table

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "raw" / "opendata-basketball"
REPORTS = ROOT / "reports"
SEED = 2026121404  # the date and the round
N_DRIVES = 60
SEEN_BEFORE = ("drive-114243-1-15", "drive-114243-2-7")
READING = "secondary, fixed before the labels"
AFTER = "after the score, not fixed before (2026-12-16)"


def draw(drive_ids: list[str], seen: set[str], seed: int = SEED, k: int = N_DRIVES) -> list[int]:
    """Universe positions of the drawn drives, in the drawn order."""
    rest = [i for i, d in enumerate(drive_ids) if d not in seen]
    return [int(i) for i in np.random.default_rng(seed).choice(rest, k, replace=False)]


def seen_drives() -> set[str]:
    seen = set(SEEN_BEFORE)
    for name in ("label_sample_key.json", "label_sample2_key.json"):
        key = json.loads((REPORTS / name).read_text(encoding="utf-8"))
        seen |= {d["drive_id"] for d in key["drives"]}
    return seen


def build(ds: Dataset, cache: Path) -> tuple[dict, dict]:
    universe, context = [], {}
    for g in ds.game_ids:
        frames = get_or_build(ds, g, cache)
        ev = ds.events(g)
        kinds = drive_kinds(frames, ev["drives"], help_table(frames, ev["drives"]))
        context[g] = (frames, ev)
        universe += [(g, k) for k in kinds.itertuples(index=False)]
    if len(universe) != 618:
        raise SystemExit(f"universe of {len(universe)} drives, rounds 1-2 drew from 618")
    seen = seen_drives()
    order = draw([k.drive_id for _, k in universe], seen)
    page = {"meta": {**META, "n_drives": len(order)}, "drives": []}
    key = {"seed": SEED, "n_universe": len(universe), "n_seen": len(seen), "drives": []}
    for n, pos in enumerate(order, start=1):
        g, k = universe[pos]
        frames, ev = context[g]
        d = ev["drives"].set_index("id").loc[k.drive_id]
        d.name = k.drive_id
        pid = f"M{n:02d}"
        drive, start_i = page_drive(frames, ev, d, int(k.handler_slot), pid,
                                    end_offset=clip_end(ev, d))
        page["drives"].append(drive)
        r0 = _row_of(frames.frame_idx, int(d.startFrame))
        m0 = frames.matchup[r0]
        key["drives"].append({
            "id": pid, "drive_id": k.drive_id, "game": int(g), "universe_position": pos,
            "start_frame": int(k.start_frame), "handler_index": int(k.handler_slot),
            "handler_def_index": N_SIDE + int(k.handler_def_slot),
            "drive_start_index": start_i,
            "matchup_start": [N_SIDE + int(s) if 0 <= int(s) < N_SIDE else None for s in m0]})
    return page, key


def run_sample(ds: Dataset, cache: Path, out: Path) -> None:
    page, key = build(ds, cache)
    (out / "label_sample4.json").write_text(json.dumps(page, separators=(",", ":")),
                                            encoding="utf-8")
    (out / "label_sample4_key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
    lens = sorted((d["n_frames"] - 1 - d["drive_start_index"]) / d["fps"] for d in page["drives"])
    print(f"{len(page['drives'])} drives from {len({d['game'] for d in key['drives']})} games, "
          f"{key['n_seen']} seen before left out; clip after the start: median "
          f"{lens[len(lens) // 2]:.2f} s, range {lens[0]:.2f}-{lens[-1]:.2f} s")


def man_left(kd: dict, helper: int) -> int | None:
    """The first attacker (never the handler) the raw matchup gives the helper at the start."""
    guarded = [a for a, dfn in enumerate(kd["matchup_start"])
               if dfn == helper and a != kd["handler_index"]]
    return guarded[0] if guarded else None


def ball_side(drive: dict, attacker: int) -> bool:
    """Whether `attacker` is on the ball's side of the court (the sign of y) at the start."""
    i = drive["drive_start_index"]
    ref = drive["ball_xy"][i] or drive["players_xy"][i][
        next(p["index"] for p in drive["players"] if p["handler"])]
    return (drive["players_xy"][i][attacker][1] >= 0) == (ref[1] >= 0)


def helped_rows(key: dict, labels: dict) -> list[dict]:
    """One row per drive where he names a helper who is not the handler's matchup."""
    rows = []
    for kd in key["drives"]:
        lab = labels[kd["id"]]
        if lab["helper"] == "none" or int(lab["helper"]) == kd["handler_def_index"]:
            continue
        if lab.get("type") not in TYPES:
            raise SystemExit(f"{kd['id']}: type {lab.get('type')!r}")
        helper = int(lab["helper"])
        second = None if lab["second"] == "none" else int(lab["second"])
        rows.append({"id": kd["id"], "type": lab["type"], "helper": helper, "second": second,
                     "has_second": second is not None, "back": bool(lab["back"]),
                     "doubtful": bool(lab["doubtful"]), "hdef": kd["handler_def_index"],
                     "left": man_left(kd, helper)})
    return rows


def primary(rows: list[dict], test: str, sample: str, reading: bool = True) -> dict:
    by = {t: [r for r in rows if r["type"] == t] for t in TYPES}
    (sl, nl), (sc, nc) = share(by["last"], "has_second"), share(by["corta"], "has_second")
    p = fisher_greater(sl, nl - sl, sc, nc - sc)
    return {"test": test, "sample": sample, "k1": sl, "n1": nl, "k2": sc, "n2": nc, "p": p,
            "reading": ("REPLICATES" if p < ALPHA else "does not") if reading else "reported"}


def scores(key: dict, labels: dict, page: dict, pooled: list[dict] | None = None) -> list[dict]:
    """Every score of the module docstring, one dict per line of the report."""
    rows = helped_rows(key, labels)
    drv = {d["id"]: d for d in page["drives"]}
    named = sum(labels[d["id"]]["helper"] != "none" for d in key["drives"])
    out = [{"test": "drives_with_a_helper", "sample": "all", "k1": named, "n1": len(key["drives"]),
            "k2": named - len(rows), "n2": "", "p": "",
            "reading": "k2: the helper was the handler's matchup, left out"}]
    out.append(primary(rows, "second_after_last_vs_corta", "with_doubtful"))
    out.append(primary([r for r in rows if not r["doubtful"]], "second_after_last_vs_corta",
                       "without_doubtful", reading=False))
    so, no = share([r for r in rows if r["type"] == "otra"], "has_second")
    out.append({"test": "second_after_otra", "sample": "with_doubtful", "k1": so, "n1": no,
                "k2": "", "n2": "", "p": "", "reading": "reported"})
    pos = {r["test"]: r for r in position_rows(rows, page, "", READING)}
    out.append(pos["position_type"])
    by = {t: [r for r in rows if r["type"] == t] for t in TYPES}
    (bc, nc), (bl, nl) = share(by["corta"], "back"), share(by["last"], "back")
    out.append({"test": "back_after_corta_vs_last", "sample": "with_doubtful", "k1": bc,
                "n1": nc, "k2": bl, "n2": nl, "p": fisher_greater(bc, nc - bc, bl, nl - bl),
                "reading": READING})
    out.append(pos["back_by_position"])
    out.append(pos["cover_gap_auc"])
    out.append({**pos["third_defender"], "reading": "reported"})
    sec = [r for r in rows if r["has_second"]]
    out.append({"test": "second_is_handler_matchup", "sample": "with_doubtful",
                "k1": sum(r["second"] == r["hdef"] for r in sec), "n1": len(sec), "k2": "",
                "n2": "", "p": "", "reading": "reported"})
    agree = sum((r["type"] == "last") == (last_by_position(drv[r["id"]], r["hdef"]) == r["helper"])
                for r in rows)
    out.append({"test": "his_last_agrees_with_position", "sample": "with_doubtful", "k1": agree,
                "n1": len(rows), "k2": "", "n2": "", "p": "", "reading": "reported"})
    side = {t: [ball_side(drv[r["id"]], r["left"]) for r in by[t] if r["left"] is not None]
            for t in ("corta", "last")}
    out.append({"test": "man_left_on_ball_side_corta_vs_last", "sample": "with_doubtful",
                "k1": sum(side["corta"]), "n1": len(side["corta"]), "k2": sum(side["last"]),
                "n2": len(side["last"]), "p": "", "reading": "reported"})
    if pooled is not None:
        out.append(primary(rows + pooled, "second_after_last_vs_corta_rounds_3_4",
                           "with_doubtful", reading=False))
    out += outcome_rows(rows, page, AFTER)
    return out


def round3_rows() -> list[dict]:
    """Round 3's drives in this file's row format, for the pooled line."""
    key = json.loads((REPORTS / "label_sample3_key.json").read_text(encoding="utf-8"))
    labels = json.loads((REPORTS / "label_coach3.json").read_text(encoding="utf-8"))["labels"]
    return [{"type": labels[d["id"]]["type"],
             "has_second": labels[d["id"]]["second"] != "none"} for d in key["drives"]]


def run_score(out: Path) -> None:
    key = json.loads((out / "label_sample4_key.json").read_text(encoding="utf-8"))
    page = json.loads((out / "label_sample4.json").read_text(encoding="utf-8"))
    labels = json.loads((out / "label_coach4.json").read_text(encoding="utf-8"))["labels"]
    missing = sorted({d["id"] for d in key["drives"]} - set(labels))
    if missing:
        raise SystemExit(f"no label for {', '.join(missing)}")
    res = scores(key, labels, page, round3_rows())
    print_rows(res)
    with (out / "label_round4_scores.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(res[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(res)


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
