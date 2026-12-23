# 08: Old NID path

**What to build:** an Old Laminated NID is read and cross-checked under its own rules. It can be rejected for clear contradictions but is never automatically approved. See plan §5 and §7.3.

**Blocked by:** 07

**Status:** ready-for-agent

- [ ] The Old NID barcode is parsed with its own schema from ticket 01
- [ ] Front number, English name and DOB are compared with the barcode
- [ ] 13- and 17-digit formats are validated, and a 17-digit number whose first four digits differ from the birth year is rejected
- [ ] The best automatic verdict is `MANUAL_REVIEW`, controlled by `OLD_NID_MAX_VERDICT`
- [ ] A test shows a perfectly consistent Old NID still returns `MANUAL_REVIEW` by default
- [ ] MRZ, ghost and hologram checks report `NOT_APPLICABLE`
- [ ] Holdout decode rate and field accuracy are reported separately for Old NIDs

