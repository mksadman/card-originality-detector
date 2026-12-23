# Bangladeshi NID Card Originality Detection System — Engineering Plan

## 1. Executive Summary & Confirmed Requirements

This plan specifies a **strictly offline, self-hosted** originality detection system for Bangladeshi National Identity (NID) cards. It checks whether the physical card presented to the camera is genuine and unaltered, without calling external government APIs (e.g., EC / Porichoy) and without sending PII to third-party cloud services.

| Dimension | Agreed Design Decision |
|---|---|
| **Supported Cards** | **Smart NID** (PVC, chip, OVD hologram, ghost photo, PDF417, TD1 MRZ) — full verification. **Old Laminated NID** (laminated paper, watermark, barcode) — machine-readable and presentation-attack checks, best automatic verdict capped at `MANUAL_REVIEW` (see §7.3) |
| **Capture Channel** | **Mobile-first Web (PWA / WebRTC)** guided live capture: Front still + server-challenged Front tilt clip (2–3 s) + Back still |
| **Verification Scope** | **Strictly card originality** (no holder selfie match; internal Smart NID portrait ↔ ghost photo comparison included) |
| **External APIs** | **None** — physical, optical, forensic, and machine-readable cross-verification only |
| **Data Assets** | ~160 original NID static images/scans, low thousands of synthetic cards, physical access to 10–30 consenting cards for live tilt clips & physical attack instruments |
| **Deployment & Hardware** | Lightweight on-device capture guidance + self-hosted Python backend on **1× RTX 4050 (6 GB VRAM)** |
| **Decision Contract** | `AUTHENTIC` / `MANUAL_REVIEW` / `REJECT` + `CAPTURE_RETRY` (capped), with per-pillar status, risk scores & reason codes for operators; minimal verdict + guidance for the end-user client |
| **Privacy & Retention** | No intentional persistence of images for automatic decisions; **24–72 h auto-purging encrypted vault** only for `MANUAL_REVIEW` evidence |

---

## 2. Threat Model

The system is only as strong as the attacks it is designed against. Every pillar in §5 maps back to a row here.

| # | Attack | In scope | Primary defenses | Residual risk |
|---|---|---|---|---|
| A1 | **Screen replay** (card image on phone / laptop / monitor) | Yes | P2 (moiré, RGB sub-pixel grid, bezel), P1 (no physical specular / OVD response) | Low |
| A2 | **Paper colour print** (matte / glossy, cut to size) | Yes | P1 (no PVC sheen, no OVD), P2 (halftone, flat reflectance) | Low for Smart NID |
| A3 | **Laminated colour print** | Yes | Smart NID: P1 (no OVD), P3 (chip), P4. Old NID: P4 only | **High for Old NID** — a genuine Old NID is itself printed paper in a pouch (§7.3) |
| A4 | **PVC reprint with generic holographic foil** | Yes | P1 (OVD *spatial pattern & location* vs. template, not just "some shimmer"), P3 (chip, fonts, emblem) | Medium |
| A5 | **Physical photo swap / re-lamination** | Yes | P5 (portrait boundary forensics, portrait ↔ ghost), P1 | Medium (a forger may swap both photos) |
| A6 | **Digitally edited card, printed and presented** | Yes | P4 (cross-field contradiction), P3 (font/baseline), P5 (tamper net trained on print-recaptured edits) | Medium — PDF417 and MRZ are public formats a competent forger can regenerate |
| A7 | **Frame injection** (virtual camera, pre-recorded clip, direct API POST) | Partially | Capture-integrity layer (§4): one-time session nonce, randomised tilt challenge, frame continuity & timing checks | **Medium** — a browser cannot attest that frames came from a physical camera; a native app with device attestation is future work |
| A8 | **Session replay** (resubmitting a previously accepted payload) | Yes | One-time nonce bound to session, payload hash de-duplication | Low |
| A9 | **Threshold probing** (repeated retries to learn what passes) | Yes | Retry cap, minimal client response, rate limiting per IP | Low |
| — | Genuine card presented by an impostor | **Out of scope** | Requires holder selfie / liveness match | — |
| — | Genuine but revoked / fraudulently issued card | **Out of scope** | Requires EC database lookup | — |

---

## 3. System Architecture

