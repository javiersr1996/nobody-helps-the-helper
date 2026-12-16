# Why a help is hard to see in tracking data

A coach's notes on what this project ran into. The README gives the result; this page gives the
reasons it took four rounds of labelling, and why the ground truth is an eye and not a rule. The
numbers come from `scripts/hard_cases.py`, which reads the committed labels.

## 1. Screen defence puts a defender in the driver's path without helping

On a pick and roll the screener's defender is in the ball's path by design: drop, flat, show,
hedge, switch. None of that is a help. Away from the ball, the defenders of an off-ball screen
move toward the lane for the same reason. A rule that reads positions sees a defender step into
the drive and calls it a help. Across the four rounds I wrote 188 labels, and 18 of my notes name
a screen or a switch as the reason a drive was hard to call. The rule I froze before round 2
named a helper where I saw none in 7 of the 20 drives where we disagreed, and my notes on three
of them say pick defence or a switch.

## 2. Teams have switching rules the data does not carry

Whether two defenders swap men is a rule of the team, of the matchup and of the moment of the
game. From outside, a switch after a help and a second help look alike: somebody else ends up on
the man the helper left. That is why the README separates the two. What replicates is mostly the
beaten defender taking the helper's man, which may be a switch rule; a third defender rotating
did not replicate.

The provider and I do not always agree either. On six of the 69 helps the provider names a
switch around the drive. Looking again, I kept my help on four, kept it with a doubt on one
("with the video it could simply be the switch"), and took one back: a Spanish pick and roll I
had labelled as a help and now read as screen defence (drive L25 in the viewer).

## 3. A short help can be a stunt

The short help I teach is to show and recover: one step toward the ball, hands up, and back. In
tracking that is a few tenths of a second and a foot or two of a dot. Telling a stunt apart
needs body pose (hips, arms, where the weight goes), and the open tracking has one point per
player, no pose. So a stunt, a defender drifting with his own man and a defender ball-watching
can leave the same trace. I
labelled a short help when the defender stepped out to stop the drive; some stunts are surely
missing, and some of my short helps may be a defender following his man.

## 4. The picture itself is uncertain

- The provider estimates the players its camera does not see. In round 4's clips that is 2.8 %
  of all player positions, and in 2 of the 31 helps the helper or the man he left is an estimate
  where the clip ends. The pages draw those players pale.
- Two players close together overlap on a top view, and an estimated player can slide in a
  straight line that no player runs.
- The clip stops 2 s after the first pass, and twice my round-4 notes say that was too soon to
  see whether the helper went back.

## 5. The eye is noisy too

- On 10 drives I labelled twice without knowing, I named the same helper 6 times.
- Of those 188 labels I marked 18 as doubtful.
- Seeing round 4 again in the viewer, I corrected one helper (drive M05: I had tapped the wrong
  defender). It changed no count in the README; `reports/label_coach4_review.json` records it.

## What would make it easier

Body pose in the tracking (it would settle the stunts), broadcast video next to the dots, the
team's own switching rules, and a second
coach who does not know what the first one expected. The labelling kit in the README is built
for that last one.
