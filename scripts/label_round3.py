"""Round 3: who helps the helper? The second help, on the coach's own first helps (item 23).

Usage: uv run python scripts/label_round3.py {sample,score} [--root D] [--cache D] [--out D]

Why (2026-12-14): the entry is "nobody helps the helper", the SECOND help. October's measure
ran on a rule's helper that was not the coach's in 136 of 246 drives (item 20.r), and no rule
of the first help clearly beats "nobody ever helps" against his blind labels (round 2). So the
second help is measured on drives where HE named the first helper, blind. Everything below is
fixed in the commit that adds this file, before any round-3 label exists.

**His words (2026-12-14), the definitions he labels with:**
- The help: "ayudar es salir a parar una penetración, ya sea con el defensor del last o con el
  defensor más cercano (ayuda corta)"; "defensas de bloqueo directo e indirecto no son ayudas".
- The second help: the defender who covers the man the helper left. Sinking toward the rim does
  not count in every case: on a pick it is drop or flat coverage, screen defence.
- **His expectation, fixed here before any label:** after a short help ("corta") nobody helps the
  helper, because "lo normal de la ayuda corta es aparecer y volver"; after the last man's help
  ("last") there is a rotation.

`sample` (seed SEED):
- **Drives.** Every drive of rounds 1 and 2 (reports/label_coach.json, label_coach2.json) whose
  label names a first helper who is not the handler's matchup (the key's `handler_def_index`).
  On the 10 drives he labelled twice, only when both labels name the same defender. Shuffled and
  named L01, L02, ... The repeats of round 2 (K ids with `repeat_of`) are never a second copy.
- **The clip.** From 0.5 s before the drive's start to the first of: its first shot, or 2.0 s
  after its first pass; plus 0.4 s; at most 7.0 s after the start; cut at the chance's end or a
  gap in the cache (`label_sample.clip_rows`). The second help can come after the kick-out.
- **The page file** (`label_sample3.json`) has `label_sample.py`'s format plus `helper_index`,
  HIS first helper (his own label, drawn highlighted); nothing from any rule. The **key**
  (`label_sample3_key.json`) holds, per id, the drive, the source label id, the handler, the
  handler's matchup, the man left (the attacker the provider's raw matchup gives the helper at
  the start, or null) and the tracking measure below, computed now, before any label.
- **The tracking measure, per defender other than the helper.** His rotation toward the man
  left as in `scbasket.rotation`: his own displacement from the start to T projected on the unit
  vector from where he started to where the man left is at T, minus the mean of the same
  projection toward the off-ball attackers who are neither the handler, the man left, nor his own
  man by the raw matchup at the start (the placebo). Feet. At T = 1.0, 1.5, 2.0 s and at the
  clip's last frame; null where the cache is not contiguous to T.

`score` (run ONCE, after the labels are stored in reports/label_coach3.json; per id `type`
("corta", "last", "otra"), `second` (page index 5-9 other than the helper, or "none"), `back`
(bool, the helper goes back to his man), `doubtful` (bool), `note`):
- **Primary, his expectation.** Share of drives with a second helper after "last" against after
  "corta"; one-sided Fisher exact test (last higher), SUPPORTS if p < ALPHA. With and without
  the doubtful labels (the primary reading keeps them). "otra" reported apart, never tested.
- **Secondary, his reason.** Share of `back` after "corta" against after "last"; one-sided
  Fisher (corta higher). Reported, not the primary.
- **Does tracking see the second helper he sees?** On the drives where he names a second helper
  who is neither the helper nor the handler's matchup and the man left exists: that defender's
  rotation minus the mean rotation of the other one or two such defenders, at the clip's last
  frame. One-sided exact sign test (positive), SEES if p < ALPHA. The same at 1.0, 1.5 and 2.0 s,
  reported. A second helper who is the handler's matchup is counted apart.
- Nothing here is tuned after the labels; a review after the score fixes words, never scores.

ADDED AFTER THE ONE SCORE (2026-12-14, after 85a67c3; NOT pre-registered, said as such): the row
`exploratory_top_rotator_clip_end`. On every drive where he names a second helper (the handler's
matchup included) and the man left exists, is his second helper the defender (any but the helper)
with the largest rotation at the clip's last frame? k of n, against about 1 in 4 by chance. It
adds a row and changes no other. (The audit of 2026-12-14 showed "1 in 4" is the wrong chance:
the handler's matchup is the top rotator in 16 of 37 drives whatever the label.)

ADDED AFTER THE ONE SCORE, from the audit (2026-12-14; NOT pre-registered, said as such): four
rows `after_score_*`, measures that read positions only (the page file), never his eye. Round 4
(`label_round4.py`) fixes the same four before its labels.
- `position_type`: the helper is the off-ball defender (not the handler's matchup) nearest the
  rim at the drive's start, the last man by position; second-help share for those against the
  rest, one-sided Fisher.
- `third_defender`: the primary with only the second helpers who are not the handler's matchup.
- `back_by_position`: at the clip's last frame the helper is the defender nearest the man left;
  share after "corta" against after "last", one-sided Fisher.
- `cover_gap_auc`: at the clip's last frame, the helper's distance to the man left minus the
  nearest other defender's; drives with a second helper against without, AUC and one-sided
  permutation p (PERMUTATIONS draws, seed SEED).

ADDED ON 2026-12-16, AFTER ROUND 4'S ONE SCORE (NOT pre-registered in either round, said as
such): six rows `after_score_*` from `outcome_rows`, the same code on rounds 3 and 4.
- `beaten_defender`: the second helper is the handler's own defender; after "last" (k1 of n1)
  and after "corta" (k2 of n2).
- `nobody_and_not_back`: no second helper and the helper does not go back; same two groups.
  In round 3 `back` was marked only from halfway, so its "corta" count is a ceiling.
- `second_and_back`: both a second helper and the helper going back; same two groups.
- `gap_sign_agrees`: drives with a man left where "another defender is nearer the man left than
  the helper at the clip's last frame" (`cover_gap` > 0) says the same as his second help / none.
- `nearest_other_is_his_second`: among his second helps, that nearest other defender is the man
  he named.
- `position_only`: with only the helper taken from him, `cover_gap` > 0 after a last man by
  position (k1 of n1) against the rest (k2 of n2), one-sided Fisher: the contrast from positions.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

import numpy as np
from label_agreement import coach_pick, wilson
from label_sample import META, PRE_FRAMES, page_drive

from scbasket.frames import N_SIDE, get_or_build
from scbasket.helper import first_frames
from scbasket.io import Dataset
from scbasket.rotation import _projection, _window_end
from scbasket.wind import _row_of

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "raw" / "opendata-basketball"
REPORTS = ROOT / "reports"
SEED = 20261214
FPS = 25
ALPHA = 0.05
AFTER_PASS = int(2.0 * FPS)
POST = int(0.4 * FPS)
CAP = int(7.0 * FPS)
HORIZONS = {"1.0s": 25, "1.5s": 38, "2.0s": 50}
TYPES = ("corta", "last", "otra")
PERMUTATIONS = 20000
DEFENDERS = range(N_SIDE, 2 * N_SIDE)


def select(key1: dict, labels1: dict, key2: dict, labels2: dict) -> list[dict]:
    """The coach's first helps of rounds 1 and 2 (see the module docstring), in id order."""
    second_look = {d["repeat_of"]: d["id"] for d in key2["drives"] if d["repeat_of"]}
    out = []
    for rnd, key, labels in ((1, key1, labels1), (2, key2, labels2)):
        for d in key["drives"]:
            if rnd == 2 and d["repeat_of"]:
                continue
            helper = coach_pick(labels[d["id"]])
            if helper is None or helper == d["handler_def_index"]:
                continue
            again = second_look.get(d["id"])
            if again is not None and coach_pick(labels2[again]) != helper:
                continue
            out.append({"source": d["id"], "drive_id": d["drive_id"], "game": int(d["game"]),
                        "start_frame": int(d["start_frame"]),
                        "handler_index": int(d["handler_index"]),
                        "handler_def_index": int(d["handler_def_index"]),
                        "helper_index": helper,
                        "doubtful_first": bool(labels[d["id"]]["doubtful"])})
    return out


