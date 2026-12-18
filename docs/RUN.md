# Run it

## The entry's claim: who helps the helper?

### Reproduce it in one command (no dataset, no network, seconds)

```bash
uv sync --extra dev
uv run python scripts/reproduce.py
```

It rescores rounds 3 and 4 from the coach's committed labels, compares every row with
`reports/label_round3_scores.csv` and `reports/label_round4_scores.csv`, prints the claim and
checks every number in the README against its CSV. It writes nothing and exits non-zero if
anything differs. `uv run pytest -q` runs the tests.

### Label your own team's drives (three commands)

```bash
uv run python scripts/label_kit.py sample --out my_labels --n 40 --seed 1   # needs the dataset
python -m http.server -d my_labels     # open http://localhost:8000, label, download label_coach.json into my_labels/
uv run python scripts/label_kit.py score --out my_labels
```

`sample` reads tracking and events in the layout of SkillCorner's opendata-basketball
(`--root`, default `data/raw/opendata-basketball`; fetch the open games with
`uv run python scripts/fetch_data.py`, about 730 MB, needs git-lfs). The page
(`scripts/label_kit_page.html`) shows positions only, keeps the labels in the browser and
exports them as a file. `score` prints the rows of round 4's score for your labels:
the second-help share after the last man's help against after a short help, whether the helper
goes back, and the position-only measures. To try the page without the dataset, the published
site serves it on round 4's 60 drives at `/label/`.

### Rounds 3 and 4, step by step

`sample` needs the dataset (the clips and the tracking measure); `score` and the figures read
only committed files. Each round's sample and tests were fixed in git before its first label.

```bash
uv run python scripts/label_round3.py sample    # the 38 drives, their clips and the rotation key
uv run python scripts/label_round3.py score     # round 3, from reports/label_coach3.json
uv run python scripts/label_round4.py sample    # 60 drives the coach had never seen
uv run python scripts/label_round4.py score     # round 4, from reports/label_coach4.json
uv run --extra figures python scripts/second_help_figures.py   # the README's two figures
uv run python scripts/second_help_page.py       # the public viewer, reports/who_helps_the_helper.html
uv run python scripts/notes_page.py             # its two subpages: the coach's notes and this guide
uv run python scripts/check_readme.py
```

### Round 5: the drives the provider does not name

The provider's `drives` table is where every round's sample comes from. `count` lists every touch
that looks like a drive by three numbers (starts within 35 ft of the hoop, gains 10 ft, ends
within 12 ft) and says whether the provider names a drive on it; `sample` draws 20 it does not
name and 10 it does, cut by one rule and shuffled; `score` reads the coach's answer.

```bash
uv run python scripts/label_round5.py count     # reports/drive_like_touches.csv (needs the dataset)
uv run python scripts/label_round5.py sample    # 30 clips, with the provider's events on them
uv run python scripts/label_round5.py score     # from reports/label_coach5.json
```

### A model of the labels, for the drives never seen

It fits the coach's first-help labels (140 drives, a random sample of the 618) and reads the
other 478: who helps, short or last man's, and whether somebody helps the helper. Its features,
the two models and every score were fixed in git before `score` ran once; each game is read
with the labels of the other nine.

```bash
uv run python scripts/help_model.py features   # the position features of the 618 drives (needs the dataset)
uv run python scripts/help_model.py score      # reports/help_model_scores.csv and help_model_predictions.csv (needs the dataset)
uv run python scripts/label_round7.py score    # the blind second look at 90 of the 140, from reports/label_coach7.json
uv run python scripts/label_round7.py refit    # the model without the drives he changed (needs the dataset)
uv run python scripts/untracked.py             # drives where the driver or a defender is mostly extrapolated (needs the dataset)
```

Without the dataset, `reproduce.py` checks these numbers against the committed CSVs; it does not
refit the model.

## Earlier work (not the entry's claim)

Kept so that the record can be rerun: the measures on the old rule-based helper (October and
November 2026) and the first-helper rule that the coach's labels did not confirm (rounds 1
and 2). The builds below stamp the old page with the current git HEAD, so after a
run tracked files show as modified; that is expected.

### From the committed CSVs (no dataset needed)

```bash
uv sync --extra dev
uv run pytest -q
uv run --extra figures python scripts/help_figures.py
uv run python scripts/wind_html.py
uv run python scripts/check_readme.py
```

### Full pipeline (needs the dataset)

```bash
uv run python scripts/fetch_data.py          # ~730 MB, needs git-lfs
uv run python scripts/build_frame_cache.py
uv run python scripts/help_wind.py
uv run python scripts/second_help.py
uv run python scripts/help_kinds.py
uv run python scripts/near_robustness.py
uv run python scripts/matchup_check.py
uv run python scripts/wind_scenes.py
uv run python scripts/shot_quality_calibration.py
uv run python scripts/near_help_effect.py
uv run --extra figures python scripts/help_scenes.py   # the page's two drives (hook, contrast)
uv run --extra figures python scripts/help_figures.py --new   # the README's two figures
```

### The first-helper rule against the coach's labels, rounds 1 and 2 (needs the dataset)

The rule is `scbasket.helper` (`coach_helper_table`). The labels, the samples and the keys are
committed under `reports/`, so every score below is recomputed, not re-labelled.

```bash
uv run python scripts/label_agreement.py        # the rules it replaced, on the 40 round-1 labels
uv run python scripts/coach_helper.py dev       # the grid and the frozen cell: 16 of 20
uv run python scripts/coach_helper.py held_out  # the frozen cell, held out: 13 of 20 (always-none 11)
uv run python scripts/coach_helper.py all       # the 618 drives: helper 364 (on time 194, late 170)
uv run python scripts/label_round2.py sample    # round 2: the same 40 new drives and 10 repeats
uv run python scripts/label_round2.py score     # once reports/label_coach2.json exists
```

### The old video (no dataset; Playwright's Chromium, ffmpeg and a GPU)

```bash
uv run --extra page playwright install chromium
uv run --extra page --extra figures python scripts/wind_video.py           # reports/video/, 4-6 min
uv run --extra page --extra figures python scripts/wind_video.py --check   # reads the cut back
```

## How this was made

Code written with an AI coding assistant; the expectation, the labels and every basketball call are mine. History tidied on 18 December 2026: working notes left out and commit messages trimmed; dates and the contents of every other file unchanged.
