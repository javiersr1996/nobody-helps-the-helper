"""Tests for scripts/wind_html.py: the page's payload equals the reports it names, the build
refuses, rather than writes, a page whose numbers or words disagree with their sources, and the
page says the README's phrases verbatim (20q, step 3).

Each refusal test spoils one source file in a copy of `reports/` (or one phrase) and expects the
guard that watches it to fire: a guard no mutation can trip has checked nothing (lesson 4).
"""

from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from chain_links import CHAIN, estimate_text  # noqa: E402
from wind_html import (  # noqa: E402
    PAGE_PHRASES,
    README,
    SOURCES,
    TEMPLATE,
    Refused,
    assemble,
    build,
    check_phrases,
    fixed_commit,
    inlined_block,
    payload,
    players,
    prove_loads,
    vendored,
)

REPORTS = ROOT / "reports"
VENDOR = ROOT / "vendor" / "three"
PLAYERS = ROOT / "vendor" / "players"
#: B4's acceptance: no number with a decimal point and a unit typed in the template.
TYPED = re.compile(r"[0-9]+\.[0-9]+ ?(%|ft\b|s\b)")
SUMMARY = "near_help_effect_summary.csv"


@pytest.fixture(scope="module")
def built() -> dict:
    return payload(REPORTS)


@pytest.fixture
def reports(tmp_path: Path) -> Path:
    """A private copy of every file the page is built from, free to spoil."""
    out = tmp_path / "reports"
    out.mkdir()
    for name in SOURCES:
        shutil.copy(REPORTS / name, out / name)
    return out


def _summary_row(measure: str) -> pd.Series:
    s = pd.read_csv(REPORTS / SUMMARY)
    return s[(s["stratum"] == "all") & (s["measure"] == measure)].iloc[0]


def _reading(low: float, high: float, sign: int) -> str:
    """The README's rule, written again here: SUPPORTS if the interval clears 0 the expected
    way, AGAINST if the other way, OPEN otherwise."""
    if low > 0 or high < 0:
        return "SUPPORTS" if (low > 0) == (sign > 0) else "AGAINST"
    return "OPEN"


def test_the_chain_rows_are_the_csv_rows(built):
    """Each link's estimate, interval and n are the summary's `all` row in the unit drawn; its
    reading is recomputed from the interval; its estimate text is chain_links's."""
    assert [r["measure"] for r in built["chain"]] == [c[0] for c in CHAIN]
    for r, (measure, _, scale, _, sign, *_, dec, suffix) in zip(built["chain"], CHAIN, strict=True):
        row = _summary_row(measure)
        for key, col in (("diff", "diff"), ("low", "ci_low"), ("high", "ci_high")):
            assert r[key] == pytest.approx(row[col] * scale, abs=1e-12)
            assert r["raw"][col] == pytest.approx(row[col], abs=1e-12)
        assert (r["n_committed"], r["n_ref"]) == (row["n_committed"], row["n_ref"])
        assert r["state"] == _reading(row["ci_low"], row["ci_high"], sign)
        if isinstance(row["reading"], str):  # the three fixed before computing carry one
            assert r["state"] == row["reading"]
        assert r["estimate"] == estimate_text(row["diff"] * scale, row["ci_low"] * scale,
                                              row["ci_high"] * scale, dec, suffix)
        assert (r["src"], r["row"]) == (SUMMARY, f"stratum=all;measure={measure}")
    assert [r["state"] for r in built["chain"]] == ["SUPPORTS", "SUPPORTS", "OPEN", "OPEN", "OPEN"]


