# 18: Chip, emblem, font and background checks

**What to build:** cards whose printed layout or security elements differ from genuine ones score as more suspicious, with a reason for each element. See plan §5, Pillar 3, and §7.6.

**Blocked by:** 14

**Status:** ready-for-agent

- [ ] Smart NID checks cover the chip, Shapla emblem, header anchors, ID number font and guilloche spectrum
- [ ] Old NID checks cover the header and seal anchors, font alignment and watermark, with the watermark weighted as weak evidence
- [ ] Texture features are scored by distance from genuine cards, excluding the card being evaluated
- [ ] Each element reports its own status and reason code
- [ ] An unrecognised template version gives `INCONCLUSIVE`, not `FAIL`
- [ ] Microtext is not checked
- [ ] Fixed template positions are measured for accuracy; if they are inadequate, a follow-up ticket is raised for a trained ROI detector
- [ ] Results are reported per element, with counts by attack type

