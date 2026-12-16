"""Tests for scripts/reproduce.py: the committed labels give the committed scores, and a
changed label or a changed cell is reported."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from reproduce import committed_rows, differences, rescore  # noqa: E402

REPORTS = ROOT / "reports"
INPUTS = ("label_sample3.json", "label_sample3_key.json", "label_coach3.json",
          "label_sample4.json", "label_sample4_key.json", "label_coach4.json")


def test_the_committed_labels_give_the_committed_scores():
    res = rescore(REPORTS)
    for n in (3, 4):
        assert differences(res[n], committed_rows(f"label_round{n}_scores.csv")) == []


def test_a_changed_cell_or_a_missing_row_is_reported():
    committed = committed_rows("label_round4_scores.csv")
    res = rescore(REPORTS)[4]
    changed = [dict(r) for r in res]
    primary = next(r for r in changed if r["test"] == "second_after_last_vs_corta")
    primary["k1"] += 1
    assert any("second_after_last_vs_corta" in d and "k1" in d
               for d in differences(changed, committed))
    drifted = [dict(r) for r in res]
    next(r for r in drifted if r["test"] == "position_type")["p"] += 1e-6
    assert any("position_type" in d and " p:" in d for d in differences(drifted, committed))
    assert differences(res[:-1], committed)


def test_one_changed_label_changes_the_scores(tmp_path):
    for name in INPUTS:
        shutil.copy(REPORTS / name, tmp_path / name)
    path = tmp_path / "label_coach4.json"
    coach = json.loads(path.read_text(encoding="utf-8"))
    key = json.loads((REPORTS / "label_sample4_key.json").read_text(encoding="utf-8"))
    hdef = {d["id"]: d["handler_def_index"] for d in key["drives"]}
    pid = next(i for i, lab in coach["labels"].items() if lab["type"] == "last"
               and lab["second"] != "none" and lab["helper"] != hdef[i])
    coach["labels"][pid].update(second="none", second_no=None)
    path.write_text(json.dumps(coach), encoding="utf-8")
    diffs = differences(rescore(tmp_path)[4], committed_rows("label_round4_scores.csv"))
    assert any(d.startswith("second_after_last_vs_corta (with_doubtful) k1") for d in diffs)
