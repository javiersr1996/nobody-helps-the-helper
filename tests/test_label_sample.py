"""Tests for scripts/label_sample.py: the sample comes from the seed, the page file carries
nothing from the key, and both files name the players by the same index."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from conftest import REAL_DATASET_ROOT, requires_real_dataset
from test_wind import CACHE_DIR

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from label_sample import META, N_SAMPLE, PAGE_DRIVE_FIELDS, SEED, sample_order  # noqa: E402

from scbasket.frames import N_SIDE, get_or_build  # noqa: E402
from scbasket.io import Dataset  # noqa: E402
from scbasket.wind import _row_of  # noqa: E402

REPORTS = ROOT / "reports"
PAGE_TEXT = (REPORTS / "label_sample.json").read_text(encoding="utf-8")
PAGE = json.loads(PAGE_TEXT)
KEY = json.loads((REPORTS / "label_sample_key.json").read_text(encoding="utf-8"))


def _keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from _keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _keys(v)


def _strings(obj):
    if isinstance(obj, dict):
        for v in obj.values():
            yield from _strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _strings(v)
    elif isinstance(obj, str):
        yield obj


def _picks(rules: dict):
    for value in rules.values():
        if isinstance(value, dict):
            if "defender_index" in value:
                yield value
            yield from _picks(value)


def test_the_sample_is_reproducible_from_the_seed_over_the_landmark_universe():
    universe = pd.read_csv(REPORTS / "path_landmark.csv")["drive_id"].drop_duplicates().tolist()
    assert len(universe) == KEY["n_universe"] == 618 and KEY["seed"] == SEED
    order = sample_order(len(universe))
    assert order == sample_order(len(universe), SEED) == KEY["universe_positions"]
    assert len(set(order)) == N_SAMPLE
    assert [universe[i] for i in order] == [d["drive_id"] for d in KEY["drives"]]
    ids = [f"J{n:02d}" for n in range(1, N_SAMPLE + 1)]
    assert [d["id"] for d in PAGE["drives"]] == [d["id"] for d in KEY["drives"]] == ids


def test_no_key_field_or_drive_id_leaks_into_the_page_file():
    page_keys = set(_keys(PAGE))
    allowed = ({"meta", "drives", "n_drives", "length_ft", "width_ft", "index", "side", "handler"}
               | set(META) | set(PAGE_DRIVE_FIELDS))
    assert page_keys <= allowed, page_keys - allowed
    key_only = set(_keys(KEY)) - {"id", "drives"}
    assert not page_keys & key_only
    assert "drive-" not in PAGE_TEXT and "matchup" not in PAGE_TEXT.lower()
    ids = {d["id"] for d in PAGE["drives"]}
    assert set(_strings(PAGE["drives"])) <= ids | {"offense", "defense"}


def test_player_indices_are_the_same_in_both_files():
    for page, key in zip(PAGE["drives"], KEY["drives"], strict=True):
        players = page["players"]
        assert [p["index"] for p in players] == list(range(2 * N_SIDE))
        assert [p["index"] for p in players if p["handler"]] == [key["handler_index"]]
        assert players[key["handler_index"]]["side"] == "offense"
        assert players[key["handler_def_index"]]["side"] == "defense"
        for pick in _picks(key["rules"]):
            if pick["defender_index"] is not None:
                assert players[pick["defender_index"]]["side"] == "defense"
                assert 0 <= pick["fires_index"] < page["n_frames"]


@requires_real_dataset
def test_the_key_names_the_players_the_page_draws_at_the_drive_start():
    ds = Dataset(REAL_DATASET_ROOT)
    for page, key in zip(PAGE["drives"], KEY["drives"], strict=True):
        frames = get_or_build(ds, key["game"], CACHE_DIR)
        r0 = _row_of(frames.frame_idx, key["start_frame"])
        drawn = np.array(page["players_xy"][page["drive_start_index"]], dtype=float)
        np.testing.assert_allclose(drawn, frames.xy[r0].astype(np.float64), atol=0.051)
        for pick in _picks(key["rules"]):
            if pick["defender_index"] is not None:
                assert int(frames.def_ids[r0, pick["defender_index"] - N_SIDE]) == pick["def_id"]
