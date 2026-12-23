# 22: Load and memory test

**What to build:** evidence that the full service stays within its memory and latency targets on the RTX 4050 under sustained use. See plan §6, §12 and §13.

**Blocked by:** 20

**Status:** ready-for-agent

- [ ] A repeatable test replays recorded sessions concurrently against the full pipeline
- [ ] Peak GPU memory, P50 and P95 latency and error counts are reported at 1 and 2 concurrent GPU jobs
- [ ] Peak GPU memory is 4.5 GB or less, with no out-of-memory errors
- [ ] P95 latency from complete upload to verdict is 4.0 seconds or less
- [ ] When the queue is full, callers get a clear retry-later response
- [ ] Memory does not grow steadily over a long run
- [ ] Any missed target is reported with its cause

