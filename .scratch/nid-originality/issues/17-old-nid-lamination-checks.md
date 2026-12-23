# 17: Old NID lamination checks

**What to build:** an Old NID presented as a bare paper print is rejected, and reviewers see evidence about the lamination. See plan §5, Pillar 1, and §7.3.

**Blocked by:** 08, 14

**Status:** ready-for-agent

- [ ] Lamination sheen across tilt frames and the pouch border are measured
- [ ] A high-confidence unlaminated print causes `REJECT`
- [ ] Worn, scratched or partly delaminated genuine cards are evaluated separately for false rejection
- [ ] Results on laminated prints are reported openly, including where they cannot be told from genuine cards
- [ ] Passing these checks never raises an Old NID above `MANUAL_REVIEW` by default
- [ ] Evaluation is grouped by card, with counts and confidence intervals

