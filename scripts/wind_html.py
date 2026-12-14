"""The entry's page: two drives in 3D, then measured from above, in the README's own words.

Usage: uv run python scripts/wind_html.py [--reports DIR] [--readme FILE] [--vendor DIR]
                                          [--players DIR] [--out FILE]

The spec is `tasks/wind_page.md` (its 20q block supersedes sections 0, 3 and 5). The page opens
on the README's figure 2 drive (the hook: a near help, a kick-out, a three) from a broadcast
camera behind the basket, plays it from the drive's start to the three's release in slow motion
with no click, then rises to the top-down view in figure 2's layout. Next drive is the contrast,
a drive where the nearest defender stays home and the shot comes at the rim. Over the stage in
plan, each drive's own passes, seconds, shot clock, three and expected points beside its group's
means; below, the claim, the coach's chain (figure 1) with its readings recomputed from the
intervals, the why and the limits, all in the README's words. Nothing numeric is drawn while the
camera is not straight down.

Every number on the page arrives in the payload below, each value read off a `reports/*.csv`,
`reports/help_scenes.json`, a frozen constant of `scbasket` or git (lesson 1); the template
types none of them. Before writing, the build refuses:

  - a scene that disagrees with `near_help_effect.csv` (its seconds, its shot clock, its group,
    the tracked distance at the shot against `open`), or whose story players are not detected
    on every frame to the shot (D2);
  - a chain row whose CSV reading is not the one its interval gives, or whose estimate lies
    outside its interval;
  - a README sentence the page repeats that the CSVs no longer make true (the rim taken away,
    a pass added, no time and no value taken, the three; the why's absence and its bound);
  - a phrase of `PAGE_PHRASES` that README.md or the built page does not say verbatim.

three.js is vendored at one pinned release in `vendor/three/` with its MIT licence and inlined
here, behind a two-line `module.exports` shim. Its hash is checked against `vendor/three/README`,
every `THREE.<name>` the template uses must be exported by it, and, when `node` is on the PATH,
the exact inlined block is run once in a bare context to prove it loads. No CDN, no font, no
request leaves the page.

The players' body is Quaternius' CC0 mannequin, trimmed and vendored in `vendor/players/` with
its licence and the trim script; it is inlined as base64 at `/*PLAYERS*/` after its hash is
checked against `vendor/players/README` and its glTF is checked to hold every clip and bone the
template names, so a different file cannot be drawn silently.

Writes {out} (default `reports/nobody_helps_the_helper.html`).
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import asdict
from datetime import date
from pathlib import Path

import pandas as pd
from _record import freeze_commits
from chain_links import CHAIN, chain_rows, nice_limit
from near_help_effect import PRIMARY

from scbasket.court import FIBA
from scbasket.help_kinds import BEAT_FRAMES, MOVE_FRAMES

ROOT = Path(__file__).resolve().parents[1]
# The page of 2026-11-02 ("What does a help take away?") speaks the README of that day, kept
# verbatim since the README moved to the second help (2026-12-14).
README = ROOT / "docs" / "archive" / "README_what_does_a_help_take_away.md"
TEMPLATE = Path(__file__).with_name("wind_template.html")
PAYLOAD = "/*PAYLOAD*/"
THREE = "/*THREE*/"
PLAYERS = "/*PLAYERS*/"
THREE_FILE = "three.cjs"
PLAYERS_FILE = "ual_mannequin_trimmed.glb"
#: What the inlined three.js must never contain: an HTML parser would end or re-enter the
#: script element on the first two, and the markers would be substituted twice.
FORBIDDEN_IN_SCRIPT = ("</script", "<script", "<!--", PAYLOAD, THREE, PLAYERS)
#: The mannequin's clips and bones the template reads by name (rig.clips.X, byName.X, and the
#: `upperarm_` / `lowerarm_` / `hand_` arms it builds from a side): the vendored GLB must hold
#: them all.
GLB_MAGIC, GLB_JSON = b"glTF", 0x4E4F534A
PLAYER_NAMES = ("upperarm_r", "upperarm_l", "lowerarm_r", "lowerarm_l", "hand_r", "hand_l")

#: How far the tracked shooter-to-defender distance at the shot may be from `open` in
#: `near_help_effect.csv` (help_scenes.py's own tolerance), feet; seconds and shot clock are
#: written at full precision on both sides.
OPEN_TOLERANCE_FT, SECS_TOLERANCE = 0.05, 1e-6
#: The script that fixed the coach's expectation; its first commit is the one the README cites.
FIXED_FILE = "scripts/near_help_effect.py"
#: Small counts the README spells out, and the bound as a share of one rotation (check_readme).
WORDS = {3: "three", 5: "five", 10: "ten"}
ORDINALS = {10: "tenth"}
#: The columns the page reads of a drive's row and of a measure's `all` row.
DRIVE_COLS = ("passes", "secs", "clock", "three", "xpts", "open")
EFFECT_COLS = ("committed", "ref", "diff", "ci_low", "ci_high", "n_committed", "n_ref")

#: Every file the page is built from, with the script that writes it.
SOURCES = {
    "help_scenes.json": "help_scenes",
    "near_help_effect.csv": "near_help_effect",
    "near_help_effect_summary.csv": "near_help_effect",
    "help_kinds_summary.csv": "help_kinds",
    "man_left_clearance.csv": "man_left_clearance",
    "near_pass.csv": "near_robustness",
    "hmm_matchups_summary.csv": "hmm_matchups",
    "help_table.csv": "help_wind",
}

#: The phrases the page says in the README's own words (lesson 2): each must stand verbatim in
#: README.md and in the built page, or the build refuses. Number-free, so a phrase is one
#: literal of the template and not a value the payload fills in.
PAGE_PHRASES = (
    "What does a help take away?",
    "the off-ball defender nearest the ball can step in",
    "Coaches expect that help to take away the easy shot",
    "make the attack work for the next one: more passes, more seconds off the clock, a worse shot",
    "We fixed that expectation in git before computing it",
    "SkillCorner games of the Liga ACB",
    "drives where the near helper steps in and does not go back, against",
    "The help takes away the rim",
    "adds a pass in about one drive in",
    "It does not take away time",
    "And it does not take away value",
    "the provider's shot score checked as a make probability",
    "The rim attempt turns into a three, and the drive is worth the same.",
    "The coach's chain: near help minus stays home",
    "and no link after that holds",
    "The help leaves a man: the attacker the helper guarded at the start.",
    "none of them, on average, moves toward the man left more than toward the others",
    "Coaches teach the cover on the pass",
    "One drive, by rule: the first help, in game order, whose first shot is a three after a "
    "kick-out.",
    "Long help (the defender farthest from the ball jumps into the drive's path)",
    "a hidden Markov model after Franks et al.",
    "The frame mirrors by the handler's lateral motion",
    "An association, not a shown effect",
    "is not a strict pre-registration: the earlier probe used the same data",
    "is an earlier rebound study",
)


class Refused(SystemExit):
    """The build will not write a page whose numbers or words disagree with their sources."""

    def __init__(self, why: str) -> None:
        super().__init__(f"refused: {why}")


def read(reports: Path, name: str) -> pd.DataFrame:
    """A reports CSV, or a message naming the script that writes it."""
    path = reports / name
    if not path.exists():
        raise SystemExit(f"no {path}; run scripts/{SOURCES[name]}.py first")
    return pd.read_csv(path)


def records(table: pd.DataFrame) -> list[dict]:
    """A DataFrame as plain records at full precision (the page shows rounded values and
    carries the exact ones in `data-value`, so a console check can compare them with the CSV)."""
    return json.loads(table.to_json(orient="records", double_precision=15))


def one(table: pd.DataFrame, what: str) -> dict:
    """The only row of a selection, as a record; refuse if there is not exactly one."""
    if len(table) != 1:
        raise Refused(f"{what}: expected one row, found {len(table)}")
    return records(table)[0]


def cell(table: pd.DataFrame, src: str, cols: tuple[str, ...], **where: object) -> dict:
    """The columns `cols` of the one row of `src` where every column equals its value, as a
    record that also names where it came from (`src`, and `row` as the page's data-row writes
    it: `k=v;k=v`). A column the page needs and the CSV leaves empty is refused."""
    rows = table
    for col, val in where.items():
        same = (rows[col] - val).abs() < 1e-9 if isinstance(val, float) else rows[col] == val
        rows = rows[same]
    rec = one(rows, f"{src} {where}")
    for col in cols:
        if rec.get(col) is None or (isinstance(rec[col], float) and not math.isfinite(rec[col])):
            raise Refused(f"{src} {where}: {col} is missing")
    return {**{c: rec[c] for c in cols}, "src": src,
            "row": ";".join(f"{k}={v}" for k, v in where.items())}


def check_finite(value, where: str = "payload") -> None:
    """Every scalar the page injects must be a finite number (or a string or a bool)."""
    if isinstance(value, dict):
        for key, item in value.items():
            check_finite(item, f"{where}.{key}")
    elif isinstance(value, list):
        for i, item in enumerate(value):
            check_finite(item, f"{where}[{i}]")
    elif isinstance(value, float) and not math.isfinite(value):
        raise Refused(f"{where} is {value}")
    elif value is None:
        raise Refused(f"{where} is missing")


def check_scene(scene: dict, effect: pd.Series, kind: str) -> None:
    """A drive of help_scenes.json against the per-drive table the page quotes beside it: its
    group, its seconds and shot clock, a three or not, the tracked distance at the shot against
    `open`; and D2, every story player detected on every frame to the shot."""
    want = "committed" if kind == "hook" else "ref"
    name, shot = scene["drive_id"], scene["shot_index"]
    if scene["group"] != want or effect["group"] != want:
        raise Refused(f"{name}: group {scene['group']} in the JSON, {effect['group']} in "
                      f"near_help_effect.csv, the {kind} needs {want}")
    if not 0 < shot < scene["n_frames"] or scene["help_index"] >= scene["n_frames"]:
        raise Refused(f"{name}: shot frame {shot} of {scene['n_frames']}")
    if abs(shot / scene_fps(scene) - float(effect["secs"])) > SECS_TOLERANCE:
        raise Refused(f"{name}: the release at {shot / scene_fps(scene):.2f} s, "
                      f"near_help_effect.csv secs {effect['secs']}")
    if abs(scene["shot_clock"] - float(effect["clock"])) > SECS_TOLERANCE:
        raise Refused(f"{name}: shot clock {scene['shot_clock']}, near_help_effect.csv "
                      f"clock {effect['clock']}")
    if bool(scene["three"]) != bool(effect["three"]):
        raise Refused(f"{name}: three {scene['three']}, near_help_effect.csv {effect['three']}")
    roles, xy = scene["roles"], scene["xy"][shot]
    gap = math.dist(xy[roles["shooter"]], xy[roles["shooter_def"]])
    if abs(gap - float(effect["open"])) > OPEN_TOLERANCE_FT:
        raise Refused(f"{name}: tracked {gap:.3f} ft at the shot, near_help_effect.csv open "
                      f"{effect['open']:.3f}")
    missed = [f for f in range(shot + 1)
              if not all(scene["detected"][f][k] for k in roles["story"])]
    if missed:
        raise Refused(f"{name}: a story player is not detected on frames {missed[:5]} (D2)")


def scene_fps(scene: dict) -> float:
    return float(scene["fps"])


def chain_payload(summary: pd.DataFrame) -> list[dict]:
    """The chain's five rows (chain_links.chain_rows, readings recomputed from the intervals),
    each with how the page writes its estimate and draws its axis. Refuses a row whose CSV
    reading (the three measures fixed before computing) is not the one its interval gives, or
    whose estimate falls outside its interval."""
    rows = chain_rows(summary)
    out = []
    for r, (measure, _, scale, _, sign, *_, dec, suffix) in zip(rows, CHAIN, strict=True):
        raw = cell(summary, "near_help_effect_summary.csv", ("diff", "ci_low", "ci_high"),
                   stratum="all", measure=measure)
        raw["reading"] = one(summary[(summary["stratum"] == "all")
                                     & (summary["measure"] == measure)], measure)["reading"]
        if measure in PRIMARY:
            if PRIMARY[measure] != sign:
                raise Refused(f"{measure}: the chain expects sign {sign}, near_help_effect "
                              f"fixed {PRIMARY[measure]}")
            if raw["reading"] != r["state"]:
                raise Refused(f"{measure}: near_help_effect_summary.csv reading "
                              f"{raw['reading']}, its interval reads {r['state']}")
        if not raw["ci_low"] <= raw["diff"] <= raw["ci_high"]:
            raise Refused(f"{measure}: the estimate {raw['diff']:+.3f} lies outside its interval "
                          f"({raw['ci_low']:+.3f} to {raw['ci_high']:+.3f})")
        out.append({**r, "scale": scale, "dec": dec, "suffix": suffix,
                    "limit": float(nice_limit(1.15 * max(abs(r["low"]), abs(r["high"])))),
                    "src": raw["src"], "row": raw["row"],
                    "raw": {k: raw[k] for k in ("diff", "ci_low", "ci_high")}})
    return out


def check_claims(chain: list[dict], summary: pd.DataFrame) -> None:
    """The README's sentences the page repeats, held to the CSV rows behind them."""
    by = {r["measure"]: r for r in chain}
    row = {m: one(summary[(summary["stratum"] == "all") & (summary["measure"] == m)], m)
           for m in ("rim", "secs", "xpts", "three", "clock")}
    said = (
        ("The help takes away the rim", row["rim"]["ci_high"] < 0),
        ("adds a pass in about one drive in", by["passes"]["state"] == "SUPPORTS"),
        ("It does not take away time", by["secs"]["state"] == "OPEN"),
        ("after the drive starts in both groups",
         f"{row['secs']['committed']:.2f}" == f"{row['secs']['ref']:.2f}"),
        ("And it does not take away value", row["xpts"]["ci_low"] < 0 < row["xpts"]["ci_high"]),
        ("the shot clock OPEN, the wrong way inside noise",
         by["clock"]["state"] == "OPEN" and row["clock"]["diff"] > 0),
        ("The rim attempt turns into a three", row["three"]["ci_low"] > 0),
    )
    for sentence, true in said:
        if not true:
            raise Refused(f"the CSV no longer makes {sentence!r} true")


