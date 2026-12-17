"""Round 5: does the provider's `drives` table hold every penetration? Fixed before the labels.

Every round so far drew from the drives the provider names (618 in the cache). This round asks
the coach about touches that LOOK like a drive and that the provider does not call one.

THE GEOMETRY (from the provider's own `touches`, nothing tuned on a label). A touch is a
candidate when: at least one dribble; it never is in the backcourt (`regionsIn`) and starts and
ends in the same half; it starts within START_MAX_FT of the hoop, gains at least GAIN_MIN_FT
toward it (start distance minus end distance) and ends within END_MAX_FT of it. The same three
numbers read on the provider's drives (their `location` and `endLoc`) say how much of his own
table the geometry holds (`run_count` prints it).

THE SAMPLE. N_MISSED candidates the provider does NOT call a drive (no row of `drives` carries
the touch) and N_CONTROL candidates he does, never labelled before, drawn with SEED and shown
shuffled as N01..N30. Both kinds are cut by ONE rule, so a clip does not say which kind it is:
the clip's start is the frame, in the 3 s before the handler's closest point to the hoop inside
the touch, where he is farthest from it; it ends as round 3's clips do (first shot, or 2 s after
the first pass, plus 0.4 s, 7 s at most).

THE EVENTS (added 2026-12-17 at the coach's word, before any label): each clip carries the
provider's events of its chance that fall inside it, as the public viewer draws them (who, and
who with): ball screens, off-ball screens, handoffs, passes, shots, fouls, turnovers, rebounds;
a screen or handoff in the 3 s before the clip is listed under the court, with how long before.
NOT the provider's `drives`, `isolations`, `posts` or `closeouts`: those are his reading of what
the handler does, which is the question asked.

THE LABEL, every field required: is it a penetration (yes / no); if yes, round 4's fields
(helper or nobody, type, second helper or nobody, back).

THE SCORE, once, descriptive (no test, no threshold; 20 clips give an interval about 40 points
wide, said as such):
- `missed_is_drive`: of the N_MISSED, how many he calls a penetration, with the exact 95 %
  interval, and the same share carried to all the candidates the provider does not call a drive
  (the estimate of what his table misses under this geometry).
- `control_is_drive`: of the N_CONTROL, how many he calls a penetration (what the same eye says
  of the provider's own drives cut the same way).
- `missed_without_post_or_transition`: the first line again without the touches the provider
  tags as a post-up or that are in a transition chance.
- `help_named`: among the clips he calls a penetration, a helper named, missed against control.
What it cannot say: touches outside the geometry (it holds for part of the provider's drives
only), and one coach's eye.

    uv run python scripts/label_round5.py count     # every candidate: drive_like_touches.csv
    uv run python scripts/label_round5.py sample    # reports/label_sample5.json and its key
    uv run python scripts/label_round5.py score     # after reports/label_coach5.json exists
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from label_round3 import clip_end
from label_sample import META, page_drive
from viewer_clips import events_of, page_event

from scbasket.court import HOOP_X
from scbasket.frames import get_or_build
from scbasket.io import Dataset
from scbasket.wind import _row_of

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "raw" / "opendata-basketball"
REPORTS = ROOT / "reports"
SEED = 2026121705  # the date and the round
START_MAX_FT, GAIN_MIN_FT, END_MAX_FT = 35.0, 10.0, 12.0
N_MISSED, N_CONTROL = 20, 10
LOOK_BACK = 75  # frames (3 s) before the closest point where the clip may start
SEEN_KEYS = ("label_sample_key.json", "label_sample2_key.json", "label_sample3_key.json",
             "label_sample4_key.json")
TAGS = ("posts", "isolations", "picks", "handoffs", "closeouts")
SCREENS = ("pick", "off_ball_screen", "handoff")
BEFORE = 75  # frames (3 s) before the clip whose screens are still listed
EVENT_KINDS = ("pick", "off_ball_screen", "handoff", "pass", "shot", "foul", "turnover",
               "rebound")


def hoop_dist(loc) -> float:
    """Feet from a raw event location to the nearer hoop (events are not rotated)."""
    return float(np.hypot(abs(loc[0]) - abs(HOOP_X), loc[1]))


def _is_loc(v) -> bool:
    return isinstance(v, (list, tuple, np.ndarray)) and len(v) == 2


def looks_like_drive(d0: float, d1: float) -> bool:
    return d0 <= START_MAX_FT and d0 - d1 >= GAIN_MIN_FT and d1 <= END_MAX_FT


def candidates(ev: dict, game: int) -> list[dict]:
    """The touches of one game that meet the geometry, with what the provider says of each."""
    drive_of = dict(zip(ev["drives"]["touchId"], ev["drives"]["id"], strict=True))
    tagged = {k: set(ev[k]["touchId"].dropna()) for k in TAGS}
    transition = ev["chances"].set_index("id")["transition"]
    out = []
    for t in ev["touches"].itertuples(index=False):
        a, b = t.location, t.endLoc
        if not (_is_loc(a) and _is_loc(b)) or a[0] * b[0] <= 0 or t.numDribbles < 1:
            continue
        if "backcourt" in list(t.regionsIn):
            continue
        d0, d1 = hoop_dist(a), hoop_dist(b)
        if not looks_like_drive(d0, d1):
            continue
        out.append({"game": int(game), "touch_id": t.id, "chance_id": t.chanceId,
                    "player_id": int(t.playerId), "start_frame": int(t.startFrame),
                    "end_frame": int(t.endFrame), "start_ft": round(d0, 1), "end_ft": round(d1, 1),
                    "dribbles": int(t.numDribbles), "drive_id": drive_of.get(t.id),
                    "transition": bool(transition.get(t.chanceId, False)),
                    **{k: t.id in s for k, s in tagged.items()}})
    return out


def clip_start(frames, c: dict) -> tuple[int, int] | None:
    """(start frame, handler slot) of the clip, or None when the cache cannot show the touch."""
    r0, r1 = _row_of(frames.frame_idx, c["start_frame"]), _row_of(frames.frame_idx, c["end_frame"])
    if r0 < 0 or r1 < 0 or r1 - r0 != c["end_frame"] - c["start_frame"]:
        return None
    slot = np.flatnonzero(frames.off_ids[r0] == c["player_id"])
    if len(slot) != 1 or (frames.off_ids[r0:r1 + 1] != frames.off_ids[r0]).any():
        return None
    h = int(slot[0])
    dist = np.hypot(frames.xy[r0:r1 + 1, h, 0] - HOOP_X, frames.xy[r0:r1 + 1, h, 1])
    closest = int(dist.argmin())
    lo = max(0, closest - LOOK_BACK)
    start = lo + int(dist[lo:closest + 1].argmax())
    return c["start_frame"] + start, h


def clip_events(frames, ev: dict, r: dict, drive: dict, start_i: int) -> list[dict]:
    """The provider's events inside the clip (EVENT_KINDS only), in the page's frames and
    indexes; a screen or handoff up to BEFORE frames before the clip keeps its negative frame."""
    d = SimpleNamespace(startFrame=r["clip_start_frame"], chanceId=r["chance_id"], category=None,
                        endType=None, ballhandlerId=None)
    chance = ev["chances"].set_index("id").loc[r["chance_id"]]
    r0 = _row_of(frames.frame_idx, r["clip_start_frame"])
    f0 = r["clip_start_frame"] - start_i
    last = f0 + drive["n_frames"] - 1
    inside = sorted((e for e in events_of(ev, d, chance)
                     if e[1] in EVENT_KINDS and f0 <= e[0] <= last
                     or e[1] in SCREENS and f0 - BEFORE <= e[0] < f0), key=lambda e: e[:3])
    return [{k: v for k, v in page_event(frames, r0, f0, last, e).items() if k != "text"}
            for e in inside]


def seen_drives() -> set[str]:
    seen = set()
    for name in SEEN_KEYS:
        key = json.loads((REPORTS / name).read_text(encoding="utf-8"))
        seen |= {d["drive_id"] for d in key["drives"]}
    return seen


def universe(ds: Dataset, cache: Path) -> tuple[list[dict], dict]:
    """Every candidate the cache can show, with its clip start, and the games' context."""
    rows, context = [], {}
    for g in ds.game_ids:
        frames, ev = get_or_build(ds, g, cache), ds.events(g)
        context[g] = (frames, ev)
        for c in candidates(ev, g):
            cs = clip_start(frames, c)
            rows.append({**c, "showable": cs is not None,
                         "clip_start_frame": cs[0] if cs else None,
                         "handler_slot": cs[1] if cs else None})
    return rows, context


