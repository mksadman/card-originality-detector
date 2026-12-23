"""ROI boxes from the standard layout of each card type and side (plan §6.1).

    python -m nid_originality.template_boxes --data FOLDER [--preview FOLDER]

Writes FOLDER/rois.coco.json for the images in catalogue.csv. The boxes are a
draft: they assume the image is cropped to the card, so correct them where the
crop is loose or tilted. An existing file is never overwritten.
"""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

import zxingcpp
from PIL import Image, ImageDraw

from nid_originality.dataset import load_catalogue

Box = tuple[float, float, float, float]
"""Left, top, right, bottom as fractions of the card."""

# The hologram is left out: its position does not show in flat photographs.
TEMPLATES: dict[tuple[str, str], dict[str, Box]] = {
    ("smart", "front"): {
        "emblem": (0.00, 0.03, 0.11, 0.20),
        "portrait": (0.02, 0.29, 0.24, 0.83),
        "ghost": (0.80, 0.10, 0.94, 0.30),
        "chip": (0.72, 0.52, 0.90, 0.71),
        "name_bn": (0.25, 0.34, 0.66, 0.43),
        "name_en": (0.25, 0.46, 0.66, 0.55),
        "father": (0.25, 0.58, 0.66, 0.67),
        "mother": (0.25, 0.71, 0.66, 0.80),
        "dob": (0.25, 0.80, 0.65, 0.90),
        "nid_number": (0.25, 0.86, 0.69, 1.00),
    },
    ("smart", "back"): {
        "barcode": (0.04, 0.05, 0.96, 0.26),
        "address": (0.01, 0.28, 0.63, 0.48),
        "emblem": (0.65, 0.32, 0.86, 0.52),
        "ghost": (0.85, 0.34, 0.98, 0.53),
        "mrz": (0.01, 0.68, 0.97, 0.95),
    },
    ("old", "front"): {
        "emblem": (0.05, 0.05, 0.19, 0.25),
        "portrait": (0.06, 0.36, 0.27, 0.70),
        "name_bn": (0.29, 0.36, 0.80, 0.45),
        "name_en": (0.27, 0.46, 0.80, 0.55),
        "father": (0.29, 0.55, 0.80, 0.64),
        "mother": (0.29, 0.64, 0.82, 0.73),
        "dob": (0.28, 0.72, 0.80, 0.83),
        "nid_number": (0.28, 0.83, 0.90, 0.96),
    },
    ("old", "back"): {
        "address": (0.01, 0.19, 0.99, 0.42),
        "signature": (0.05, 0.50, 0.42, 0.70),
        "barcode": (0.01, 0.71, 0.98, 0.95),
    },
}
CATEGORIES = sorted({name for template in TEMPLATES.values() for name in template})


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Draft ROI boxes from the card layouts.")
    parser.add_argument("--data", type=Path, required=True, help="folder of card images")
    parser.add_argument("--preview", type=Path, help="also save the images with boxes drawn here")
    args = parser.parse_args(argv)
    target = args.data / "rois.coco.json"
    if target.exists():
        print(f"error: {target} exists; move it away to draft again", file=sys.stderr)
        return 1
    if args.preview:
        if args.preview.resolve().is_relative_to(args.data.resolve()):
            parser.error("--preview must be outside the data folder")
        args.preview.mkdir(parents=True, exist_ok=True)

    images: list[dict[str, object]] = []
    annotations: list[dict[str, object]] = []
    skipped: list[str] = []
    measured = 0
    for row in load_catalogue(args.data):
        template = TEMPLATES.get((row.card_type, row.side))
        path = args.data / row.image
        if row.split == "excluded":
            continue
        if template is None or not path.exists():
            skipped.append(row.image)
            continue
        with Image.open(path) as opened:
            picture = opened.convert("RGB")
        width, height = picture.size
        boxes = {
            name: (left * width, top * height, right * width, bottom * height)
            for name, (left, top, right, bottom) in template.items()
        }
        if "barcode" in boxes and (found := locate_barcode(picture)):
            boxes["barcode"] = found
            measured += 1
        image_id = len(images) + 1
        images.append({"id": image_id, "file_name": row.image, "width": width, "height": height})
        for name, (left, top, right, bottom) in boxes.items():
            annotations.append(
                {
                    "id": len(annotations) + 1,
                    "image_id": image_id,
                    "category_id": CATEGORIES.index(name) + 1,
                    "bbox": [round(v, 1) for v in (left, top, right - left, bottom - top)],
                    "area": round((right - left) * (bottom - top), 1),
                    "iscrowd": 0,
                }
            )
        if args.preview:
            draw = ImageDraw.Draw(picture)
            for name, box in boxes.items():
                draw.rectangle(box, outline="red", width=max(2, width // 300))
                draw.text((box[0] + 3, box[1] + 3), name, fill="red")
            picture.thumbnail((900, 900))
            picture.save(args.preview / f"{path.stem}.jpg", quality=80)

    categories = [{"id": n, "name": name} for n, name in enumerate(CATEGORIES, 1)]
    coco = {"images": images, "annotations": annotations, "categories": categories}
    target.write_text(json.dumps(coco), encoding="utf-8")
    print(f"{len(images)} images, {len(annotations)} boxes, {measured} barcodes located")
    if skipped:
        print(f"skipped (unknown type or missing file): {', '.join(skipped)}")
    return 0


def locate_barcode(picture: Image.Image) -> tuple[float, float, float, float] | None:
    for found in zxingcpp.read_barcodes(picture, return_errors=True):
        if found.format != zxingcpp.BarcodeFormat.PDF417:
            continue
        p = found.position
        corners = (p.top_left, p.top_right, p.bottom_right, p.bottom_left)
        xs, ys = [c.x for c in corners], [c.y for c in corners]
        # A barcode that could not be decoded may be reported as a sliver.
        if max(xs) - min(xs) > picture.width / 3 and max(ys) - min(ys) > picture.height / 20:
            return min(xs), min(ys), max(xs), max(ys)
    return None


if __name__ == "__main__":
    sys.exit(main())
