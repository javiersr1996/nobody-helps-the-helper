#!/usr/bin/env python
"""How many of the 618 drives are played by a man the provider did not see?

The provider extrapolates the players its camera loses and flags them. Javier found two such
clips by eye in round 7 (Q59: a defender never detected, other defenders walking through him;
Q24: the driver extrapolated through the drive, the ball running ahead of his dot). This counts
them over the whole universe, from the drive's start to the end of its clip (the window
`help_model.py` reads): a man is "untracked" when he is extrapolated on more than HALF of it.

Usage: uv run python scripts/untracked.py        # writes reports/untracked.csv
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

from label_round3 import clip_end

from scbasket.frames import N_SIDE, get_or_build
from scbasket.help_kinds import drive_kinds
from scbasket.io import Dataset
from scbasket.rotation import _window_end
from scbasket.wind import _row_of, help_table

ROOT = Path(__file__).resolve().parents[1]
HALF = 0.5


def shares(detected) -> list[float]:
    """Share of the frames each of the ten players is extrapolated on."""
    return (1.0 - detected.mean(axis=0)).tolist()


def rows(ds: Dataset, cache: Path) -> list[dict]:
    out = []
    for g in ds.game_ids:
        frames, ev = get_or_build(ds, g, cache), ds.events(g)
        drives = ev["drives"].set_index("id")
        kinds = drive_kinds(frames, ev["drives"], help_table(frames, ev["drives"]))
        for k in kinds.itertuples(index=False):
            r0 = _row_of(frames.frame_idx, int(k.start_frame))
            r1 = _window_end(frames, r0, max(clip_end(ev, drives.loc[k.drive_id]), 0))
            sh = shares(frames.detected[r0:max(r1, r0) + 1])
            out.append({"drive_id": k.drive_id, "game": int(g),
                        "driver": round(sh[int(k.handler_slot)], 3),
                        "worst_defender": round(max(sh[N_SIDE:]), 3)})
    return out


def counts(table: list[dict]) -> dict[str, int]:
    driver = [float(r["driver"]) > HALF for r in table]
    defender = [float(r["worst_defender"]) > HALF for r in table]
    return {"drives": len(table), "driver": sum(driver), "defender": sum(defender),
            "either": sum(a or b for a, b in zip(driver, defender, strict=True))}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", type=Path, default=ROOT / "data" / "raw" / "opendata-basketball")
    ap.add_argument("--cache", type=Path, default=ROOT / "data" / "interim")
    ap.add_argument("--out", type=Path, default=ROOT / "reports" / "untracked.csv")
    a = ap.parse_args()
    table = rows(Dataset(a.root), a.cache)
    with a.out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(table[0]))
        w.writeheader()
        w.writerows(table)
    print(counts(table))


if __name__ == "__main__":
    main()
