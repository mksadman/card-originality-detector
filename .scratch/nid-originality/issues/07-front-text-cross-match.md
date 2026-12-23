# 07: Front text cross-match

**What to build:** a Smart NID whose printed front text disagrees with its barcode or MRZ is rejected, and the operator sees which field disagreed. See plan §5, Pillar 4, and §8.1.

**Blocked by:** 06

**Status:** ready-for-agent

- [ ] English and digit OCR reads the NID number, name and DOB from the front
- [ ] Names and dates are normalised before comparison, with unit tests
- [ ] OCR confusions such as `O/0`, `I/1` and `B/8` are tolerated before a mismatch is declared
- [ ] High-confidence contradictions on shared fields cause `REJECT`; low-confidence reads give `INCONCLUSIVE`
- [ ] The number's 10-digit format and the DOB's calendar validity are checked
- [ ] The operator response names the mismatched field and sources
- [ ] An edited DOB on an otherwise genuine test image is rejected
- [ ] OCR field accuracy and false mismatches on the static holdout are reported