def test_the_drive_panel_and_the_claim_are_the_csv_rows(built):
    effect = pd.read_csv(REPORTS / "near_help_effect.csv").set_index("drive_id")
    scenes = json.loads((REPORTS / "help_scenes.json").read_text(encoding="utf-8"))
    for kind in ("hook", "contrast"):
        drive = scenes[kind]["drive_id"]
        got = built["drives"][drive]
        for col in ("passes", "secs", "clock", "three", "xpts", "open"):
            assert got[col] == pytest.approx(effect.loc[drive, col], abs=1e-12)
        assert got["row"] == f"drive_id={drive}"
    for measure, got in built["effects"].items():
        row = _summary_row(measure)
        for col in ("committed", "ref", "diff", "ci_low", "ci_high", "n_committed", "n_ref"):
            assert got[col] == pytest.approx(row[col], abs=1e-12)
    assert built["games"]["value"] == effect["game"].nunique() == 10
    assert built["words"] == {"games": "ten", "per_pass": "five", "tenth": "tenth"}


def test_the_why_and_the_limits_are_their_csv_cells(built):
    kinds = pd.read_csv(REPORTS / "help_kinds_summary.csv")
    claim = kinds[(kinds["measure"] == "paired_diff") & (kinds["kind"] == "near_committed")
                  & (kinds["variant"] == "primary") & np.isclose(kinds["horizon"], 1.52)].iloc[0]
    for col in ("mean", "ci_low", "ci_high", "nearest_helper"):
        assert built["why"]["claim"][col] == pytest.approx(claim[col], abs=1e-12)
    clear = pd.read_csv(REPORTS / "man_left_clearance.csv")
    level = clear[(clear["quantity"] == "level") & np.isclose(clear["horizon"], 1.52)].iloc[0]
    assert built["why"]["level"]["diff"] == pytest.approx(level["diff"], abs=1e-12)
    # the mirror and the depth, recounted here by a second route
    table = pd.read_csv(REPORTS / "help_table.csv")
    left = table[(table["status"] == "ok") & (table["provider_direction"] == "left")]
    agree = (left["flip"] == 1).mean()
    assert built["limits"]["direction"]["left"]["value"] == pytest.approx(agree)
    effect = pd.read_csv(REPORTS / "near_help_effect.csv")
    deeper = effect.groupby("group")["progress"].mean()
    assert built["limits"]["progress"]["committed"]["value"] == pytest.approx(deeper["committed"])
    assert built["limits"]["count"]["long"]["n"] == 7


def _edit(reports: Path, name: str, where: dict, col: str, value) -> None:
    df = pd.read_csv(reports / name)
    hit = np.ones(len(df), dtype=bool)
    for k, v in where.items():
        hit &= np.isclose(df[k], v) if isinstance(v, float) else (df[k] == v).to_numpy()
    assert hit.sum() == 1, (name, where)
    df.loc[hit, col] = value
    df.to_csv(reports / name, index=False)


def _all(measure: str) -> dict:
    return {"stratum": "all", "measure": measure}


def _hook_id() -> str:
    scenes = json.loads((REPORTS / "help_scenes.json").read_text(encoding="utf-8"))
    return scenes["hook"]["drive_id"]


