# The film's words

The four sections of the three-minute film, one voice take each. `scripts/second_help_video.py` reads them from here, times every shot on them and checks every number against the README.

## DRAFT v5, "Who helps the helper?"

**1. Why this problem (0:00-0:49)**
When a defender steps out to stop a drive, he leaves his own man. Who covers that man? Coaches
call it helping the helper. I am a basketball coach, and I looked for it in SkillCorner's open
tracking of ten Liga ACB games. A help looks like a screen coverage or a
switch. A short help can be one fake step, and the data has a dot per player, not a body. No rule
I wrote clearly beat saying nobody ever helps. A model of my labels did, barely, and it agrees with me
less than I do myself, so the ground truth here is my eye.

**2. What I did (0:49-1:21)**
Before any label, I wrote my expectation in git. A short help shows and goes back, so nobody
needs to help the helper. The last man's help leaves the basket, so somebody rotates. Then I
labelled the drives on a page that shows positions only. It showed on 38 drives, but I had seen those clips before. So I did it again, on
60 drives I had never seen.

**3. How I solved it (1:21-2:11)**
It replicated, narrowly. After the last man's help, somebody took his man in 8 of 13 drives;
after a short help, in 4 of 17. After a short help the helper went back in 10 of 17 drives; after
the last man's, never. Who helps the helper? Most often the beaten defender: he takes the man
left while the helper takes the ball. A third defender rotating did not replicate. Then tracking:
where the clip ends, is another defender nearer the man left than the helper? It separates my
second helps from the rest: AUC 0.97. But it needs my first helper: from positions alone, the
contrast fades.

**4. Implications and open source (2:11-2:56)**
For a staff, the drives to watch are the exceptions: 9 times in 28 the last man stepped out and
nobody took his man. For SkillCorner, the second help is an event to add once the first help is
detected. One labeller, small samples, assuming man-to-man: next comes another coach, and everything is open for it. One command checks every number. A kit
draws your own team's drives to label. And 140 labelled drives are a benchmark
for any help detector. Label your drives, and check whether your rotations happen.
