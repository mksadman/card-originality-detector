# 13: Session collector and replay

**What to build:** an operator records full capture sessions with known labels, then runs any saved session through the pipeline again to compare results. See plan §7.4 and §12.

**Blocked by:** 11

**Status:** ready-for-agent

- [ ] A collector mode uses the same capture flow and saves the full session
- [ ] It is separate from normal verification, restricted to operators and off by default
- [ ] Recording requires a card ID and a consent reference
- [ ] Labels include genuine or attack type, phone, lighting, background and card condition
- [ ] Saved sessions are encrypted, and all sessions for one card can be deleted if consent is withdrawn
- [ ] A command replays one or many sessions and reports verdicts and pillar results
- [ ] Replaying the same session with the same models and policy gives the same result
- [ ] Replay skips nonce freshness explicitly, and that bypass cannot be used through the normal API
- [ ] A regression command reports which verdicts changed between two runs

