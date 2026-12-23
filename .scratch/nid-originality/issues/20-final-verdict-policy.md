# 20: Final verdict policy

**What to build:** all check results combine into one explainable verdict, and a genuine Smart NID can now be approved automatically. See plan §7.2 and §8.1.

**Blocked by:** 07, 09, 15, 16, 18, 19

**Status:** ready-for-agent

- [ ] The full waterfall runs in order: integrity, retry, hard vetoes, review triggers, weighted score
- [ ] Weights are hand-set and versioned; there is no learned fusion model
- [ ] Thresholds are chosen by card-grouped cross-validation and never on the cards they are evaluated on
- [ ] An `INCONCLUSIVE` result on any check required for `AUTHENTIC` prevents approval
- [ ] A check that ticket 16 or 19 found unreliable is not relied on for approval
- [ ] Old NIDs stay capped at `MANUAL_REVIEW` by default
- [ ] Table-driven tests cover each rule and conflicts between rules
- [ ] A genuine recorded Smart NID session returns `AUTHENTIC` from end to end
- [ ] The operator response shows which rule or score decided the verdict
- [ ] A regression set covering genuine sessions and every recorded attack type is fixed for later changes

