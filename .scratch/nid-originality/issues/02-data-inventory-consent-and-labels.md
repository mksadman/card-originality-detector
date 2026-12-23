# 02: Data inventory, consent and labels

**What to build:** a trustworthy starting dataset: every real image belongs to a known physical card, is labelled, and sits in a fixed card-level split. See plan §7.1, §7.2 and §7.7.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Originals are counted by card type and side, and front/back pairs of the same card are identified
- [x] Corners, card type and side are labelled on all real images, and ROI boxes on the real originals
- [x] English fields are transcribed for the static holdout
- [x] 30-40 originals, stratified by card type, are fixed as the static holdout
- [x] An automated check fails if any card appears in more than one split
- [x] Real card data is stored with restricted access and outside version control

## Comments

### 2026-12-22: tool built, human work remains

`python -m nid_originality.dataset inventory|split|check --data FOLDER`. How to use it and what to
fill in: `docs/data/README.md`. Forms: `docs/data/consent-form.md` and
`docs/data/attack-instrument-authorisation.md` (drafts, not legally reviewed).

Findings on the 309 images:

- They show 155 physical cards, not the 162 their labels claim. Six groups of card IDs are the same card.
- By draft labels: 79 smart (72 with front and back), 72 old (63), 4 of unknown or contradictory type.
- The holdout is 35 cards: 19 smart, 16 old.
- The corners in `manifest.json` refer to the uncropped source photos, which are not on this PC. The
  images here are already cropped, so they cannot train the corner detector (ticket 05) alone.
- About 10 cards labelled old have a 10-digit number. Plan section 5 expects 13 or 17 digits.

### 2026-12-23: closed

Consent and authorisation items were dropped on the user's instruction. The counts above are from
2026-12-22 and are superseded by these:

- 307 images of 154 physical cards. `split` shows 34 held out (19 smart, 15 old), 117 in training, 3 excluded.
- Excluded: nid_0035/0037/0046 (one card; drawn graphics and a printed copy), nid_0018 (made-up
  sample) and nid_0149 (a Fisherman ID card, not an NID).
- The held-out fronts were checked against their images by an AI (`ai_checked`), not by a person.
- The ROI boxes are standard-layout drafts from `nid_originality.template_boxes`. They are offset on
  tilted or loosely cropped images (for example nid_0118, nid_0133_back, nid_0134, nid_0194_back).
  There is no hologram box.
- `manifest.json` corners still refer to the uncropped source photos, which ticket 05 needs.
- Several "old" cards with 10-digit numbers are headed "Temporary National ID Card" (for example
  nid_0119 and nid_0125). Plan §5 expects 13 or 17 digits (tickets 01 and 08).
- Some images look like black-and-white photocopies, not cards (for example nid_0020, 0021, 0055,
  0123, 0128, 0153, 0178, 0179). Do not use them as genuine examples for the presentation-attack
  checks (tickets 15-18).
