"""C2: guard the root README.md of the entry.

Usage: uv run python scripts/check_readme.py [README.md]

Three checks, one line each, exit 0 if all pass and 1 otherwise:

  words    at most 1000. A word is a whitespace-separated token of the prose left after
           removing fenced code blocks, HTML comments and the URL of every link and image
           (`[text](url)` keeps `[text]`).
  rendered at most 1000 too, counting the tokens inside fenced code blocks as well (what a
           judge sees who counts the rendered page, code included).
  images   exactly two images, the two figures in order, and both files exist.
  bold     every bold span (`**...**`) is a number the table SOURCES below maps to a CSV.
           Each entry names the text that must stand right before the bold span (its
           anchor), the CSV, a selector that picks the value from it and a formatter. The
           check recomputes the printed string from the CSV and fails when the README prints
           something else, when an entry finds no bold span, and when a bold span matches
           no entry. A bold number with no source is a failure, not a skip.
  plain    an entry with `bold=False` is a number in plain text: anchor and printed value
           must stand together exactly once. An entry whose CSV is `CODE` reads a constant
           of the package (a threshold of the definition) instead of a CSV.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
MAX_WORDS = 1000
FIGURES = (
    "reports/figures/help_chain_links.png",
    "reports/figures/help_one_drive_kickout_three.png",
)
HEADLINE = 38  # frames: 1.52 s, the headline horizon (decision D4)


def pct0(x: float) -> str:
    return f"{100 * x:.0f} %"


def ft(x: float) -> str:
    return f"{x:.2f} ft"


def span(pair: tuple[float, float]) -> str:
    return f"{pair[0]:+.2f} to {pair[1]:+.2f}"


def plain(x: object) -> str:
    return str(x)


def csv(name: str, reports: Path = REPORTS) -> pd.DataFrame:
    return pd.read_csv(reports / name)


def resolved(t: pd.DataFrame) -> pd.DataFrame:
    return t[t["status"] == "ok"]


def is_true(col: pd.Series) -> pd.Series:
    return col.astype(str) == "True"


def summary(df: pd.DataFrame, helped: bool) -> pd.Series:
    rows = df[(df["horizon"] == HEADLINE) & (is_true(df["helped"]) == helped)]
    assert len(rows) == 1
    return rows.iloc[0]


def one(df: pd.DataFrame, **where: object) -> pd.Series:
    rows = df
    for col, val in where.items():
        rows = rows[rows[col] == val]
    assert len(rows) == 1, where
    return rows.iloc[0]


def direction_agreement(t: pd.DataFrame, label: str) -> float:
    """Share of drives the provider labels `label` whose un-mirrored lateral sign agrees."""
    ok = resolved(t)
    rows = ok[ok["provider_direction"] == label]
    return float(((rows["provider_direction"] == "left") == (rows["flip"] == 1)).mean())


def hmm_agreement(df: pd.DataFrame, series: str) -> float:
    """hmm_matchups_summary.csv: the HMM's agreement with the provider, committed drives."""
    return float(one(df, section="agreement", config="frozen", group="committed",
                     series=series)["value"])


def clearance(df: pd.DataFrame, quantity: str) -> pd.Series:
    """man_left_clearance.csv: the man left's clearance, committed minus reference, at 1.5 s."""
    return one(df, quantity=quantity, horizon=HEADLINE / 25)


def ci_of_diff(row: pd.Series) -> tuple[float, float]:
    """The difference's 95 % interval, resampling games (the script's primary)."""
    return float(row["ci_low_diff"]), float(row["ci_high_diff"])


@dataclass(frozen=True)
class Source:
    """One number: the text before it, where it comes from and how it is printed."""

    anchor: str
    csv: str
    select: Callable[[pd.DataFrame], object]
    fmt: Callable[[object], str]
    bold: bool = True  # False: plain text, still matched and checked


def sft(x: float) -> str:
    return f"{x:+.2f} ft"


def ft1(x: float) -> str:
    return f"{x:.1f} ft"