```mermaid
flowchart TB
    subgraph Client["Mobile-First Web Capture Client (PWA / WebRTC)"]
        C0["Session Start<br/>Receives nonce + random tilt challenge"]
        C1["Camera Stream & Overlay Guide"]
        C2["On-Device Pre-Checks (WASM/Canvas)<br/>4-Corner Lock · Blur · ROI Glare · Tilt Tracking · Optional Barcode Pre-Read"]
        C3["Payload Packager<br/>Front Still + 8-10 Tilt Keyframes + Back Still<br/>+ Frame Timestamps & Indices + Nonce"]
        C0 --> C1 --> C2 --> C3
    end

    subgraph Backend["Self-Hosted Private Backend (FastAPI + GPU Worker on RTX 4050 6GB)"]
        API["FastAPI Gateway<br/>TLS · Per-IP Rate Limit · Size Cap · In-Memory Body"]
        INT["Capture-Integrity Check<br/>Nonce · Challenge Match · Frame Continuity · Replay Hash"]
        Q["Bounded Job Queue (1-2 GPU workers)"]

        subgraph Pipeline["Verification Engine"]
            P0["Stage 0: Quality Gate, 4-Corner Dewarp & Router<br/>Smart/Old x Front/Back + UNKNOWN · Side Check · Template Version"]
            P1["Pillar 1: Live Tilt & Optical Physics<br/>OVD Spatial Response · Specular Sweep · Lamination Sheen"]
            P2["Pillar 2: Presentation Attack Detection<br/>Screen Moiré · Print Halftone · Bezel / Edge"]
            P3["Pillar 3: Layout & Security Elements<br/>Chip · Shapla Emblem · Guilloché Spectrum · Fonts · Watermark"]
            P4["Pillar 4: Machine-Readable Cross-Consistency<br/>Front OCR <-> PDF417 <-> TD1 MRZ"]
            P5["Pillar 5: Tamper & Portrait Forensics<br/>Tamper Heatmap · Portrait <-> Ghost"]
        end

        Fusion["Stage 6: Policy Engine<br/>Retry Cap · Hard Vetoes · Review Triggers · Weighted Risk Score"]
        API --> INT --> Q --> P0
        P0 --> P1 & P2 & P3 & P4 & P5
        P1 & P2 & P3 & P4 & P5 --> Fusion
    end

    subgraph Storage["Audit & Review Layer"]
        Audit["Pseudonymous Audit DB<br/>Verdict · Scores · Reason Codes · HMAC(NID)<br/>Model Hashes · Policy Version — no images, no plaintext PII"]
        Vault["Encrypted Review Vault (AES-256-GCM, 24-72h TTL)<br/>Manual Review Crops & Heatmaps Only"]
        ReviewUI["Reviewer Dashboard (local port only)"]
        Status["Status Endpoint"]
        Vault --> ReviewUI --> Status
    end

    C3 -- "HTTPS (memory only)" --> API
    INT -- "INTEGRITY_FAIL -> REJECT" --> Audit
    Fusion -- "AUTHENTIC / REJECT / RETRY (release buffers)" --> Audit
    Fusion -- "MANUAL_REVIEW" --> Vault
    Fusion -- "MANUAL_REVIEW" --> Audit
```

---

## 4. Guided Mobile-Web Capture Protocol (PWA / WebRTC)

Live optical cues (Smart NID hologram shift, PVC/laminate specular glare) cannot be recovered from a single flat photo, so the capture flow is the first line of defense. Client-side checks are **UX helpers only**: every check that matters for the verdict is repeated on the server, because the client can be bypassed (A7).

### 4.1 Capture Sequence (~10–15 seconds total)

0. **Session start**: the client requests a session; the server returns a one-time `nonce` (valid ~2 minutes) and a **random tilt challenge** (e.g., "tilt top away, then tilt right" — two moves drawn from {top-away, top-toward, left, right}).
1. **Front Still Capture**:
   - Viewport shows an ISO ID-1 aspect-ratio guide frame. Camera is requested at **1920×1080** (`getUserMedia` constraints); where supported (Android Chrome), the still is taken with `ImageCapture.takePhoto()` at full sensor resolution.
   - Auto-capture once: all 4 corners inside the frame, effective **card width ≥ 1000 px**, Laplacian variance above the sharpness threshold, and **no blown-out glare on the portrait, ID number, or text ROIs**. Glare on the hologram ROI is allowed (Pillar 1 needs it).
   - If the device cannot deliver ≥ 1000 px card width (e.g., 720p-only browsers), the client shows "move closer" guidance; if still impossible, the session ends with `DEVICE_UNSUPPORTED` rather than sending a low-quality capture.
2. **Front Challenged Tilt Clip (2.5–3.0 s)**:
   - On-screen animation shows the requested challenge moves (~15°–20° each).
   - Client tracks quad deformation and samples **8–10 sharp keyframes**, cropped to the card plus a 10 % margin (the margin keeps screen bezels visible for Pillar 2), downscaled to ~1280 px card width, JPEG q≈85.
   - Each keyframe carries its capture timestamp and frame index. The server verifies (a) timestamps are monotonic with plausible spacing, (b) consecutive frames differ by small, continuous homographies (no cuts), and (c) the observed tilt sequence matches the issued challenge.
   - Tilt angle is estimated from the homography with an **assumed field of view** (browsers do not expose camera intrinsics), so it is treated as approximate; the threshold is set on recorded genuine sessions.
   - Torch: optionally enabled on Android Chrome in low light; iOS Safari relies on ambient light.
   - `DeviceOrientationEvent` deltas are attached as advisory telemetry only (on iOS this requires `DeviceOrientationEvent.requestPermission()`).
3. **Back Still Capture**:
   - Focus on crisp readability of the **PDF417 barcode** (both card types) and the **3-line TD1 MRZ** (Smart NID).
   - Optional client-side `zxing-wasm` pre-check: if the barcode does not decode, prompt an immediate re-snap.

### 4.2 Payload & Transport Budget

