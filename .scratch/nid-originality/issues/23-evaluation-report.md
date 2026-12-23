# 23: Evaluation report

**What to build:** a report an assessor can read to judge how well the system works, what each check contributes and where it is weak. See plan §2 and §13.

**Blocked by:** 17, 20

**Status:** ready-for-agent

- [ ] One command regenerates every figure from saved sessions
- [ ] APCER and catch rate are reported per attack type, and BPCER and review rate for genuine Smart NIDs
- [ ] Every rate shows its count and a 95% Wilson confidence interval, with the number of distinct cards
- [ ] The worst attack type is highlighted rather than hidden in an average
- [ ] An ablation table shows each pillar alone and the system with each pillar removed
- [ ] Old NID outcomes are reported separately
- [ ] If cards were set aside in ticket 14, they are evaluated once, after the policy is frozen
- [ ] Remaining risks from the threat model are stated, including attack types with no samples
- [ ] The report contains no personal data or identifiable card images

