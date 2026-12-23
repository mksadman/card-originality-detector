# Real card data

How to maintain the real card dataset (plan §7). Card images, transcriptions and the catalogue
stay in a folder outside this project.

## Commands

    pip install -e .
    python -m nid_originality.dataset inventory --data FOLDER
    python -m nid_originality.dataset split     --data FOLDER
    python -m nid_originality.dataset check     --data FOLDER

- `inventory` counts the cards and refreshes `FOLDER/catalogue.csv`. Run it after adding or changing files.
- `split` fixes the holdout once and records it in `FOLDER/holdout.txt`. Later runs only place new
  cards.
- `check` exits with 1 if anything below is unfinished. `--only leakage,catalogue` runs selected checks.
  Before every training run, at least `--only leakage,catalogue,holdout` must pass.

Output shows card IDs and file names only, never names, dates or card numbers.

## What to fill in

In `catalogue.csv` (Excel works; close it before running a command):

| Column | Value |
|---|---|
| `same_card_as` | Another `label_id`, if you see that both are the same physical card |

Do not edit the other columns: `inventory` recalculates them, and `split` manages `split`.
The exception is leakage: if `check` reports a card in two splits, set `split` by hand to `holdout` for
all its images if any was held out. If a model has already trained on that card, set `excluded` instead.

Do not add columns, and back up `catalogue.csv` and `holdout.txt`: nothing else records splits.
A row whose image file is missing stays until you delete the row.

In each `.gt.txt` file:

- `# nid_version`: `smart` or `regular` (the old laminated card).
- `# label_status`: held-out fronts need `verified` (a person compared every English field with the
  image) or `ai_checked` (an AI did; spot-check some of these).

Files in the folder:

- `manifest.json`: four corners per image, in the coordinates of the **uncropped source photo**.
- `rois.coco.json`: ROI boxes on the cropped images, exported as COCO from CVAT or Label Studio.
  Categories: portrait, ghost, chip, hologram, emblem, barcode, MRZ, and each text field.
  `check` only confirms that every image has a box, not that every category is present.

Run CVAT or Label Studio on your own machine. The hosted versions would upload the cards.

## Draft ROI boxes

    python -m nid_originality.template_boxes --data FOLDER --preview PREVIEWS

Writes `rois.coco.json` from the standard layout of each card type and side, and saves images with
the boxes drawn to `PREVIEWS` for spot-checking. It never overwrites an existing file.

## How cards are grouped

Two images are the same card if they share a card label, are identical files, carry the same NID
number, or are linked by `same_card_as`. Cards with the same English name and birth date stay in one
split. OCR mistakes can hide a match, so run `inventory` and `check` again after correcting text.