def near(df: pd.DataFrame, measure: str, kind: str, horizon: float,
         variant: str = "primary") -> pd.Series:
    """One row of help_kinds_summary.csv: a variant (primary unless named) at a horizon, s."""
    rows = df[(df["measure"] == measure) & (df["kind"] == kind) & (df["variant"] == variant)
              & ((df["horizon"] - horizon).abs() < 1e-9)]
    assert len(rows) == 1, (measure, kind, variant, horizon)
    return rows.iloc[0]


def robust(df: pd.DataFrame, check: str, group: str = "committed") -> pd.DataFrame:
    """The rows of near_robustness.csv of one check and group at the headline horizon."""
    return df[(df["check"] == check) & (df["group"] == group)
              & ((df["horizon"] - 1.52).abs() < 1e-9)]


def pass_count(df: pd.DataFrame, who: str) -> int:
    return int(one(df, measure="count", who=who, group="committed")["n"])


def count(df: pd.DataFrame, kind: str, variant: str) -> int:
    rows = df[(df["measure"] == "count") & (df["kind"] == kind) & (df["variant"] == variant)]
    assert len(rows) == 1, (kind, variant)
    return int(rows["n"].iloc[0])


def ci_of(row: pd.Series) -> tuple[float, float]:
    return row["ci_low"], row["ci_high"]


KINDS = "help_kinds_summary.csv"
COMMIT = "near_committed"
EFFECT = "near_help_effect_summary.csv"
DRIVES = "near_help_effect.csv"
CALIB = "shot_quality_calibration.csv"
CODE = "code"  # not a CSV: the selector reads a constant of the package and ignores its argument
#: Figure 2's drive, the first that help_figures.py's rule picks (tests/test_help_figures.py).
FIGURE_2_DRIVE = "drive-114243-2-7"
WORDS = {3: "three", 5: "five", 10: "ten"}
ORDINALS = {10: "tenth"}


def word(n: int) -> str:
    """A small count spelled out, as the README writes it; any other value prints as digits."""
    return WORDS.get(n, str(n))


def effect(df: pd.DataFrame, measure: str) -> pd.Series:
    """near_help_effect_summary.csv: one measure, committed near help against stays home."""
    return one(df, stratum="all", measure=measure)


def span0_points(pair: tuple[float, float]) -> str:
    return f"{100 * pair[0]:+.0f} to {100 * pair[1]:+.0f}"


def games_expected(df: pd.DataFrame, measure: str, sign: int) -> tuple[int, int]:
    """near_help_effect.csv, recounted: games where the per-game mean difference has the
    coach's sign, and the games with both groups."""
    g = df.groupby(["game", "group"])[measure].mean().unstack().dropna()
    return int(((g["committed"] - g["ref"]) * sign > 0).sum()), len(g)


def primaries() -> dict[str, int]:
    """near_help_effect.PRIMARY: the measures fixed in git before the run, with their sign."""
    from near_help_effect import PRIMARY

    return PRIMARY


def same_readings(df: pd.DataFrame) -> str:
    """'same' if resampling drives gives every primary the reading resampling games gives."""
    from near_help_effect import reading

    same = all(reading(effect(df, m)["ci_low_drives"], effect(df, m)["ci_high_drives"], sign)
               == effect(df, m)["reading"] for m, sign in primaries().items())
    return "same" if same else "different"


def depth_holds(df: pd.DataFrame) -> str:
    """'three' if in each depth tercile the rim falls and the three rises, and the seconds and
    the shot clock stay flat (their interval holds 0): the README's sentence, whole."""
    strata = ("depth_shallow", "depth_middle", "depth_deep")

    def flat(row: pd.Series) -> bool:
        return row["ci_low"] < 0 < row["ci_high"]

    ok = all(one(df, stratum=s, measure="rim")["diff"] < 0
             and one(df, stratum=s, measure="three")["diff"] > 0
             and flat(one(df, stratum=s, measure="secs"))
             and flat(one(df, stratum=s, measure="clock")) for s in strata)
    return "three" if ok else "none"


