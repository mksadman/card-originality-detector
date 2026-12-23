# 09: Portrait and ghost comparison

**What to build:** a Smart NID whose main portrait does not match its ghost photo is sent to a reviewer. See plan §5, Pillar 5.

**Blocked by:** 05

**Status:** ready-for-agent

- [ ] The portrait and ghost are cropped from the rectified front and compared with face embeddings
- [ ] The similarity distribution on genuine training cards is measured and reported before a threshold is set
- [ ] A mismatch triggers `MANUAL_REVIEW` and never `REJECT`
- [ ] An undetected or low-quality ghost face gives `INCONCLUSIVE`, not `PASS`
- [ ] Swapping only the main portrait on test images triggers review; the catch rate is reported
- [ ] Embeddings are not stored or logged