def draw(rows: list[dict], seen: set[str], seed: int = SEED) -> list[int]:
    """Positions into `rows` of the N_MISSED and N_CONTROL drawn clips, in the shuffled order."""
    rng = np.random.default_rng(seed)
    missed = [i for i, r in enumerate(rows) if r["showable"] and r["drive_id"] is None]
    control = [i for i, r in enumerate(rows)
               if r["showable"] and r["drive_id"] is not None and r["drive_id"] not in seen]
    picked = (list(rng.choice(missed, N_MISSED, replace=False))
              + list(rng.choice(control, N_CONTROL, replace=False)))
    return [int(picked[i]) for i in rng.permutation(len(picked))]


def provider_coverage(ds: Dataset) -> tuple[int, int]:
    """How many of the provider's drives meet the geometry on their own start and end."""
    k = n = 0
    for g in ds.game_ids:
        for d in ds.events(g)["drives"].itertuples(index=False):
            if _is_loc(d.location) and _is_loc(d.endLoc):
                n += 1
                k += looks_like_drive(hoop_dist(d.location), hoop_dist(d.endLoc))
    return k, n


def counts(rows: list[dict]) -> dict:
    missed = [r for r in rows if r["drive_id"] is None]
    return {"candidates": len(rows), "provider_drive": len(rows) - len(missed),
            "not_a_drive": len(missed),
            "not_a_drive_showable": sum(r["showable"] for r in missed),
            "not_a_drive_post": sum(r["posts"] for r in missed),
            "not_a_drive_transition": sum(r["transition"] for r in missed),
            "not_a_drive_plain": sum(not (r["posts"] or r["transition"]) for r in missed)}


