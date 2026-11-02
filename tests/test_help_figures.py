"""Tests for the two figures of 20.p in scripts/help_figures.py: the coach's chain (which row and
which column each dot is read from) and the one drive picked by rule (the candidates, the
distance drawn)."""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib
import pandas as pd
import pytest
from conftest import REAL_DATASET_ROOT, requires_real_dataset
from test_wind import CACHE_DIR

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
matplotlib.use("Agg")
from help_figures import (  # noqa: E402
    CHAIN,
    chain_figure,
    chain_rows,
    check_chain,
    estimate_text,
    first_candidates,
    kickout_three_candidates,
    nice_limit,
)

from scbasket.io import Dataset  # noqa: E402

REPORTS = ROOT / "reports"


def _summary() -> pd.DataFrame:
    """Every measure with its own distinct numbers, and a decoy stratum with other numbers."""
    rows = []
    for i, (measure, *_) in enumerate(CHAIN, start=1):
        base = {"measure": measure, "n_committed": 10 + i, "n_ref": 20 + i, "reading": "",
                "games_expected_dir": 0}
        rows.append({**base, "stratum": "all", "diff": 0.1 * i, "ci_low": 0.1 * i - 0.05,
                     "ci_high": 0.1 * i + 0.05})
        rows.append({**base, "stratum": "depth_deep", "n_committed": 1, "n_ref": 2,
                     "diff": -9.0, "ci_low": -9.5, "ci_high": -8.5})
    return pd.DataFrame(rows)


def test_the_chain_reads_the_all_stratum_of_each_measure_in_the_unit_drawn():
    rows = {r["measure"]: r for r in chain_rows(_summary())}
    assert list(rows) == ["rim", "passes", "secs", "clock", "xpts"]  # the coach's order
    assert rows["rim"]["diff"] == pytest.approx(10.0)  # 0.1 as percentage points
    assert rows["passes"]["diff"] == pytest.approx(0.2)
    assert (rows["secs"]["n_committed"], rows["secs"]["n_ref"]) == (13, 23)
    assert rows["xpts"]["low"] == pytest.approx(0.45)


def test_the_plain_reading_follows_the_interval_and_the_expected_direction():
    s = _summary()
    by = {r["measure"]: r for r in chain_rows(s)}
    # passes: interval 0.15 to 0.25, expected up -> clears; rim: 5 to 15 points, expected down
    assert by["passes"]["words"] == "One pass more"
    assert by["rim"]["words"] == "More rim shots"
    s.loc[(s["measure"] == "passes") & (s["stratum"] == "all"), "ci_low"] = -0.1
    assert {r["measure"]: r for r in chain_rows(s)}["passes"]["words"] == "No extra pass"


def test_a_missing_or_duplicated_row_is_refused():
    s = _summary()
    with pytest.raises(ValueError, match="rim"):
        chain_rows(s[s["measure"] != "rim"])
    with pytest.raises(ValueError, match="rim"):
        chain_rows(pd.concat([s, s[(s["measure"] == "rim") & (s["stratum"] == "all")]]))


def test_the_figure_draws_what_the_summary_holds_and_the_check_can_fail(tmp_path):
    s = _summary()
    drawn = chain_figure(s, 10, 1433, tmp_path / "chain.png")
    check_chain(drawn, s)  # read back off the drawn lines
    assert drawn["passes"]["diff"] == pytest.approx(0.2)
    assert drawn["passes"]["low"] == pytest.approx(0.15)
    wrong_row = {**drawn, "secs": drawn["passes"]}  # another link's numbers under this name
    with pytest.raises(ValueError, match="secs"):
        check_chain(wrong_row, s)
    swapped = {**drawn, "xpts": {**drawn["xpts"], "low": drawn["xpts"]["high"]}}
    with pytest.raises(ValueError, match="xpts low"):
        check_chain(swapped, s)
    bad_text = {**drawn, "passes": {**drawn["passes"], "estimate": "+0.19 (+0.05 to +0.34)"}}
    with pytest.raises(ValueError, match="passes estimate"):
        check_chain(bad_text, s)
    bad_n = {**drawn, "clock": {**drawn["clock"], "n_ref": 1}}
    with pytest.raises(ValueError, match="denominators"):
        check_chain(bad_n, s)


