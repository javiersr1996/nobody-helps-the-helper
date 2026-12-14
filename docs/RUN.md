# Run it

Both blocks came from the README; the claim's three scripts joined the full pipeline on
2026-11-02. The build stamps the page and the docx with the current git HEAD, so after a run
three tracked files show as modified; that is expected.

### From the committed CSVs (no dataset needed)

```bash
uv sync --extra dev
uv run pytest -q
uv run --extra figures python scripts/help_figures.py
uv run python scripts/wind_html.py
npm install -g docx
NODE_PATH="$(npm root -g)" node docs/memoria/build_memoria.js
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

### The helper measure against the coach's labels (needs the dataset)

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

### The second help, round 3: the README's claim since 2026-12-14

`sample` needs the dataset (the clips and the tracking measure); `score` and the figures read
only committed files.

```bash
uv run python scripts/label_round3.py sample    # the 38 drives, their clips and the rotation key
uv run python scripts/label_round3.py score     # the claim, from reports/label_coach3.json
uv run --extra figures python scripts/second_help_figures.py   # the README's two figures
uv run python scripts/check_readme.py
```

### The video (no dataset; Playwright's Chromium, ffmpeg and a GPU)

```bash
uv run --extra page playwright install chromium
uv run --extra page --extra figures python scripts/wind_video.py           # reports/video/, 4-6 min
uv run --extra page --extra figures python scripts/wind_video.py --check   # reads the cut back
```
