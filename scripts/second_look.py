"""The contrast read with the coach's second look, AFTER the scores: descriptive, not a test.

Usage: uv run python scripts/second_look.py [--out D]

After round 4 was scored the coach looked again at some drives of both rounds, in the public
viewer, and saw more than one help in a drive or a help his one-help label could not hold
(reports/help_chains.json). Every count of the entry uses the label that was scored. This asks
what the primary contrast (somebody takes the man left: after the last man's help against after
a short help) would read with the second look, two ways:

- `every_help`: each help he saw counts, so a drive with two helps counts twice;
- `first_help`: only the first help of each drive, one row a drive, as the scored label has.

He knew the result when he looked again, so this is no evidence for it: it answers "and with
the second look?". Reads committed files only; writes reports/second_look.csv, one row per
round and reading (`scored` is the label as scored, the README's own counts), with a one-sided
Fisher exact p as in label_round3.py.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from label_round3 import fisher_greater  # noqa: E402
from second_help_page import merge  # noqa: E402

READINGS = {
    "scored": lambda d: [(d["type"], d["second"] != "none")],
    "every_help": lambda d: [(h["type"], h["cover"] is not None) for h in d["helps"]],
    "first_help": lambda d: [(d["helps"][0]["type"], d["helps"][0]["cover"] is not None)],
}


def looked_again(drives: list[dict]) -> tuple[int, int]:
    """How many drives he looked at again, of how many."""
    return sum(d["chain"] for d in drives), len(drives)


def table(drives: list[dict]) -> pd.DataFrame:
    rows = []
    for rnd in (3, 4):
        for name, read in READINGS.items():
            helps = [h for d in drives if d["round"] == rnd for h in read(d)]
            k1, n1 = (sum(took for kind, took in helps if kind == "last"),
                      sum(kind == "last" for kind, _ in helps))
            k2, n2 = (sum(took for kind, took in helps if kind == "corta"),
                      sum(kind == "corta" for kind, _ in helps))
            rows.append({"round": rnd, "reading": name, "k1": k1, "n1": n1, "k2": k2, "n2": n2,
                         "p": round(fisher_greater(k1, n1 - k1, k2, n2 - k2), 4)})
    return pd.DataFrame(rows)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--out", type=Path, default=ROOT / "reports")
    args = ap.parse_args()
    drives = merge()
    df = table(drives)
    df.to_csv(args.out / "second_look.csv", index=False, lineterminator="\n")
    again, n = looked_again(drives)
    print(f"he looked again at {again} of the {n} drives")
    for r in df.itertuples():
        print(f"round {r.round} {r.reading:11s}: {r.k1} of {r.n1} after the last man's help, "
              f"{r.k2} of {r.n2} after a short help, one-sided Fisher p {r.p:.3f}")


if __name__ == "__main__":
    main()