| Item | Target |
|---|---|
| Total upload per session | **≤ 3 MB** (stills uploaded as soon as captured; tilt frames streamed during the clip) |
| Server request size cap | 6 MB (larger requests rejected before decoding) |
| Transport | HTTPS with a browser-trusted certificate (required for camera access on phones; for LAN demos use a real domain or tunnel) |

### 4.3 Platform Notes
- iPhones with several rear lenses may default to a lens that focuses poorly at card distance; the client enumerates devices and prefers the main wide lens, with a manual switch.
- Guidance strings (`"GLARE_ON_BARCODE"`, `"INSUFFICIENT_TILT"`, `"MOVE_CLOSER"`, …) are shown in **Bangla and English**.

---

## 5. Card-Specific Verification Pillars (Defense-in-Depth)

**Stage 0** detects the 4 corners, rectifies the card to a canonical resolution (`1280 × 807 px` for both card types, ISO ID-1 proportion), and routes it into `SMART_FRONT`, `SMART_BACK`, `OLD_FRONT`, `OLD_BACK`, or **`UNKNOWN`** (passport, driving licence, unsupported card version, or anything else). It also checks that the side matches the requested step (front shown when back was asked → `CAPTURE_RETRY`) and records the detected **template version**, since print layouts differ between issuance batches.

Every pillar returns, for each check: a **status** (`PASS` / `FAIL` / `INCONCLUSIVE` / `NOT_APPLICABLE`), a **risk score in [0, 1] where higher always means more suspicious**, and reason codes. `INCONCLUSIVE` (e.g., hologram ROI fully occluded, ghost face not detected) is never silently treated as `PASS`.

| Verification Pillar | Smart NID (PVC) Checks | Old Laminated NID (Paper + Pouch) Checks |
|---|---|---|
| **Pillar 1: Live Tilt & Optical Physics** | • **OVD / hologram response**: inside the template-defined OVD region (aligned per frame via homography), measure HSV hue/saturation/luminance change across tilt keyframes and compare the **spatial pattern** of the change against the genuine response profile learned from real cards. Generic holographic foil shimmers too, so the *where* and *how* of the response matter, not only its magnitude.<br>• **PVC Specular Sweep**: a smooth directional highlight moving consistently with the tilt direction. | • **Lamination Sheen**: specular band sweeping across the pouch during tilt.<br>• **Pouch Overhang Geometry**: translucent sealed border around the inner paper.<br>• **Matte Paper Rejection**: rejects unlaminated printouts.<br>• *Limitation*: does **not** separate a laminated colour print from a genuine card (A3). |
| **Pillar 2: Presentation Attack Detection (PAD)** | • **Screen Replay**: FFT moiré & sub-pixel RGB grid, unnatural edge contrast, bezel/frame context in the outer margin.<br>• **Colour Print / Inkjet**: halftone dot patterns, micro-texture loss, flat reflectance across tilt frames. | • **Screen Replay**: same FFT/moiré + multi-frame PAD classifier.<br>• **Plain Paper Copy**: paper fibre texture without lamination boundary or glossy reflection. |
| **Pillar 3: Layout, Typography & Security Elements** | • **EMV Chip Pad**: presence, aspect ratio, metallic specular gradient, geometric anchor.<br>• **Guilloché Spectrum**: high-frequency energy of the background line pattern in non-text zones, compared to genuine cards (low-resolution fakes and photocopies lose it). *Microtext is not checked: at ~15 px/mm after JPEG compression it is not resolvable from phone captures.*<br>• **Fixed Anchors & Fonts**: Shapla emblem, header text, Bangla & English label geometry, `NID No.` font metrics, digit spacing (3-3-4) and baseline. | • **Shapla Background Watermark**: presence/contrast of the faint central watermark (treated as a weak signal: often low-contrast under lamination).<br>• **Header & Seal Anchors**: header layout, signature/seal region on back.<br>• **Font & Alignment Consistency**: pasted fonts or misaligned baseline/kerning on edited fields. |
| **Pillar 4: Machine-Readable Cross-Consistency** | • **PDF417 Decode (Back)** via `zxing-cpp`: parse the structured payload.<br>• **ICAO 9303 TD1 MRZ (Back)**: parse 3×30 lines, validate all 7-3-1 check digits, **including the long-document-number overflow rule** (`<` in the check-digit position, remaining digits and check digit continued in the optional data field).<br>• **Cross-Match**: compare Front OCR, PDF417, and MRZ **only on fields confirmed to be shared** in Phase 0 (§11) — e.g., DOB and normalized English name across all three; the NID number only between sources that actually carry the same number.<br>• **`<ds>` field**: no issuer public key is available, so structural checks only (present, expected encoding/length), reported as *not cryptographically verified*.<br>• **Format Rules**: 10-digit Smart NID number, valid calendar DOB. | • **PDF417 Decode (Back)** via `zxing-cpp` with an Old-NID-specific payload parser (schema confirmed in Phase 0; not assumed identical to Smart NID).<br>• **Cross-Match**: Front OCR ↔ PDF417 (NID number, English name, DOB).<br>• **Format Rules**: 13- or 17-digit legacy number; for 17-digit numbers, the first 4 digits must equal the birth year. |
| **Pillar 5: Tamper & Portrait Forensics** | • **Portrait ↔ Ghost Photo**: face embeddings from the main portrait and the ghost image; similarity compared to the distribution measured on genuine cards. The ghost image is small and low-contrast, so a mismatch is a **review trigger, not an automatic reject**.<br>• **Tamper Localization Heatmap**: noise-residual / SRM forensic net over high-risk ROIs (portrait boundary, Name, Father/Mother, DOB, ID NO). | • **Photo-Paste / Re-lamination**: edge discontinuity, shadow/thickness artifact, noise-residual mismatch around the portrait border.<br>• **Text Field Tamper Heatmap**: local inconsistency around Name, DOB, ID NO. |

