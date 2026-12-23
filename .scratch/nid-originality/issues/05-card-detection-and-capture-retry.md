# 05: Card detection and capture retry

**What to build:** the system finds the card in each photo, straightens it and knows which type and side it is. A poor capture gets specific guidance in Bangla and English instead of a fraud verdict. See plan §4.1, §5, §7.5 and §8.1.

**Blocked by:** 02, 03

**Status:** ready-for-agent

- [ ] The corner detector and router is trained on synthetic cards composited on varied backgrounds, then fine-tuned on real training originals
- [ ] Real and synthetic images receive the same degradation augmentations
- [ ] Cards are rectified to the canonical size and routed to Smart/Old and front/back, or `UNKNOWN`
- [ ] Missing corners, blur, low resolution, wrong side, `UNKNOWN`, and glare over the portrait or ID text return `CAPTURE_RETRY` with specific guidance
- [ ] Glare on the hologram region alone does not cause a retry
- [ ] After 3 retries the session becomes `MANUAL_REVIEW` with `CAPTURE_ATTEMPTS_EXHAUSTED`
- [ ] The phone page auto-captures when its own checks pass, and the server repeats every check that affects the verdict
- [ ] Routing accuracy and corner error on the static holdout are reported by card type

