"""Does the provider's shotQuality (a "0-100 score" per its dictionary) read as a make probability?

Usage: uv run python scripts/shot_quality_calibration.py [--root DIR] [--out DIR]

Every shot of the ten games with a score: the score / 100 against the share made, by decile of
the score, by two and three, and overall; the least-squares slope of made on the score and the
Brier score against the base rate's. `near_help_effect.py` turns the score into expected points
(score / 100 x the shot's value), which this check is what licenses.

Writes {out}/shot_quality_calibration.csv: group (decile_0..9 | two | three | all), n, score,
made, and on the `all` row slope, brier, brier_base.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from scbasket.io import Dataset

ROOT = Path(__file__).resolve().parents[1]


def calibration(shots: pd.DataFrame) -> pd.DataFrame:
    s = shots[shots["shotQuality"].notna()]
    p = s["shotQuality"].to_numpy(float) / 100
    made = (s["outcome"] == True).to_numpy(float)  # noqa: E712 (a boolean column)
    rows = []
    decile = pd.qcut(p, 10, labels=False)
    for d in range(10):
        m = decile == d
        rows.append({"group": f"decile_{d}", "n": int(m.sum()), "score": p[m].mean(),
                     "made": made[m].mean()})
    three = s["three"].astype(bool).to_numpy()
    for name, m in (("two", ~three), ("three", three)):
        rows.append({"group": name, "n": int(m.sum()), "score": p[m].mean(),
                     "made": made[m].mean()})
    rows.append({"group": "all", "n": len(p), "score": p.mean(), "made": made.mean(),
                 "slope": np.polyfit(p, made, 1)[0], "brier": np.mean((p - made) ** 2),
                 "brier_base": np.mean((made.mean() - made) ** 2)})
    return pd.DataFrame(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--root", type=Path, default=ROOT / "data" / "raw" / "opendata-basketball")
    parser.add_argument("--out", type=Path, default=ROOT / "reports")
    args = parser.parse_args()
    ds = Dataset(args.root)
    shots = pd.concat([ds.events(g)["shots"] for g in ds.game_ids], ignore_index=True)
    out = calibration(shots)
    out.to_csv(args.out / "shot_quality_calibration.csv", index=False)
    print(out.round(3).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
