# 16: Hologram and PVC sheen

**What to build:** when a Smart NID is tilted, the system checks that the hologram responds in the right place and pattern and that light moves across the surface like PVC. See plan §5, Pillar 1.

**Blocked by:** 14

**Status:** ready-for-agent

- [ ] Tilt frames are aligned to the rectified card, and poorly aligned frames are dropped
- [ ] Colour and brightness changes in the hologram region are compared with a spatial profile built from genuine cards
- [ ] The highlight's movement is compared with the tilt direction
- [ ] An occluded region or too few usable frames gives `INCONCLUSIVE`
- [ ] Profiles and thresholds exclude the card being evaluated
- [ ] Results are given as counts for genuine cards, screens, paper prints and laminated prints, with confidence intervals
- [ ] If foil mockups exist, their results are reported separately
- [ ] If the check does not separate genuine from fake, that is stated and it is kept as evidence only
- [ ] The operator evidence includes a response map

