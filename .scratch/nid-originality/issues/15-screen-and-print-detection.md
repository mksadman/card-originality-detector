# 15: Screen and print detection

**What to build:** showing a card on a screen or as a paper print is recognised and rejected. See plan §5, Pillar 2.

**Blocked by:** 14

**Status:** ready-for-agent

- [ ] Frequency features for moire and halftone, plus a multi-frame classifier, produce one presentation-attack result
- [ ] Training uses recorded physical sessions, not real-versus-synthetic labels
- [ ] Evaluation is grouped by card, using a frozen backbone or 5 folds
- [ ] High-confidence screen replays and unlaminated paper prints cause `REJECT`; uncertain cases do not pass silently
- [ ] The check runs on both card types
- [ ] Results are given as counts per attack type and screen or paper type, with confidence intervals
- [ ] False alarms on genuine cards are reported by phone and lighting