def seconds_of(frames: int) -> str:
    from scbasket.wind import FPS

    return f"{frames / FPS:.1f} s"


def feet(x: float) -> str:
    return f"{x:g} ft"


def tenth(df: pd.DataFrame) -> str:
    """The bound as a share of one rotation, said as an ordinal (0.098 is "a tenth")."""
    bound = near(df, "paired_diff", COMMIT, 1.52)["ci_high"]
    n = round(near(df, "scale", COMMIT, 1.52, "one_rotates")["mean"] / bound)
    return ORDINALS.get(n, f"1/{n}")


def hk():
    """scbasket.help_kinds, where the definition's thresholds are fixed."""
    from scbasket import help_kinds

    return help_kinds


def unscored(df: pd.DataFrame) -> int:
    """Drives left out of expected points: a first shot with no score, in either group."""
    p, x = effect(df, "passes"), effect(df, "xpts")
    return int(p["n_committed"] - x["n_committed"] + p["n_ref"] - x["n_ref"])


def loo_holds(df: pd.DataFrame) -> str:
    """'out' if, with each game left out in turn, the interval still holds 0."""
    rows = robust(df, "leave_one_out")
    return "out" if ((rows["ci_low"] < 0) & (rows["ci_high"] > 0)).all() else "out: FAILS"