def fixed_commit(readme: str) -> str:
    """The commit that added the expectation's script, abbreviated as the README cites it."""
    log = subprocess.run(["git", "log", "--diff-filter=A", "--format=%H", "--", FIXED_FILE],
                         capture_output=True, text=True, cwd=ROOT)
    full = log.stdout.split()
    if log.returncode != 0 or not full:
        raise Refused(f"git cannot name the commit that added {FIXED_FILE}")
    for n in range(7, 13):
        if f"`{full[-1][:n]}`" in readme:
            return full[-1][:n]
    raise Refused(f"README.md does not cite {full[-1][:7]}, the commit that added {FIXED_FILE}")


def payload(reports: Path, readme: Path = README) -> dict:
    """Everything the page shows, gathered from the reports, the frozen constants and git."""
    for name in SOURCES:
        if not (reports / name).exists():
            raise SystemExit(f"no {reports / name}; run scripts/{SOURCES[name]}.py first")
    text = readme.read_text(encoding="utf-8")
    scenes = json.loads((reports / "help_scenes.json").read_text(encoding="utf-8"))
    effect = read(reports, "near_help_effect.csv")
    summary = read(reports, "near_help_effect_summary.csv")
    kinds = read(reports, "help_kinds_summary.csv")
    clear = read(reports, "man_left_clearance.csv")
    passed = read(reports, "near_pass.csv")
    hmm = read(reports, "hmm_matchups_summary.csv")
    table = read(reports, "help_table.csv")

    by_id = effect.set_index("drive_id")
    drives = {}
    for kind in ("hook", "contrast"):
        scene = scenes[kind]
        if scene is None or scene["drive_id"] not in by_id.index:
            raise Refused(f"help_scenes.json: no {kind} drive in near_help_effect.csv")
        check_scene({**scene, "fps": scenes["fps"]}, by_id.loc[scene["drive_id"]], kind)
        drives[scene["drive_id"]] = cell(effect, "near_help_effect.csv", DRIVE_COLS,
                                         drive_id=scene["drive_id"])

    chain = chain_payload(summary)
    check_claims(chain, summary)
    ES = "near_help_effect_summary.csv"
    games_col = {"passes": ("games_expected_dir",)}
    effects = {m: cell(summary, ES, EFFECT_COLS + games_col.get(m, ()), stratum="all", measure=m)
               for m in ("passes", "secs", "clock", "rim", "three", "xpts", "open")}
    n_games = int(effect["game"].nunique())
    per_pass = round(1 / effects["passes"]["diff"])

    # The why (help_kinds_summary.csv, man_left_clearance.csv, near_pass.csv), at 1.5 s.
    KS = "help_kinds_summary.csv"
    horizon = BEAT_FRAMES / scenes["fps"]
    claim = cell(kinds, KS, ("mean", "ci_low", "ci_high", "nearest_helper"), measure="paired_diff",
                 kind="near_committed", variant="primary", horizon=horizon)
    ref = cell(kinds, KS, ("nearest_helper",), measure="paired_diff", kind="near_committed_ref",
               variant="primary", horizon=horizon)
    rot = cell(kinds, KS, ("mean",), measure="scale", kind="near_committed", variant="one_rotates",
               horizon=horizon)
    if claim["ci_low"] > 0:
        raise Refused("the committed near help's interval lies above 0: 'none of them, on "
                      "average, moves toward the man left more' would be false")
    if not claim["ci_high"] < rot["mean"]:
        raise Refused(f"the bound {claim['ci_high']:+.2f} does not rule out one rotation "
                      f"({rot['mean']:+.2f})")
    span = ("diff", "ci_low_diff", "ci_high_diff")
    level = cell(clear, "man_left_clearance.csv", span, quantity="level", horizon=horizon)
    gain = cell(clear, "man_left_clearance.csv", span, quantity="gain", horizon=horizon)
    if not level["ci_low_diff"] <= 0 <= level["ci_high_diff"]:
        raise Refused("man_left_clearance.csv: the level's interval excludes 0: 'the man left "
                      "is no more open' would be false")
    after = one(passed[(passed["measure"] == "after_pass") & (passed["who"] == "three")
                       & (passed["group"] == "committed")], "near_pass.csv three committed")
    if after["reading"] != "LIMIT":
        raise Refused(f"near_pass.csv: the pass reads {after['reading']}, the page says too few "
                      "to measure")
    counts = {w: cell(passed, "near_pass.csv", ("n",), measure="count", who=w, group="committed")
              for w in ("pass_in_window", "drives")}
    tenth = round(rot["mean"] / claim["ci_high"])

    # The limits: long help, the HMM against the provider, the mirror, the depth.
    count = {v: cell(kinds, KS, ("n",), measure="count", kind=k, variant=v)
             for k, v in (("flag", "long"), ("drives", "resolved"))}
    HM = "hmm_matchups_summary.csv"
    agree = {"hmm": cell(hmm, HM, ("value",), section="agreement", config="frozen",
                         group="committed", series="hmm"),
             "attacker": cell(hmm, HM, ("value",), section="agreement", config="baseline",
                              group="committed", series="closest_attacker")}
    ok = table[table["status"] == "ok"]
    direction = {}
    for side in ("left", "right"):
        rows = ok[ok["provider_direction"] == side]
        direction[side] = {"value": float(((rows["provider_direction"] == "left")
                                           == (rows["flip"] == 1)).mean()),
                           "src": "help_table.csv", "row": f"status=ok;provider_direction={side}",
                           "col": "flip", "agg": "agree"}
    progress = {g: {"value": float(effect.loc[effect["group"] == g, "progress"].mean()),
                    "src": "near_help_effect.csv", "row": f"group={g}", "col": "progress",
                    "agg": "mean"} for g in ("committed", "ref")}
    if not progress["committed"]["value"] > progress["ref"]["value"]:
        raise Refused("near_help_effect.csv: committed drives no longer go deeper: the "
                      "association limit would be false")

    data = {
        "built": date.today().isoformat(),
        "record": [{"sha": sha, "subject": subject} for sha, subject in freeze_commits()[:1]],
        "fixed": fixed_commit(text),
        "court": {"geometry": asdict(FIBA)},
        "consts": {"BEAT_FRAMES": BEAT_FRAMES, "MOVE_FRAMES": MOVE_FRAMES},
        "drives": drives,
        "effects": effects,
        "chain": chain,
        "games": {"value": n_games, "src": "near_help_effect.csv", "col": "game",
                  "agg": "nunique", "row": ""},
        "words": {"games": WORDS.get(n_games, str(n_games)),
                  "per_pass": WORDS.get(per_pass, str(per_pass)),
                  "tenth": ORDINALS.get(tenth, f"1/{tenth}")},
        "why": {"claim": claim, "ref": ref, "rot": rot, "level": level, "gain": gain,
                "pass": counts},
        "limits": {"count": count, "agree": agree, "direction": direction,
                   "progress": progress},
    }
    check_finite(data)
    # Checked above or by help_scenes.py, and allowed its nulls (the contrast has no pass).
    data["scenes"] = scenes
    return data


