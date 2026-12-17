"""C2: guard the root README.md of the entry, "Who helps the helper?" (rounds 3 and 4, 2026-12-16).

Usage: uv run python scripts/check_readme.py [README.md]

Checks, one line each, exit 0 if all pass and 1 otherwise:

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
           no entry. A bold number with no source is a failure, not a skip; a bold span
           with no digit in it is a run-in heading and is left alone.
  plain    an entry with `bold=False` is a number in plain text: anchor and printed value
           must stand together exactly once. An entry whose CSV is `CODE` reads the committed
           labels and keys, or a constant of a script, instead of a CSV.

The README of 2026-11-02 ("What does a help take away?") is kept in docs/archive/ for the page
of that day, which `wind_html.py` still checks against it.
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
sys.path.insert(0, str(Path(__file__).resolve().parent))
from help_context import screens_around  # noqa: E402
from label_round3 import AFTER_PASS, ALPHA, CAP, FPS, POST  # noqa: E402
from label_round4 import N_DRIVES, READING  # noqa: E402
from label_round6 import pooled_inside  # noqa: E402
from label_sample import PRE_FRAMES  # noqa: E402
from second_help_page import merge  # noqa: E402
from second_look import looked_again  # noqa: E402

MAX_WORDS = 1000
FIGURES = (
    "reports/figures/second_help_bars.png",
    "reports/figures/second_help_one_drive.png",
)


def plain(x: object) -> str:
    return str(x)


def csv(name: str, reports: Path = REPORTS) -> pd.DataFrame:
    return pd.read_csv(reports / name)


@dataclass(frozen=True)
class Source:
    """One number: the text before it, where it comes from and how it is printed."""

    anchor: str
    csv: str
    select: Callable[[pd.DataFrame], object]
    fmt: Callable[[object], str]
    bold: bool = True  # False: plain text, still matched and checked


def round5_list() -> dict:
    """Round 5's count of drive-like touches (scripts/label_round5.py count)."""
    return json.loads((REPORTS / "drive_like_touches.json").read_text(encoding="utf-8"))


CODE = "code"  # not a CSV: the selector reads committed JSON or a constant and ignores its argument
R4 = "label_round4_scores.csv"
R3 = "label_round3_scores.csv"
R2 = "label_round2_scores.csv"
LOOK = "second_look.csv"  # the contrast with the coach's second look: after the scores
CONTEXT = "help_context.csv"  # the provider's events around each labelled drive: descriptive
ALL618 = "coach_helper.csv"
MODEL = "help_model_scores.csv"  # the model of his labels, leaving each game out
LOOK7 = "label_round7_scores.csv"  # his blind second look at 90 of the 140
UNTRACKED = "untracked.csv"  # the share of each drive a man is extrapolated on
WORDS = {1: "one", 2: "twice", 3: "three", 4: "Four", 10: "ten"}


def row(df: pd.DataFrame, **where: object) -> pd.Series:
    rows = df
    for col, val in where.items():
        rows = rows[rows[col] == val]
    assert len(rows) == 1, where
    return rows.iloc[0]


def r(df: pd.DataFrame, test: str, sample: str = "with_doubtful") -> pd.Series:
    return row(df, test=test, sample=sample)


def of(k: object, n: object) -> str:
    return f"{int(k)} of {int(n)}"


def pair(test: str, sample: str = "with_doubtful") -> Callable[[pd.DataFrame], pd.Series]:
    return lambda d: r(d, test, sample)


def versus(x: pd.Series) -> str:
    return f"{of(x['k1'], x['n1'])} against {of(x['k2'], x['n2'])}"


def json_of(name: str) -> dict:
    return json.loads((REPORTS / name).read_text(encoding="utf-8"))


def rounds(test3: str, test4: str | None = None) -> tuple[pd.Series, pd.Series]:
    """The same row of round 3's and round 4's scores (round 3 prefixes some with after_score_)."""
    return r(csv(R3), test3), r(csv(R4), test4 or test3)


def after_last() -> dict[str, int]:
    """Last-man helps of both rounds: how many, with a second help, by whom."""
    prim = rounds("second_after_last_vs_corta")
    beaten = rounds("after_score_beaten_defender")
    third = rounds("after_score_third_defender", "third_defender")
    return {"n": sum(int(x["n1"]) for x in prim), "second": sum(int(x["k1"]) for x in prim),
            "beaten": sum(int(x["k1"]) for x in beaten),
            "third": sum(int(x["k1"]) for x in third)}


def first_help_drives() -> int:
    """Drives labelled for the first help: round 1, round 2's new ones and round 4."""
    key2 = json_of("label_sample2_key.json")["drives"]
    return (len(json_of("label_coach.json")["labels"]) + sum(not d["repeat_of"] for d in key2)
            + len(json_of("label_sample4_key.json")["drives"]))


def round3_drives() -> int:
    return len(json_of("label_sample3_key.json")["drives"])


