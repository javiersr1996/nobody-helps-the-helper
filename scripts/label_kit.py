"""Ask "who helps the helper?" of your own games: draw drives, label them, score them.

Usage:
  uv run python scripts/label_kit.py sample --out DIR [--n 40] [--seed 1] [--root D] [--cache D]
  python -m http.server -d DIR          # open http://localhost:8000 and label; download the file
  uv run python scripts/label_kit.py score --out DIR [--labels FILE]

`sample` needs tracking and events in the layout of SkillCorner's opendata-basketball (--root).
It draws N drives uniformly among every drive `label_round4.py` would consider (the same
universe, clip and key; `--exclude-seen` leaves out the drives this repo's coach had already
seen, which only matters on the open dataset) and writes into DIR:
  index.html              scripts/label_kit_page.html, the labelling page (English, no server)
  label_sample.json       what the page shows: positions only, nothing any rule measured
  label_sample_key.json   which drive each id is, the handler, his defender and the matchups
`score` reads DIR/label_coach.json (the page's download; --labels for another path), prints
`label_round4.scores`' rows and writes them to DIR/label_scores.csv. Nothing is fixed before
your labels here, so no row says "replicates": the first line is the second-help share after
the last man's help against after a short help, with its one-sided Fisher p.
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
from pathlib import Path

from label_round3 import clip_end, print_rows
from label_round4 import DATA, ROOT, draw, scores, seen_drives
from label_sample import META, page_drive

from scbasket.frames import N_SIDE, get_or_build
from scbasket.help_kinds import drive_kinds
from scbasket.io import Dataset
from scbasket.wind import _row_of, help_table

PAGE = ROOT / "scripts" / "label_kit_page.html"
READINGS = {"REPLICATES": "second help after last vs short, one-sided Fisher p",
            "does not": "second help after last vs short, one-sided Fisher p",
            "secondary, fixed before the labels": "one-sided"}


def build(ds: Dataset, cache: Path, n: int, seed: int, exclude_seen: bool) -> tuple[dict, dict]:
    """The page file and its key: `label_round4.build` with the draw's size, seed and
    exclusions as arguments (that function fixes them to round 4's)."""
    universe, context = [], {}
    for g in ds.game_ids:
        frames = get_or_build(ds, g, cache)
        ev = ds.events(g)
        kinds = drive_kinds(frames, ev["drives"], help_table(frames, ev["drives"]))
        context[g] = (frames, ev)
        universe += [(g, k) for k in kinds.itertuples(index=False)]
    seen = seen_drives() if exclude_seen else set()
    order = draw([k.drive_id for _, k in universe], seen, seed, n)
    page = {"meta": {**META, "n_drives": len(order)}, "drives": []}
    key = {"seed": seed, "n_universe": len(universe), "n_seen": len(seen), "drives": []}
    for i, pos in enumerate(order, start=1):
        g, k = universe[pos]
        frames, ev = context[g]
        d = ev["drives"].set_index("id").loc[k.drive_id]
        d.name = k.drive_id
        pid = f"D{i:0{max(2, len(str(n)))}d}"
        drive, start_i = page_drive(frames, ev, d, int(k.handler_slot), pid,
                                    end_offset=clip_end(ev, d))
        page["drives"].append(drive)
        m0 = frames.matchup[_row_of(frames.frame_idx, int(d.startFrame))]
        key["drives"].append({
            "id": pid, "drive_id": k.drive_id, "game": int(g), "universe_position": pos,
            "start_frame": int(k.start_frame), "handler_index": int(k.handler_slot),
            "handler_def_index": N_SIDE + int(k.handler_def_slot),
            "drive_start_index": start_i,
            "matchup_start": [N_SIDE + int(s) if 0 <= int(s) < N_SIDE else None for s in m0]})
    return page, key


def run_sample(ds: Dataset, cache: Path, out: Path, n: int, seed: int,
               exclude_seen: bool = False) -> None:
    page, key = build(ds, cache, n, seed, exclude_seen)
    out.mkdir(parents=True, exist_ok=True)
    (out / "label_sample.json").write_text(json.dumps(page, separators=(",", ":")),
                                           encoding="utf-8")
    (out / "label_sample_key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
    shutil.copyfile(PAGE, out / "index.html")
    print(f"{n} drives of {key['n_universe']} from {len({d['game'] for d in key['drives']})} "
          f"games (seed {seed}) in {out}\nlabel them: python -m http.server -d \"{out}\" , "
          f"then open http://localhost:8000")


def kit_scores(key: dict, labels: dict, page: dict) -> list[dict]:
    """`label_round4.scores` with a first run's wording in the reading column."""
    missing = sorted({d["id"] for d in key["drives"]} - set(labels))
    if missing:
        raise SystemExit(f"no complete label for {', '.join(missing)}: finish them on the page")
    return [{**r, "reading": "reported" if r["reading"].startswith("after the score")
             else READINGS.get(r["reading"], r["reading"])} for r in scores(key, labels, page)]


def run_score(out: Path, labels_file: Path | None = None) -> list[dict]:
    key = json.loads((out / "label_sample_key.json").read_text(encoding="utf-8"))
    page = json.loads((out / "label_sample.json").read_text(encoding="utf-8"))
    labels = json.loads((labels_file or out / "label_coach.json").read_text(encoding="utf-8"))
    res = kit_scores(key, labels["labels"], page)
    print_rows(res)
    with (out / "label_scores.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(res[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(res)
    return res


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("mode", choices=("sample", "score"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--root", type=Path, default=DATA)
    parser.add_argument("--cache", type=Path, default=ROOT / "data" / "interim")
    parser.add_argument("--n", type=int, default=40)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--exclude-seen", action="store_true")
    parser.add_argument("--labels", type=Path)
    args = parser.parse_args()
    if args.mode == "sample":
        run_sample(Dataset(args.root), args.cache, args.out, args.n, args.seed, args.exclude_seen)
    else:
        run_score(args.out, args.labels)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