def check_phrases(page: str, readme: str) -> None:
    """Each phrase of PAGE_PHRASES stands verbatim in README.md and in the built page."""
    for phrase in PAGE_PHRASES:
        if phrase not in readme:
            raise Refused(f"README.md no longer says {phrase!r}")
        if phrase not in page:
            raise Refused(f"the page does not say {phrase!r} as the README does")


def vendored(vendor: Path, template: str) -> tuple[str, str]:
    """The vendored three.js as inlined text and its release, after the checks of section 8.

    The hash in `vendor/three/README` is of the file with LF line endings, so a checkout that
    rewrote them (git's autocrlf) still passes, and the page always inlines the LF text.
    """
    readme = (vendor / "README").read_text(encoding="utf-8")
    pinned = re.search(r"three@([0-9.]+)", readme)
    digest = re.search(r"sha256 ([0-9a-f]{64})", readme)
    if pinned is None or digest is None:
        raise Refused(f"{vendor / 'README'} must name the release (three@X) and its sha256")
    code = (vendor / THREE_FILE).read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(code).hexdigest() != digest.group(1):
        raise Refused(f"{vendor / THREE_FILE} does not hash to the sha256 in its README")
    text = code.decode("utf-8")
    for bad in FORBIDDEN_IN_SCRIPT:
        if bad.lower() in text.lower():
            raise Refused(f"the vendored three.js contains {bad!r}; it cannot be inlined")
    if re.search(r"^\s*(import|export)\s", text, flags=re.MULTILINE):
        raise Refused("the vendored three.js has ES module syntax; the shim needs the CJS build")
    exported = set(re.findall(r"^exports\.([A-Za-z0-9_$]+) = ", text, flags=re.MULTILINE))
    used = set(re.findall(r"THREE\.([A-Za-z0-9_$]+)", template))
    if used - exported:
        raise Refused(f"the template uses THREE.{sorted(used - exported)}, which "
                      f"three {pinned.group(1)} does not export")
    return text, pinned.group(1)