def clip_end(ev: dict, d) -> int:
    """Frames after the start where the round-3 clip ends (before the chance and gap cuts)."""
    first_pass, first_shot = first_frames(ev, d)
    ends = []
    if first_shot is not None:
        ends.append(first_shot - int(d.startFrame))
    if first_pass is not None:
        ends.append(first_pass - int(d.startFrame) + AFTER_PASS)
    return min(min(ends) + POST, CAP) if ends else CAP


def man_left(matchup0: np.ndarray, helper_slot: int, handler: int) -> int | None:
    """The attacker the raw matchup gives the helper at the start (first one), or None."""
    guarded = [int(k) for k in np.flatnonzero(matchup0 == helper_slot) if int(k) != handler]
    return guarded[0] if guarded else None


def rotation(xy: np.ndarray, r0: int, t: int, slot: int, left: int, handler: int,
             matchup0: np.ndarray) -> float:
    """Rotation of defender `slot` toward the man left minus the placebo, over r0..r0+t."""
    p0, p1 = xy[r0, N_SIDE + slot], xy[r0 + t, N_SIDE + slot]
    own = {int(k) for k in np.flatnonzero(matchup0 == slot)}
    others = [k for k in range(N_SIDE) if k not in {handler, left} | own]
    if not others:
        return math.nan
    to_left = _projection(p0, p1, xy[r0 + t, left])
    placebo = float(np.mean([_projection(p0, p1, xy[r0 + t, k]) for k in others]))
    return to_left - placebo


