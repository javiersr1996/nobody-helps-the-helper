# What does a help take away?

When a drive beats its defender, the off-ball defender nearest the ball can step in. Coaches expect that help to take away the easy shot and make the attack work for the next one: more passes, more seconds off the clock, a worse shot. We fixed that expectation in git before computing it (`82b65df`) and measured it on ten SkillCorner games of the Liga ACB: 246 drives where the near helper steps in and does not go back, against 199 where he stays home. The help takes away the rim: 33 % of those drives end at the basket, against 44 % (CI -17 to -4 points). It adds a pass in about one drive in five (+0.19, CI +0.05 to +0.33; 8 of 10 games). It does not take away time: on the 213 and 169 drives with a shot, it comes 3.47 s after the drive starts in both groups (CI -0.46 to +0.38). And it does not take away value: 0.77 expected points per drive against 0.76 (CI -0.06 to +0.09), the provider's shot score checked as a make probability. The rim attempt turns into a three, and the drive is worth the same.

A PySport x SkillCorner Analytics Cup 2.0 entry. The page: [javiersr1996.github.io/nobody-helps-the-helper](https://javiersr1996.github.io/nobody-helps-the-helper/).

## How it is measured

The help: the off-ball defender nearest the ball moves at least 2 ft toward the handler within 1.0 s and, at 2.0 s, stands more than 1 ft farther from where his man started than at the start: **246 of 618** drives. The reference: he moves less than 1 ft toward the handler (199 drives).

From the drive's start to the first shot of the same chance: the passes (to the chance's end without one), the seconds, and the shot clock at the shot, three measures fixed in git, with the coach's expected direction, before computing. Each reads SUPPORTS if its 95 % interval (games resampled) excludes 0 the expected way, AGAINST if the other way, OPEN otherwise. The rim, the three, the score and the points were seen in an earlier probe: reported, not read.

Expected points, secondary: the provider's 0-100 shot score / 100 times the shot's value, 0 without a shot; 3 drives with an unscored shot left out. Undocumented as a make probability, it reads as one on 1,433 scored shots: 0.432 predicted against 0.417 made, slope 1.00 (`reports/shot_quality_calibration.csv`).

## The result

![Figure 1: the coach's chain](reports/figures/help_chain_links.png)

*Figure 1. The coach's chain: near help minus stays home.*

The help takes the rim (seen before) and adds a pass, and no link after that holds: passes read SUPPORTS (0.68 against 0.49), seconds OPEN, and the shot clock OPEN, the wrong way inside noise (8.8 against 8.4 s left, +0.41, CI -0.25 to +1.27). The first shot is a three in 25 % against 13 % (CI +6 to +19 points).

## Why: who helps the helper?

The help leaves a man: the attacker the helper guarded at the start. For each of the other three defenders, his move toward the man left minus toward the other off-ball attackers reads **-0.22 ft** at 1.5 s (CI -0.58 to +0.13): none of them, on average, moves toward the man left more than toward the others. The data rule out more than **+0.13 ft**, about a tenth of one rotation (**+1.35 ft**, one moving as far as his helper stepped). And the man left is no more open: at 1.5 s his nearest defender is +0.46 ft farther than in the reference (CI -0.13 to +1.06), though he started closer and gains +0.82 ft more (CI +0.19 to +1.46); that defender is the helper himself in 56 % (70 % when he stays home). Coaches teach the cover on the pass, which starts within 1.5 s in only **28 of 246** drives, too few to measure. The first shot's nearest defender stands 3.91 against 3.65 ft (+0.26, CI -0.23 to +0.79; 212 and 167 shots), seen before, not read.

![Figure 2: one drive](reports/figures/help_one_drive_kickout_three.png)

*Figure 2. One drive, by rule: the first help, in game order, whose first shot is a three after a kick-out. Its helper is the shooter's nearest defender, 3.6 ft away. Not the rule.*

## How solid it is

Fixed before computing (`82b65df`) is not a strict pre-registration: the earlier probe used the same data. Resampling drives gives the same readings. Per game, passes go the expected way in 8 of 10, seconds in 3, the shot clock in 4. By terciles of the drive's depth, the point estimates put the rim down and the three up in all three, seconds and shot clock flat: strata chosen after, not read. An association, not a shown effect: committed drives also go deeper over the same 1.5 s (the handler gets 13.6 ft closer to the hoop, against 12.0). The why was seen before it was claimed, and narrowed to near help after seeing long help; its interval holds 0 in all **48** threshold combinations (CI tops +0.08 to +0.35), each game left out and games resampled (CI -0.51 to +0.11).

## Limits

- Long help (the defender farthest from the ball jumps into the drive's path): 7 of 618 drives, too few to tell.
- The man left is the provider's matchup; a hidden Markov model after Franks et al. (2015) agrees in **79 %** of these drives (the nearest attacker alone: 84 %), and where they agree the absence holds.
- The frame mirrors by the handler's lateral motion; the provider's direction agrees on 67 % (left) and 72 % (right).

## What ships

The claim: `scripts/near_help_effect.py` and `scripts/shot_quality_calibration.py`; the why: `wind` and `rotation`; both on `help_kinds`. `docs/bounce/` is an earlier rebound study. `scripts/check_readme.py` recomputes every number here.

## Run it

```bash
uv sync --extra dev
uv run pytest -q
```

All commands: [docs/RUN.md](docs/RUN.md).

## Licence

MIT, both ways: this repository (`LICENSE.md`) and SkillCorner's [opendata-basketball](https://github.com/SkillCorner/opendata-basketball), not versioned here. Vendored: three.js (MIT) and the Quaternius mannequin (CC0), see `vendor/`.