> [!IMPORTANT]
> **What Pillar 4 can and cannot prove.** PDF417 and the TD1 MRZ are public formats and the 7-3-1 check-digit algorithm is public, so a competent forger can generate a consistent front, barcode, and MRZ. Pillar 4 reliably catches **careless forgeries and field edits that were not propagated** to every source. Only verifying the `SG` signature, for which no key is available, would make the machine-readable layer resistant to a deliberate forger. The physical pillars (1–3) carry the main burden against A4–A6.

### 5.1 Card Wear
Old laminated cards are often 10+ years old: scratched, faded, partly delaminated. Genuine worn cards are deliberately included in the genuine training and evaluation sets, and wear-like augmentations (scratches, fading, bubble/peel artifacts) are applied so that wear alone does not trigger PAD or tamper findings.

---

## 6. RTX 4050 (6 GB VRAM) Model Stack, Memory & Training Budget

All GPU models run via **ONNX Runtime (`CUDAExecutionProvider`, FP16)** in a single process sharing one CUDA context, with `gpu_mem_limit` set per session and `arena_extend_strategy = kSameAsRequested` to prevent arena growth. Deterministic/classical workloads run on CPU.

### 6.1 Inference Stack

| Component | Model / Library | Device | Est. VRAM | Est. Latency |
|---|---|---|---|---|
| **4-Corner Detector & Router** | `YOLO11n-pose` (4 corners; classes: Smart/Old × Front/Back + `UNKNOWN`) | GPU | ~160 MB | ~20 ms |
| **ROI Security Element Detector** | `YOLO11n` (portrait, ghost, chip, hologram, emblem, barcode, MRZ, text boxes) — falls back to template coordinates after dewarping | GPU | ~160 MB | ~20 ms |
| **English & Digit OCR** | `PaddleOCR v4 mobile` (det + EN rec) on cropped ROIs | GPU | ~600 MB | ~250 ms |
| **Bangla OCR** *(optional, last)* | Bangla CRNN / SVTR-tiny trained on synthetic text lines | GPU | ~200 MB | ~100 ms |
| **Multi-Frame PAD Classifier** | `ConvNeXt-Tiny` or `MobileViT-S`, RGB + FFT dual-branch (still + 6–8 tilt frames) | GPU | ~350 MB | ~180 ms |
| **Tamper Localization Net** | SRM filter + `ResNet34` / `SegFormer-B0` decoder (512×320 crop + ROI patches) | GPU | ~650 MB | ~150 ms |
| **Genuine-Manifold Features** | `DINOv2-S` patch embeddings for guilloché / chip / OVD anomaly distance | GPU | ~150 MB | ~40 ms |
| **Portrait ↔ Ghost Matcher** | InsightFace `w600k_mbf` (MobileFaceNet) | GPU | ~120 MB | ~25 ms |
| **PDF417 & MRZ** | `zxing-cpp` + custom ICAO TD1 parser & check-digit validator | CPU | 0 | ~40 ms |
| **Tilt Physics, OVD & Guilloché** | OpenCV (per-frame homography, HSV/specular delta maps, FFT) | CPU | 0 | ~300 ms |
| **Policy Engine** | Deterministic rules + hand-set weighted score | CPU | 0 | < 5 ms |
| **TOTAL** | 1–2 concurrent GPU jobs | **RTX 4050 6 GB** | **≤ 4.5 GB peak** | **~1.2–2.0 s compute** |

### 6.2 Training Compute Budget (single RTX 4050)

Rough estimates per training run with pretrained weights and a few thousand images. Training runs one at a time on the single GPU, mostly overnight.

| Model | One run | Notes |
|---|---|---|
| Corner detector / router (`YOLO11n-pose`) | 1–3 h | Synthetic cards composited on random backgrounds give free labels; fine-tune on real |
| ROI detector (`YOLO11n`) | 1–3 h | Same synthetic pipeline |
| PAD classifier | 1–4 h (minutes with a frozen backbone) | Cross-validation multiplies this; see below |
| Tamper net | 2–5 h | Generator produces masks automatically |
| Bangla OCR | 12–48 h | Most expensive and least valuable; trained last, if at all |
| Face matcher, English OCR, DINOv2 | 0 | Pretrained, used as-is |
| Policy engine | seconds | Rules and weights, no training |

**One full pass ≈ 1–2.5 GPU-days** (under 1 day without Bangla OCR); budget **3–4×** for reruns and ablations. Leave-one-card-out cross-validation on 20 cards means 20 PAD trainings, so cross-validation uses a **frozen backbone with a trained head** or **5 card-grouped folds**.

---

