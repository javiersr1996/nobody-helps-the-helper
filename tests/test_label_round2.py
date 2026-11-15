"""Tests for scripts/label_round2.py: the draw comes from the seed, the page file carries
nothing from the key, and the cut against "always none" counts only the drives that differ."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from label_round2 import N_NEW, N_REPEAT, cut, draw, run_score, sign_test  # noqa: E402

REPORTS = ROOT / "reports"
PAGE_TEXT = (REPORTS / "label_sample2.json").read_text(encoding="utf-8")
KEY = json.loads((REPORTS / "label_sample2_key.json").read_text(encoding="utf-8"))
KEY1 = json.loads((REPORTS / "label_sample_key.json").read_text(encoding="utf-8"))
HELPS = [f"J{i:02d}" for i in range(1, 20)]
NONES = [f"J{i:02d}" for i in range(20, 41)]


def test_the_draw_is_the_seeds_and_never_takes_a_round_one_drive_as_new():
    round1 = list(range(0, 80, 2))
    new, repeats, order = draw(618, round1, HELPS, NONES)
    assert (new, repeats, order) == draw(618, round1, HELPS, NONES)
    assert len(set(new)) == N_NEW and not set(new) & set(round1)
    assert len(set(repeats)) == N_REPEAT
    assert sum(j in HELPS for j in repeats) == N_REPEAT // 2
    assert sorted(order) == list(range(N_NEW + N_REPEAT))
    assert draw(618, round1, HELPS, NONES, seed=1)[0] != new


def test_the_stored_key_is_forty_new_drives_and_ten_repeats_of_round_one():
    first = {d["drive_id"]: d["id"] for d in KEY1["drives"]}
    drives = KEY["drives"]
    assert [d["id"] for d in drives] == [f"K{i:02d}" for i in range(1, 51)]
    assert len({d["drive_id"] for d in drives}) == 50
    new = [d for d in drives if d["repeat_of"] is None]
    assert len(new) == N_NEW and not any(d["drive_id"] in first for d in new)
    assert all(first[d["drive_id"]] == d["repeat_of"] for d in drives if d["repeat_of"])


def test_the_page_file_carries_nothing_from_the_key():
    page = json.loads(PAGE_TEXT)
    assert [d["id"] for d in page["drives"]] == [d["id"] for d in KEY["drives"]]
    for word in ('"v2"', "repeat_of", "drive-", '"timing"', '"late"', '"status"', "universe"):
        assert word not in PAGE_TEXT, word
    assert not any(f'"J{i:02d}"' in PAGE_TEXT for i in range(1, 41))


def test_the_sign_test_is_the_exact_binomial_tail():
    assert sign_test(0, 0) == 1.0
    assert sign_test(4, 2) == 22 / 64  # round 1's held-out half: 0.34, not clear
    assert sign_test(5, 0) == 1 / 32
    assert sign_test(0, 5) == 1.0


def test_the_cut_counts_only_the_drives_where_the_rule_and_always_none_differ():
    coach = {"a": 6, "b": 6, "c": None, "d": None, "e": 7}
    picks = {"a": 6, "b": 7, "c": 8, "d": None, "e": None}
    # a: the rule's win; b (wrong man) and e (missed): both wrong; c: its loss; d: both right
    assert cut(picks, coach, list(coach)) == {"wins": 1, "losses": 1, "p": 0.75,
                                              "clearly": False}
    six = {str(i): 6 for i in range(6)}
    assert cut(six, six, list(six))["clearly"]  # 6 wins, no loss: p 1/64
    assert not cut(six, dict.fromkeys(six), list(six))["clearly"]  # 6 losses


def test_the_score_runs_on_labels_and_refuses_a_missing_one(tmp_path, capsys):
    for f in ("label_sample2_key.json", "label_coach.json"):
        (tmp_path / f).write_text((REPORTS / f).read_text(encoding="utf-8"), encoding="utf-8")
    labels = {d["id"]: {"helper": d["v2"]["defender_index"] or "none",
                        "late": d["v2"]["timing"] == "late", "doubtful": False, "note": ""}
              for d in KEY["drives"]}
    (tmp_path / "label_coach2.json").write_text(json.dumps({"labels": labels}),
                                                encoding="utf-8")
    run_score(tmp_path)
    out = capsys.readouterr().out
    n_help = sum(d["v2"]["defender_index"] is not None for d in KEY["drives"]
                 if d["repeat_of"] is None)
    assert f"exact {N_NEW}/{N_NEW}" in out and f"wins {n_help}, losses 0" in out
    assert "CLEARLY BEATS" in out and f"same on-time / late {n_help}/{n_help}" in out
    del labels["K07"]
    (tmp_path / "label_coach2.json").write_text(json.dumps({"labels": labels}),
                                                encoding="utf-8")
    try:
        run_score(tmp_path)
    except SystemExit as e:
        assert "K07" in str(e)
    else:
        raise AssertionError("a missing label must stop the score")
