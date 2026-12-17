# Why a help is hard to see in tracking data

A coach's notes on what this project ran into. The README gives the result; this page gives the
reasons it took round after round of labelling, and why the ground truth is an eye and not a rule. The
numbers come from `scripts/hard_cases.py`, which reads the committed labels.

## 1. Screen defence puts a defender in the driver's path without helping

On a pick and roll the screener's defender is in the ball's path by design: drop, flat, show,
hedge, switch. None of that is a help. Away from the ball, the defenders of an off-ball screen
move toward the lane for the same reason. A rule that reads positions sees a defender step into
the drive and calls it a help. Across the first four rounds I wrote 188 labels, and 18 of my notes name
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
- Sometimes it is a whole drive. In 43 of the 618 drives the driver (21) or a defender (23),
  in one drive both, is an estimate on more than half of the clip. I came across two in my
  blind second look (section 7): a defender never seen, with two team-mates walking through
  him, and a driver whose dot trails the ball all the way to the rim. Neither the eye nor a model can read a help there.
  `scripts/untracked.py` counts them.
- The clip stops 2 s after the first pass, and twice my round-4 notes say that was too soon to
  see whether the helper went back.

## 5. The eye is noisy too

- On 10 drives I labelled twice without knowing, I named the same helper 6 times.
- Of those 188 labels I marked 18 as doubtful.
- Seeing round 4 again in the viewer, I corrected two wrong taps (M05, M38). No tested
  count moved; the split by second helper did, by one. `reports/label_coach4_review.json`
  records them.
- On two of the nine drives where I saw nobody take the last man's man, the helper ends nearer
  that man than any other defender. Looking again, I keep one and doubt the other (M07: he goes
  to the open man but does not seem to stop the drive). No label changed.

## 6. The list of drives is the provider's, and my definition is wider

Every round drew its drives from the provider's own table. So I asked the other way round: which
touches look like a drive and are not in it? By three numbers on the provider's touches (a
dribble, starts within 35 ft of the hoop, gains 10 ft toward it, ends within 12 ft), which hold
for 441 of the provider's 659 drives, there are 380 touches, and the provider names no drive on
87 of them. I looked at 20 of those 87 and at 10 the provider does name, cut by one rule and
shuffled so that I could not tell them apart, and called a penetration all 20 of the 20 and
all 10 of the 10. On this round alone the exact interval gives at least 72 of the 87: about one in five of this kind is not in
the table. I do not know the provider's rule for a drive: this is a difference of definition, and it may not be a miss.

For me a penetration is moving with the ball from one spot to another to attack the rim. It
does not have to end the play: it can end in a shot, in a pass to the far corner or to the post,
in a foul or in a turnover. The difference holds whatever the ending: the provider names no drive
on 48 of 197 that end in a shot, 17 of 97 that end in a pass, 14 of 53 that end in a foul, 5 of 24 that end in a turnover.

In that round I never said no, so it tested the three numbers and not my eye. Round 6 was the control: 15 more touches the provider names no drive on, shuffled and unmarked. I called a penetration none of the 5 far from the three numbers, 2 of the 5 just outside them and 3 of the 5 inside. So I do say no, and the three numbers are not my definition: I turned down a post-up and a catch with nobody to beat, and took two drives that stop 16 to 18 ft out. While I labelled I wrote the definition down: a penetration starts on the perimeter and attacks a defender with the dribble to break the first line, wherever the ball is let go. Over the two rounds I called a penetration 23 of the 25 touches inside the numbers and outside the table.

One caution stays: none of this says anything of the drives the three numbers do not hold.

I named a helper on 7 of those 20 and on 3 of the 10. After the score, and with the provider's screens and
passes drawn on the court, which the earlier rounds did not have: somebody took the helper's man
after 4 of 6 last-man helps and 0 of 4 short ones, the direction of rounds 3 and 4, and 3 of those 4 second helps
are on drives the provider does not name. `scripts/label_round5.py` computes all of it.

## 7. A model of my labels reads the drives I have not seen

The 140 drives I labelled for the first help were drawn at random from the 618 of the provider's drives I can use, so
by my first look my shares carry to the other 478 without any model: a help on about 246 of them (207 to 285),
a short one on 122 (91 to 160), the last man's on 98 (69 to 134), and somebody helping the
helper on 94 (67 to 130). Each interval is the share's, times 478, and the types are
counted over the 137 drives where I gave one. My second look, below, names fewer helps.

Which ones? A model fitted on my labels gives each defender a score from positions (how close
he gets to the driver and to his path, whether he leaves his man, whether he defends a
screener). It was fixed in git before it was scored, and it reads each game with the labels of
the other nine. It names my helper, or none where I named none, on 85 of 140 drives; "nobody
ever helps" gets 68 (sign test p 0.017) and my frozen rule 80. It is the first thing that beats
"nobody helps"; it does not beat the rule. Where it names my helper, the type read from his
position (last man or short) is mine on 31 of 35.

The second help is where it stops. Given my helper, it is right about a second help on 51 of
69 drives ("never" gets 42; AUC 0.86). Given its own helper, it does worse than "never": 97
of 137 against 110. So positions can draw the list of helps to watch, and who helps the helper
still needs the eye. `scripts/help_model.py` computes all of it and
`reports/help_model_predictions.csv` holds its reading of every drive.

Is the gap the model's, or my own noise? I labelled 90 of those drives a second time, blind:
the 47 where the model and I disagreed on help or no help, and 43 drawn from the other 93, the
protocol fixed in git before the labels. I gave the same answer on 68 of the 90, which weighted back to
the 140 is 78 in 100. Against my second look the model gets 59 in 100 and "nobody helps" 57:
my second look names fewer helps, and the model's lead almost vanishes. It sits well below
my own repeat, so the gap is the model's. Weighted the same way, on the drives I answered the
same twice it gets 68 in 100 against 54 for "nobody helps", and refitted without the 22 I
changed, 70. Where I
marked a doubt, my notes are mostly about timing (the helper arrives late, or after the shot).
And none of this knows a zone defence from man-to-man: in a zone nobody has a man to leave,
and the open data has no field that says which.
`scripts/label_round7.py` computes it.

## What would make it easier

Body pose in the tracking (it would settle the stunts), broadcast video next to the dots, the
team's own switching rules, and a second
coach who does not know what the first one expected. The labelling kit (`docs/RUN.md`) is built
for that last one.
