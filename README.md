# Who helps the helper?

[Watch the 69 drives](https://javiersr1996.github.io/who-helps-the-helper/) · [Label them yourself](https://javiersr1996.github.io/who-helps-the-helper/label/) · PySport x SkillCorner Analytics Cup 2.0, basketball
<!-- VIDEO: the YouTube link goes first in the line above once it is uploaded. -->

When a defender steps out to stop a drive, he leaves his own man. Who covers that man? Coaches call it helping the helper, and teach it. I am a basketball coach. On SkillCorner's open tracking of ten Liga ACB games I wrote down what I expected, labelled the drives on a page that shows positions only, and then did it again on 60 drives I had never seen.

**What I expected, in git before the labels.** A short help shows and goes back, so nobody needs to help the helper. The last man's help leaves the basket, so somebody rotates.

**What I found.** On the new drives, after the last man's help somebody took his man in **8 of 13**; after a short help, in **4 of 17**: it replicates, narrowly (one-sided Fisher exact test p 0.042, fixed before the labels; 0.054 without the one doubtful label). On the drives I had already seen it was **11 of 15** against **2 of 18**. After a short help the helper went back to his man in 10 of 17 drives; after the last man's, in 0 of 13.

**Who is that somebody?** Most often the beaten defender, the driver's own man, who takes the man left while the helper takes the ball: 12 of the 19 second helps after a last man's help, both rounds. A third defender rotated in the other 7.

**What a staff does with it.** The drives to watch are the exceptions: 9 times in 28 the last man stepped out and nobody took his man, which is not always a breakdown.

**How many helps nobody labelled?** My 140 first-help drives were a random draw from the provider's 618 usable drives, so, by my first look, about 246 (207 to 285) of the other 478 hold a help, and about 94 (67 to 130) a second help.

## Why this is hard

The open data has positions and events, but no help. My best rule for the first helper (`b9c3c58`) matched me on 20 of 40 fresh drives; "nobody ever helps" matched me on 17 (sign test p 0.315). A model fitted on my labels, scored leaving each game out, matched me on 85 of 140 drives against 68 for "nobody ever helps" (p 0.017) and 80 for my rule. I labelled 90 of them again, blind: weighted, I agreed with myself on 78 in 100, the model matched that second look on 59 and "nobody helps" on 57, a near tie. The model cannot find the second help without my first helper. Screen coverages and switches look like helps (a screen or handoff surrounds 107 of my 140 first-help drives), a stunt cannot be told apart without body pose, a zone is not told from man-to-man, and in 43 of the 618 drives the driver or a defender is mostly the provider's estimate: [what makes it hard](docs/HARD.md).

## How it was labelled

Every sample, question and test was committed before its labels.

- Round 3 (`c345d7b`): the 38 drives of earlier rounds where I had named a helper. I had seen those clips before writing the expectation, and marked "goes back" only from halfway: its count, 8 of 18, is a floor.
- Round 4 (`365d4ea`): 60 drives drawn at random among those unseen. I named a helper on 33; the 2 where he was the driver's own defender are left out.

A short help comes from the defender one pass away, usually ball side; the last man guards the basket. Defending a screen is not a help; sinking in drop or flat pick coverage is not a second help.

![Figure 1](reports/figures/second_help_bars.png)

*Figure 1. The man left, by help and round.*

## Does tracking see it?

Three measures that read positions only were fixed before round 4's labels; two passed.

- **The second help.** Where the clip ends, how much farther from the man left the helper is than the nearest other defender. It separates the drives where I marked a second help from the rest: AUC **0.97** (permutation p < 0.001; 0.71 in round 3, where it was found).
- **The type.** When the helper is the off-ball defender nearest the rim at the drive's start, a second help followed in 8 of 12 drives; otherwise in 5 of 19 (p 0.032).
- **Going back**, read from positions, did not pass: 11 of 17 against 4 of 13, p 0.070.

Tracking does not replace the eye: positions alone do not reproduce the contrast (8 of 12 against 8 of 19).

![Figure 2](reports/figures/second_help_one_drive.png)

*Figure 2. One drive chosen by rule; the measure on every help.*

## Limits

- One labeller, who knew his expectation; next, a coach who does not. Assumes man-to-man.
- Small samples: 31 helps in round 4, 38 in round 3, and the replication does not survive dropping one doubtful label.
- What replicates is mostly the beaten defender's switch: a third defender alone rotated in 2 of 13 last-man helps and 3 of 17 short ones.
- The man left is the provider's matchup at the start.
- After the scores: the split by second helper, positions alone, the model, two wrong taps corrected (M05, M38: tested counts unchanged, the split moved by one), and a review of 9 of the 69 drives. With that review, every help counted, round 4 reads 10 of 15 against 3 of 19.

## Open source: ask it of your own team

Every number checked, no dataset:

```bash
uv sync --extra dev
uv run python scripts/reproduce.py
```

Label your own games, in SkillCorner's open format: [docs/RUN.md](docs/RUN.md).

- **For SkillCorner:** 87 of 380 drive-like touches carry no drive in its table; 23 of 25 fit my definition ([list](reports/drive_like_touches.csv)).
- **A benchmark for help detectors:** 140 drives with a coach's first-help label and 69 with the second help.

MIT (`LICENSE.md`), like SkillCorner's [opendata-basketball](https://github.com/SkillCorner/opendata-basketball).
