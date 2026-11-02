"""Is the man left more open after a committed near help? His clearance, against the reference.

Usage: uv run python scripts/man_left_clearance.py [--reports DIR]

The claim says nobody moves toward the man the helper leaves more than toward any other attacker;
this reads what that leaves him: his CLEARANCE, the distance in feet from him to the nearest
defender (any of the five, the helper included), as `rotation_table` writes it per drive in
`near_committed_drives.csv` (`left_clear_<frames>`). No dataset needed: the input is committed.

Groups, as in that CSV: committed near help (`helped`, 246) against the reference, drives where
the nearest off-ball defender moves less than 1 ft toward the handler (199), whose "man left" is
that defender's own man. Counts are asserted equal to `help_kinds_summary.csv`.

- **level**: his clearance at 1.0, 1.5 and 2.0 s, committed minus reference.
- **gain**: clearance at the horizon minus at the drive's start, committed minus reference.
- **start**: clearance at the start (the groups do not start alike).
- **nearest**: who his nearest defender is at 1.5 s (the helper, the handler's defender, a third),
  counts per group (`nearest_who_38`).

Intervals: `man_left_outcome.cluster_ci`, 95 % percentile bootstrap, BOOTSTRAP_DRAWS and
BOOTSTRAP_SEED of `second_help`; primary resampling GAMES (ten), also resampling drives
(`*_drive`).

Written 2026-11-02, AFTER the numbers were seen: an ad hoc aggregate of the same CSV (item 19.b
of tasks/todo.md), made because simulated judges asked every round what the absence costs. NOT a
pre-registration. Part of the gain is built in: "committed" asks the helper to stand, at 2.0 s,
more than 1 ft farther from where his man started than at the start.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from man_left_outcome import cluster_ci

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
HORIZONS = {25: 1.0, 38: 1.52, 50: 2.0}  # frames -> seconds, the rotation table's horizons
WHO = ("helper", "handler_def", "third")


def clearance_rows(drives: pd.DataFrame) -> pd.DataFrame:
    """One row per (quantity, horizon[, who]): committed (a) against reference (b)."""
    in_a = drives["helped"].to_numpy(dtype=bool)
    in_b = ~in_a
    games, ids = drives["game"].to_numpy(), drives["drive_id"].to_numpy()
    start = drives["left_clear_0"].to_numpy(dtype=np.float64)
    series = [("start", 0.0, start)]
    for frames, sec in HORIZONS.items():
        level = drives[f"left_clear_{frames}"].to_numpy(dtype=np.float64)
        series += [("level", sec, level), ("gain", sec, level - start)]
    out = []
    for quantity, sec, values in series:
        by_game = cluster_ci(values, games, in_a, in_b)
        by_drive = cluster_ci(values, ids, in_a, in_b)
        out.append({"quantity": quantity, "horizon": sec, "who": "", **by_game,
                    "ci_low_diff_drive": by_drive["ci_low_diff"],
                    "ci_high_diff_drive": by_drive["ci_high_diff"]})
    who = drives["nearest_who_38"]
    for name in WHO:
        is_a, is_b = who[in_a] == name, who[in_b] == name
        out.append({"quantity": "nearest", "horizon": HORIZONS[38], "who": name,
                    "n_a": int(is_a.sum()), "mean_a": float(is_a.mean()),
                    "n_b": int(is_b.sum()), "mean_b": float(is_b.mean())})
    return pd.DataFrame(out)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--reports", type=Path, default=REPORTS)
    args = parser.parse_args()

    drives = pd.read_csv(args.reports / "near_committed_drives.csv")
    counts = pd.read_csv(args.reports / "help_kinds_summary.csv")
    flags = counts[(counts["measure"] == "count") & (counts["kind"] == "flag")]
    want = dict(zip(flags["variant"], flags["n"], strict=True))
    assert int(drives["helped"].sum()) == want["near_committed"], want
    assert int((~drives["helped"]).sum()) == want["near_ref"], want

    rows = clearance_rows(drives)
    rows.to_csv(args.reports / "man_left_clearance.csv", index=False)
    pd.set_option("display.width", 160)
    show = ["quantity", "horizon", "who", "n_a", "mean_a", "n_b", "mean_b", "diff", "ci_low_diff",
            "ci_high_diff", "ci_low_diff_drive", "ci_high_diff_drive"]
    print(rows[show].round(2).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