CSV_FIELDS = ("game", "touch_id", "chance_id", "start_frame", "end_frame", "start_ft", "end_ft",
              "dribbles", "drive_id", "transition", *TAGS, "showable", "ending")
ENDINGS = ("shot", "pass", "foul", "turnover", "other")


def ending_of(outcomes) -> str:
    """How a touch ends, from the provider's `outcomes` of it: the first of ENDINGS that fits."""
    o = set(outcomes)
    if o & {"FGM", "FGX", "FGM3", "FGX3"}:
        return "shot"
    if "FOUL" in o:
        return "foul"
    return "turnover" if "TO" in o else "pass" if "PASS" in o else "other"


def by_ending(rows: list[dict]) -> dict[str, list[int]]:
    """For each ending: [touches the provider names no drive on, touches]."""
    return {e: [sum(r["ending"] == e and not r["drive_id"] for r in rows),
                sum(r["ending"] == e for r in rows)] for e in ENDINGS}


def run_count(ds: Dataset, cache: Path, out: Path) -> None:
    """Every touch that meets the geometry, one row each; `drive_id` is empty where the provider
    names no drive on it."""
    rows, context = universe(ds, cache)
    for g, (_, ev) in context.items():
        outcomes = dict(zip(ev["touches"]["id"], ev["touches"]["outcomes"], strict=True))
        for r in rows:
            if r["game"] == g:
                r["ending"] = ending_of(outcomes[r["touch_id"]])
    k, n = provider_coverage(ds)
    with (out / "drive_like_touches.csv").open("w", newline="\n", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_FIELDS, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows({**r, "drive_id": r["drive_id"] or ""} for r in rows)
    (out / "drive_like_touches.json").write_text(json.dumps(
        {"provider_drives": n, "provider_drives_in_geometry": k, **counts(rows),
         "not_a_drive_by_ending": by_ending(rows)}, indent=1) + "\n",
        encoding="utf-8", newline="\n")
    print(f"the geometry holds for {k} of the provider's {n} drives")
    for name, v in counts(rows).items():
        print(f"  {name}: {v}")


def run_sample(ds: Dataset, cache: Path, out: Path) -> None:
    rows, context = universe(ds, cache)
    order = draw(rows, seen_drives())
    page = {"meta": {**META, "n_drives": len(order)}, "drives": []}
    key = {"seed": SEED, "geometry": {"start_max_ft": START_MAX_FT, "gain_min_ft": GAIN_MIN_FT,
                                      "end_max_ft": END_MAX_FT},
           "counts": counts(rows), "drives": []}
    for n, pos in enumerate(order, start=1):
        r = rows[pos]
        frames, ev = context[r["game"]]
        d = SimpleNamespace(startFrame=r["clip_start_frame"], chanceId=r["chance_id"])
        pid = f"N{n:02d}"
        drive, start_i = page_drive(frames, ev, d, r["handler_slot"], pid,
                                    end_offset=clip_end(ev, d))
        drive["events"] = clip_events(frames, ev, r, drive, start_i)
        page["drives"].append(drive)
        key["drives"].append({"id": pid, "kind": "control" if r["drive_id"] else "missed",
                              "handler_index": r["handler_slot"], "drive_start_index": start_i,
                              **{k: v for k, v in r.items()
                                 if k not in ("showable", "handler_slot")}})
    (out / "label_sample5.json").write_text(json.dumps(page, separators=(",", ":")),
                                            encoding="utf-8")
    (out / "label_sample5_key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
    lens = sorted((d["n_frames"] - 1 - d["drive_start_index"]) / d["fps"] for d in page["drives"])
    print(f"{len(order)} clips from {len({d['game'] for d in key['drives']})} games; clip after "
          f"the start: median {lens[len(lens) // 2]:.2f} s, range {lens[0]:.2f}-{lens[-1]:.2f} s")
    for name, v in key["counts"].items():
        print(f"  {name}: {v}")


def _tail(k: int, n: int, p: float) -> float:
    """P(X >= k) for X binomial(n, p)."""
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k, n + 1))


