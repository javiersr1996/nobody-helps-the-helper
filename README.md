# Who helps the helper?

When a defender steps out to stop a drive, he leaves his own man. Who covers that man? Coaches call it helping the helper, and teach it. I am a basketball coach, and I labelled it blind on SkillCorner's open tracking of ten Liga ACB games, with my expectation written in git before the first label (`aaa65d1`): a short help shows and goes back, so nobody needs to help the helper; the last man's help leaves the basket, so somebody rotates. That is what I saw. After the last man's help, somebody helped the helper in **11 of 15** drives; after a short help, in **2 of 18** (one-sided Fisher exact test, p 0.0004), and in 8 of those 18 the helper went back to his man. Half the second helps, 7 of 14, came from the beaten defender, the driver's own man. The drives that break the rule are the ones to watch: 4 times in 15 the last man helps and nobody rotates. One labeller, who knew what he expected, so the next step is a second coach, blind.

A PySport x SkillCorner Analytics Cup 2.0 entry. The 38 drives with my labels, to watch: [javiersr1996.github.io/nobody-helps-the-helper](https://javiersr1996.github.io/nobody-helps-the-helper/).
<!-- VIDEO: the YouTube link goes here once it is uploaded. -->

## Why my eye and not a rule

The open data has every player's position and the provider's events (drives, picks, passes), but no help. I wrote rules to find the first helper and checked them against my blind labels. None written before the labels beats "nobody ever helps": that answer matches me on 21 of 40 drives, the best rule on 20. A rule written on my definition matched me on 16 of the 20 drives it was written on, and on 13 of 20 it was not (11 for "nobody ever helps"). Frozen again in git (`7907bfc`), it matched me on 20 of 40 fresh drives, against 17: not clearly better, by the sign test I fixed before labelling (p 0.315). And on 10 drives I labelled twice, blind, I gave the same answer 6 times. So the ground truth here is my eye, not a rule.

## How it was labelled

Three rounds, on a page that shows positions only and nothing from any rule (`scripts/label_page*.html`); every sample, key and test went into git before the labels. Rounds 1 and 2: who helps, on 80 drives. Round 3 (`scripts/label_round3.py`, fixed in `aaa65d1`): the 38 drives where I had named the helper, leaving out 3 where I named another man when I labelled them twice and 1 where the helper was the driver's own defender. Each clip runs to the first shot or 2.0 s after the first pass. For each drive I marked the type of help, short (the nearest defender) or the last man's (the one guarding the basket); who covers the man the helper left, or nobody; and whether the helper goes back to his man. My definitions: to help is to step out to stop the drive; defending a screen is not a help, and sinking in drop or flat pick coverage is not a second help.

![Figure 1: second help and recovery by type of help](reports/figures/second_help_bars.png)

*Figure 1. Round 3: one coach's labels on 38 drives, with 95 % Wilson intervals.*

## Does tracking see it?

For every defender but the helper: how far he moves toward the man left (his displacement projected toward where the man left ends up), minus the same toward the other off-ball attackers. It was computed and committed before the labels. The test fixed before labelling compares the second helper I named, when he is not the driver's own defender, with his teammates at the clip's end: only 6 drives qualify, 5 go the right way (sign test p 0.11), so it stays open. Looking after the score, not fixed before: the defender who moves most toward the man left is the one I named in 8 of 13 drives, where chance gives about 1 in 4.

![Figure 2: one drive](reports/figures/second_help_one_drive.png)

*Figure 2. One drive, chosen by rule: the first last-man help, in label order, whose second helper is the driver's own defender.*

## Limits

- One labeller, who knew his expectation and marked the type of help and the second help together. A coach blind to the expectation is the next test.
- 38 drives from 9 of the 10 games: the intervals are wide.
- The man left is the attacker the provider's matchup gives the helper at the drive's start.
- Some positions are extrapolated by the provider; the labelling page draws them pale.
- Earlier work here measured the second help on a rule's helper that did not match my definition; it stays as history (`tasks/archive/`), not as a claim.

## Use it on your team

- `scripts/label_round3.py sample` draws the drives and the tracking measure; `scripts/label_page3.html` labels them; `score` runs the tests on your labels.
- The first-help rule is `scbasket.helper.coach_helper_table`; the rotation measure is `rotation` in `scripts/label_round3.py`.
- My labels and the keys: `reports/label_coach*.json`, `reports/label_sample*_key.json`.

## Run it

```bash
uv sync --extra dev
uv run pytest -q
uv run python scripts/label_round3.py score
uv run python scripts/label_round2.py score
uv run python scripts/check_readme.py
```

The first two scores read the committed labels and rewrite `reports/label_round*_scores.csv` unchanged; the last recomputes every number in this README. From the raw data: [docs/RUN.md](docs/RUN.md).

## Licence

MIT, both ways: this repository (`LICENSE.md`) and SkillCorner's [opendata-basketball](https://github.com/SkillCorner/opendata-basketball), not versioned here. Vendored: three.js (MIT) and the Quaternius mannequin (CC0), see `vendor/`.
