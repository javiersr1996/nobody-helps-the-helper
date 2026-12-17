"""A model of the coach's labels, to read the drives he has not seen (item 33).

Usage: uv run python scripts/help_model.py {features,score} [--root D] [--cache D] [--out D]

Why (2026-12-17, his ask): "crear un modelo de predicción" from his labels and say, on the
drives he never labelled, how many carry a short help, how many a last man's help, and whether
somebody helps the helper. Everything below was fixed in the commit that adds this file, with
`features` run (it reads no label) and `score` never run.

**What is known without any model.** Rounds 1, 2 and 4 drew their drives uniformly, without
replacement, from the same 618 (`label_sample.py`, `label_round2.py`, `label_round4.py`): the
140 labelled drives are a random sample of the 618, so his shares carry to the other 478 with
a binomial interval (Wilson, `label_agreement.wilson`). That is the count. The model adds WHICH
drives, and `score` says how far to trust it.

**Labels.** Per drive: the helper he names (rounds 1, 2 without its 10 repeats, and 4), read as
"none" when it is the handler's own defender (round 3's rule); the type and the second help
from round 3 (on the helps of rounds 1-2 it kept) and round 4, as scored, no second look.
Rounds 5 and 6 are out: their clips are not drives of the 618 and showed the events.

**Model 1, the helper** (a conditional logit: one score per off-ball defender, "none" scores
0, softmax; L2 of 1 on the summed loss, no tuning). The window is `scbasket.helper`'s (the
start to the first pass or shot, at most 5 s). Per candidate, FEATURES_1: whether he gets into
the driver's path and whether he is in it at the start (`helper.in_path`), his least distance
to the path and to the driver, his largest step toward the driver, how far he ends from his
own man compared with the start (at his nearest frame to the driver), his distance to the rim
and to the driver at the start and whether he is the nearest of the four to each, whether he
defends the screener of the driver's pick, the driver's distance to the rim at the start, the
feet the driver gains, and the window's length.
**The type** is no model: "last" when the helper is the off-ball defender nearest the rim at
the drive's start (`label_round3.last_by_position`'s rule), else "corta". "otra" is never said.
**Model 2, the second help** (a logistic regression, same L2), on the drives with a helper,
read at the end of round 3's clip (`label_round3.clip_end`). The man left is the attacker the
raw matchup gives the helper at the start, or the attacker nearest him when it gives none.
FEATURES_2: `cover_gap` at the clip's end (the helper's distance to the man left minus the
nearest other defender's), that other defender's distance, the helper's, the largest step of
another defender toward the man left, whether the helper is the last man by position, whether
the matchup named the man left.

**`score`.** Leave one game out (10 games): each labelled drive is read by models that never
saw its game, end to end (model 2 gets model 1's helper, not his). On the labelled drives:
- `help_yes_no` and `exact` (the same defender, or none on both sides), against "always none"
  (one-sided sign test on the drives where they differ, ALPHA) and against the frozen rule v2
  (reports/coach_helper.csv), reported.
- `type`: on the drives where the model names his helper and he gave a type.
- `second_given_his_helper`: model 2 alone, fed his helper (AUC and share right), against
  "never a second help"; `second_end_to_end`: per drive, "a help with a second help" yes or no.
- the model's counts on the labelled drives beside his.
The ceiling is known and low: on 10 blind repeats he gave the same helper on 6
(`label_round2.py`). BEATS "always none" only if exact wins the sign test; otherwise the model
is not used for anything and the counts below are the sample's alone.
Then both models are fitted on every labelled drive and read the 478 he has not seen
(reports/help_model_predictions.csv); their counts stand beside the sample's estimate.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np
from label_agreement import coach_pick, wilson
from label_round3 import auc_greater, clip_end, sign_test

from scbasket.frames import N_SIDE, get_or_build
from scbasket.help_kinds import drive_kinds
from scbasket.helper import FROZEN, in_path, screener_defenders, window_frames
from scbasket.io import Dataset
from scbasket.rotation import _projection, _window_end
from scbasket.wind import FPS, HOOP, _row_of, help_table

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "raw" / "opendata-basketball"
REPORTS = ROOT / "reports"
ALPHA = 0.05
L2 = 1.0
FEATURES_1 = ("gets_in", "in_at_start", "path_min", "reach_min", "step", "leaves_man",
              "rim0", "nearest_rim", "driver0", "nearest_driver", "screener_def",
              "driver_rim0", "driver_gain", "window_s")
FEATURES_2 = ("gap", "other", "helper_far", "step_to_left", "last_by_position", "has_man")
NONE = N_SIDE - 1  # the "none" option's index among a drive's four candidates plus none


def _d(p: np.ndarray, q: np.ndarray) -> float:
    return float(np.linalg.norm(p - q))


def own_man(matchup0: np.ndarray, slot: int, handler: int) -> int | None:
    """The first attacker, never the handler, the raw matchup gives defender `slot`."""
    mine = [int(k) for k in np.flatnonzero(matchup0 == slot) if int(k) != handler]
    return mine[0] if mine else None


def candidate_features(xy: np.ndarray, r0: int, n: int, handler: int, cands: list[int],
                       matchup0: np.ndarray, screeners: list[int]) -> np.ndarray:
    """FEATURES_1 for each of `cands` (defender slots) over frames r0..r0+n: (len, F)."""
    inside, seg = in_path(xy, r0, handler, cands, n)
    h = xy[r0:r0 + n + 1, handler]
    rim0 = [_d(xy[r0, N_SIDE + c], HOOP) for c in cands]
    drv0 = [_d(xy[r0, N_SIDE + c], h[0]) for c in cands]
    rows = []
    for i, c in enumerate(cands):
        p = xy[r0:r0 + n + 1, N_SIDE + c]
        reach = np.linalg.norm(p - h, axis=1)
        t = int(reach.argmin())
        man = own_man(matchup0, c, handler)
        leaves = 0.0 if man is None else _d(p[t], xy[r0 + t, man]) - _d(p[0], xy[r0, man])
        step = max((_projection(p[0], p[k], h[k]) for k in range(1, n + 1)), default=0.0)
        rows.append([float(inside[1:, i].any() and not inside[0, i]), float(inside[0, i]),
                     float(seg[:, i].min()), float(reach.min()), step, leaves,
                     rim0[i], float(rim0[i] == min(rim0)), drv0[i],
                     float(drv0[i] == min(drv0)), float(c in screeners),
                     _d(h[0], HOOP), _d(h[0], HOOP) - _d(h[-1], HOOP), n / FPS])
    return np.array(rows)


def second_features(xy: np.ndarray, r0: int, t: int, handler: int, helper: int,
                    cands: list[int], matchup0: np.ndarray) -> np.ndarray:
    """FEATURES_2 for `helper` (a defender slot among `cands`) at frame r0+t."""
    man = own_man(matchup0, helper, handler)
    left = man
    if left is None:
        left = min((k for k in range(N_SIDE) if k != handler),
                   key=lambda k: _d(xy[r0, N_SIDE + helper], xy[r0, k]))
    target = xy[r0 + t, left]
    others = [k for k in range(N_SIDE) if k != helper]
    other = min(_d(xy[r0 + t, N_SIDE + k], target) for k in others)
    far = _d(xy[r0 + t, N_SIDE + helper], target)
    step = max(_projection(xy[r0, N_SIDE + k], xy[r0 + t, N_SIDE + k], target) for k in others)
    return np.array([far - other, other, far, step,
                     float(helper == last_slot(xy, r0, cands)), float(man is not None)])


def last_slot(xy: np.ndarray, r0: int, cands: list[int]) -> int:
    """The off-ball defender nearest the rim at the start: the last man by position."""
    return min(cands, key=lambda c: _d(xy[r0, N_SIDE + c], HOOP))


def universe(ds: Dataset, cache: Path) -> list[dict]:
    """One dict per drive of the 618, in `label_sample.py`'s order, with both feature sets
    (the second one for each of the four candidates as helper)."""
    out = []
    for g in ds.game_ids:
        frames, ev = get_or_build(ds, g, cache), ds.events(g)
        xy = frames.xy.astype(np.float64)
        drives = ev["drives"].set_index("id")
        kinds = drive_kinds(frames, ev["drives"], help_table(frames, ev["drives"]))
        for k in kinds.itertuples(index=False):
            d = drives.loc[k.drive_id]
            r0 = _row_of(frames.frame_idx, int(k.start_frame))
            s, hd = int(k.handler_slot), int(k.handler_def_slot)
            cands = [c for c in range(N_SIDE) if c != hd]
            n = window_frames(frames, ev, d, r0, FROZEN.cap_frames)
            scr = screener_defenders(frames, ev["picks"], d, r0, n, s)
            m0 = frames.matchup[r0]
            t = max(0, _window_end(frames, r0, max(clip_end(ev, d), 0)) - r0)
            out.append({"drive_id": k.drive_id, "game": int(g), "cands": cands,
                        "x1": candidate_features(xy, r0, n, s, cands, m0, scr),
                        "x2": np.array([second_features(xy, r0, t, s, c, cands, m0)
                                        for c in cands]),
                        "last": last_slot(xy, r0, cands)})
    return out


def labels() -> dict[str, dict]:
    """drive_id -> his label: `helper` (defender slot or None), `type` and `second` (None when
    he was not asked), `id`."""
    def load(name: str) -> dict:
        return json.loads((REPORTS / name).read_text(encoding="utf-8"))
    out: dict[str, dict] = {}
    for key, lab in (("label_sample_key.json", "label_coach.json"),
                     ("label_sample2_key.json", "label_coach2.json"),
                     ("label_sample4_key.json", "label_coach4.json")):
        marks = load(lab)["labels"]
        for d in load(key)["drives"]:
            if d.get("repeat_of"):
                continue
            m = marks[d["id"]]
            pick = coach_pick(m)
            helper = None if pick in (None, d["handler_def_index"]) else pick - N_SIDE
            asked = helper is not None and m.get("type") is not None
            out[d["drive_id"]] = {
                "id": d["id"], "helper": helper, "type": m["type"] if asked else None,
                "second": (m["second"] != "none") if asked else None}
    marks3 = load("label_coach3.json")["labels"]
    for d in load("label_sample3_key.json")["drives"]:
        m, row = marks3[d["id"]], out[d["drive_id"]]
        if row["helper"] != d["helper_index"] - N_SIDE:
            raise SystemExit(f"{d['id']}: round 3's helper is not the one of {row['id']}")
        row["type"], row["second"] = m["type"], m["second"] != "none"
    return out


def fit(x: np.ndarray, y: np.ndarray, l2: float = L2, steps: int = 20000) -> dict:
    """Conditional logit by gradient descent. `x` (drives, options, F), `y` the chosen option,
    or x.shape[1] for "none" (score 0). Returns the standardisation and the weights."""
    flat = x.reshape(-1, x.shape[-1])
    mu, sd = flat.mean(0), np.where(flat.std(0) > 0, flat.std(0), 1.0)
    z = np.concatenate([(x - mu) / sd, np.ones((*x.shape[:2], 1))], axis=-1)
    hot = np.zeros((len(y), x.shape[1] + 1))
    hot[np.arange(len(y)), y] = 1.0
    w = np.zeros(z.shape[-1])
    pen = np.append(np.full(x.shape[-1], l2), 0.0)
    for _ in range(steps):
        grad = np.einsum("do,dof->f", _soft(z @ w)[:, :-1] - hot[:, :-1], z) + pen * w
        w -= 0.05 * grad / len(y)
    return {"mu": mu, "sd": sd, "w": w}


def _soft(s: np.ndarray) -> np.ndarray:
    s = np.concatenate([s, np.zeros((len(s), 1))], axis=1)
    e = np.exp(s - s.max(axis=1, keepdims=True))
    return e / e.sum(axis=1, keepdims=True)


def predict(m: dict, x: np.ndarray) -> np.ndarray:
    """Probabilities (drives, options + 1); the last column is "none"."""
    z = np.concatenate([(x - m["mu"]) / m["sd"], np.ones((*x.shape[:2], 1))], axis=-1)
    return _soft(z @ m["w"])


def train(rows: list[dict], lab: dict) -> tuple[dict, dict]:
    """Both models on `rows` (labelled drives)."""
    y1 = np.array([NONE if lab[r["drive_id"]]["helper"] is None
                   else r["cands"].index(lab[r["drive_id"]]["helper"]) for r in rows])
    m1 = fit(np.stack([r["x1"] for r in rows]), y1)
    asked = [r for r in rows if lab[r["drive_id"]]["second"] is not None]
    x2 = np.stack([r["x2"][r["cands"].index(lab[r["drive_id"]]["helper"])] for r in asked])
    y2 = np.array([0 if lab[r["drive_id"]]["second"] else 1 for r in asked])
    return m1, fit(x2[:, None, :], y2)


def read(rows: list[dict], m1: dict, m2: dict) -> list[dict]:
    """The models' reading of `rows`: helper (slot or None), type, second, probabilities."""
    p1 = predict(m1, np.stack([r["x1"] for r in rows]))
    out = []
    for r, p in zip(rows, p1, strict=True):
        i = int(p.argmax())
        helper = None if i == NONE else r["cands"][i]
        j = int(p[:NONE].argmax()) if helper is None else i
        p2 = float(predict(m2, r["x2"][j][None, None, :])[0, 0])
        out.append({"drive_id": r["drive_id"], "game": r["game"], "helper": helper,
                    "p_help": float(1 - p[NONE]),
                    "type": None if helper is None else
                    ("last" if helper == r["last"] else "corta"),
                    "second": None if helper is None else p2 >= 0.5, "p_second": p2})
    return out