def round4_helps(d: pd.DataFrame) -> int:
    x = row(d, test="drives_with_a_helper")
    return int(x["k1"]) - int(x["k2"])


def doubtful_dropped(d: pd.DataFrame) -> int:
    a, b = r(d, "second_after_last_vs_corta"), r(d, "second_after_last_vs_corta",
                                                 "without_doubtful")
    return int(a["n1"]) + int(a["n2"]) - int(b["n1"]) - int(b["n2"])



def fixed_before(d: pd.DataFrame) -> pd.DataFrame:
    return d[d["reading"] == READING]


def unseen(d: pd.DataFrame, what: str) -> tuple[str, str]:
    """("478", "246 (207 to 285)"): the drives never labelled and what the sample says of them."""
    said = row(d, test=f"unseen_{what}")["reading"]
    return said.split("of the ")[1].split(" unseen")[0], said.split("sample ")[1].split(";")[0]


def second_look7(d: pd.DataFrame, sample: str) -> pd.Series:
    return row(d, test="against_second_look_exact", sample=sample)


def in_100(x: pd.Series) -> str:
    return str(round(100 * float(x["weighted_share"])))


def untracked(d: pd.DataFrame) -> dict[str, int]:
    either = (d["driver"] > 0.5) | (d["worst_defender"] > 0.5)
    return {"drives": len(d), "either": int(either.sum())}


def secs(frames: int, digits: int = 1) -> str:
    return f"{frames / FPS:.{digits}f} s"


