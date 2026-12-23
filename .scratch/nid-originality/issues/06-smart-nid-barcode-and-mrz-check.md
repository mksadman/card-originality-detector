# 06: Smart NID barcode and MRZ check

**What to build:** the back of a Smart NID is read and checked for internal consistency, so a card with invalid check digits or a barcode that contradicts its MRZ is rejected with a reason. See plan §5, Pillar 4.

**Blocked by:** 01, 05

**Status:** ready-for-agent

- [ ] PDF417 is decoded and parsed using the schema confirmed in ticket 01
- [ ] The TD1 MRZ is read and all check digits validated, including document-number overflow
- [ ] Unit tests cover ICAO 9303 specimen data, overflow, OCR confusions and MRZ century handling
- [ ] Barcode and MRZ are compared only on fields ticket 01 confirmed they share
- [ ] A sharp, high-confidence contradiction or check-digit failure causes `REJECT`; a low-confidence read never does
- [ ] An unreadable barcode causes `CAPTURE_RETRY` and counts toward the retry cap
- [ ] The `SG` signature is verified if a key is available; otherwise it gets structural checks and is reported as not cryptographically verified
- [ ] The audit record now includes the NID HMAC
- [ ] Decode rates on the static holdout are reported

