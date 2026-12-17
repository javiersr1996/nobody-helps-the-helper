"""Round 7: a blind second look at drives he has labelled. Is the model at the labels' ceiling?

Usage: uv run python scripts/label_round7.py {sample,score,refit}

Why (2026-12-17, item 33): the model of his labels (`help_model.py`, scored once in 87492e5)
names his helper or none on 85 of 140 drives, and a scratchpad probe found neither more labels
nor more features move it. He agrees with himself on 6 of 10 blind repeats (round 2). If the
labels are that noisy, 85 of 140 may be all a model can get. Ten repeats cannot say; this round
can. Everything below is fixed in the commit that adds this file, before any round-7 label.

`sample` (seed SEED, no dataset: the clips are the committed ones he saw the first time, from
reports/label_sample.json, label_sample2.json and label_sample4.json, frame for frame):
- `disagree`: every labelled drive where the model's frozen reading (the `helper` column of
  reports/help_model_predictions.csv, each game read without its own labels) and his first
  label differ on "a help, yes or no".
- `agree`: N_AGREE drawn uniformly without replacement among the other labelled drives.
- Shuffled together, ids Q01.., nothing on the page says which is which or what he or the model
  said (reports/label_sample7.json); the key (label_sample7_key.json) holds the source id, the
  drive and the stratum.
- The question is round 1's: who helps, or nobody. Type and second help are not asked: the
  clips of rounds 1 and 2 end 0.4 s after the pass.

`score` (once, after reports/label_coach7.json holds his answers; DESCRIPTIVE, no threshold).
His second look is read like the first: "none" when he names the handler's own defender. The
`disagree` drives are all of their kind and count 1; the `agree` drives stand for the rest and
count (drives of that kind) / N_AGREE: every share below is so weighted, and is an estimate
over the labelled drives.
- `same_answer`: he gives the same answer twice (the same defender, or none twice), and the
  same on yes or no; per stratum as counted, and weighted.
- `against_second_look`: who agrees with his second look: his own first look, the model's
  frozen reading, "always none" and rule v2. The model's labels never saw the second look, so
  this is the model against a fresh look of the coach, beside the coach against himself.
  **AT THE CEILING if the model's weighted exact share is within CEILING_GAP of his first
  look's; BELOW IT otherwise.**
- `on_stable`: on the drives where he gives the same answer twice, the model and "always none".
`refit` (needs the dataset; descriptive): `help_model`'s two models leaving one game out, with
the drives he answers differently left out of the labels; exact agreement on the stable drives
of this round, weighted, beside the frozen reading's.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
SEED = 2026121707  # the date and the round
N_AGREE = 43
CEILING_GAP = 0.05
SOURCES = {"J": ("label_sample.json", "label_sample_key.json"),
           "K": ("label_sample2.json", "label_sample2_key.json"),
           "M": ("label_sample4.json", "label_sample4_key.json")}
N_SIDE = 5


def _load(name: str) -> dict:
    return json.loads((REPORTS / name).read_text(encoding="utf-8"))


def readings() -> list[dict]:
    """The labelled rows of reports/help_model_predictions.csv, in its order."""
    with (REPORTS / "help_model_predictions.csv").open(encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if r["label_id"]]


def strata(rows: list[dict]) -> tuple[list[str], list[str]]:
    """(label ids where model and coach differ on yes or no, the other label ids)."""
    differ = [r["label_id"] for r in rows if (r["helper"] == "") != (r["his_helper"] == "")]
    return differ, [r["label_id"] for r in rows if r["label_id"] not in set(differ)]


def draw(differ: list[str], same: list[str], seed: int = SEED, k: int = N_AGREE
         ) -> list[tuple[str, str]]:
    """[(source label id, stratum)] in the shuffled order of the page."""
    rng = np.random.default_rng(seed)
    picked = [same[int(i)] for i in rng.choice(len(same), k, replace=False)]
    both = [(s, "disagree") for s in differ] + [(s, "agree") for s in picked]
    return [both[int(i)] for i in rng.permutation(len(both))]


def run_sample(out: Path) -> None:
    rows = readings()
    differ, same = strata(rows)
    by_label = {r["label_id"]: r for r in rows}
    pages = {p: (_load(page), {d["id"]: d for d in _load(key)["drives"]})
             for p, (page, key) in SOURCES.items()}
    meta = dict(pages["J"][0]["meta"])
    page = {"meta": meta, "drives": []}
    key = {"seed": SEED, "n_labelled": len(rows), "n_disagree": len(differ),
           "n_agree_pool": len(same), "n_agree": N_AGREE, "drives": []}
    for n, (src, stratum) in enumerate(draw(differ, same), start=1):
        source_page, source_key = pages[src[0]]
        drive = dict(next(d for d in source_page["drives"] if d["id"] == src))
        drive["id"] = f"Q{n:02d}"
        page["drives"].append(drive)
        key["drives"].append({"id": drive["id"], "source": src, "stratum": stratum,
                              "drive_id": by_label[src]["drive_id"],
                              "handler_def_index": source_key[src]["handler_def_index"]})
    meta["n_drives"] = len(page["drives"])
    (out / "label_sample7.json").write_text(json.dumps(page, separators=(",", ":")),
                                            encoding="utf-8")
    (out / "label_sample7_key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
    print(f"{len(page['drives'])} clips: {len(differ)} disagree, {N_AGREE} of {len(same)} agree")


def pick(label: dict, handler_def: int) -> str:
    """His answer as the predictions file writes one: the page index, or "" for none (also
    when he names the handler's own defender)."""
    h = label["helper"]
    return "" if h in ("none", None) or int(h) == handler_def else str(int(h))


def table(key: dict, labels: dict) -> list[dict]:
    """One row per clip: his two looks and the three readings, as page indices or ""."""
    by_label = {r["label_id"]: r for r in readings()}
    with (REPORTS / "coach_helper.csv").open(encoding="utf-8") as f:
        v2 = {r["drive_id"]: str(int(float(r["defender_index"]))) if r["status"] == "helper"
              else "" for r in csv.DictReader(f)}
    weight = {"disagree": 1.0, "agree": key["n_agree_pool"] / key["n_agree"]}
    return [{"id": d["id"], "stratum": d["stratum"], "w": weight[d["stratum"]],
             "first": by_label[d["source"]]["his_helper"],
             "second": pick(labels[d["id"]], d["handler_def_index"]),
             "model": by_label[d["source"]]["helper"], "none": "", "rule_v2": v2[d["drive_id"]]}
            for d in key["drives"]]


def share(rows: list[dict], hit) -> tuple[int, int, float]:
    """(hits, rows, weighted share)."""
    w = sum(r["w"] for r in rows)
    return (sum(bool(hit(r)) for r in rows), len(rows),
            round(sum(r["w"] for r in rows if hit(r)) / w, 3) if w else float("nan"))


def scores(key: dict, labels: dict) -> list[dict]:
    rows = table(key, labels)
    res = []

    def add(test: str, sample: str, rs: list[dict], hit, reading: str = "") -> float:
        k, n, s = share(rs, hit)
        res.append({"test": test, "sample": sample, "k": k, "n": n, "weighted_share": s,
                    "reading": reading})
        return s

    kinds = {"exact": lambda a, b: a == b, "yes_no": lambda a, b: (a == "") == (b == "")}
    for name, same in kinds.items():
        for st in ("disagree", "agree"):
            add(f"same_answer_{name}", st, [r for r in rows if r["stratum"] == st],
                lambda r, same=same: same(r["first"], r["second"]))
        got = {who: add(f"against_second_look_{name}", who, rows,
                        lambda r, same=same, who=who: same(r[who], r["second"]))
               for who in ("first", "model", "none", "rule_v2")}
        if name == "exact":
            res[-3]["reading"] = ("AT THE CEILING" if got["first"] - got["model"] <= CEILING_GAP
                                  else "BELOW IT")
    stable = [r for r in rows if r["first"] == r["second"]]
    for who in ("model", "none", "rule_v2"):
        add("on_stable_exact", who, stable, lambda r, who=who: r[who] == r["second"])
    return res


def run_score(out: Path) -> None:
    res = scores(_load("label_sample7_key.json"), _load("label_coach7.json")["labels"])
    with (out / "label_round7_scores.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(res[0]))
        w.writeheader()
        w.writerows(res)
    for r in res:
        print(f"{r['test']:28} {r['sample']:9} {r['k']:>3} / {r['n']:<3} weighted "
              f"{r['weighted_share']:.3f} {r['reading']}")


def run_refit(out: Path) -> None:
    import help_model as hm

    from scbasket.io import Dataset

    key = _load("label_sample7_key.json")
    rows = table(key, _load("label_coach7.json")["labels"])
    drive_of = {d["id"]: d["drive_id"] for d in key["drives"]}
    unstable = {drive_of[r["id"]] for r in rows if r["first"] != r["second"]}
    lab = {k: v for k, v in hm.labels().items() if k not in unstable}
    seen = [r for r in hm.universe(Dataset(hm.DATA), ROOT / "data" / "interim")
            if r["drive_id"] in lab]
    cv = {c["drive_id"]: c for c in hm.cross_read(seen, lab)[0]}
    stable = [r for r in rows if r["first"] == r["second"]]

    def refit_right(r: dict) -> bool:
        h = cv[drive_of[r["id"]]]["helper"]
        return ("" if h is None else str(N_SIDE + h)) == r["second"]

    res = [{"test": "on_stable_exact", "sample": who, "k": k, "n": n, "weighted_share": s,
            "reading": f"{len(unstable)} unstable drives left out of the labels"}
           for who, (k, n, s) in (("refit", share(stable, refit_right)),
                                  ("model", share(stable, lambda r: r["model"] == r["second"])))]
    with (out / "label_round7_refit.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(res[0]))
        w.writeheader()
        w.writerows(res)
    for r in res:
        print(r)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("mode", choices=("sample", "score", "refit"))
    ap.add_argument("--out", type=Path, default=REPORTS)
    a = ap.parse_args()
    {"sample": run_sample, "score": run_score, "refit": run_refit}[a.mode](a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
