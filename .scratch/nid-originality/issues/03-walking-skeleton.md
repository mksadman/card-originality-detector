# 03: Walking skeleton

**What to build:** a person opens a page on their phone, takes a front and a back photo, and sees a verdict returned by the self-hosted backend. The verdict is a stub, but the whole path is real and the response already has its final shape. See plan §3, §4, §8.2 and §8.3.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] The project is a git repo whose ignore rules exclude card images, datasets, model weights, keys and secrets, set up before any data is added
- [ ] The page opens the rear camera on Android Chrome and iOS Safari over HTTPS with a trusted certificate
- [ ] Front and back stills are captured with an ID-1 guide frame and uploaded
- [ ] The backend returns the client response, and the full operator response is defined with per-pillar status, risk (higher is more suspicious) and reason codes
- [ ] Unimplemented pillars report `INCONCLUSIVE` and the stub verdict is `MANUAL_REVIEW`; nothing can return `AUTHENTIC`
- [ ] Requests over the size cap are rejected before decoding
- [ ] A test proves that an upload over 1 MB creates no temporary file
- [ ] Jobs pass through a bounded queue that refuses work clearly when full
- [ ] An automated end-to-end test covers upload to verdict using a synthetic card

