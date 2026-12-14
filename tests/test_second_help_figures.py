"""The bar values come from the scores CSV and the drive is picked by rule."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from second_help_figures import bar_groups, pick_drive  # noqa: E402

REPORTS = ROOT / "reports"


def test_bars_read_the_csv():
    groups = bar_groups(pd.read_csv(REPORTS / "label_round3_scores.csv"))
    counts = [[(k, n) for _, k, n, _ in bars] for _, bars in groups]
    assert counts == [[(11, 15), (2, 18)], [(8, 18), (0, 15)]]


def test_selected_drive_is_l17():
    labels = json.loads((REPORTS / "label_coach3.json").read_text("utf-8"))["labels"]
    key = {x["id"]: x for x in json.loads(
        (REPORTS / "label_sample3_key.json").read_text("utf-8"))["drives"]}
    assert pick_drive(labels, key) == "L17"