SOURCES: tuple[Source, ...] = (
    # The opening: the coach's chain on committed near help against stays home
    # (near_help_effect_summary.csv, the `all` rows; games recounted from near_help_effect.csv).
    Source("measured it on ", DRIVES, lambda d: int(d["game"].nunique()), word, False),
    Source("Liga ACB: ", EFFECT, lambda d: int(effect(d, "passes")["n_committed"]), plain, False),
    Source("does not go back, against ", EFFECT, lambda d: int(effect(d, "passes")["n_ref"]),
           plain, False),
    Source("takes away the rim: ", EFFECT, lambda d: effect(d, "rim")["committed"], pct0, False),
    Source("end at the basket, against ", EFFECT, lambda d: effect(d, "rim")["ref"], pct0, False),
    Source("against 44 % (CI ", EFFECT, lambda d: ci_of(effect(d, "rim")), span0_points, False),
    Source("about one drive in ", EFFECT, lambda d: round(1 / effect(d, "passes")["diff"]), word,
           False),
    Source("one drive in five (", EFFECT, lambda d: f"{effect(d, 'passes')['diff']:+.2f}", plain,
           False),
    Source("five (+0.19, CI ", EFFECT, lambda d: ci_of(effect(d, "passes")), span, False),
    Source("+0.33; ", DRIVES, lambda d: games_expected(d, "passes", 1),
           lambda v: f"{v[0]} of {v[1]} games", False),
    Source("take away time: on the ", EFFECT,
           lambda d: (int(effect(d, "secs")["n_committed"]), int(effect(d, "secs")["n_ref"])),
           lambda v: f"{v[0]} and {v[1]}", False),
    # "in both groups": the two means print the same, or the check prints both and fails
    Source("it comes ", EFFECT,
           lambda d: (f"{effect(d, 'secs')['committed']:.2f}", f"{effect(d, 'secs')['ref']:.2f}"),
           lambda v: f"{v[0]} s" if v[0] == v[1] else f"{v[0]} and {v[1]} s", False),
    Source("drive starts in both groups (CI ", EFFECT, lambda d: ci_of(effect(d, "secs")), span,
           False),
    Source("take away value: ", EFFECT, lambda d: f"{effect(d, 'xpts')['committed']:.2f}", plain,
           False),
    Source("expected points per drive against ", EFFECT,
           lambda d: f"{effect(d, 'xpts')['ref']:.2f}", plain, False),
    Source("against 0.76 (CI ", EFFECT, lambda d: ci_of(effect(d, "xpts")), span, False),
    # How it is measured: the definition's thresholds (scbasket.help_kinds) and the counts.
    Source("moves at least ", CODE, lambda _: hk().NEAR_STEP_FT, feet, False),
    Source("toward the handler within ", CODE, lambda _: hk().MOVE_FRAMES, seconds_of, False),
    Source("and, at ", CODE, lambda _: hk().OUTCOME_FRAMES, seconds_of, False),
    Source("stands more than ", CODE, lambda _: hk().RECOVER_FT, feet, False),
    Source("than at the start: ", KINDS,
           lambda d: (count(d, "flag", "near_committed"), count(d, "drives", "resolved")),
           lambda v: f"{v[0]} of {v[1]}"),
    Source("he moves less than ", CODE, lambda _: hk().NEAR_STAY_FT, feet, False),
    Source("toward the handler (", KINDS, lambda d: count(d, "flag", "near_ref"), plain, False),
    Source("the shot clock at the shot, ", CODE, lambda _: len(primaries()), word, False),
    # The provider's score as a make probability (shot_quality_calibration.csv, the `all` row).
    Source("without a shot; ", EFFECT, unscored, plain, False),
    Source("reads as one on ", CALIB, lambda d: int(one(d, group="all")["n"]),
           lambda v: f"{v:,}", False),
    Source("scored shots: ", CALIB, lambda d: f"{one(d, group='all')['score']:.3f}", plain,
           False),
    Source("predicted against ", CALIB, lambda d: f"{one(d, group='all')['made']:.3f}", plain,
           False),
    Source("slope ", CALIB, lambda d: f"{one(d, group='all')['slope']:.2f}", plain, False),
    # The result: the three primaries' readings, the clock and the three.
    Source("passes read ", EFFECT, lambda d: effect(d, "passes")["reading"], plain, False),
    Source("passes read SUPPORTS (", EFFECT, lambda d: f"{effect(d, 'passes')['committed']:.2f}",
           plain, False),
    Source("SUPPORTS (0.68 against ", EFFECT, lambda d: f"{effect(d, 'passes')['ref']:.2f}",
           plain, False),
    Source("), seconds ", EFFECT, lambda d: effect(d, "secs")["reading"], plain, False),
    Source("and the shot clock ", EFFECT, lambda d: effect(d, "clock")["reading"], plain, False),
    Source("the wrong way inside noise (", EFFECT,
           lambda d: f"{effect(d, 'clock')['committed']:.1f}", plain, False),
    Source("(8.8 against ", EFFECT, lambda d: f"{effect(d, 'clock')['ref']:.1f} s", plain, False),
    Source("8.4 s left, ", EFFECT, lambda d: f"{effect(d, 'clock')['diff']:+.2f}", plain, False),
    Source("+0.41, CI ", EFFECT, lambda d: ci_of(effect(d, "clock")), span, False),
    Source("is a three in ", EFFECT, lambda d: effect(d, "three")["committed"], pct0, False),
    Source("25 % against ", EFFECT, lambda d: effect(d, "three")["ref"], pct0, False),
    Source("13 % (CI ", EFFECT, lambda d: ci_of(effect(d, "three")), span0_points, False),
    # Why: the measure of who covers the man left (help_kinds_summary.csv), at 1.5 s.
    Source("off-ball attackers reads ", KINDS,
           lambda d: near(d, "paired_diff", COMMIT, 1.52)["mean"], ft),
    Source("**-0.22 ft** at ", CODE, lambda _: hk().BEAT_FRAMES, seconds_of, False),
    Source("**-0.22 ft** at 1.5 s (CI ", KINDS,
           lambda d: ci_of(near(d, "paired_diff", COMMIT, 1.52)), span, False),
    Source("The data rule out more than ", KINDS,
           lambda d: near(d, "paired_diff", COMMIT, 1.52)["ci_high"], sft),
    Source("about a ", KINDS, tenth, plain, False),
    Source("one rotation (", KINDS,
           lambda d: near(d, "scale", COMMIT, 1.52, "one_rotates")["mean"], sft),
    Source("no more open: at ", CODE, lambda _: hk().BEAT_FRAMES, seconds_of, False),
    Source("his nearest defender is ", "man_left_clearance.csv",
           lambda d: clearance(d, "level")["diff"], sft, False),
    Source("farther than in the reference (CI ", "man_left_clearance.csv",
           lambda d: ci_of_diff(clearance(d, "level")), span, False),
    Source("he started closer and gains ", "man_left_clearance.csv",
           lambda d: clearance(d, "gain")["diff"], sft, False),
    Source("+0.82 ft more (CI ", "man_left_clearance.csv",
           lambda d: ci_of_diff(clearance(d, "gain")), span, False),
    Source("the helper himself in ", KINDS,
           lambda d: near(d, "paired_diff", COMMIT, 1.52)["nearest_helper"], pct0, False),
    Source("56 % (", KINDS,
           lambda d: near(d, "paired_diff", "near_committed_ref", 1.52)["nearest_helper"], pct0,
           False),
    Source("which starts within ", CODE, lambda _: hk().BEAT_FRAMES, seconds_of, False),
    Source("within 1.5 s in only ", "near_pass.csv",
           lambda d: (pass_count(d, "pass_in_window"), pass_count(d, "drives")),
           lambda v: f"{v[0]} of {v[1]}"),
    Source("nearest defender stands ", EFFECT, lambda d: f"{effect(d, 'open')['committed']:.2f}",
           plain, False),
    Source("3.91 against ", EFFECT, lambda d: f"{effect(d, 'open')['ref']:.2f} ft", plain, False),
    Source("3.65 ft (", EFFECT, lambda d: f"{effect(d, 'open')['diff']:+.2f}", plain, False),
    Source("+0.26, CI ", EFFECT, lambda d: ci_of(effect(d, "open")), span, False),
    Source("+0.79; ", EFFECT,
           lambda d: (int(effect(d, "open")["n_committed"]), int(effect(d, "open")["n_ref"])),
           lambda v: f"{v[0]} and {v[1]} shots", False),
    Source("nearest defender, ", DRIVES,
           lambda d: float(one(d, drive_id=FIGURE_2_DRIVE)["open"]), ft1, False),
    # How solid: drives resampled, games counted, depth, and the why's robustness
    # (near_sensitivity.csv, near_robustness.csv).
    Source("Resampling drives gives the ", EFFECT, same_readings, plain, False),
    Source("passes go the expected way in ", DRIVES, lambda d: games_expected(d, "passes", 1),
           lambda v: f"{v[0]} of {v[1]}", False),
    Source("of 10, seconds in ", DRIVES, lambda d: games_expected(d, "secs", 1)[0], plain, False),
    Source("the shot clock in ", DRIVES, lambda d: games_expected(d, "clock", -1)[0], plain,
           False),
    Source("the three up in all ", EFFECT, depth_holds, plain, False),
    Source("over the same ", CODE, lambda _: hk().BEAT_FRAMES, seconds_of, False),
    Source("the handler gets ", DRIVES,
           lambda d: d.loc[d["group"] == "committed", "progress"].mean(), ft1, False),
    Source("closer to the hoop, against ", DRIVES,
           lambda d: f"{d.loc[d['group'] == 'ref', 'progress'].mean():.1f}", plain, False),
    Source("holds 0 in all ", "near_sensitivity.csv",
           lambda d: len(d) if ((d["ci_low"] < 0) & (d["ci_high"] > 0)).all() else -1, plain),
    Source("(CI tops ", "near_sensitivity.csv", lambda d: (d["ci_high"].min(), d["ci_high"].max()),
           span, False),
    Source(", each game left ", "near_robustness.csv", loo_holds, plain, False),
    Source("games resampled (CI ", "near_robustness.csv",
           lambda d: ci_of(robust(d, "game_cluster").iloc[0]), span, False),
    # Limits: long help, the HMM cross-check of the provider's matchups, the mirror.
    Source("jumps into the drive's path): ", KINDS,
           lambda d: (count(d, "flag", "long"), count(d, "drives", "resolved")),
           lambda v: f"{v[0]} of {v[1]}", False),
    Source("agrees in ", "hmm_matchups_summary.csv",
           lambda d: hmm_agreement(d, "hmm"), pct0),
    Source("the nearest attacker alone: ", "hmm_matchups_summary.csv",
           lambda d: float(one(d, section="agreement", config="baseline", group="committed",
                               series="closest_attacker")["value"]), pct0, False),
    Source("direction agrees on ", "help_table.csv",
           lambda d: direction_agreement(d, "left"), pct0, False),
    Source("% (left) and ", "help_table.csv",
           lambda d: direction_agreement(d, "right"), pct0, False),
)