def test_the_shipped_summary_is_what_the_chain_draws(tmp_path):
    s = pd.read_csv(REPORTS / "near_help_effect_summary.csv")
    drawn = chain_figure(s, 10, 1433, tmp_path / "chain.png")
    check_chain(drawn, s)
    assert (drawn["passes"]["n_committed"], drawn["passes"]["n_ref"]) == (246, 199)
    assert (drawn["xpts"]["n_committed"], drawn["xpts"]["n_ref"]) == (245, 197)
    assert drawn["rim"]["diff"] == pytest.approx(-10.8878, abs=1e-3)
    # the estimates as the README writes them, typed here from its text, read off the figure
    assert {m: d["estimate"] for m, d in drawn.items()} == {
        "rim": "-11 % points (-17 to -4)", "passes": "+0.19 (+0.05 to +0.33)",
        "secs": "+0.00 s (-0.46 to +0.38)", "clock": "+0.41 s (-0.25 to +1.27)",
        "xpts": "+0.01 (-0.06 to +0.09)"}
    verdicts = {r["measure"]: (r["verdict"], r["words"]) for r in chain_rows(s)}
    assert verdicts["rim"] == ("as the coach expected", "Rim shot taken away")
    assert verdicts["secs"] == ("not as the coach expected", "No seconds burned")
    assert verdicts["xpts"] == ("not as the coach expected", "Same expected points")


def test_an_estimate_is_signed_rounded_and_never_minus_zero():
    assert estimate_text(-10.89, -17.3, -4.43, 0, " points") == "-11 points (-17 to -4)"
    assert estimate_text(0.0024, -0.0004, 0.384, 2, " s") == "+0.00 s (+0.00 to +0.38)"


def test_nice_limit_is_the_next_round_number_above():
    assert nice_limit(17.3) == 20
    assert nice_limit(0.37) == 0.5
    assert nice_limit(1.27) == 2
    assert nice_limit(0.093) == 0.1


def _events(three=True, end="kickout", passer=7, receiver=9) -> tuple[dict, pd.DataFrame]:
    drives = pd.DataFrame({"id": ["d1"], "chanceId": ["c1"], "startFrame": [100],
                           "endType": [end], "ballhandlerId": [7]})
    shots = pd.DataFrame({"chanceId": ["c1", "c1"], "startFrame": [200, 300],
                          "shooterId": [9, 5], "three": [three, True], "outcome": [True, False],
                          "closestDefDist": [4.5, 2.0], "closestDefId": [31, 32],
                          "shotClock": [12.0, 8.0]})
    passes = pd.DataFrame({"chanceId": ["c1"], "startFrame": [150], "passerId": [passer],
                           "receiverId": [receiver]})
    kinds = pd.DataFrame({"drive_id": ["d1"], "near_committed": [True]})
    return {"drives": drives, "shots": shots, "passes": passes}, kinds


def test_a_candidate_is_a_committed_kickout_whose_first_shot_is_a_three_after_a_pass():
    ev, kinds = _events()
    (c,) = kickout_three_candidates(ev, kinds, 1)
    assert (c["drive_id"], c["shooter_id"], c["pass_frame"], c["shot_frame"]) == (
        "d1", 9, 150, 200)
    assert c["closest_def_dist"] == 4.5  # the FIRST shot's, not the later one's
    assert kickout_three_candidates(_events(three=False)[0], kinds, 1) == []
    assert kickout_three_candidates(_events(end="pullup")[0], kinds, 1) == []
    assert kickout_three_candidates(_events(passer=8)[0], kinds, 1) == []  # not the handler's
    assert kickout_three_candidates(_events(receiver=5)[0], kinds, 1) == []  # not to the shooter
    ref = pd.DataFrame({"drive_id": ["d1"], "near_committed": [False]})
    assert kickout_three_candidates(ev, ref, 1) == []


@requires_real_dataset
def test_the_drive_picked_by_rule_and_the_distance_drawn(tmp_path):
    from help_figures import drive_figure

    ds = Dataset(REAL_DATASET_ROOT)
    cands, context = first_candidates(ds, CACHE_DIR, n=1)
    (c,) = cands
    assert c["drive_id"] == "drive-114243-2-7"  # the first game's first, as the todo records
    frames, near = context[c["game"]]
    effect = pd.read_csv(REPORTS / "near_help_effect.csv")
    d = drive_figure(frames, near, c, effect, tmp_path / "drive.png")
    want = effect.loc[effect["drive_id"] == c["drive_id"], "open"].iloc[0]
    assert d["open_ft"] == pytest.approx(want)
    assert d["open_ft"] == pytest.approx(c["closest_def_dist"])
    assert d["tracking_ft"] == pytest.approx(d["open_ft"], abs=0.1)  # the tracking agrees
    assert d["help_s"] == 1.0  # the help moment marked is the definition's 1.0 s