## 7. Data Strategy & Anti-Shortcut-Learning Protocol

> [!CAUTION]
> **The #1 failure mode with this dataset (~160 originals + low-thousands synthetics)**: a binary network trained on `real photos` vs. `synthetic renders` learns **capture-domain shortcuts** ("camera noise + natural light = real; clean graphics = fake"). It scores ~99.9 % on validation and **fails completely** on real printed counterfeits or screen replays.

### 7.1 Data Inventory (before any training)
- Count the ~160 originals by **card type × side**, and record which images are **front/back pairs of the same card** (Pillar 4 evaluation needs pairs).
- Record provenance and consent status for every real image.

### 7.2 Card-Level Splits & Evaluation Protocol (Zero Leakage)
- Group all images, crops, and tilt frames by **physical card**. A card never appears in both training and evaluation.
- **Static holdout**: 30–40 of the ~160 originals (stratified Smart/Old), used only to measure Stage 0, OCR, and Pillar 4 accuracy.
- **Physical cards (10–30)**: too few for a fixed train/calibration/test split. Use **card-grouped cross-validation** (leave-one-card-out or 5 grouped folds): in each fold, models and thresholds are fit on the other cards and evaluated on the held-out card. Thresholds are **never** chosen on the cards they are evaluated on. If ≥ 20 cards are available, additionally keep 3–5 cards fully untouched for a final check.

### 7.3 Old NID Policy
A genuine Old NID is printed paper sealed in a pouch — physically the same construction as a laminated colour print (A3). The system therefore **never auto-approves an Old NID**: the best automatic verdict is `MANUAL_REVIEW` (configurable via `OLD_NID_MAX_VERDICT`), while `REJECT` still applies for hard-veto evidence (barcode contradiction, screen replay, unlaminated print, 17-digit prefix mismatch). This residual risk is reported explicitly rather than hidden in an average.

### 7.4 Controlled Physical Recapture Collection (10–30 Consenting Cards)
For each card (with written consent and access controls):
- **Genuine captures**: 3+ phone models (budget Android & iPhone), 3 lighting environments (daylight, warm indoor, fluorescent), 2 backgrounds, full guided sessions with varied tilt challenges. Include old and worn cards.
- **Physical attack instruments (real hard negatives)**:
  - **Screen replay**: card image on laptop LCD, OLED phone, matte monitor.
  - **Paper print**: colour laser/inkjet on matte and glossy paper, cut to size.
  - **Laminated print**: colour print sealed in a standard pouch.
  - **PVC / altered mockups** (if authorised): photo-overlaid or altered cards, optionally with generic holographic foil.
  - **Print-recaptured digital edits**: a subset of the tampered images from §7.5 printed and captured through the normal flow, so the tamper net sees edits that survived printing.

### 7.5 Role of Synthetic Cards
- **Pre-training geometric & OCR models**: corner detection, ROI localization, OCR alignment — where layout and text variation matter more than sensor noise.
- **Tampered-real hard negatives (Pillar 5)**: take the training originals and programmatically tamper **1–2 localized regions** (face swap in the portrait, 2-digit DOB/ID edits, mismatched font patch, blurred guilloché behind text) while keeping the rest of the genuine image. The net segments *only the edited pixels*. Because pure digital splice traces do not survive print → recapture, the training set mixes (a) digital edits, (b) edits passed through a simulated print-and-scan pipeline, and (c) the physically print-recaptured subset from §7.4.
- **Symmetric degradation**: real and synthetic crops both pass through randomized ISP augmentations (lens blur, chromatic aberration, shot noise, colour-temperature jitter, JPEG re-compression) so pixel noise cannot reveal the source.

### 7.6 Anomaly Modeling on Real Originals
Visual security features (guilloché spectrum, OVD response profile, chip texture) are scored as **distance to the genuine manifold** (Mahalanobis / cosine distance on DINOv2-S patch embeddings or hand-crafted feature banks), calibrated only on genuine physical cards, rather than relying on synthetic-vs-real classification.

### 7.7 Annotation Plan
| Label | Source | Tool |
|---|---|---|
| Card corners, type, side | Automatic for synthetics; manual on all real images | CVAT or Label Studio |
| ROI boxes (portrait, ghost, chip, hologram, emblem, barcode, MRZ, text fields) | Automatic for synthetics; manual on real originals; template coordinates after dewarping as fallback | CVAT or Label Studio |
| Text transcriptions (English fields) | Manual on the static holdout only (for OCR accuracy) | Spreadsheet keyed by card ID |
| Tamper masks | Automatic from the tamper generator | — |
| Attack type per capture session | Recorded at capture time by the collector app | Collector app metadata |

---

## 8. Decision Policy & Output Contract

The policy engine separates **capture quality** from **fraud risk**, so genuine users with shaky hands or dim lighting are asked to retry rather than branded as fraudsters. Learned fusion (LightGBM / calibrated regression) is deliberately **not** used: only the 10–30 physical cards produce complete sessions with every pillar score, which is far too little to train a fusion model without overfitting. Rules and hand-set weights are also easier to explain and audit.

