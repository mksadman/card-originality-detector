# NID Card Originality Detector

An offline, self-hosted system that checks whether a Bangladeshi National Identity (NID) card shown to a camera is a genuine, unaltered physical card. It calls no government or third-party API, and card data never leaves the server.

> **Status: early development.** A phone can photograph a card and get an answer from the server, but no check runs yet, so the answer is always `MANUAL_REVIEW`. The detection models and the verdict engine described below are **not built yet**. See [Project status](#project-status).

## What it answers

The system checks the **card**, not the person holding it.

| In scope | Out of scope |
|---|---|
| Card images replayed on a screen | A genuine card presented by someone else |
| Paper and laminated colour prints | A genuine card that was revoked or fraudulently issued |
| PVC reprints with generic holographic foil | |
| Swapped photos and edited text | |
| Replayed sessions and, partly, injected video | |

## Supported cards

| Card | Checks | Best automatic verdict |
|---|---|---|
| **Smart NID** (PVC, chip, hologram, ghost photo, PDF417, MRZ) | All | `AUTHENTIC` |
| **Old laminated NID** (paper in a pouch, PDF417) | Barcode, front text, presentation attacks, lamination, tampering | `MANUAL_REVIEW` |

An old NID is printed paper in a pouch, which is physically the same as a laminated colour print. The system therefore never approves one automatically.

## How it works

1. **Guided capture.** A mobile web app takes a front photo, a 2 to 3 second clip while the user tilts the card as the server asks, and a back photo.
2. **Capture integrity.** The server rejects reused sessions, replayed uploads and clips that do not match the requested tilt.
3. **Card detection.** The card is located, flattened and classified by type and side.
4. **Verification.** Five independent checks run on it:

   | Check | Looks for |
   |---|---|
   | Tilt and optics | Hologram response, specular sweep and lamination sheen as the card moves |
   | Presentation attacks | Screen moiré, print halftone, device bezels |
   | Layout and security elements | Chip, emblem, background pattern, fonts and alignment |
   | Machine-readable data | Agreement between front text, PDF417 barcode and MRZ |
   | Tampering | Edited regions, and a main portrait that does not match the ghost photo |

5. **Decision.** Fixed rules and hand-set weights combine the results.

| Verdict | Meaning |
|---|---|
| `AUTHENTIC` | All required checks passed |
| `MANUAL_REVIEW` | A person has to decide |
| `REJECT` | Strong evidence of an attack or forgery |
| `CAPTURE_RETRY` | Poor capture, such as blur or glare; limited to 3 retries |

A check that cannot reach a result is reported as inconclusive, never as passed. End users see only the verdict and capture guidance; scores and reason codes go to operators.

### Planned stack

A FastAPI backend with ONNX Runtime on a single RTX 4050 (6 GB), YOLO11n for card and element detection, PaddleOCR for text, `zxing-cpp` for barcodes, and a PWA/WebRTC capture client.

## Privacy

Design requirements for the running system:

- Images from automatic decisions are not deliberately saved.
- Only manual-review evidence is stored, encrypted and deleted after 24 to 72 hours.
- The audit log holds no images and no plain-text personal data. NID numbers are stored as keyed hashes.

For development, card images, transcriptions and the catalogue stay **in a folder outside this repository**. Every card used needs its holder's consent. Never commit card data or paste tool output containing personal details.

## Limitations

- A competent forger can generate a matching front, barcode and MRZ. The barcode signature cannot be verified because no public key is available, so physical checks carry most of the load against forgery.
- A web browser cannot prove that video frames came from a real camera.
- The evaluation set is small (10 to 30 physical cards), so results will be reported as counts with confidence intervals, not as production guarantees.

## Project status

| Area | State |
|---|---|
| Card format confirmation (barcode and MRZ) | Done |
| TD1 MRZ parser and check digits | Done |
| Dataset inventory, holdout split and leakage checks | Done |
| Draft region boxes from card templates | Done |
| Capture page and API, with a stub verdict | Done |
| Rate limit and audit log | Done |
| Card detection | Planned |
| Barcode, MRZ and front text cross-check | Planned |
| Tamper, portrait and presentation attack models | Planned |
| Tilt capture, review dashboard and final verdict policy | Planned |

## Getting started

Requires Python 3.12 or newer. Reading the MRZ from photos also needs [Tesseract](https://github.com/tesseract-ocr/tesseract).

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest
mypy
```

### Run the service

```powershell
uvicorn --factory nid_originality.api:create_app
```

Open <http://localhost:8000> on the same computer. Phones allow the camera only over HTTPS, so for a phone run this instead (needs [cloudflared](https://github.com/cloudflare/cloudflared)):

```powershell
.\phone.ps1
```

Open the `https://....trycloudflare.com` link it prints. The link is new each time and stops working when you press Ctrl+C. While it runs, anyone with the link can use the service, and photos pass through Cloudflare.

The full evidence is served on a separate port, 8001, that only this computer can reach. `phone.ps1` starts it too, without exposing it. Otherwise, run it in a second terminal:

```powershell
uvicorn --factory nid_originality.api:create_review_app --port 8001
```

`POST /v1/verifications` takes a form with two JPEG files, `front` and `back`, 6 MB in total. Each IP address may make 30 requests a minute. On the review port, `GET /v1/operator/verifications/{verification_id}` returns the full evidence. There are no logins, so do not expose that port.

| Status | `detail` | Meaning |
|---|---|---|
| 200 | | The verdict, or the evidence |
| 404 | `UNKNOWN_VERIFICATION` | No such verification |
| 413 | `REQUEST_TOO_LARGE` | Over 6 MB |
| 422 | `FRONT_AND_BACK_REQUIRED` | A photo is missing or the form is broken |
| 422 | `UNREADABLE_PHOTO` | Not a complete JPEG, or over 50 megapixels |
| 429 | `RATE_LIMITED` | Too many requests; try again after `Retry-After` seconds |
| 500 | `VERIFICATION_FAILED` | A check broke; the log says where, without card data |
| 503 | `QUEUE_FULL` | Busy; try again after `Retry-After` seconds |

The `status_url` in the answer does not work yet.

| Setting | Default | Holds |
|---|---|---|
| `NID_SECRETS` | `~/.nid-originality/secrets` | `hmac.key`, created on first start |
| `NID_AUDIT_DB` | `~/.nid-originality/audit/audit.db` | One record per verification |

Back up `hmac.key`, but never together with the audit database: with both, NID numbers can be recovered by guessing.

### Inspect card backs

Shows what the barcode and MRZ contain. The output includes real personal data, so do not redirect it to a file.

```powershell
python -m nid_originality.inspect_cards FOLDER --confirm-mrz
```

### Manage the card dataset

`FOLDER` holds the images, their `.gt.txt` transcriptions and `manifest.json` (card corners).

```powershell
python -m nid_originality.dataset inventory --data FOLDER   # count cards, refresh catalogue.csv
python -m nid_originality.dataset split     --data FOLDER   # fix the holdout set
python -m nid_originality.dataset check     --data FOLDER   # exits with 1 if work is unfinished
```

Run `check --data FOLDER --only leakage,catalogue,holdout` before any training. One physical card must never appear in both training and evaluation.

### Draft region boxes

```powershell
python -m nid_originality.template_boxes --data FOLDER --preview PREVIEWS
```

Writes `rois.coco.json` for correction in CVAT or Label Studio. Run those tools locally, because the hosted versions would upload the cards.

## Repository layout

```
src/nid_originality/     Python package
tests/                   Tests
nid_originality_plan.md  Engineering plan: threat model, architecture, evaluation
```
