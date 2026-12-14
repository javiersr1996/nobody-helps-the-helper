"""C2: guard the root README.md of the entry, "Who helps the helper?" (since 2026-12-14).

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
           no entry. A bold number with no source is a failure, not a skip.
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
from label_round3 import AFTER_PASS, FPS  # noqa: E402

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


CODE = "code"  # not a CSV: the selector reads committed JSON or a constant and ignores its argument
R3 = "label_round3_scores.csv"
R2 = "label_round2_scores.csv"
AGREE = "label_agreement.csv"
DEV = "coach_helper_dev_scores.csv"
HELD = "coach_helper_held_out_scores.csv"
ALL618 = "coach_helper.csv"
FROZEN_CELL = "cap 5.0s, step 0 ft, closest"
WORDS = {10: "ten"}


def row(df: pd.DataFrame, **where: object) -> pd.Series:
    rows = df
    for col, val in where.items():
        rows = rows[rows[col] == val]
    assert len(rows) == 1, where
    return rows.iloc[0]


def r3(df: pd.DataFrame, test: str, sample: str = "with_doubtful") -> pd.Series:
    return row(df, test=test, sample=sample)


def of(k: object, n: object) -> str:
    return f"{int(k)} of {int(n)}"


def json_of(name: str) -> dict:
    return json.loads((REPORTS / name).read_text(encoding="utf-8"))


def frozen(df: pd.DataFrame) -> pd.Series:
    return row(df, cell=FROZEN_CELL, doubtful="with_doubtful")


def best_old_rule(df: pd.DataFrame) -> int:
    rows = df[(df["half"] == "all") & (df["doubtful"] == "with_doubtful")
              & ~df["rule"].isin(["always_none", "always_nearest"])]
    return int(rows["exact"].max())


def first_help_drives() -> int:
    """Drives labelled blind for the first help: all of round 1 and round 2's new ones."""
    key2 = json_of("label_sample2_key.json")["drives"]
    return len(json_of("label_coach.json")["labels"]) + sum(not d["repeat_of"] for d in key2)


def left_out() -> tuple[int, int]:
    """Round-1 helps he named differently when labelled twice; helps by the driver's own man."""
    labels1 = json_of("label_coach.json")["labels"]
    labels2 = json_of("label_coach2.json")["labels"]
    key1 = {d["id"]: d for d in json_of("label_sample_key.json")["drives"]}
    key2 = json_of("label_sample2_key.json")["drives"]
    changed = sum(labels1[d["repeat_of"]]["helper"] != "none"
                  and labels2[d["id"]]["helper"] != labels1[d["repeat_of"]]["helper"]
                  for d in key2 if d["repeat_of"])
    own = sum(lab["helper"] == key1[j]["handler_def_index"] for j, lab in labels1.items())
    own += sum(labels2[d["id"]]["helper"] == d["handler_def_index"]
               for d in key2 if not d["repeat_of"])
    return changed, own


def round3_drives() -> int:
    return len(json_of("label_sample3_key.json")["drives"])


def round3_games() -> int:
    return len({d["game"] for d in json_of("label_sample3_key.json")["drives"]})


SOURCES: tuple[Source, ...] = (
    # The opening: the data, the result, the rule's exceptions.
    Source("open tracking of ", ALL618, lambda d: int(d["game"].nunique()),
           lambda n: WORDS[int(n)], False),
    Source("somebody helped the helper in ", R3,
           lambda d: of(r3(d, "second_after_last_vs_corta")["k1"],
                        r3(d, "second_after_last_vs_corta")["n1"]), plain),
    Source("after a short help, in ", R3,
           lambda d: of(r3(d, "second_after_last_vs_corta")["k2"],
                        r3(d, "second_after_last_vs_corta")["n2"]), plain),
    Source("exact test, p ", R3, lambda d: float(r3(d, "second_after_last_vs_corta")["p"]),
           lambda p: f"{p:.4f}", False),
    Source("and in ", R3, lambda d: r3(d, "back_after_corta_vs_last"),
           lambda r: f"{int(r['k1'])} of those {int(r['n1'])}", False),
    Source("the second helps, ", R3, lambda d: r3(d, "second_is_handler_matchup"),
           lambda r: of(r["k1"], r["n1"]), False),
    Source("rule are the ones to watch: ", R3, lambda d: r3(d, "second_after_last_vs_corta"),
           lambda r: f"{int(r['n1']) - int(r['k1'])} times in {int(r['n1'])}", False),
    # Why my eye: the first-help rules against the labels.
    Source("that answer matches me on ", AGREE,
           lambda d: row(d, rule="always_none", half="all", doubtful="with_doubtful"),
           lambda r: of(r["exact"], r["n"]), False),
    Source("the best rule on ", AGREE, best_old_rule, plain, False),
    Source("matched me on ", DEV, frozen, lambda r: f"{int(r['exact'])} of the {int(r['n'])}",
           False),
    Source("and on ", HELD, frozen, lambda r: of(r["exact"], r["n"]), False),
    Source("it was not (", HELD, lambda d: int(frozen(d)["n_none"]), plain, False),
    Source("it matched me on ", R2, lambda d: row(d, sample="with_doubtful"),
           lambda r: f"{int(r['exact'])} of {int(r['n'])} fresh drives, against "
                     f"{int(r['always_none'])}", False),
    Source("before labelling (p ", R2, lambda d: float(row(d, sample="with_doubtful")["p"]),
           lambda p: f"{p:.3f}", False),
    Source("And on ", R2, lambda d: int(row(d, sample="repeats")["n"]),
           lambda n: f"{n} drives", False),
    Source("the same answer ", R2, lambda d: int(row(d, sample="repeats")["exact"]),
           lambda k: f"{k} times", False),
    # How it was labelled.
    Source("who helps, on ", CODE, lambda _: first_help_drives(), lambda n: f"{n} drives",
           False),
    Source("fixed in `aaa65d1`): the ", CODE, lambda _: round3_drives(),
           lambda n: f"{n} drives", False),
    Source("leaving out ", CODE, lambda _: left_out()[0], plain, False),
    Source("twice and ", CODE, lambda _: left_out()[1], plain, False),
    Source("the first shot or ", CODE, lambda _: AFTER_PASS / FPS, lambda s: f"{s:.1f} s",
           False),
    Source("labels on ", CODE, lambda _: round3_drives(), lambda n: f"{n} drives", False),
    # Does tracking see it?
    Source("only ", R3, lambda d: r3(d, "tracking_sees_second_clip_end"),
           lambda r: f"{int(r['n1'])} drives qualify, {int(r['k1'])} go the right way", False),
    Source("(sign test p ", R3, lambda d: float(r3(d, "tracking_sees_second_clip_end")["p"]),
           lambda p: f"{p:.2f}", False),
    Source("the one I named in ", R3, lambda d: r3(d, "exploratory_top_rotator_clip_end"),
           lambda r: of(r["k1"], r["n1"]), False),
    # Limits.
    Source("- ", ALL618, lambda d: (round3_drives(), round3_games(), int(d["game"].nunique())),
           lambda v: f"{v[0]} drives from {v[1]} of the {v[2]}", False),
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