def glb_json(glb: bytes) -> dict:
    """The JSON chunk of a binary glTF, or a refusal if the bytes are not one."""
    if glb[:4] != GLB_MAGIC or len(glb) < 20:
        raise Refused(f"{PLAYERS_FILE} is not a binary glTF")
    length, kind = int.from_bytes(glb[12:16], "little"), int.from_bytes(glb[16:20], "little")
    if kind != GLB_JSON:
        raise Refused(f"{PLAYERS_FILE}'s first chunk is not its JSON")
    return json.loads(glb[20:20 + length])


def players(vendor: Path, template: str) -> tuple[str, int]:
    """The vendored mannequin as base64 and its size in bytes, after the checks: its hash is
    the one in `vendor/players/README` (a binary file, hashed as it is), and it holds every
    clip (`rig.clips.<name>`) and bone (`byName.<name>`, the arms) the template asks for."""
    readme = (vendor / "README").read_text(encoding="utf-8")
    digest = re.search(re.escape(PLAYERS_FILE) + r" sha256 ([0-9a-f]{64})", readme)
    if digest is None:
        raise Refused(f"{vendor / 'README'} must give {PLAYERS_FILE}'s sha256")
    glb = (vendor / PLAYERS_FILE).read_bytes()
    if hashlib.sha256(glb).hexdigest() != digest.group(1):
        raise Refused(f"{vendor / PLAYERS_FILE} does not hash to the sha256 in its README")
    gltf = glb_json(glb)
    clips = {a["name"] for a in gltf.get("animations", [])}
    bones = {gltf["nodes"][j]["name"] for skin in gltf.get("skins", []) for j in skin["joints"]}
    want_clips = set(re.findall(r"rig\.clips\.([A-Za-z0-9_]+)", template))
    want_bones = set(re.findall(r"byName\.([A-Za-z0-9_]+)", template))
    want_bones |= set(re.findall(r'byName\["([A-Za-z0-9_]+)"\]', template))
    want_bones |= set(re.findall(r'"(spine_0[0-9])"', template)) | set(PLAYER_NAMES)
    if not want_clips:
        raise Refused("the template names no clip of the mannequin")
    if want_clips - clips:
        raise Refused(f"{PLAYERS_FILE} lacks the clips {sorted(want_clips - clips)}")
    if want_bones - bones:
        raise Refused(f"{PLAYERS_FILE} lacks the bones {sorted(want_bones - bones)}")
    return base64.b64encode(glb).decode("ascii"), len(glb)