def cross_read(rows: list[dict], lab: dict) -> tuple[list[dict], dict[str, float]]:
    """Leave one game out: the end-to-end reading of every labelled drive, and model 2's
    probability when fed his helper (drive_id -> p, drives he typed)."""
    out, oracle = [], {}
    for g in sorted({r["game"] for r in rows}):
        m1, m2 = train([r for r in rows if r["game"] != g], lab)
        held = [r for r in rows if r["game"] == g]
        out += read(held, m1, m2)
        for r in held:
            his = lab[r["drive_id"]]
            if his["second"] is not None:
                x = r["x2"][r["cands"].index(his["helper"])]
                oracle[r["drive_id"]] = float(predict(m2, x[None, None, :])[0, 0])
    return out, oracle


def versus(right_a: list[bool], right_b: list[bool]) -> tuple[int, int, float]:
    """Drives only a gets right, only b gets right, and a's one-sided sign test."""
    wins = sum(a and not b for a, b in zip(right_a, right_b, strict=True))
    losses = sum(b and not a for a, b in zip(right_a, right_b, strict=True))
    return wins, losses, sign_test(wins, losses)


def score_rows(cv: list[dict], oracle: dict[str, float], lab: dict, v2: dict) -> list[dict]:
    his = [lab[c["drive_id"]] for c in cv]
    n = len(cv)
    res = []

    def row(test: str, k: int, total: int, **more: object) -> None:
        lo, hi = wilson(k, total) if total else (0.0, 0.0)
        res.append({"test": test, "k": k, "n": total, "lo": round(lo, 3), "hi": round(hi, 3),
                    "wins": "", "losses": "", "p": "", "reading": "", **more})

    for name, ok in (("help_yes_no", lambda a, b: (a is None) == (b is None)),
                     ("exact", lambda a, b: a == b)):
        model = [ok(c["helper"], h["helper"]) for c, h in zip(cv, his, strict=True)]
        none = [ok(None, h["helper"]) for h in his]
        rule = [ok(v2[c["drive_id"]], h["helper"]) for c, h in zip(cv, his, strict=True)]
        w, lost, p = versus(model, none)
        verdict = "" if name != "exact" else (
            "BEATS always none" if p < ALPHA else "DOES NOT beat always none")
        row(f"{name}_model", sum(model), n, wins=w, losses=lost, p=p, reading=verdict)
        row(f"{name}_always_none", sum(none), n)
        w, lost, p = versus(model, rule)
        row(f"{name}_rule_v2", sum(rule), n, wins=w, losses=lost, p=p,
            reading="wins and losses are the model's against the rule; reported")
    typed = [(c, h) for c, h in zip(cv, his, strict=True)
             if h["type"] is not None and c["helper"] == h["helper"]]
    row("type_on_his_helper", sum(c["type"] == h["type"] for c, h in typed), len(typed),
        reading="the model never says otra")
    asked = [(oracle[c["drive_id"]], h["second"]) for c, h in zip(cv, his, strict=True)
             if h["second"] is not None]
    auc, p = auc_greater([q for q, s in asked if s], [q for q, s in asked if not s])
    right = [(q >= 0.5) == s for q, s in asked]
    w, lost, ps = versus(right, [not s for _, s in asked])
    row("second_given_his_helper", sum(right), len(asked), wins=w, losses=lost, p=ps,
        reading=f"against never a second help; AUC {auc:.3f}, permutation p {p:.4f}")
    row("second_never", sum(not s for _, s in asked), len(asked))
    known = [(c, h) for c, h in zip(cv, his, strict=True)
             if h["helper"] is None or h["second"] is not None]
    e2e = [bool(c["second"]) == bool(h["second"]) for c, h in known]
    w, lost, p = versus(e2e, [not h["second"] for _, h in known])
    row("second_end_to_end", sum(e2e), len(known), wins=w, losses=lost, p=p,
        reading="a help with a second help, yes or no, per drive; against never")
    for what, mine, theirs in (
            ("help", lambda c: c["helper"] is not None, lambda h: h["helper"] is not None),
            ("corta", lambda c: c["type"] == "corta", lambda h: h["type"] == "corta"),
            ("last", lambda c: c["type"] == "last", lambda h: h["type"] == "last"),
            ("second", lambda c: bool(c["second"]), lambda h: bool(h["second"]))):
        row(f"count_{what}_model_cv", sum(mine(c) for c in cv), n,
            reading=f"his count on the same drives: {sum(theirs(h) for h in his)}")
    return res


