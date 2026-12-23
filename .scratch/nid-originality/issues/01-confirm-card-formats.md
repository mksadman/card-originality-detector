# 01: Confirm card formats

**What to build:** a command that takes a folder of real card-back photos, decodes the PDF417 barcode and shows the MRZ lines, so the format assumptions the machine-readable checks depend on are settled with evidence. A person must supply the cards and transcribe or confirm MRZ text. See plan §11, Phase 0.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Several real Smart NIDs and several real Old NIDs have been decoded; the number tried and the number decoded are recorded
- [x] It is recorded whether the Smart NID `<pin>` holds the 10-digit NID or a 17-digit PIN
- [x] It is recorded how the 10-digit NID is encoded in the TD1 document-number field, including overflow and check digits
- [x] The Old NID barcode payload schema is recorded
- [x] The encoding and length of `<ds>` are recorded, and whether a verification key is obtainable
- [x] DOB formats in front text, PDF417 and MRZ are recorded
- [x] Every "To verify" row in plan §11 is updated, along with any plan text the findings contradict
- [x] Findings contain no real names, NID numbers or other personal data
- [x] Decoding runs locally and writes no decoded personal data to disk

## Comments

### 2026-12-22: command built, real cards still needed

The command exists and is tested on synthetic card backs only. No real card has been decoded, so every evidence box above is still open.

Put back photos of one card type, one photo per card so the totals count cards, in a folder **outside this repo** (JPEG or PNG, not HEIC), then run from the repo root in a normal terminal:

```powershell
.venv\Scripts\python -m pip install -e .   # once
.venv\Scripts\python -m nid_originality.inspect_cards C:\path\to\smart-backs --confirm-mrz
.venv\Scripts\python -m nid_originality.inspect_cards C:\path\to\old-backs
```

- The output shows real values. Do not redirect it to a file, paste it here or into an AI chat, or run it from an AI agent's terminal.
- With `--confirm-mrz`, compare each line with the card. Press Enter if it is right, or type all three lines. OCR can misread characters that no check digit covers, such as the name line.

Record formats only, never values:

| Question | Smart NID | Old NID |
|---|---|---|
| Photos tried / PDF417 decoded | | |
| Barcode field names, order and lengths | | |
| `<pin>` length, and whether it equals the number on the front | | n/a |
| MRZ document number: length, overflow, check digits pass, equals front number? | | n/a |
| `<ds>` length and alphabet; is a verification key obtainable, and from whom? | | |
| DOB format on front / in PDF417 / in MRZ | | |

### 2026-12-23: Smart NID backs decoded

79 scans tried, 8 PDF417 decoded. All 8 MRZs read with check digits passing. Formats are in plan §11.

Still open: Old NID cards and payload schema, whether a signature verification key is obtainable, and the DOB format on the front.

## Answer

Smart NID backs: 79 tried, 8 decoded. Old NID backs: 62 tried, 5 decoded (4 laminated, 1 temporary card). No signature key is available. Formats are recorded in plan §11.

Open for a later decision: temporary National ID cards are not covered by the plan.