def _solve(f, target: float) -> float:
    """The p in [0, 1] where the increasing f(p) reaches target, by bisection."""
    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if f(mid) < target else (lo, mid)
    return (lo + hi) / 2


def exact_interval(k: int, n: int, level: float = 0.95) -> tuple[float, float]:
    """Clopper-Pearson interval of k successes in n (no dependency: the binomial tail itself)."""
    a = (1 - level) / 2
    return (0.0 if k == 0 else _solve(lambda p: _tail(k, n, p), a),
            1.0 if k == n else _solve(lambda p: _tail(k + 1, n, p), 1 - a))


def scores(key: dict, labels: dict) -> list[dict]:
    """Every line of the module docstring's score, one dict each."""
    rows = [{**d, "is_drive": bool(labels[d["id"]]["is_drive"]),
             "helped": labels[d["id"]]["helper"] not in (None, "none")} for d in key["drives"]]
    missed = [r for r in rows if r["kind"] == "missed"]
    control = [r for r in rows if r["kind"] == "control"]
    plain = [r for r in missed if not (r["posts"] or r["transition"])]

    def line(test: str, part: list[dict], carried_to: int | None = None) -> dict:
        k, n = sum(r["is_drive"] for r in part), len(part)
        lo, hi = exact_interval(k, n) if n else (float("nan"), float("nan"))
        row = {"test": test, "k": k, "n": n, "lo": round(lo, 3), "hi": round(hi, 3),
               "carried_to": "", "estimate": "", "estimate_lo": "", "estimate_hi": ""}
        if carried_to is not None and n:
            row.update(carried_to=carried_to, estimate=round(carried_to * k / n, 1),
                       estimate_lo=round(carried_to * lo, 1), estimate_hi=round(carried_to * hi, 1))
        return row

    def helped(test: str, part: list[dict]) -> dict:
        drives = [r for r in part if r["is_drive"]]
        return {"test": test, "k": sum(r["helped"] for r in drives), "n": len(drives), "lo": "",
                "hi": "", "carried_to": "", "estimate": "", "estimate_lo": "", "estimate_hi": ""}

    c = key["counts"]
    return [line("missed_is_drive", missed, c["not_a_drive"]),
            line("control_is_drive", control),
            line("missed_without_post_or_transition", plain, c["not_a_drive_plain"]),
            helped("help_named_missed", missed), helped("help_named_control", control)]