### 8.1 Decision Waterfall
0. **Capture integrity** (before any model runs): invalid/expired/reused nonce, tilt sequence not matching the challenge, discontinuous or implausibly timed frames, or a payload hash already seen → **`REJECT`** with `INTEGRITY_FAIL_*`.
1. **`CAPTURE_RETRY`** (no fraud penalty):
   - Missing corners, excessive blur, glare over portrait/ID/barcode, unreadable PDF417, wrong side, `UNKNOWN` card class, or insufficient tilt.
   - Returns actionable guidance (`"GLARE_ON_BARCODE"`, `"INSUFFICIENT_TILT"`, `"IMAGE_TOO_BLURRY"`, `"WRONG_SIDE"`, …).
   - **Capped at 3 retries per session.** After the cap → `MANUAL_REVIEW` with `CAPTURE_ATTEMPTS_EXHAUSTED` (prevents a forger from hiding a contradictory barcode behind endless glare).
2. **`REJECT` — hard vetoes** (deterministic, high confidence):
   - Sharp, high-confidence Front OCR **contradicts** PDF417 or MRZ on a shared field (after OCR-confusion tolerance, e.g., `O/0`, `I/1`, `B/8`).
   - Sharp, high-confidence MRZ fails ICAO check digits after confusion tolerance.
   - 17-digit Old NID prefix ≠ birth year.
   - High-confidence screen replay (moiré + no specular/OVD change + bezel) or unlaminated paper print.
3. **`MANUAL_REVIEW` triggers**:
   - Portrait ↔ ghost similarity below the genuine-distribution threshold.
   - Localized tamper peak above threshold without a supporting hard veto.
   - Any pillar `INCONCLUSIVE` on a check required for `AUTHENTIC`.
   - Card is an Old NID (§7.3).
4. **Weighted risk score** (Smart NID only reaches this step): hand-set weights over pillar risk scores, with thresholds chosen per fold during cross-validation (§7.2):
   - `risk < T_low` → **`AUTHENTIC`**
   - `T_low ≤ risk < T_high` → **`MANUAL_REVIEW`**
   - `risk ≥ T_high` → **`REJECT`**

### 8.2 Client Response (end-user app)
The end-user client receives only what it needs to act. Pillar scores and reason codes are withheld because they tell an attacker what to fix (A9).

```json
{
  "verification_id": "ver_01J...",
  "verdict": "MANUAL_REVIEW",
  "capture_guidance": null,
  "retries_remaining": 2,
  "status_url": "/v1/verifications/ver_01J.../status"
}
```

### 8.3 Operator Response (local review port only, no login)

```json
{
  "verification_id": "ver_01J...",
  "verdict": "MANUAL_REVIEW",
  "card_type": "SMART_NID",
  "template_version": "smart_v1",
  "overall_risk_score": 0.48,
  "pillars": {
    "optical_tilt":            { "status": "PASS",         "risk": 0.38, "reason_codes": ["WEAK_HOLOGRAM_RESPONSE"] },
    "presentation_attack":     { "status": "PASS",         "risk": 0.18, "reason_codes": [] },
    "layout_security":         { "status": "PASS",         "risk": 0.22, "reason_codes": [] },
    "machine_readable":        { "status": "PASS",         "risk": 0.02, "reason_codes": [] },
    "tamper_portrait":         { "status": "INCONCLUSIVE", "risk": 0.55, "reason_codes": ["PORTRAIT_BOUNDARY_NOISE_ANOMALY", "GHOST_FACE_LOW_QUALITY"] }
  },
  "machine_readable_checks": {
    "pdf417_decoded": true,
    "mrz_decoded": true,
    "mrz_checksum_valid": true,
    "sg_signature": "NOT_CRYPTOGRAPHICALLY_VERIFIED",
    "front_back_dob_match": true,
    "front_back_name_match": true,
    "portrait_ghost_similarity": 0.41
  },
  "model_versions": { "router": "sha256:…", "pad": "sha256:…", "tamper": "sha256:…" },
  "policy_version": "2026.12-r1",
  "review_vault_ref": "rev_9f82a..."
}
```

### 8.4 Manual Review Lifecycle
- `MANUAL_REVIEW` is asynchronous: the caller polls `status_url`.
- A reviewer resolves the case as `AUTHENTIC` or `REJECT` within the TTL; the decision and its time are written to the audit log. There are no logins, so the log does not show who decided.
- If the TTL expires unreviewed, the status becomes `REVIEW_EXPIRED`, evidence is purged, and the caller must start a new session.
- Reviewer decisions are **not** retained with images for training by default. Retaining labelled evidence requires a separate, explicit consent flag — a deliberate trade-off between privacy and model improvement.

---

## 9. Privacy, Security & Retention Architecture