BOLD = re.compile(r"\*\*(.+?)\*\*")


def prose(text: str) -> str:
    """The text the word count sees: no code blocks, HTML comments or link/image URLs."""
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    return re.sub(r"\]\([^)]*\)", "]", text)


def body(text: str) -> str:
    """The README without fenced code blocks, where bold spans are looked for."""
    return re.sub(r"```.*?```", " ", text, flags=re.S)


def check_words(text: str) -> tuple[bool, str]:
    n = len(prose(text).split())
    return n <= MAX_WORDS, f"{n} words, limit {MAX_WORDS}"


def rendered_words(text: str) -> int:
    """Prose words plus the tokens of every fenced code block, fences and language tags out."""
    code = sum(len(re.sub(r"^```\w*|```$", "", b).split())
               for b in re.findall(r"```.*?```", text, flags=re.S))
    return len(prose(text).split()) + code


def check_rendered(text: str) -> tuple[bool, str]:
    n = rendered_words(text)
    return n <= MAX_WORDS, f"{n} words with code, limit {MAX_WORDS}"


def check_images(text: str, root: Path) -> tuple[bool, str]:
    paths = re.findall(r"!\[[^\]]*\]\(([^)]*)\)", body(text))
    ok = tuple(paths) == FIGURES and all((root / p).is_file() for p in paths)
    return ok, f"{len(paths)} images: {', '.join(paths) or 'none'}"