def build(ds: Dataset, cache: Path, out: Path) -> tuple[dict, dict]:
    def load(name: str) -> dict:
        return json.loads((REPORTS / name).read_text(encoding="utf-8"))
    chosen = select(load("label_sample_key.json"), load("label_coach.json")["labels"],
                    load("label_sample2_key.json"), load("label_coach2.json")["labels"])
    order = np.random.default_rng(SEED).permutation(len(chosen))
    page = {"meta": {**META, "n_drives": len(chosen),
                     "helper_index": "the coach's own first helper (rounds 1-2), drawn"},
            "drives": []}
    key = {"seed": SEED, "horizons_frames": {**HORIZONS, "clip_end": "per drive"},
           "drives": []}
    frames_of: dict[int, object] = {}
    for n, o in enumerate(order, start=1):
        c = chosen[int(o)]
        g = c["game"]
        if g not in frames_of:
            frames_of[g] = (get_or_build(ds, g, cache), ds.events(g))
        frames, ev = frames_of[g]
        d = ev["drives"].set_index("id").loc[c["drive_id"]]
        d.name = c["drive_id"]
        pid = f"L{n:02d}"
        end = clip_end(ev, d)
        drive, start_i = page_drive(frames, ev, d, c["handler_index"], pid, end_offset=end)
        drive["helper_index"] = c["helper_index"]
        page["drives"].append(drive)
        r0 = _row_of(frames.frame_idx, int(d.startFrame))
        if int(frames.frame_idx[r0]) != c["start_frame"]:
            raise SystemExit(f"{pid}: start frame {frames.frame_idx[r0]} != {c['start_frame']}")
        matchup0 = frames.matchup[r0]
        handler, helper = c["handler_index"], c["helper_index"] - N_SIDE
        left = man_left(matchup0, helper, handler)
        last_t = drive["n_frames"] - 1 - start_i
        reach = _window_end(frames, r0, max(last_t, max(HORIZONS.values()))) - r0
        rot = {}
        if left is not None:
            for s in range(N_SIDE):
                if s == helper:
                    continue
                rot[str(N_SIDE + s)] = {
                    h: (None if t > reach else round(rotation(frames.xy, r0, t, s, left,
                                                              handler, matchup0), 3))
                    for h, t in {**HORIZONS, "clip_end": last_t}.items()}
        key["drives"].append({"id": pid, **c, "clip_end_s": round(last_t / FPS, 2),
                              "pre_frames": PRE_FRAMES, "drive_start_index": start_i,
                              "man_left_index": left, "rotation": rot})
    return page, key