def assemble(template: str, data: dict, three: str, body: str) -> str:
    """The template with three.js, the players' GLB (base64) and the payload in place of their
    markers, once each."""
    for marker in (PAYLOAD, THREE, PLAYERS):
        if template.count(marker) != 1:
            raise SystemExit(f"{TEMPLATE} must hold {marker} exactly once")
    if re.fullmatch(r"[A-Za-z0-9+/=]*", body) is None:
        raise Refused("the players' GLB is not plain base64")
    # `</` inside a <script> would close it early, whatever the JSON says it means.
    blob = json.dumps(data, allow_nan=False).replace("</", "<\\/")
    head, tail = template.split(PAYLOAD)

    def fill(part: str) -> str:
        return part.replace(THREE, three).replace(PLAYERS, body)

    return fill(head) + blob + fill(tail)


#: Runs one classic script in a bare context (no require, no module, no DOM) and prints what
#: it left on `window.THREE`: the same conditions as a browser's <script>.
NODE_PROBE = (
    "const vm = require('vm'), fs = require('fs');"
    "const box = {}; box.window = box; vm.createContext(box);"
    "vm.runInContext(fs.readFileSync(process.argv[1], 'utf8'), box);"
    "const T = box.THREE || {};"
    "console.log(JSON.stringify({revision: T.REVISION, renderer: typeof T.WebGLRenderer,"
    " names: Object.keys(T).length}));"
)


