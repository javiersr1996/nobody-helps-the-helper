"""The count of drives played by a man the provider did not see, and the notes that print it."""
from __future__ import annotations

import csv
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from untracked import counts, shares  # noqa: E402


def test_a_share_is_the_frames_a_player_is_extrapolated_on():
    det = np.ones((4, 10), dtype=bool)
    det[:3, 5] = False
    sh = shares(det)
    assert sh[5] == 0.75 and sh[0] == 0.0


def test_a_man_counts_past_half_and_a_drive_counts_once():
    table = [{"driver": 0.6, "worst_defender": 0.9}, {"driver": 0.5, "worst_defender": 0.0},
             {"driver": 0.0, "worst_defender": 0.51}]
    assert counts(table) == {"drives": 3, "driver": 1, "defender": 2, "either": 2}


def test_the_notes_print_the_count():
    with (ROOT / "reports" / "untracked.csv").open(encoding="utf-8") as f:
        c = counts(list(csv.DictReader(f)))
    doc = " ".join((ROOT / "docs" / "HARD.md").read_text(encoding="utf-8").split())
    assert (f"In {c['either']} of the {c['drives']} drives the driver ({c['driver']}) or a "
            f"defender ({c['defender']})") in doc
