"""Tests for scripts/label_kit.py: the kit's score is round 4's on round 4's labels, its page
stores what the score reads, and the sample is the seed's."""

from __future__ import annotations

import csv
import json
import shutil
import sys
from pathlib import Path

import pytest
from conftest import REAL_DATASET_ROOT, requires_real_dataset

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from label_kit import PAGE, kit_scores, run_sample, run_score  # noqa: E402

from scbasket.io import Dataset  # noqa: E402

REPORTS = ROOT / "reports"


def kit_dir(tmp_path: Path) -> Path:
    """Round 4's committed files under the kit's names."""
    for src, dst in (("label_sample4.json", "label_sample.json"),
                     ("label_sample4_key.json", "label_sample_key.json"),
                     ("label_coach4.json", "label_coach.json")):
        shutil.copy(REPORTS / src, tmp_path / dst)
    return tmp_path


def test_the_kit_scores_round_4_labels_as_round_4_did(tmp_path, capsys):
    res = run_score(kit_dir(tmp_path))
    with (REPORTS / "label_round4_scores.csv").open(newline="", encoding="utf-8") as f:
        committed = {(r["test"], r["sample"]): r for r in csv.DictReader(f)}
    # The pooled line needs round 3 and is not the kit's.
    assert len(res) >= 12
    for r in res:
        want = committed[(r["test"], r["sample"])]
        for field in ("k1", "n1", "k2", "n2"):
            if r["test"].endswith("_auc") and field == "k1":
                assert float(want[field]) == pytest.approx(r[field])
            else:
                assert str(r[field]) == want[field]
    assert "REPLICATES" not in capsys.readouterr().out
    assert res[1]["reading"] == "second help after last vs short, one-sided Fisher p"
    written = (tmp_path / "label_scores.csv").read_text(encoding="utf-8").splitlines()
    assert len(written) == len(res) + 1


def test_an_unfinished_file_is_refused(tmp_path):
    out = kit_dir(tmp_path)
    key = json.loads((out / "label_sample_key.json").read_text(encoding="utf-8"))
    page = json.loads((out / "label_sample.json").read_text(encoding="utf-8"))
    labels = json.loads((out / "label_coach.json").read_text(encoding="utf-8"))["labels"]
    del labels["M07"]
    with pytest.raises(SystemExit, match="M07"):
        kit_scores(key, labels, page)


def test_the_page_stores_the_tokens_the_score_reads_and_talks_to_no_server():
    page = PAGE.read_text(encoding="utf-8")
    for token in ('data-type="corta"', 'data-type="last"', 'data-type="otra"',
                  '"label_sample.json"', '"label_coach.json"', "window.labelKit"):
        assert token in page
    for gone in ("claude", "labels4", "label_sample4", "Nadie", "ayuda"):
        assert gone not in page


@pytest.mark.data
@requires_real_dataset
def test_the_sample_is_the_seeds_and_writes_the_three_files(tmp_path):
    ds, cache = Dataset(REAL_DATASET_ROOT), ROOT / "data" / "interim"
    a, b, c = tmp_path / "a", tmp_path / "b", tmp_path / "c"
    run_sample(ds, cache, a, 6, 11)
    run_sample(ds, cache, b, 6, 11)
    run_sample(ds, cache, c, 6, 12)
    for name in ("index.html", "label_sample.json", "label_sample_key.json"):
        assert (a / name).read_bytes() == (b / name).read_bytes()
    assert (a / "index.html").read_bytes() == PAGE.read_bytes()
    key = json.loads((a / "label_sample_key.json").read_text(encoding="utf-8"))
    page = json.loads((a / "label_sample.json").read_text(encoding="utf-8"))
    assert [d["id"] for d in key["drives"]] == [f"D{i:02d}" for i in range(1, 7)]
    assert [d["id"] for d in page["drives"]] == [d["id"] for d in key["drives"]]
    assert len({d["drive_id"] for d in key["drives"]}) == 6
    other = json.loads((c / "label_sample_key.json").read_text(encoding="utf-8"))
    assert [d["drive_id"] for d in other["drives"]] != [d["drive_id"] for d in key["drives"]]
