"""Reproduce the entry's claim from the committed labels: no dataset, no network, seconds.

Usage: uv run python scripts/reproduce.py [--reports DIR] [--no-readme]

Rescores rounds 3 and 4 in memory from the coach's labels and the page files under reports/
(`label_round3.scores`, `label_round4.scores`), compares every row with the committed
label_round3_scores.csv and label_round4_scores.csv (counts exact, p within 1e-9), prints the
claim, then runs scripts/check_readme.py (every number in the README against its CSV). Writes
nothing; exits non-zero when anything differs.
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from pathlib import Path

import label_round3
import label_round4

ROOT = Path(__file__).resolve().parents[1]
TOL = 1e-9
# (the line of the table, round 3's test, round 4's test)
CLAIM = (
    ("somebody helps the helper: after the last man's help vs after a short help",
     "second_after_last_vs_corta", "second_after_last_vs_corta"),
    ("the helper goes back to his man: after a short help vs after the last man's",
     "back_after_corta_vs_last", "back_after_corta_vs_last"),
    ("positions only: helper nearest the rim at the start, second help vs the rest",
     "after_score_position_type", "position_type"),
    ("positions only: helper nearest his man at the clip's end, short vs last",
     "after_score_back_by_position", "back_by_position"),
    ("a third defender alone takes the man left: after the last man's help vs a short one",
     "after_score_third_defender", "third_defender"),
    ("positions only: cover gap at the clip's end, AUC second help vs none",
     "after_score_cover_gap_auc", "cover_gap_auc"),
)


def _load(reports: Path, name: str) -> dict:
    return json.loads((reports / name).read_text(encoding="utf-8"))


def rescore(reports: Path) -> dict[int, list[dict]]:
    """Rounds 3 and 4, scored from the labels and page files in `reports`."""
    label_round4.REPORTS = reports  # round 4's pooled line reads round 3 from there
    r3 = label_round3.scores(_load(reports, "label_sample3_key.json"),
                             _load(reports, "label_coach3.json")["labels"],
                             _load(reports, "label_sample3.json"))
    r4 = label_round4.scores(_load(reports, "label_sample4_key.json"),
                             _load(reports, "label_coach4.json")["labels"],
                             _load(reports, "label_sample4.json"), label_round4.round3_rows())
    return {3: r3, 4: r4}


def _same(a: object, b: str) -> bool:
    if a == "" or b == "":
        return str(a) == b
    try:
        return abs(float(a) - float(b)) <= TOL
    except (TypeError, ValueError):
        return str(a) == b


def differences(computed: list[dict], committed: list[dict]) -> list[str]:
    """Every cell where the rescored rows and the committed CSV's rows disagree."""
    out = []
    if len(computed) != len(committed):
        out.append(f"{len(computed)} rows computed, {len(committed)} committed")
    for c, k in zip(computed, committed, strict=False):
        for field, want in k.items():
            if not _same(c.get(field, ""), want):
                out.append(f"{k['test']} ({k['sample']}) {field}: computed {c.get(field)!r}, "
                           f"committed {want!r}")
    return out


def committed_rows(name: str) -> list[dict]:
    with (ROOT / "reports" / name).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _cell(rows: list[dict], test: str) -> str:
    r = next(r for r in rows if r["test"] == test and r["sample"] == "with_doubtful")
    if test.endswith("_auc"):
        return f"AUC {r['k1']:.2f} ({r['n1']} vs {r['n2']}), p {r['p']:.4f}"
    return f"{r['k1']} of {r['n1']} vs {r['k2']} of {r['n2']}, p {r['p']:.4f}"


def print_claim(res: dict[int, list[dict]]) -> None:
    print("Who helps the helper? One coach's labels; one-sided tests, doubtful labels kept.")
    print("Round 3: 38 drives where he had named the helper. Round 4: 60 drives never seen,")
    print("every test fixed in git before the first label.\n")
    for text, t3, t4 in CLAIM:
        print(text)
        print(f"    round 3  {_cell(res[3], t3)}")
        print(f"    round 4  {_cell(res[4], t4)}")
    pooled = next(r for r in res[4] if r["test"].endswith("rounds_3_4"))
    print(f"\nRounds 3 and 4 pooled: second help {pooled['k1']} of {pooled['n1']} after the last "
          f"man's help, {pooled['k2']} of {pooled['n2']} after a short one.\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--reports", type=Path, default=ROOT / "reports",
                        help="where the labels and page files are read from")
    parser.add_argument("--no-readme", action="store_true", help="skip scripts/check_readme.py")
    args = parser.parse_args()
    res = rescore(args.reports)
    print_claim(res)
    diffs = []
    for n in (3, 4):
        name = f"label_round{n}_scores.csv"
        d = differences(res[n], committed_rows(name))
        print(f"{'DIFFERS' if d else 'matches'}  reports/{name} ({len(res[n])} rows)")
        diffs += d
    for d in diffs:
        print("   ", d)
    readme = 0
    if not args.no_readme:
        run = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_readme.py")],
                             capture_output=True, text=True)
        readme = run.returncode
        tail = (run.stdout.strip().splitlines() or [run.stderr.strip()])[-1]
        print(f"{'FAILS  ' if readme else 'matches'}  README.md against its CSVs ({tail})")
        if readme:
            print(run.stdout + run.stderr)
    return 1 if diffs or readme else 0


if __name__ == "__main__":
    raise SystemExit(main())