def inlined_block(page: str) -> str:
    """The <script id="three-js"> element's text, as the browser will run it."""
    found = re.search(r'<script id="three-js">(.*?)</script>', page, flags=re.DOTALL)
    if found is None:
        raise SystemExit('the page has no <script id="three-js"> element')
    return found.group(1)


def prove_loads(page: str, release: str) -> str:
    """Run the inlined three.js block once under node; refuse if it does not load.

    Returns what was checked, or why it could not be (no node on the PATH: the structural
    checks of `vendored` still hold, and the console driver loads it in a real browser).
    """
    node = shutil.which("node")
    if node is None:
        return "node not found: the inlined three.js was checked by hash and exports only"
    with tempfile.TemporaryDirectory() as scratch:
        script = Path(scratch) / "three_block.js"
        script.write_text(inlined_block(page), encoding="utf-8")
        run = subprocess.run([node, "-e", NODE_PROBE, str(script)], capture_output=True,
                             text=True, timeout=120)
    if run.returncode != 0:
        raise Refused(f"the inlined three.js does not load: {run.stderr.strip()[-400:]}")
    seen = json.loads(run.stdout.strip().splitlines()[-1])
    if seen["renderer"] != "function" or f"0.{seen['revision']}." not in f"{release}.":
        raise Refused(f"the inlined three.js loaded as {seen}, expected r{release}")
    return f"loaded under node: three r{seen['revision']}, {seen['names']} exports"