SOURCES: tuple[Source, ...] = (
    # The opening: the data, the expectation's test in both rounds, who helps, the exceptions.
    Source("Watch the ", CODE, lambda _: round3_drives() + round4_helps(csv(R4)),
           lambda n: f"{n} drives", False),
    Source("open tracking of ", ALL618, lambda d: int(d["game"].nunique()),
           lambda n: WORDS[int(n)], False),
    Source("did it again on ", CODE, lambda _: N_DRIVES, lambda n: f"{n} drives", False),
    Source("took his man in ", R4, pair("second_after_last_vs_corta"),
           lambda x: of(x["k1"], x["n1"])),
    Source("after a short help, in ", R4, pair("second_after_last_vs_corta"),
           lambda x: of(x["k2"], x["n2"])),
    Source("already seen it was ", R3, pair("second_after_last_vs_corta"),
           lambda x: of(x["k1"], x["n1"])),
    Source("** against ", R3, pair("second_after_last_vs_corta"),
           lambda x: of(x["k2"], x["n2"])),
    Source("Fisher exact test p ", R4, pair("second_after_last_vs_corta"),
           lambda x: f"{float(x['p']):.3f}", False),
    Source("fixed before the labels; ", R4,
           pair("second_after_last_vs_corta", "without_doubtful"),
           lambda x: f"{float(x['p']):.3f}", False),
    Source("0.054 without the ", R4, doubtful_dropped, lambda n: WORDS[n], False),
    Source("went back to his man in ", R4, pair("back_after_corta_vs_last"),
           lambda x: of(x["k1"], x["n1"]), False),
    Source("after the last man's, in ", R4, pair("back_after_corta_vs_last"),
           lambda x: of(x["k2"], x["n2"]), False),
    Source("takes the ball: ", CODE, lambda _: after_last(),
           lambda v: f"{v['beaten']} of the {v['second']}", False),
    Source("rotated in the other ", CODE, lambda _: after_last()["third"], plain, False),
    Source("are the exceptions: ", CODE, lambda _: after_last(),
           lambda v: f"{v['n'] - v['second']} times in {v['n']}", False),
    Source("nobody labelled?** My ", MODEL, lambda d: int(row(d, test="unseen_help")["n"]),
           lambda n: f"{n} first-help drives were a random draw", False),
    Source("so the other ", MODEL, lambda d: unseen(d, "help"),
           lambda v: f"{v[0]} hold a help on about {v[1]}", False),
    Source("a second help on about ", MODEL, lambda d: unseen(d, "second")[1], plain, False),
    # Why a coach's eye: the first-help rule against the labels.
    Source("matched me on ", R2, lambda d: row(d, sample="with_doubtful"),
           lambda x: f"{int(x['exact'])} of {int(x['n'])} fresh drives", False),
    Source("\"nobody ever helps\" matched me on ", R2,
           lambda d: int(row(d, sample="with_doubtful")["always_none"]), plain, False),
    Source("(sign test p ", R2, lambda d: float(row(d, sample="with_doubtful")["p"]),
           lambda p: f"{p:.3f}", False),
    Source("leaving each game out, matched me on ", MODEL, lambda d: row(d, test="exact_model"),
           lambda x: f"{int(x['k'])} of {int(x['n'])} drives", False),
    Source("drives against ", MODEL, lambda d: int(row(d, test="exact_always_none")["k"]),
           lambda k: f"{k} for", False),
    Source("\"nobody ever helps\" (p ", MODEL, lambda d: float(row(d, test="exact_model")["p"]),
           lambda v: f"{v:.3f}", False),
    Source("I labelled ", LOOK7, lambda d: second_look7(d, "first"),
           lambda x: f"{int(x['n'])} of them again", False),
    Source("repeated myself on ", LOOK7, lambda d: second_look7(d, "first"),
           lambda x: f"{in_100(x)} in 100", False),
    Source("that second look on ", LOOK7, lambda d: second_look7(d, "model"),
           in_100, False),
    Source("and \"nobody helps\" on ", LOOK7, lambda d: second_look7(d, "none"), in_100, False),
    Source("handoff surrounds ", CONTEXT, screens_around,
           lambda v: f"{v[0]} of my {v[1]} first-help drives", False),
    Source("man-to-man, and in ", UNTRACKED, untracked,
           lambda c: f"{c['either']} of the {c['drives']} drives", False),
    # How it was labelled.
    Source("A clip runs from ", CODE, lambda _: PRE_FRAMES, secs, False),
    Source("the first shot or ", CODE, lambda _: AFTER_PASS, secs, False),
    Source("after the first pass, plus ", CODE, lambda _: POST, secs, False),
    Source("plus 0.4 s, ", CODE, lambda _: CAP, lambda f: f"{secs(f, 0)} at most", False),
    Source("(`aaa65d1`): the ", CODE, lambda _: round3_drives(), lambda n: f"{n} drives", False),
    Source("only from halfway: its count, ", R3, pair("back_after_corta_vs_last"),
           lambda x: of(x["k1"], x["n1"]), False),
    Source("(`2e6de65`): ", CODE, lambda _: N_DRIVES, lambda n: f"{n} drives", False),
    Source("I named a helper on ", R4, lambda d: int(row(d, test="drives_with_a_helper")["k1"]),
           plain, False),
    Source("; the ", R4, lambda d: int(row(d, test="drives_with_a_helper")["k2"]),
           lambda n: f"{n} where he was", False),
    # Does tracking see it?
    Source("see it?\n\n", R4, lambda d: len(fixed_before(d)),
           lambda n: f"{WORDS[n]} measures", False),
    Source("round 4's labels; ", R4, lambda d: int((fixed_before(d)["p"] < ALPHA).sum()),
           lambda n: f"{WORDS[n]} passed", False),
    Source("from the rest: AUC ", R4, pair("cover_gap_auc"), lambda x: f"{float(x['k1']):.2f}"),
    Source("(permutation ", R4, pair("cover_gap_auc"),
           lambda x: "p < 0.001" if float(x["p"]) < 0.001 else f"p {float(x['p']):.3f}", False),
    Source("p < 0.001; ", R3, pair("after_score_cover_gap_auc"),
           lambda x: f"{float(x['k1']):.2f} in round 3", False),
    Source("a second help followed in ", R4, pair("position_type"),
           lambda x: f"{of(x['k1'], x['n1'])} drives; otherwise in {of(x['k2'], x['n2'])}",
           False),
    Source("5 of 19 (p ", R4, pair("position_type"), lambda x: f"{float(x['p']):.3f}", False),
    Source("did not pass: ", R4, pair("back_by_position"),
           lambda x: f"{versus(x)}, p {float(x['p']):.3f}", False),
    Source("reproduce the contrast (", R4, pair("after_score_position_only"), versus, False),
    # Round 5: the touches that look like a drive and that the provider names no drive on.
    Source("**For SkillCorner:** ", CODE, lambda _: round5_list(),
           lambda c: f"{c['not_a_drive']} of {c['candidates']} drive-like touches", False),
    Source("no drive in its table; ", CODE, lambda _: pooled_inside(),
           lambda kn: f"{kn[0]} of {kn[1]} fit my definition", False),
    # Limits.
    Source("Small samples: ", R4, round4_helps,
           lambda n: f"{n} helps in round 4, {round3_drives()} in round 3", False),
    Source("survive dropping ", R4, doubtful_dropped, lambda n: WORDS[n], False),
    Source("alone rotated in ", R4, pair("third_defender"),
           lambda x: f"{of(x['k1'], x['n1'])} last-man helps and {of(x['k2'], x['n2'])} short",
           False),
    Source("and a second look at ", CODE, lambda _: looked_again(merge()),
           lambda v: f"{v[0]} of the {v[1]} drives", False),
    Source("every help counted, round 4 reads ", LOOK,
           lambda d: row(d, round=4, reading="every_help"), versus, False),
    # Open source.
    Source("detectors:** ", CODE, lambda _: first_help_drives(), lambda n: f"{n} drives", False),
    Source("first-help label and ", CODE, lambda _: round3_drives() + round4_helps(csv(R4)),
           lambda n: f"{n} with the second help", False),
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
        if m.start(1) not in claimed and re.search(r"\d", m.group(1)):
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
