# The 1-minute video, "What does a help take away?" (D1)

Rules: one minute, own voice, English. It is the argument, not a summary of the README. The
picture is the silent cut built by D2 (`scripts/wind_video.py`): the drive captured from the page
frame by frame (`wind.seek(t)`, `wind.flight(p)`) and figure 1's rows, cut from its PNG. Every number spoken appears in `README.md`, and the phrases that define the measure
are the README's own (since v8, `check_against_readme` in `scripts/wind_video.py` refuses to build
otherwise). Never say or
imply that a defender chose, decided or read anything, and never say where help comes from:
the work measures displacements and distances. Record in one pass over the cut; at 2.6 words
per second each line fills its scene.

**APPROVED 2026-10-31 by Javier**: the scene 5 short version was chosen by him; scenes 2 and 4 were shown to him in the same question (the lines of scenes 2, 4
and 5 are new, scenes 1, 3 and 6 are as he approved them). **v7, 2026-11-02, approved by Javier**
("dale"): scene 6 ends on the implication the README already states (line 5, "the measure runs on
any tracking data with matchups"), "Check your own team: the measure is open.", which the video
lacked; scenes 3, 4 and 5 give a second each to scene 6. **v8, 2026-11-02, approved by Javier**
("sí", asking for coherence with the README), after a simulated three-judge cold viewing (5.5/10;
all three lost at the scene 5 sentence, implications 2-3/10): scene 5 in plain words (the placebo
said as what it is, 618 left to the count card), scene 6 closes on README line 5 ("does not show
up as a default") instead of the call to action, and every defining phrase is the README's
(scene 2 "toward the handler", scene 5 "the other off-ball attackers" and "the mean would read").
A line saying the man left is no more open at the catch was proposed and dropped: README line 27
measures it on 263 drives (went back or not); on the 246 the point estimate leans the other way
(open at the catch 11 of 16 against 10 of 18, `man_left_outcome_summary.csv`). **v9 to v11,
2026-11-02**, on Javier's "no quiero que paremos hasta que tengamos una nota sobresaliente": five
simulated cold jury rounds (three fresh Sonnet judges each, same brief: club analyst, SkillCorner
data scientist, organiser; 1-fps sheets and the transcript), mean 5.50 (v7), 5.67 (v8), 5.83 (v9),
6.17 (v10), 5.83 (v11). v9: scene 4 reads the measure off the bars, the 2.6 ft line removed;
v10: scene 1 plays the drive (no still at 0 s), long help to an on-screen band, the data on the
count card; v11: "on average, nobody", "about a tenth", scene 1 in 5 s, the reference legend.
Plateau about 6: what holds it is content (no measured cost, a null with a firm title, rotation on
the pass), not wording. **v12, 2026-11-02** (item 19.a), the pitch around the tool: scene 4
says no public metric we checked measures it (README line 39, "no public metric we opened") and
defines the measure, scene 5 opens "First use", scene 6 closes "run it on your team", and the
closing card names the package's three public functions. Jury round 6 (same brief, three fresh
judges): 6, 6, 6, mean 6.00 against v11's 5.83, inside the half point one judge varies between
rounds; Why 5.3 and Implications 3.7 as before. The data scientist did read "a reusable measure";
all three suggested cutting the "No public metric" line ("unverifiable and a little boastful").
The tool frame does not lift the plateau. **v13, 2026-11-02** (item 19.b, Javier's choice "no
queda más solo"): the content the judges asked for, said as README line 27 now says it, "The man
left is no more open" (`scripts/man_left_clearance.py`: at 1.5 s his nearest defender is +0.46 ft
farther than in the reference, CI -0.13 to +1.06; from a closer start he gains +0.82 ft, CI
+0.19 to +1.46). Scene 6 says it after "nobody helps the helper" ("Yet the man left is no more
open.") with a card under the headline number; scene 4 drops "No public metric we checked"
(three judges of three would cut it) for "We built a measure". Jury round 7: 5.5, 6, 5.5, mean
5.67 (v12 6.00): two judges read "Yet ... no more open" as an unexplained paradox, and the data
scientist notes its CI's top (+1.06 ft) does not rule out almost a foot. Two rounds without a
rise: the stop rule is met. **v14, 2026-11-02** (item 20.a, the reframe; title "Who helps the
helper?"): scene 6 follows the README's new opening, line 5: near help reads what a coach expects
and the man left is no more open (no "Yet": the paradox two judges read is gone with it), long help
leans the taught way on too few drives, then the v12 close. Scene 4 gives scene 6 a second (9 and
15 s on the guide voice, see Checks). Not shown to a jury. **v15, 2026-11-02** (item 20.p steps 4
and 5; title "What does a help take away?"): the six lines say the README's new claim in its own
words. Scene 1 opens on the question; scenes 2-4 are the opening's first two sentences (the help,
then the coach's chain); scene 5 the two links the help delivers (the rim, a pass); scene 6 turns on
"But not the clock", then "And not the value", and closes on the README's implication line. The
why stays in the README: a review of the first draft found its scene 6 line ("The help leaves a man,
yet the man left is no more open") spliced two README sentences into one the README does not say,
reopening the paradox the v13 judges read, so it was cut. Windows and cuts are ESTIMATED at 2.6
words per second (no TTS run, nothing filmed): read them off a voice before recording. The picture
of scenes 4-6 (the bars, the count card and figure 2's interval panel, the -0.22 ft card, the long
help band) is still v14's, the why's measure: it follows the words in step (4) of 20.p. Javier
approves the words before he records; the v9-v14 words are superseded unless he keeps them.
**v16, 2026-11-02, approved by Javier** ("v16 con el retoque"; item 20.p): v15 plus three claims the
README makes and the video lacked, each in the README's words: the source (scene 5 opens "On ten
SkillCorner games of the Liga ACB:"), that the expectation was fixed before the numbers (scene 4
ends "We fixed that expectation in git before computing it"; the hash `63ffcb2` is on the closing
card, not in the voice) and the call to action (scene 6 ends "Run it: a script recomputes every
number."; `scripts/check_readme.py` is on the card). To make room: scene 2 "When a drive beats its
defender," becomes "On a drive,", scene 4 drops "off the clock", scene 6 drops "But" and "And". The
retouch Javier asked for: no "here" after "every number" (README line 43 says "recomputes every
number here"; "recomputes every number" is its substring). The closing card now lands on "Run it", so
the video ends on an action. Windows 3, 5, 4, 11, 19 and 18 s, MEASURED on the guide voice (see
Checks). Nothing cut. Not recorded. **Picture redone 2026-11-03** (20q step 5, words unchanged):
the "On screen" parts below are the 20q picture; the v14 ones are gone.

**Scope (v15, 2026-11-02):** the claim is the README's opening: on 246 committed near helps against
199 drives where the nearest stays home, the help takes away the rim and adds a pass, but the first
shot comes no later and the drive is worth the same in expected points. The why is not said. The
scope below is v14's, kept for the record.

**Scope (rewritten 2026-10-31, after the review of item 13):** the claim is a measured absence:
after the off-ball defender nearest the ball steps toward the handler and does not go back to where his
man started, the other three defenders move toward the man he left no more than toward any other
attacker, on average over 246 of 618 drives, with the CI's top (+0.13 ft) as the bound against
one rotation (+1.35 ft). Not pre-registered (README). Long help by the last defender is a limit
(7 drives). Scene 0 of the page is `drive-114243-1-1`: a pull-up, the man left 4.5 ft from the
nearest defender at t = 0 and 2.6 ft at 1.5 s, that defender being the helper himself
(`near_committed_drives.csv`: `left_clear_0`, `left_clear_38`, `nearest_who_38`); at 1.5 s the
three others have moved +5.3, +7.2 and -5.0 ft toward the man left and -0.2, +7.2 and +0.3 toward
the placebo (`near_committed_pairs.csv`, horizon 38, def_slots 0, 2, 4): "one of them heads his
way" holds for the first (+5.3 against -0.2); the second moves as far toward the others. The
timings were read off the guide voice (en-GB-RyanNeural): every line fits its window (v13,
2026-11-02, see Checks); Javier's own pass still decides.

---

**[0:00-0:03] Scene 1, the question.** On screen: the page in `broadcast` on the hook (figure 2's
drive, `drive-114243-2-7`, `reports/help_scenes.json`) from t = 0, under the page's title band,
which asks the same question. Scenes 1 and 2 run the page's own slow motion (`wind.hookTime`)
from the drive's start to the help frame, stretched over their 8 s, frame by frame (`wind.seek`).

> What does a help take away?

**[0:03-0:08] Scene 2, the help.** On screen: the title band leaves over the first 0.6 s; the run
goes on through the page's slow window around the helper's move to the help frame, t = 1.0 s
(`help_index`). The line is the README's first sentence.

> On a drive, the off-ball defender nearest the ball can step in.

**[0:08-0:12] Scene 3, the expectation.** On screen: frozen at the help frame; from 0.2 s before
"the easy shot" a ring round the rim at its height, labelled "the easy shot" (D5; a lane on the
floor to the rim was filmed first and read as running away from it: from this camera, high behind
the basket, the floor under the rim sits near the frame's foot); about a second of silence after
the line.

> Coaches expect that help to take away the easy shot

**[0:12-0:23] Scene 4, the coach's chain.** On screen: on at the page's own pace from the help to
the release (T = `shot_index` / fps, read off `wind.T`), slow at the kick-out, the ring leaving as
the scene starts; the page's hold and rise (`wind.flight(p)`), landing in `plan` with the drive's
panel to the scene's end; from 0.2 s before "We fixed" the card "Fixed in git before computing:
63ffcb2", top left.

> and make the attack work for the next one: more passes, more seconds, a worse shot. We fixed that expectation in git before
> computing it.

**[0:23-0:42] Scene 5, what it takes away.** On screen: the count card ("On ten SkillCorner games
of the Liga ACB", "246 drives where the near helper steps in and does not go back", "against 199
where he stays home"), then figure 1's caption and its rows 1 (the rim) and 2 (the passes), cut
from `reports/figures/help_chain_links.png` at `chain_links.py`'s row geometry, each from 0.2 s
before its words ("takes away the rim", "adds a pass").

> On ten SkillCorner games of the Liga ACB: 246 drives where the near helper steps in and does not go back, against 199 where he stays
> home, the help takes away the rim, 33 percent against 44, and adds a pass in about one drive in
> five.

**[0:42-1:00] Scene 6, the turn, close.** On screen: the page in `plan` at T, washed toward paper
and without the drive's panel, under figure 1's row 3 (seconds) and the band "An association, not
a shown effect" (D6) from the scene's start; row 5 (expected points) from 0.2 s before "Not the
value"; the shares "33 % of those drives end at the basket, against 44 %" and "The first shot is a
three in 25 % against 13 %" from 0.2 s before "the rim attempt"; from 0.2 s before "Run it" the
closing card: title, entry, page URL, repo URL, "The claim: scripts/near_help_effect.py" (D7),
"Run it: scripts/check_readme.py recomputes every number", "Fixed in git before computing:
63ffcb2", data and licence credits, so the repo is on screen as the voice says "Run it".

> Not the clock: on the drives with a shot, it comes 3.47 seconds after the drive starts in
> both groups. Not the value: the rim attempt turns into a three, and the drive is worth the
> same. Run it: a script recomputes every number.

---

## Checks

Spoken word count, computed from the quoted lines (lines starting with `>`):

```bash
grep '^>' tasks/video_script_wind.md | sed 's/^> *//' | wc -w
```

Output 2026-11-02 (v16): **144** words; per scene 6, 12, 10, 25, 47, 44. Before: 129 (v15), 148 (v14), 145 (v13), 144 (v12), 143 (v11), 139 (v8), 131
(v7), 123 (v5), 119 (2026-10-31). The gate is time, not the count (the 140-word rule of thumb is
retired): since v11 a window must exceed its line's last word by at least 0.5 s on the guide voice.
v16 MEASURED, guide voice en-GB-RyanNeural, edge-tts 7.2+ through
`uv run --no-project --with "edge-tts>=7.2"` (the anaconda edge-tts gets a 403), script
`data/processed/voice/jury/guide_voice.py` (end of each line's last word boundary): 1.45, 3.50,
2.79, 9.19, 16.68 and 15.40 s against windows of 3, 5, 4, 11, 19 and 18 s (slack 1.55, 1.50, 1.21,
1.81, 2.32 and 2.60 s; 60 s). The 2.6 words per second estimate was pessimistic this time (the
draft's windows 3.0, 5.3, 4.5, 10.3, 18.8, 18.1 are whole seconds here: the header takes m:ss).
Scene 4 at the draft's 10 s would have left 0.81 s; it took a second from scene 3. Nothing cut:
"about" and "in both groups" stay. Javier's own voice is slower than the guide: his pass decides.
Guide voice v14 (7.3.1): 4.36, 6.85, 3.94, 8.28, 16.64 and 14.25 s.
Cuts (v16, 20q picture): `VOICE` in `scripts/wind_video.py` types where the guide voice starts each
cue's words, seconds into its scene, and the overlay comes in 0.2 s before: scene 3 "the easy shot"
1.86; scene 4 "We fixed" 5.91; scene 5 "takes away the rim" 10.53, "adds a pass" 14.31; scene 6
"Not the value" 7.33, "the rim attempt" 8.35, "Run it" 12.97 (the count card, row 3 and the band
come in with their scene). `check_voice` refuses a typed offset more than 0.15 s off a fresh guide
voice (`data/processed/voice/guia_v16/words.json`, git-ignored); `--check` reads each overlay back
off the built MP4. The v14 cues (`BARS_IN`, `INTERVAL_AT`, `ROTATION_AT`, `BOUND_AT`, `CLEAR_AT`,
`CARD_AT`) went with the v14 picture.

Numbers spoken (`check_against_readme` refuses a spoken number the README does not carry):

| Spoken | Source |
|---|---|
| 246, 199 ("On ten SkillCorner games of the Liga ACB: 246 drives ... against 199 where he stays home") | README opening ("246 drives where the near helper steps in and does not go back, against 199 where he stays home"); `near_help_effect_summary.csv` |
| 33, 44 ("33 percent against 44") | README opening ("33 % of those drives end at the basket, against 44 %") |
| five ("about one drive in five") | README opening ("It adds a pass in about one drive in five (+0.19 ...)") |
| 3.47 ("it comes 3.47 seconds after the drive starts in both groups") | README opening ("on the 213 and 169 drives with a shot, it comes 3.47 s after the drive starts in both groups") |

Words, against the README (v16; `README_PHRASES` in `scripts/wind_video.py` holds the spoken ones
and the build refuses a script that drops one):

| Said or shown | README |
|---|---|
| "What does a help take away?" (scene 1) | the title |
| "the off-ball defender nearest the ball can step in" (scene 2) | the opening's first sentence |
| "Coaches expect that help to take away the easy shot" and "make the attack work for the next one: more passes, more seconds, a worse shot" (scenes 3, 4) | the opening's second sentence (v16 leaves out "off the clock") |
| "We fixed that expectation in git before computing it" (scene 4) | the opening, same sentence minus the hash (`63ffcb2`, on the closing card) |
| "ten SkillCorner games of the Liga ACB" (scene 5) | the opening |
| "Run it" and "recomputes every number" (scene 6) | the heading "Run it"; What ships, "`scripts/check_readme.py` recomputes every number here" (the file name is on the closing card) |
| "where the near helper steps in and does not go back", "where he stays home" (scene 5) | the opening |
| "takes away the rim", "adds a pass in about one drive in five" (scene 5) | the opening |
| "drives with a shot, it comes", "after the drive starts in both groups" (scene 6) | the opening's time sentence, with its denominator said as "on the drives with a shot" |
| "Not the clock", "Not the value" (scene 6) | the opening, "does not take away time/value" (not a README phrase word for word, so not in `README_PHRASES`) |
| "The rim attempt turns into a three, and the drive is worth the same." (scene 6) | the opening's last sentence, the implication |
| on screen, every card line (`card_lines`; `check_cards` refuses one the README does not say, and a number no cell of `near_help_effect_summary.csv` gives) | count card: the opening; "The coach's chain: near help minus stays home": figure 1's caption; the shares: the opening and The result; the band: How solid it is; "Fixed in git before computing" and `63ffcb2`: the opening; closing card: the title, the entry line, the page, What ships ("The claim: `scripts/near_help_effect.py`", "`scripts/check_readme.py` recomputes every number") and the heading "Run it" |