def build(reports: Path, readme: Path, vendor: Path, players_dir: Path,
          template: str | None = None) -> tuple[str, dict, str, int]:
    """The page as text, its payload, the three.js release and the players' size, after every
    check but the node load."""
    template = TEMPLATE.read_text(encoding="utf-8") if template is None else template
    three, release = vendored(vendor, template)
    body, body_bytes = players(players_dir, template)
    data = payload(reports, readme)
    page = assemble(template, data, three, body)
    check_phrases(page, readme.read_text(encoding="utf-8"))
    return page, data, release, body_bytes


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--reports", type=Path, default=ROOT / "reports")
    parser.add_argument("--readme", type=Path, default=README)
    parser.add_argument("--vendor", type=Path, default=ROOT / "vendor" / "three")
    parser.add_argument("--players", type=Path, default=ROOT / "vendor" / "players")
    parser.add_argument("--out", type=Path, default=ROOT / "reports/nobody_helps_the_helper.html")
    args = parser.parse_args()

    page, data, release, body_bytes = build(args.reports, args.readme, args.vendor, args.players)
    proof = prove_loads(page, release)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(page, encoding="utf-8")

    print(f"wrote {args.out} ({args.out.stat().st_size / 1024:.0f} KB: three.js {release}, "
          f"players {body_bytes / 1024:.0f} KB, payload {len(json.dumps(data)) / 1024:.0f} KB)")
    hook, contrast = data["scenes"]["hook"], data["scenes"]["contrast"]
    print(f"  drives {hook['drive_id']} ({hook['n_frames']} frames) and {contrast['drive_id']} "
          f"({contrast['n_frames']} frames); {len(data['chain'])} chain rows, "
          f"{len(PAGE_PHRASES)} README phrases; three.js {proof}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
