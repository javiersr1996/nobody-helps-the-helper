"""Tests for scripts/check_readme.py (C2): the real README passes, and a README with one bold
number changed fails, because a check that cannot fail has checked nothing (lesson 4)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from check_readme import MAX_WORDS, rendered_words, run  # noqa: E402

README = ROOT / "README.md"


def test_real_readme_passes() -> None:
    rows = run(README)
    assert [name for ok, name, _ in rows if not ok] == []


def test_changed_bold_number_fails(tmp_path: Path) -> None:
    text = README.read_text(encoding="utf-8")
    assert "took his man in **8 of 13**" in text  # the replication's headline count
    copy = tmp_path / "README.md"
    copy.write_text(text.replace("took his man in **8 of 13**", "took his man in **9 of 13**"),
                    encoding="utf-8")
    failed = [(name, detail) for ok, name, detail in run(copy) if not ok]
    assert len(failed) == 1
    assert "took his man in " in failed[0][0]
    assert "9 of 13" in failed[0][1] and "8 of 13" in failed[0][1]


def test_changed_plain_number_fails(tmp_path: Path) -> None:
    text = README.read_text(encoding="utf-8")
    assert "exact test p 0.042" in text  # the primary test, in plain text
    copy = tmp_path / "README.md"
    copy.write_text(text.replace("exact test p 0.042", "exact test p 0.041"), encoding="utf-8")
    failed = [name for ok, name, _ in run(copy) if not ok]
    assert failed == ["plain after 'Fisher exact test p ' <- label_round4_scores.csv"]


def test_a_longer_number_behind_the_anchor_fails(tmp_path: Path) -> None:
    text = README.read_text(encoding="utf-8")
    old = "helps\" matched me on 17 ("
    assert old in text
    copy = tmp_path / "README.md"
    copy.write_text(text.replace(old, "helps\" matched me on 170 ("), encoding="utf-8")
    failed = [name for ok, name, _ in run(copy) if not ok]
    assert failed == ["plain after '\"nobody ever helps\" matched me on ' "
                      "<- label_round2_scores.csv"]


def test_code_tokens_count_toward_the_rendered_limit(tmp_path: Path) -> None:
    text = README.read_text(encoding="utf-8")
    over = MAX_WORDS - rendered_words(text) + 1  # one code token past the limit
    copy = tmp_path / "README.md"
    copy.write_text(text + "\n```bash\n" + "word " * over + "\n```\n", encoding="utf-8")
    failed = [name for ok, name, _ in run(copy) if not ok]
    assert failed == ["rendered"]


def test_a_bold_heading_is_left_alone_and_a_bold_number_is_not(tmp_path: Path) -> None:
    text = README.read_text(encoding="utf-8")
    copy = tmp_path / "README.md"
    copy.write_text(text.replace("**What I found.**", "**What I found.** In **7 of 9**."),
                    encoding="utf-8")
    failed = [name for ok, name, _ in run(copy) if not ok and name.startswith("bold")]
    assert failed == ["bold '7 of 9'"]  # the four planted words may also pass the word limit
