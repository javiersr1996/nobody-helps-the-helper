"""Split the coach's 40 labelled drives into a dev half and a held-out half (21c, step 1).

Usage: uv run python scripts/label_split.py [--out FILE]

Written and committed BEFORE any rule is compared with the labels. The revised helper rule is
fitted by looking at the dev half only; the held-out half is read once, after the rule, its
parameters, its tests and its dev scores are committed.

- **Strata.** (coach says help / none) x (doubtful / sure), in that order: help-sure,
  help-doubtful, none-sure, none-doubtful.
- **Draw.** Within each stratum the ids, sorted, are permuted by one
  `numpy.random.default_rng(SEED)` used stratum after stratum; the four permutations are
  concatenated and the positions alternate dev, held-out, dev, ... So every stratum splits
  within one drive of half, and the halves are 20 and 20.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
LABELS = ROOT / "reports" / "label_coach.json"
SEED = 20261103
STRATA = (("help", False), ("help", True), ("none", False), ("none", True))


def stratum(label: dict) -> tuple[str, bool]:
    return ("none" if label["helper"] == "none" else "help", bool(label["doubtful"]))


def split(labels: dict[str, dict], seed: int = SEED) -> tuple[list[str], list[str]]:
    """(dev ids, held-out ids), each sorted; see the module docstring."""
    rng = np.random.default_rng(seed)
    order = []
    for s in STRATA:
        ids = sorted(j for j, lab in labels.items() if stratum(lab) == s)
        order += [ids[i] for i in rng.permutation(len(ids))]
    return sorted(order[0::2]), sorted(order[1::2])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--out", type=Path, default=ROOT / "reports" / "label_split.json")
    args = parser.parse_args()
    labels = json.loads(LABELS.read_text(encoding="utf-8"))["labels"]
    dev, held = split(labels)
    counts = {half: {f"{h}_{'doubtful' if d else 'sure'}":
                     sum(stratum(labels[j]) == (h, d) for j in ids) for h, d in STRATA}
              for half, ids in (("dev", dev), ("held_out", held))}
    out = {"seed": SEED, "source": "reports/label_coach.json", "method": __doc__.split("\n\n")[3],
           "dev": dev, "held_out": held, "counts": counts}
    args.out.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(f"wrote {args.out}")
    for half, c in counts.items():
        print(f"{half}: {sum(c.values())} drives; " + ", ".join(f"{k} {v}" for k, v in c.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
