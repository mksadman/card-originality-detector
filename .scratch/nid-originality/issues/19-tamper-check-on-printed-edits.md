# 19: Tamper check on printed edits

**What to build:** proof of whether the tamper check still works once an edited card has been printed and photographed, with the model retrained on such samples. A person must print, assemble and record them. See plan §7.4 and §7.5.

**Blocked by:** 10, 13

**Status:** ready-for-human

- [ ] Authorisation from ticket 02 covers these samples
- [ ] A varied subset of edited cards is printed and recorded through the normal capture flow, with edit type and region labelled
- [ ] Printed but unedited cards are recorded too, so the model cannot learn "printed" as "tampered"
- [ ] The model from ticket 10 is measured on these samples before retraining
- [ ] The retrained model is evaluated on cards unseen in training
- [ ] Before and after results are reported by edit type, with counts and confidence intervals
- [ ] If printed edits remain undetectable, the plan's threat model says so
- [ ] Printed samples are inventoried and stored securely