- **No intentional persistence**: the request body is read directly into a size-capped `bytearray` (avoiding Starlette's `UploadFile`, which spools uploads larger than ~1 MB to a temporary file on disk). Buffers are overwritten and released after `AUTHENTIC`, `REJECT`, or `CAPTURE_RETRY`. Python and native libraries may still hold transient copies, so this is a best-effort guarantee; the host runs with **swap disabled or encrypted**.
- **Logging**: a logging filter strips OCR text, decoded barcode payloads, and NID numbers from logs and tracebacks.
- **Pseudonymous audit log**: `verification_id`, timestamp, `card_type`, `template_version`, verdict, pillar statuses & scores, reason codes, model hashes, policy version, and **`HMAC-SHA256(secret_key, normalized_NID)`** for duplicate/velocity checks. A plain salted hash is not used: NID numbers have a small search space and can be brute-forced once the salt is known, and per-record salts would break duplicate detection. The HMAC key is stored separately from the database. These records are still pseudonymous personal data and follow the same retention policy.
- **Encrypted manual-review vault (24–72 h)**:
  - Used **only** for `MANUAL_REVIEW`.
  - Stores dewarped front/back stills, selected tilt keyframes, and the tamper heatmap, encrypted with **AES-256-GCM** (per-record data key wrapped by a local key file created on first start).
  - Hourly sweeper hard-deletes expired records; reviewers view images through short-lived links on the local review port, and each view is logged with the case and time.
- **API security**: this is a demo system, so there are no API keys, logins or roles. The public port serves capture, verdicts and `status_url`, with rate limiting per IP and a request size cap. The operator response, review pages, images and decisions are served on a separate port that listens only on the computer running the service and must never be exposed through the tunnel.

---

## 10. Legal, Ethics & Consent

- Written consent from every person whose card is imaged or recorded; consent covers purpose, retention, and withdrawal.
- Documented provenance for the ~160 original images.
- **Written authorisation** from the assignment owner before producing physical attack instruments (laminated prints, PVC mockups) of identity documents. Instruments are inventoried, stored securely, and destroyed after evaluation.
- Synthetic card generators and tampered images are kept access-controlled, as they could be misused to produce forgeries.

---

## 11. Phased Implementation Roadmap

### Phase 0: Format Verification, Inventory & Setup
- Decode PDF417 and MRZ from several real Smart and Old NIDs and confirm the assumptions Pillar 4 depends on:

  | Assumption | Status |
  |---|---|
  | Which number the Smart NID PDF417 holds | **Confirmed:** there is no `<pin>` tag. `NW` holds the 10-digit NID and `OL` a 17-digit number starting with the birth year |
  | How the 10-digit NID is encoded in the TD1 MRZ document-number field | **Confirmed:** ICAO overflow (9 digits, `<`, then the 10th digit and check digit in the optional field); equals `NW` |
  | Old NID barcode payload schema | **Confirmed:** XML-style tags, see below |
  | Encoding and length of the signature field, and whether a verification key is obtainable | **Confirmed:** no key is available. Smart `SG` is 88 base64 characters (64 bytes); Old `ds` varies (see below). Structural checks only |
  | DOB formats in front text, PDF417, and MRZ (century handling for MRZ `YYMMDD`) | **Confirmed:** front `DD Mon YYYY` (both types); Smart PDF417 `BR` `YYYYMMDD`; MRZ `YYMMDD`; Old PDF417 `DOB` `DD Mon YYYY`. Century comes from the front or PDF417 |

**Smart NID back, observed on 8 cards** (79 scans tried, 8 barcodes decoded):

- PDF417 payload: header `<]?` + `0x1E`, then fields separated by `0x1D`, ending in `0x04`. Each field is a 2-letter tag followed by its value. It is not XML.
- Field order and length: `NM` (name), `NW` (10 digits), `OL` (17 digits), `BR` (8 digits), `PE` (4), `PR` (4), `VA` (6), `DT` (8), `PK` (2), `SG` (88 base64), `CH` (10 hex). The meaning of `PE`, `PR`, `VA`, `DT`, `PK` and `CH` is unconfirmed.
- The barcode is printed upside down relative to the MRZ.
- MRZ: issuer and nationality `BGD`. Line 3 is the last word of the name, `<<`, then the other words (6 of 8 matched exactly; the other 2 are unexplained).
- Most existing scans are too poor to decode, so Pillar 4 needs better captures than these.

**Old NID back, observed on 4 laminated cards** (62 photos tried, 5 barcodes decoded, one of them a temporary card):

- Tags: `<pin>` (13 or 17 digits), `<name>`, `<DOB>`, `<FP>` (fingerprint data), then a variable tail: `<F>`, `<TYPE>`, `<V>`, `<rnd>`, `<ds>`.
- `pin`, `name` (ignoring case) and `DOB` matched the front on every card.
- `ds` differs between cards: a hex-encoded DER signature (92 to 94 characters), or 20 or 40 raw bytes. A parser must not expect one form.
- **Temporary National ID card** (paper, 10-digit `pin`, same tag style, no `FP`): a third card type this plan does not cover. To decide: route it to `UNKNOWN` or support it.

- Data inventory (§7.1), consent and authorisation (§10), annotation tool setup (§7.7).

### Phase 1: Deterministic Core
- PII-safe dataset manager with card-level splits.
- **Stage 0** (`YOLO11n-pose` pre-trained on synthetics, fine-tuned on real originals; `UNKNOWN` class; side check).
- **Pillar 4** (PDF417, TD1 MRZ with overflow handling, English/digit OCR, cross-match on verified shared fields, NID format validators).
- **Pillar 5a** (portrait ↔ ghost similarity; measure the genuine similarity distribution).
- Unit tests (§12).
- **Milestone 1**: end-to-end static API on the RTX 4050 with Stage 0, OCR, and Pillar 4 accuracy measured on the static holdout.

### Phase 2: Physical Collection, PAD & Tamper Models
- **Capture Collector PWA** to record the physical cards (genuine + all attack instruments in §7.4) across phones and lighting.
- **Tampered-real generator** (digital, simulated print-scan, physical print-recapture) and **Pillar 5b** tamper net.
- **Pillar 2** PAD model and **Pillar 3** security-element checks.
- **Milestone 2**: screen replays, prints, and localized edits detected under card-grouped cross-validation.

### Phase 3: Challenged Live Tilt Capture & Optical Physics
- Production capture flow: session nonce, random tilt challenge, 4-corner lock, ROI glare gate, keyframe sampling with timestamps, `zxing-wasm` pre-check, bilingual guidance.
- Server-side capture-integrity checks (§8.1 step 0).
- **Pillar 1** (multi-frame homography registration, OVD spatial-response analyzer, specular sweep, lamination sheen & pouch border).
- **Milestone 3**: live browser-to-RTX-4050 flow on Android and iOS, including retry UX and challenge verification.

### Phase 4: Policy, Review, Evaluation & Hardening
- Policy engine (§8) with thresholds set via cross-validation; Old NID cap.
- Review vault, purge worker, status endpoint, and **Reviewer Dashboard** on the local review port (side-by-side front/back, OCR vs. barcode vs. MRZ diff, portrait vs. ghost crops, tamper heatmap overlay, tilt-frame scrubber).
- Full evaluation (§13), per-pillar ablation, VRAM and latency stress tests.
- Demo preparation (§14).

---

## 12. Testing & Reproducibility

- **Unit tests**: MRZ parser and check digits (ICAO 9303 specimen data, overflow cases, OCR-confusion tolerance), NID validators (10/13/17-digit, birth-year prefix), PDF417 payload parsers for both card types, DOB normalization.
- **Regression set**: a fixed set of recorded sessions (genuine + each attack type) re-run after every model or policy change; verdict changes must be explained.
- **Reproducibility**: model files identified by SHA-256 hash; policy weights and thresholds versioned; both recorded in every audit entry so any past decision can be replayed.
- **Load tests**: sustained concurrent sessions measuring peak VRAM, queue backpressure, and latency.

---

## 13. Verification & Success Criteria

With 10–30 physical cards, results are reported as **counts with 95 % confidence intervals** (Wilson interval), not as production gates. For scale: claiming an attack acceptance rate ≤ 1.5 % with 95 % confidence requires about 200 attack attempts with zero accepted (rule of three). Metrics follow **ISO/IEC 30107-3** terminology and are reported **per attack type**, with the worst attack type highlighted.

| Metric | Definition | Design goal (reported with CI) |
|---|---|---|
| **APCER per attack type** (A1–A6) | Attack sessions auto-approved as `AUTHENTIC` | ≤ 2 % (e.g., "0 of 60 screen replays accepted") |
| **Attack catch rate** | Attack sessions routed to `REJECT` or `MANUAL_REVIEW` | ≥ 97 % for screen replay & paper print; ≥ 95 % for photo swap / text edit |
| **BPCER (Smart NID)** | Genuine sessions auto-rejected | ≤ 2 % |
| **Genuine review rate (Smart NID)** | Genuine sessions routed to `MANUAL_REVIEW` | ≤ 15 % |
| **Old NID outcomes** | Distribution of `MANUAL_REVIEW` / `REJECT` for genuine and attack sessions | Reported separately (no `AUTHENTIC` by design) |
| **Static holdout accuracy** | Stage 0 routing, corner error, OCR field accuracy, PDF417/MRZ decode rate | Reported per card type |
| **Peak GPU memory** | Under sustained load | ≤ 4.5 GB, 0 OOM errors |
| **Server latency** | From full upload to verdict | P95 ≤ 4.0 s |
| **Upload size** | Per session | ≤ 3 MB |

**Ablation table**: for each attack type, which pillars alone catch it, and the catch rate with each pillar removed. This shows that each pillar earns its place.

---

## 14. Demo Plan

- **Live flow**: genuine Smart NID → `AUTHENTIC`; screen replay → `REJECT`; colour print → `REJECT`; altered card → `MANUAL_REVIEW` with evidence in the Reviewer Dashboard, shown on the computer running the service; glare on barcode → `CAPTURE_RETRY` with guidance.
- **Evidence views**: OVD response map across tilt frames, moiré spectrum, tamper heatmap, field-by-field cross-match diff.
- **Fallback**: pre-recorded sessions of every scenario, replayable through the same API (with integrity checks switched to a clearly labelled demo mode), in case the live capture fails.
- **Results**: the §13 tables and ablation, with the residual risks from §2 stated openly.

---

## 15. Future Work

- Learned fusion once enough complete sessions exist.
- Native mobile app with device/camera attestation to close the frame-injection gap (A7).
- Cryptographic `SG` signature verification if the issuer's public key becomes available.
- Full Old NID authentication (would require security features not reliably visible to phone cameras, e.g., UV).
- Bangla OCR, if not completed in Phase 1.