SPOILS = {
    "reading": (lambda r: _edit(r, SUMMARY, _all("passes"), "reading", "OPEN"), "reading OPEN"),
    "outside": (lambda r: _edit(r, SUMMARY, _all("rim"), "diff", -0.5), "outside its interval"),
    "rim": (lambda r: _edit(r, SUMMARY, _all("rim"), "ci_high", 0.01),
            "The help takes away the rim"),
    "value": (lambda r: _edit(r, SUMMARY, _all("xpts"), "ci_low", 0.005),
              "And it does not take away value"),
    "both_groups": (lambda r: _edit(r, SUMMARY, _all("secs"), "ref", 3.6), "in both groups"),
    "three": (lambda r: _edit(r, SUMMARY, _all("three"), "ci_low", -0.01),
              "turns into a three"),
    "missing": (lambda r: _edit(r, SUMMARY, _all("open"), "n_ref", np.nan), "n_ref is missing"),
    "why": (lambda r: _edit(r, "help_kinds_summary.csv",
                            {"measure": "paired_diff", "kind": "near_committed",
                             "variant": "primary", "horizon": 1.52}, "ci_low", 0.01),
            "moves toward the man left more"),
    "bound": (lambda r: _edit(r, "help_kinds_summary.csv",
                              {"measure": "scale", "variant": "one_rotates", "horizon": 1.52},
                              "mean", 0.05), "does not rule out one rotation"),
    "open": (lambda r: _edit(r, "near_help_effect.csv", {"drive_id": _hook_id()}, "open", 3.8),
             "tracked"),
    "release": (lambda r: _edit(r, "near_help_effect.csv", {"drive_id": _hook_id()}, "secs",
                                4.24), "the release at"),
    "pass": (lambda r: _edit(r, "near_pass.csv", {"measure": "after_pass", "who": "three",
                                                  "group": "committed"}, "reading", "ABSENCE"),
             "too few to measure"),
    "clearance": (lambda r: _edit(r, "man_left_clearance.csv",
                                  {"quantity": "level", "horizon": 1.52}, "ci_low_diff", 0.01),
                  "no more open"),
    "deeper": (lambda r: _edit(r, "near_help_effect.csv", {"drive_id": _hook_id()}, "progress",
                               -5000.0), "go deeper"),
}


def _undetected(reports: Path) -> None:
    path = reports / "help_scenes.json"
    scenes = json.loads(path.read_text(encoding="utf-8"))
    scenes["contrast"]["detected"][10][scenes["contrast"]["roles"]["story"][0]] = 0
    path.write_text(json.dumps(scenes), encoding="utf-8")


SPOILS["undetected"] = (_undetected, "(D2)")


@pytest.mark.parametrize("name", list(SPOILS))
def test_the_build_refuses_a_source_that_disagrees(reports, name):
    spoil, says = SPOILS[name]
    payload(reports)  # the untouched copy builds
    spoil(reports)
    with pytest.raises(Refused, match=re.escape(says)):
        payload(reports)


def test_every_phrase_stands_in_the_readme_and_the_built_page(built):
    template = TEMPLATE.read_text(encoding="utf-8")
    code, _ = vendored(VENDOR, template)
    page = assemble(template, built, code, players(PLAYERS, template)[0])
    readme = README.read_text(encoding="utf-8")
    check_phrases(page, readme)
    assert all(p in readme and p in page for p in PAGE_PHRASES)
    assert len(PAGE_PHRASES) >= 20


@pytest.mark.parametrize("phrase", ["The help takes away the rim",
                                    "is not a strict pre-registration: the earlier probe used "
                                    "the same data"])
def test_a_dropped_phrase_is_refused(tmp_path, phrase):
    """The phrase taken out of the template stops the build; so does a README that drops it."""
    template = TEMPLATE.read_text(encoding="utf-8")
    assert template.count(phrase) >= 1
    with pytest.raises(Refused, match="the page does not say"):
        build(REPORTS, README, VENDOR, PLAYERS, template.replace(phrase, "a phrase of our own"))
    readme = tmp_path / "README.md"
    readme.write_text(README.read_text(encoding="utf-8").replace(phrase, "words of our own"),
                      encoding="utf-8")
    with pytest.raises(Refused, match="README.md no longer says"):
        build(REPORTS, readme, VENDOR, PLAYERS)


def test_the_fixed_commit_is_the_one_the_readme_cites():
    readme = README.read_text(encoding="utf-8")
    sha = fixed_commit(readme)
    assert re.fullmatch(r"[0-9a-f]{7,12}", sha) and f"`{sha}`" in readme
    with pytest.raises(Refused, match="does not cite"):
        fixed_commit(readme.replace(sha, "0000000"))


def test_the_template_types_no_number_with_a_unit():
    assert TYPED.search("the helper moves 5.5 ft")  # the pattern itself can fire
    assert TYPED.search("58.3 %") and TYPED.search("it comes 3.47 s after")
    assert TYPED.findall(TEMPLATE.read_text(encoding="utf-8")) == []


