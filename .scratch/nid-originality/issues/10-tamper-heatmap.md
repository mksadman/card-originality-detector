# 10: Tamper heatmap

**What to build:** edited regions on a card front, such as a replaced portrait or altered digits, are highlighted and sent to review. This ticket covers digital and simulated-print edits; ticket 19 covers physically printed ones. See plan §5, Pillar 5, and §7.5.

**Blocked by:** 02, 05

**Status:** ready-for-agent

- [ ] A generator makes 1-2 local edits on genuine training originals and outputs exact masks
- [ ] Edits cover face swaps, digit changes, font patches and blurred background, both digital and through a simulated print-and-scan step
- [ ] The generator never uses static holdout cards, and its outputs are access-controlled
- [ ] The trained network outputs a heatmap and a peak score on the rectified card
- [ ] A peak above threshold without a supporting hard veto triggers `MANUAL_REVIEW`
- [ ] Wear-like augmentations are included, and false alarms on worn genuine cards are reported
- [ ] Detection is reported by edit type, separately for digital and simulated-print edits, on cards unseen in training