def second_by_type(labels: dict) -> dict[str, tuple[int, int]]:
    """(second helps, helps) by the help's type. NOT a line of the score: after it, descriptive."""
    out = {}
    for t in ("last", "corta"):
        mine = [v for v in labels.values() if v["type"] == t]
        out[t] = (sum(v["second"] != "none" for v in mine), len(mine))
    return out


def _all_of(row: dict) -> str:
    return ("all " if row["k"] == row["n"] else "") + f"{row['k']} of the {row['n']}"


def facts() -> dict[str, str]:
    """Round 5's numbers as docs/HARD.md prints them, from the committed files."""
    key = json.loads((REPORTS / "label_sample5_key.json").read_text(encoding="utf-8"))
    labels = json.loads((REPORTS / "label_coach5.json").read_text(encoding="utf-8"))["labels"]
    count = json.loads((REPORTS / "drive_like_touches.json").read_text(encoding="utf-8"))
    res = {r["test"]: r for r in scores(key, labels)}
    sec = second_by_type(labels)
    unseen = sum(labels[d["id"]]["second"] not in (None, "none") and d["kind"] == "missed"
                 for d in key["drives"])
    m, c = res["missed_is_drive"], res["control_is_drive"]
    return {
        "geometry": f"{count['provider_drives_in_geometry']} of the provider's "
                    f"{count['provider_drives']} drives",
        "candidates": f"{count['candidates']} touches",
        "not_named": f"{count['not_a_drive']} of them",
        "missed": _all_of(m),
        "control": _all_of(c),
        "floor": f"at least {int(m['estimate_lo'])} of the {m['carried_to']}",
        "helped": f"{res['help_named_missed']['k']} of those {res['help_named_missed']['n']}",
        "helped_control": (f"{res['help_named_control']['k']} of the "
                           f"{res['help_named_control']['n']}"),
        "second": f"{sec['last'][0]} of {sec['last'][1]} last-man helps and "
                  f"{sec['corta'][0]} of {sec['corta'][1]} short ones",
        "second_unseen": f"{unseen} of those {sec['last'][0] + sec['corta'][0]} second helps",
        "endings": ", ".join(f"{k} of {n} that end in a {e}" for e, (k, n) in
                             count["not_a_drive_by_ending"].items() if e != "other"),
    }


def run_score(out: Path) -> None:
    key = json.loads((out / "label_sample5_key.json").read_text(encoding="utf-8"))
    labels = json.loads((out / "label_coach5.json").read_text(encoding="utf-8"))["labels"]
    res = scores(key, labels)
    with (out / "label_round5_scores.csv").open("w", newline="\n", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(res[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(res)
    for r in res:
        print("  ".join(f"{k}={v}" for k, v in r.items() if v != ""))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", choices=("count", "sample", "score"))
    ap.add_argument("--cache", type=Path, default=ROOT / "data" / "interim")
    ap.add_argument("--out", type=Path, default=REPORTS)
    args = ap.parse_args()
    if args.command == "score":
        run_score(args.out)
        return 0
    ds = Dataset(DATA)
    (run_count if args.command == "count" else run_sample)(ds, args.cache, args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