def test_the_vendored_three_is_the_pinned_file_and_exports_what_the_page_uses(tmp_path):
    template = TEMPLATE.read_text(encoding="utf-8")
    code, release = vendored(VENDOR, template)
    assert release in (VENDOR / "README").read_text(encoding="utf-8")
    assert "exports.WebGLRenderer = WebGLRenderer;" in code
    with pytest.raises(Refused, match="does not export"):
        vendored(VENDOR, template + " THREE.NoSuchThing ")
    spoilt = tmp_path / "three"
    shutil.copytree(VENDOR, spoilt)
    with open(spoilt / "three.cjs", "a", encoding="utf-8") as f:
        f.write("\n")
    with pytest.raises(Refused, match="does not hash"):
        vendored(spoilt, template)


def test_the_vendored_players_are_the_pinned_glb_with_every_clip_and_bone_the_page_names(tmp_path):
    template = TEMPLATE.read_text(encoding="utf-8")
    body, size = players(PLAYERS, template)
    assert size == (PLAYERS / "ual_mannequin_trimmed.glb").stat().st_size
    assert re.fullmatch(r"[A-Za-z0-9+/=]+", body)
    assert "CC0" in (PLAYERS / "LICENSE.txt").read_text(encoding="utf-8")
    assert (PLAYERS / "trim.mjs").exists()
    with pytest.raises(Refused, match="lacks the clips"):
        players(PLAYERS, template + " rig.clips.Moonwalk_Loop ")
    with pytest.raises(Refused, match="lacks the bones"):
        players(PLAYERS, template + " B.byName.tail_01 ")
    spoilt = tmp_path / "players"
    shutil.copytree(PLAYERS, spoilt)
    with open(spoilt / "ual_mannequin_trimmed.glb", "ab") as f:
        f.write(b"\0")
    with pytest.raises(Refused, match="does not hash"):
        players(spoilt, template)


def test_assembly_fills_each_marker_once_and_keeps_the_payload_inside_its_script():
    template = ("<script id=\"three-js\">/*THREE*/</script><script>/*PAYLOAD*/</script>"
                "<script>/*PLAYERS*/</script>")
    page = assemble(template, {"a": "</script><b>"}, "var x = 1;", "Z2xURg==")
    assert page.count("</script>") == 3
    assert '"<\\/script><b>"' in page and "Z2xURg==" in page
    with pytest.raises(SystemExit, match="exactly once"):
        assemble(template.replace("/*THREE*/", ""), {}, "", "")
    with pytest.raises(SystemExit, match="exactly once"):
        assemble(template.replace("/*PLAYERS*/", ""), {}, "", "")
    with pytest.raises(Refused, match="base64"):
        assemble(template, {}, "", "</script>")


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not on the PATH")
def test_the_inlined_three_loads_and_a_broken_one_is_refused(built):
    template = TEMPLATE.read_text(encoding="utf-8")
    code, release = vendored(VENDOR, template)
    page = assemble(template, built, code, players(PLAYERS, template)[0])
    assert "three r185" in prove_loads(page, release)
    block = inlined_block(page)
    broken = page.replace(block, block.replace("'use strict';", "'use strict'; )", 1))
    with pytest.raises(Refused, match="does not load"):
        prove_loads(broken, release)


def test_the_page_loads_nothing_from_the_network(built):
    template = TEMPLATE.read_text(encoding="utf-8")
    code, _ = vendored(VENDOR, template)
    page = assemble(template, built, code, players(PLAYERS, template)[0])
    loads = r"<script[^>]*\bsrc=|<link\b|<img\b|<iframe\b|@import|url\(\s*['\"]?https?:"
    assert not re.search(loads, page)
    linked = set(re.findall(r"""\b(?:src|href|action)\s*=\s*["'](https?:[^"']*)""", page))
    # a link to click, not a load
    assert linked == {"https://github.com/SkillCorner/opendata-basketball"}