def estimate_rows(his: list[dict], rest: list[dict]) -> list[dict]:
    """His shares carried to the drives he has not seen, and the fitted models' counts there."""
    m, res = len(rest), []
    typed = [h for h in his if h["helper"] is None or h["type"] is not None]
    for what, pool, hit, mine in (
            ("help", his, lambda h: h["helper"] is not None, lambda c: c["helper"] is not None),
            ("corta", typed, lambda h: h["type"] == "corta", lambda c: c["type"] == "corta"),
            ("last", typed, lambda h: h["type"] == "last", lambda c: c["type"] == "last"),
            ("second", typed, lambda h: bool(h["second"]), lambda c: bool(c["second"]))):
        k = sum(hit(h) for h in pool)
        lo, hi = wilson(k, len(pool))
        res.append({"test": f"unseen_{what}", "k": k, "n": len(pool), "lo": round(lo, 3),
                    "hi": round(hi, 3), "wins": "", "losses": "", "p": "",
                    "reading": f"of the {m} unseen: sample {round(k / len(pool) * m)} "
                               f"({round(lo * m)} to {round(hi * m)}); the model names "
                               f"{sum(mine(c) for c in rest)}"})
    return res


def run_score(ds: Dataset, cache: Path, out: Path) -> None:
    rows, lab = universe(ds, cache), labels()
    seen = [r for r in rows if r["drive_id"] in lab]
    cv, oracle = cross_read(seen, lab)
    with (REPORTS / "coach_helper.csv").open(encoding="utf-8") as f:
        v2 = {r["drive_id"]: int(float(r["defender_index"])) - N_SIDE
              if r["status"] == "helper" else None for r in csv.DictReader(f)}
    m1, m2 = train(seen, lab)
    full = read(rows, m1, m2)
    rest = [c for c in full if c["drive_id"] not in lab]
    res = score_rows(cv, oracle, lab, v2) + estimate_rows(
        [lab[r["drive_id"]] for r in seen], rest)
    with (out / "help_model_scores.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(res[0]))
        w.writeheader()
        w.writerows(res)
    by_cv = {c["drive_id"]: c for c in cv}
    with (out / "help_model_predictions.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["drive_id", "game", "label_id", "his_helper", "his_type", "his_second",
                    "reading", "helper", "p_help", "type", "second", "p_second"])
        for c in full:
            h = lab.get(c["drive_id"])
            c = by_cv.get(c["drive_id"], c)
            idx = lambda s: "" if s is None else N_SIDE + s  # noqa: E731
            w.writerow([c["drive_id"], c["game"], h["id"] if h else "",
                        idx(h["helper"]) if h else "", (h["type"] or "") if h else "",
                        "" if not h or h["second"] is None else int(h["second"]),
                        "left out of the fit (its game)" if h else "fitted on every label",
                        idx(c["helper"]), round(c["p_help"], 3), c["type"] or "",
                        "" if c["second"] is None else int(c["second"]),
                        round(c["p_second"], 3)])
    print(f"{len(seen)} labelled drives of {len(rows)}, {len(rest)} unseen")
    for r in res:
        print(f"{r['test']:28} {r['k']:>4} / {r['n']:<4} [{r['lo']}, {r['hi']}] "
              f"{r['wins']} {r['losses']} {r['p']} {r['reading']}")
    for name, m, feats in (("model 1", m1, FEATURES_1), ("model 2", m2, FEATURES_2)):
        print(name, "weights (standardised):",
              ", ".join(f"{f} {w:+.2f}" for f, w in zip((*feats, "bias"), m["w"], strict=True)))


def run_features(ds: Dataset, cache: Path) -> None:
    rows = universe(ds, cache)
    x1 = np.concatenate([r["x1"] for r in rows])
    x2 = np.concatenate([r["x2"] for r in rows])
    print(f"{len(rows)} drives, {len(x1)} candidates; finite {np.isfinite(x1).all()} "
          f"{np.isfinite(x2).all()}")
    for feats, x in ((FEATURES_1, x1), (FEATURES_2, x2)):
        for f, col in zip(feats, x.T, strict=True):
            print(f"  {f:18} min {col.min():8.2f}  median {np.median(col):8.2f}  "
                  f"max {col.max():8.2f}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("mode", choices=("features", "score"))
    ap.add_argument("--root", type=Path, default=DATA)
    ap.add_argument("--cache", type=Path, default=ROOT / "data" / "interim")
    ap.add_argument("--out", type=Path, default=REPORTS)
    a = ap.parse_args()
    ds = Dataset(a.root)
    if a.mode == "features":
        run_features(ds, a.cache)
    else:
        run_score(ds, a.cache, a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
