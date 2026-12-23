# 11: Challenged tilt capture

**What to build:** each session asks the person to tilt the card in a random sequence, and the server confirms that the frames are fresh, continuous and match the request. See plan §4.1, §4.2 and §8.1, step 0.

**Blocked by:** 05

**Status:** ready-for-agent

- [ ] Starting a session returns a one-time, short-lived nonce and a random two-move tilt challenge
- [ ] The page animates the challenge and captures 8-10 sharp keyframes with timestamps and indices, keeping a margin around the card
- [ ] An expired, reused or missing nonce, or a repeated payload, is rejected with an `INTEGRITY_FAIL_*` code
- [ ] Spliced frames, implausible timing or the wrong tilt sequence are rejected
- [ ] Too little tilt causes `CAPTURE_RETRY` with `INSUFFICIENT_TILT`, not `REJECT`
- [ ] Motion-sensor data is advisory only, and refusing iOS motion permission does not block capture
- [ ] Total upload is 3 MB or less on a typical session
- [ ] Automated tests cover reused, spliced and mismatched sessions
- [ ] Capture works on at least one Android phone and one iPhone

