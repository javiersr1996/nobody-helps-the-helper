"""Builds reports/review_sample.json: the 11 drives where the frozen helper rule and the coach disagree.

Usage: python scripts/review_sample.py [--check]

Inputs: reports/label_sample.json (clips), reports/label_coach.json (his blind labels),
reports/coach_helper_{held_out,dev}.csv (the frozen rule's pick, cell "cap 5.0s, step 0 ft, closest").
Output: reports/review_sample.json, the clips in the order held-out first, each with both picks and a
one-line reason. `--check` also prints the geometry behind each reason (entry times, distances).
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from path_help import in_path  # noqa: E402

REPORTS = ROOT / "reports"
CELL = "cap 5.0s, step 0 ft, closest"
ORDER = [("held_out", i) for i in ("J05", "J10", "J11", "J14", "J30", "J38", "J39")] + [
    ("dev", i) for i in ("J17", "J18", "J23", "J24")]

REASONS = {
    "J05": "El 3 entra en la trayectoria a 1,36 s, después del primer pase (1,24 s), y solo por el borde.",
    "J10": "El 4 es el defensor del bloqueador en el bloqueo al que penetra, y la regla excluye a ese defensor.",
    "J11": "El 4 es el defensor del bloqueador; el 5 ya está en la trayectoria desde el inicio.",
    "J14": "El 4 apenas se mueve (0,7 ft hasta que entra): es el que penetra quien se le echa encima.",
    "J30": "El 4 entra primero, pero el 5 se acerca más a la línea hacia el aro, y la regla elige al más cercano.",
    "J38": "El 5 roza el borde primero; después el 2 entra de lleno, y la regla elige al más cercano a la línea.",
    "J39": "El 4 llega de lleno a 2,52 s; tu nota decía que el 4 debería haber saltado.",
    "J17": "El 3 entra en la trayectoria a 1,48 s, pero tú no viste ayuda.",
    "J18": "El 2 entra en la trayectoria a 0,60 s, pero tú no viste ayuda.",
    "J23": "El 3 es el defensor de un bloqueador, y la regla excluye a ese defensor.",
    "J24": "El 2 entra en la trayectoria a 2,80 s; tú dudaste y marcaste nadie porque no parece que salga a parar la penetración (se mueve 2,1 ft).",
}


def rule_rows() -> dict:
    out = {}
    for half in ("held_out", "dev"):
        for r in csv.DictReader(open(REPORTS / f"coach_helper_{half}.csv", encoding="utf-8")):
            if r["cell"] == CELL:
                out[r["id"]] = r
    return out


def geometry(d: dict, row: dict) -> dict:
    """In-path flags per defender over the whole clip from the drive start (for --check)."""
    xy = np.array(d["players_xy"], dtype=float)
    r0 = d["drive_start_index"]
    handler = next(p["index"] for p in d["players"] if p["handler"])
    n = d["n_frames"] - 1 - r0
    inside, seg = in_path(xy, r0, handler, [0, 1, 2, 3, 4], n)
    first = {k + 5: (None if not inside[:, k].any() else round(float(inside[:, k].argmax()) / d["fps"], 2))
             for k in range(5)}
    move = {k + 5: round(float(np.linalg.norm(xy[r0 + inside.shape[0] - 1, k + 5] - xy[r0, k + 5])), 1)
            for k in range(5)}
    return {"in_path_from_start": [k + 5 for k in range(5) if inside[0, k]], "first_in_path_s": first,
            "min_dist_to_line_ft": {k + 5: round(float(np.where(inside[:, k], seg[:, k], np.inf).min()), 1)
                                    for k in range(5)}, "net_move_ft": move}


def main() -> None:
    sample = json.load(open(REPORTS / "label_sample.json", encoding="utf-8"))
    labels = json.load(open(REPORTS / "label_coach.json", encoding="utf-8"))["labels"]
    rules = rule_rows()
    by_id = {d["id"]: d for d in sample["drives"]}
    clips = []
    for split, cid in ORDER:
        d, lab, row = by_id[cid], labels[cid], rules[cid]
        coach = None if lab["helper"] == "none" else int(lab["helper"])
        rule = int(float(row["defender_index"])) if row["status"] == "helper" else None
        assert coach != rule, cid
        entry_s = float(row["entry_s"]) if row["entry_s"] else None
        clip = dict(d)
        clip.update({
            "split": split,
            "coach": {"helper": coach, "doubtful": bool(lab["doubtful"]), "note": lab.get("note", "")},
            "rule": {"helper": rule, "status": row["status"], "entry_s": entry_s,
                     "entry_frame": None if entry_s is None else d["drive_start_index"] + round(entry_s * d["fps"])},
            "reason": REASONS[cid],
        })
        clips.append(clip)
        if "--check" in sys.argv:
            print(cid, split, "coach", coach, "rule", rule, row["status"], entry_s,
                  "screeners", row["screener_defs"], "window", row["window_s"], geometry(d, row))
    out = {"meta": {"source": "reports/label_sample.json + label_coach.json + coach_helper_*.csv, cell " + CELL,
                    "note": "helper = page player index 5-9 (defender number = index - 4) or null for nobody"},
           "drives": clips}
    (REPORTS / "review_sample.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print("wrote", len(clips), "clips")


if __name__ == "__main__":
    main()
