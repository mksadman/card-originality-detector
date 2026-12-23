# 12: Manual review lifecycle

**What to build:** a case sent to manual review waits in an encrypted vault, a reviewer opens and decides it, and the caller learns the result. Unreviewed evidence disappears on time. See plan §8.4 and §9.

**Blocked by:** 04

**Status:** ready-for-agent

- [ ] Only `MANUAL_REVIEW` cases are written to the vault
- [ ] Evidence is encrypted with AES-256-GCM using a data key per record, wrapped by a separately held key
- [ ] A reviewer can list open cases, see the images and reason codes, and resolve a case as `AUTHENTIC` or `REJECT`
- [ ] Images are served only through short-lived links to the reviewer role, and each view is logged
- [ ] The caller can poll a status endpoint or receive a signed webhook
- [ ] The decision and reviewer ID are added to the audit log
- [ ] Expired cases become `REVIEW_EXPIRED` and their evidence is deleted by an hourly sweep; a test covers this
- [ ] Evidence is not kept for training unless a separate consent flag is set