def run_sample(ds: Dataset, cache: Path, out: Path) -> None:
    page, key = build(ds, cache, out)
    (out / "label_sample3.json").write_text(json.dumps(page, separators=(",", ":")),
                                            encoding="utf-8")
    (out / "label_sample3_key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
    ks = key["drives"]
    print(f"{len(ks)} drives: round 1 {sum(d['source'][0] == 'J' for d in ks)}, round 2 "
          f"{sum(d['source'][0] == 'K' for d in ks)}; doubtful first help "
          f"{sum(d['doubtful_first'] for d in ks)}; no man left "
          f"{sum(d['man_left_index'] is None for d in ks)}")
    lens = sorted(d["clip_end_s"] for d in ks)
    print(f"clip after the start: median {lens[len(lens) // 2]:.2f} s, "
          f"range {lens[0]:.2f}-{lens[-1]:.2f} s")


def fisher_greater(a: int, b: int, c: int, d: int) -> float:
    """One-sided Fisher exact p that row 1's share (a of a+b) exceeds row 2's (c of c+d)."""
    n1, n2, k = a + b, c + d, a + c
    n = n1 + n2
    if n1 == 0 or n2 == 0:
        return 1.0
    hi = min(n1, k)
    return sum(math.comb(n1, x) * math.comb(n2, k - x) for x in range(a, hi + 1)) / math.comb(n, k)


def sign_test(pos: int, neg: int) -> float:
    n = pos + neg
    return sum(math.comb(n, k) for k in range(pos, n + 1)) / 2 ** n if n else 1.0


def share(rows: list[dict], field: str) -> tuple[int, int]:
    return sum(bool(r[field]) for r in rows), len(rows)


def _dist(p: list[float], q: list[float]) -> float:
    return math.hypot(p[0] - q[0], p[1] - q[1])


def last_by_position(drive: dict, handler_def: int) -> int:
    """Page index of the off-ball defender (not the handler's matchup) nearest the rim at the
    drive's start: the last man by position."""
    f, rim = drive["players_xy"][drive["drive_start_index"]], META["attacked_rim_xy"]
    return min((j for j in DEFENDERS if j != handler_def), key=lambda j: _dist(f[j], rim))


def nearest_to(drive: dict, attacker: int) -> int:
    """Page index of the defender nearest `attacker` at the clip's last frame."""
    f = drive["players_xy"][-1]
    return min(DEFENDERS, key=lambda j: _dist(f[j], f[attacker]))


def cover_gap(drive: dict, helper: int, left: int) -> float:
    """At the clip's last frame, the helper's distance to the man left minus the nearest other
    defender's (ft): positive when somebody else is closer to him."""
    f = drive["players_xy"][-1]
    others = min(_dist(f[j], f[left]) for j in DEFENDERS if j != helper)
    return _dist(f[helper], f[left]) - others


def auc_greater(pos: list[float], neg: list[float], seed: int = SEED,
                n_perm: int = PERMUTATIONS) -> tuple[float, float]:
    """AUC of `pos` over `neg` (ties count half) and its one-sided permutation p."""
    def auc(a: np.ndarray, b: np.ndarray) -> float:
        diff = a[:, None] - b[None, :]
        return float(((diff > 0) + 0.5 * (diff == 0)).mean())
    a, b = np.asarray(pos, float), np.asarray(neg, float)
    if not len(a) or not len(b):
        return math.nan, 1.0
    obs, both, rng = auc(a, b), np.concatenate([a, b]), np.random.default_rng(seed)
    hits = 0
    for _ in range(n_perm):
        p = rng.permutation(both)
        hits += auc(p[:len(a)], p[len(a):]) >= obs - 1e-12
    return obs, (hits + 1) / (n_perm + 1)


def position_rows(rows: list[dict], page: dict, prefix: str, reading: str) -> list[dict]:
    """The four position-only measures (docstring), on `rows` with `helper`, `left` (or None),
    `type`, `second` and the handler's matchup `hdef`."""
    drv = {d["id"]: d for d in page["drives"]}
    out = []
    pos = [r for r in rows if last_by_position(drv[r["id"]], r["hdef"]) == r["helper"]]
    rest = [r for r in rows if r not in pos]
    (a, n1), (c, n2) = share(pos, "has_second"), share(rest, "has_second")
    out.append({"test": f"{prefix}position_type", "sample": "with_doubtful", "k1": a, "n1": n1,
                "k2": c, "n2": n2, "p": fisher_greater(a, n1 - a, c, n2 - c),
                "reading": reading})
    by = {t: [r for r in rows if r["type"] == t] for t in TYPES}
    third = {t: sum(r["second"] is not None and r["second"] != r["hdef"] for r in by[t])
             for t in TYPES}
    nl, nc = len(by["last"]), len(by["corta"])
    out.append({"test": f"{prefix}third_defender", "sample": "with_doubtful",
                "k1": third["last"], "n1": nl, "k2": third["corta"], "n2": nc,
                "p": fisher_greater(third["last"], nl - third["last"],
                                    third["corta"], nc - third["corta"]), "reading": reading})
    near = {t: [nearest_to(drv[r["id"]], r["left"]) == r["helper"] for r in by[t]
                if r["left"] is not None] for t in TYPES}
    bc, bl = sum(near["corta"]), sum(near["last"])
    out.append({"test": f"{prefix}back_by_position", "sample": "with_doubtful", "k1": bc,
                "n1": len(near["corta"]), "k2": bl, "n2": len(near["last"]),
                "p": fisher_greater(bc, len(near["corta"]) - bc, bl, len(near["last"]) - bl),
                "reading": reading})
    gaps = [(r["second"] is not None, cover_gap(drv[r["id"]], r["helper"], r["left"]))
            for r in rows if r["left"] is not None]
    yes, no = [g for s, g in gaps if s], [g for s, g in gaps if not s]
    auc, p = auc_greater(yes, no)
    out.append({"test": f"{prefix}cover_gap_auc", "sample": "with_doubtful",
                "k1": round(auc, 3), "n1": len(yes), "k2": "", "n2": len(no), "p": p,
                "reading": reading})
    return out


def nearest_other(drive: dict, helper: int, attacker: int) -> int:
    """Page index of the defender other than the helper nearest `attacker` at the last frame."""
    f = drive["players_xy"][-1]
    return min((j for j in DEFENDERS if j != helper), key=lambda j: _dist(f[j], f[attacker]))


def outcome_rows(rows: list[dict], page: dict, reading: str) -> list[dict]:
    """The six `after_score_*` rows of 2026-12-16 (docstring), on `position_rows`' rows."""
    drv = {d["id"]: d for d in page["drives"]}
    by = {t: [r for r in rows if r["type"] == t] for t in ("last", "corta")}

    def pair(test: str, hit) -> dict:
        return {"test": f"after_score_{test}", "sample": "with_doubtful",
                "k1": sum(hit(r) for r in by["last"]), "n1": len(by["last"]),
                "k2": sum(hit(r) for r in by["corta"]), "n2": len(by["corta"]), "p": "",
                "reading": reading}

    out = [pair("beaten_defender", lambda r: r["second"] is not None and r["second"] == r["hdef"]),
           pair("nobody_and_not_back", lambda r: r["second"] is None and not r["back"]),
           pair("second_and_back", lambda r: r["second"] is not None and r["back"])]
    left = [r for r in rows if r["left"] is not None]
    over = {r["id"]: cover_gap(drv[r["id"]], r["helper"], r["left"]) > 0 for r in left}
    out.append({"test": "after_score_gap_sign_agrees", "sample": "with_doubtful",
                "k1": sum(over[r["id"]] == (r["second"] is not None) for r in left),
                "n1": len(left), "k2": "", "n2": "", "p": "", "reading": reading})
    named = [r for r in left if r["second"] is not None]
    out.append({"test": "after_score_nearest_other_is_his_second", "sample": "with_doubtful",
                "k1": sum(nearest_other(drv[r["id"]], r["helper"], r["left"]) == r["second"]
                          for r in named),
                "n1": len(named), "k2": "", "n2": "", "p": "", "reading": reading})
    pos = [r for r in left if last_by_position(drv[r["id"]], r["hdef"]) == r["helper"]]
    rest = [r for r in left if r not in pos]
    a, c = sum(over[r["id"]] for r in pos), sum(over[r["id"]] for r in rest)
    out.append({"test": "after_score_position_only", "sample": "with_doubtful", "k1": a,
                "n1": len(pos), "k2": c, "n2": len(rest),
                "p": fisher_greater(a, len(pos) - a, c, len(rest) - c), "reading": reading})
    return out


def scores(key: dict, labels: dict, page: dict | None = None) -> list[dict]:
    """Every score of the module docstring, one dict per line of the report; the
    `after_score_*` rows only when the page file is given."""
    rows = []
    for d in key["drives"]:
        lab = labels[d["id"]]
        if lab["type"] not in TYPES:
            raise SystemExit(f"{d['id']}: type {lab['type']!r}")
        second = None if lab["second"] == "none" else int(lab["second"])
        rows.append({"id": d["id"], "type": lab["type"], "has_second": second is not None,
                     "second": second, "back": bool(lab["back"]),
                     "doubtful": bool(lab["doubtful"]), "kd": d})
    out = []
    for tag in ("with_doubtful", "without_doubtful"):
        rs = [r for r in rows if tag == "with_doubtful" or not r["doubtful"]]
        by = {t: [r for r in rs if r["type"] == t] for t in TYPES}
        (sl, nl), (sc, nc) = share(by["last"], "has_second"), share(by["corta"], "has_second")
        p = fisher_greater(sl, nl - sl, sc, nc - sc)
        out.append({"test": "second_after_last_vs_corta", "sample": tag, "k1": sl, "n1": nl,
                    "k2": sc, "n2": nc, "p": p, "reading": "SUPPORTS" if p < ALPHA else "OPEN"})
        so, no = share(by["otra"], "has_second")
        out.append({"test": "second_after_otra", "sample": tag, "k1": so, "n1": no,
                    "k2": "", "n2": "", "p": "", "reading": "reported"})
        (bc, nc2), (bl, nl2) = share(by["corta"], "back"), share(by["last"], "back")
        p = fisher_greater(bc, nc2 - bc, bl, nl2 - bl)
        out.append({"test": "back_after_corta_vs_last", "sample": tag, "k1": bc, "n1": nc2,
                    "k2": bl, "n2": nl2, "p": p, "reading": "reported"})
    for h in ("clip_end", *HORIZONS):
        pos = neg = 0
        for r in rows:
            kd, s = r["kd"], r["second"]
            if s is None or s == kd["handler_def_index"] or kd["man_left_index"] is None:
                continue
            rot = kd["rotation"]
            mates = [i for i in rot if int(i) not in (s, kd["handler_def_index"])]
            vals = [rot[i][h] for i in mates]
            if rot[str(s)][h] is None or not vals or any(v is None for v in vals):
                continue
            diff = rot[str(s)][h] - float(np.mean(vals))
            pos += diff > 0
            neg += diff < 0
        p = sign_test(pos, neg)
        out.append({"test": f"tracking_sees_second_{h}", "sample": "with_doubtful", "k1": pos,
                    "n1": pos + neg, "k2": neg, "n2": "", "p": p,
                    "reading": ("SEES" if p < ALPHA else "OPEN") if h == "clip_end"
                    else "reported"})
    matchup_seconds = sum(r["second"] is not None and r["second"] == r["kd"]["handler_def_index"]
                          for r in rows)
    out.append({"test": "second_is_handler_matchup", "sample": "with_doubtful",
                "k1": matchup_seconds, "n1": sum(r["has_second"] for r in rows), "k2": "",
                "n2": "", "p": "", "reading": "reported"})
    hit = n = 0
    for r in rows:
        kd = r["kd"]
        if r["second"] is None or kd["man_left_index"] is None:
            continue
        vals = {int(i): v["clip_end"] for i, v in kd["rotation"].items()
                if v["clip_end"] is not None}
        if r["second"] not in vals or len(vals) < 2:
            continue
        n += 1
        hit += max(vals, key=vals.get) == r["second"]
    out.append({"test": "exploratory_top_rotator_clip_end", "sample": "with_doubtful",
                "k1": hit, "n1": n, "k2": "", "n2": "", "p": "",
                "reading": "exploratory, added after the score"})
    if page is not None:
        pos_rows = [{**r, "helper": r["kd"]["helper_index"], "left": r["kd"]["man_left_index"],
                     "hdef": r["kd"]["handler_def_index"]} for r in rows]
        out += position_rows(pos_rows, page, "after_score_", "after the score (audit)")
        out += outcome_rows(pos_rows, page, "after round 4's score (2026-12-16)")
    return out


def print_rows(res: list[dict]) -> None:
    def pct(k: object, n: object) -> str:
        if n in ("", 0) or not isinstance(n, int):
            return f"{k}" if k != "" else ""
        lo, hi = wilson(int(k), n)
        return f"{k}/{n} [{100 * lo:.0f},{100 * hi:.0f}]"
    for r in res:
        p = "" if r["p"] == "" else f"p {r['p']:.3f}"
        if r["test"].endswith("_auc"):
            cells = f"AUC {r['k1']:.2f}, n {r['n1']} vs {r['n2']}"
            print(f"{r['test']:40s} {r['sample']:16s} {cells:33s} {p:8s} {r['reading']}")
            continue
        print(f"{r['test']:40s} {r['sample']:16s} {pct(r['k1'], r['n1']):16s} "
              f"{pct(r['k2'], r['n2']):16s} {p:8s} {r['reading']}")


def run_score(out: Path) -> None:
    key = json.loads((out / "label_sample3_key.json").read_text(encoding="utf-8"))
    labels = json.loads((out / "label_coach3.json").read_text(encoding="utf-8"))["labels"]
    missing = sorted({d["id"] for d in key["drives"]} - set(labels))
    if missing:
        raise SystemExit(f"no label for {', '.join(missing)}")
    page = json.loads((out / "label_sample3.json").read_text(encoding="utf-8"))
    res = scores(key, labels, page)
    print_rows(res)
    with (out / "label_round3_scores.csv").open("w", newline="", encoding="utf-8") as f:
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
