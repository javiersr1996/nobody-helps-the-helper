"""The numbers behind docs/HARD.md: what makes a help hard to label from positions.

Usage: uv run python scripts/hard_cases.py

Reads committed files only (the four rounds' labels, round 4's page file and key) and prints one
line per number; `facts()` is what tests/test_hard_cases.py holds docs/HARD.md to.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
sys.path.insert(0, str(Path(__file__).resolve().parent))
from label_round4 import helped_rows  # noqa: E402

SCREEN_WORDS = re.compile("bloqueo|cambio|switch|pick|flat|drop", re.I)
ROUNDS = ("label_coach.json", "label_coach2.json", "label_coach3.json", "label_coach4.json")


def read(name: str) -> dict:
    return json.loads((REPORTS / name).read_text(encoding="utf-8"))


def facts() -> dict[str, str]:
    """Each number of docs/HARD.md as the text the document prints."""
    labels = [lab for name in ROUNDS for lab in read(name)["labels"].values()]
    page = read("label_sample4.json")
    cells = [seen for d in page["drives"] for frame in d["detected"] for seen in frame]
    rows = helped_rows(read("label_sample4_key.json"), read("label_coach4.json")["labels"])
    last = {d["id"]: d["detected"][-1] for d in page["drives"]}
    estimated_end = sum(not (last[r["id"]][r["helper"]] and last[r["id"]][r["left"]]) for r in rows)
    return {
        "labels": f"{len(labels)} labels",
        "screen_notes": f"{sum(bool(SCREEN_WORDS.search(v.get('note', ''))) for v in labels)} "
                        "of my notes",
        "doubtful": f"{sum(bool(v.get('doubtful')) for v in labels)} as doubtful",
        "estimated": f"{100 * (1 - sum(cells) / len(cells)):.1f} %",
        "estimated_end": f"{estimated_end} of the {len(rows)} helps",
    }


if __name__ == "__main__":
    for name, text in facts().items():
        print(f"{name:16s} {text}")