def check_bold(text: str, reports: Path) -> list[tuple[bool, str, str]]:
    """One row per source, then one per bold span no source claimed."""
    text = body(text)
    rows: list[tuple[bool, str, str]] = []
    claimed: set[int] = set()
    for src in SOURCES:
        want = src.fmt(src.select(None if src.csv == CODE else csv(src.csv, reports)))
        if not src.bold:
            n = len(re.findall(re.escape(src.anchor + want) + r"(?!\d|[.,]\d)", text))
            rows.append((n == 1, f"plain after {src.anchor!r} <- {src.csv}",
                         f"{n} places print {want!r} here, need 1"))
            continue
        hits = list(re.finditer(re.escape(src.anchor) + r"\*\*(.+?)\*\*", text))
        label = f"bold after {src.anchor!r} <- {src.csv}"
        if len(hits) != 1:
            rows.append((False, label, f"{len(hits)} bold spans follow this anchor, need 1"))
            continue
        printed = hits[0].group(1)
        claimed.add(hits[0].start(1))
        rows.append((printed == want, label, f"README {printed!r}, CSV {want!r}"))
    for m in BOLD.finditer(text):
        if m.start(1) not in claimed:
            rows.append((False, f"bold {m.group(1)!r}", "no source maps it"))
    return rows


def run(readme: Path, root: Path = ROOT) -> list[tuple[bool, str, str]]:
    text = readme.read_text(encoding="utf-8")
    words_ok, words_detail = check_words(text)
    images_ok, images_detail = check_images(text, root)
    rend_ok, rend_detail = check_rendered(text)
    rows = [(words_ok, "words", words_detail), (rend_ok, "rendered", rend_detail),
            (images_ok, "images", images_detail)]
    rows.extend(check_bold(text, root / "reports"))
    return rows


def main(argv: list[str]) -> int:
    readme = Path(argv[1]) if len(argv) > 1 else ROOT / "README.md"
    rows = run(readme)
    for ok, name, detail in rows:
        print(f"{'PASS' if ok else 'FAIL'}  {name}  [{detail}]")
    n_fail = sum(not r[0] for r in rows)
    print(f"{len(rows) - n_fail} passed, {n_fail} failed")
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
