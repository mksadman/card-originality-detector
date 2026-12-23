"""Draft ROI boxes from the standard card layouts."""

import json
from pathlib import Path
from typing import Any

import zxingcpp
from PIL import Image

from nid_originality.template_boxes import main

COLUMNS = "image,card_id,label_id,side,card_type,label_status,corners,sha256,provenance,consent,consent_ref,same_card_as,split"


def make(data: Path, *cards: tuple[str, str, str], picture: Image.Image | None = None) -> None:
    rows = [COLUMNS]
    for name, side, card_type in cards:
        (picture or Image.new("RGB", (1000, 630), "white")).save(data / name)
        rows.append(f"{name},c,c,{side},{card_type},ai_checked,yes,0,,,,,train")
    (data / "catalogue.csv").write_text("\n".join(rows), encoding="utf-8-sig")


def boxes(data: Path) -> dict[str, dict[str, list[float]]]:
    coco: dict[str, Any] = json.loads((data / "rois.coco.json").read_text(encoding="utf-8"))
    names = {c["id"]: c["name"] for c in coco["categories"]}
    images = {i["id"]: i["file_name"] for i in coco["images"]}
    found: dict[str, dict[str, list[float]]] = {name: {} for name in images.values()}
    for box in coco["annotations"]:
        found[images[box["image_id"]]][names[box["category_id"]]] = box["bbox"]
    return found


def test_each_type_and_side_gets_its_own_elements(tmp_path: Path) -> None:
    make(tmp_path, ("a.png", "front", "smart"), ("b.png", "back", "smart"), ("c.png", "back", "old"))

    assert main(["--data", str(tmp_path)]) == 0

    found = boxes(tmp_path)
    assert {"portrait", "ghost", "chip", "name_en", "dob", "nid_number"} <= set(found["a.png"])
    assert {"barcode", "mrz"} <= set(found["b.png"])
    assert "barcode" in found["c.png"] and "mrz" not in found["c.png"]
    x, y, width, height = found["a.png"]["chip"]
    assert 650 < x < 800 and x + width <= 1000 and 250 < y < 400 and y + height <= 630


def test_a_locatable_barcode_is_boxed_where_it_is(tmp_path: Path) -> None:
    symbol = zxingcpp.create_barcode("SAMPLE " * 20, zxingcpp.BarcodeFormat.PDF417)
    barcode = Image.fromarray(symbol.to_image(scale=3)).convert("RGB")
    card = Image.new("RGB", (1000, 630), "white")
    card.paste(barcode, (100, 300))
    make(tmp_path, ("b.png", "back", "smart"), picture=card)

    main(["--data", str(tmp_path)])

    x, y, _, _ = boxes(tmp_path)["b.png"]["barcode"]
    assert abs(x - 100) < 40 and abs(y - 300) < 40


def test_boxes_a_person_may_have_corrected_are_not_overwritten(tmp_path: Path) -> None:
    make(tmp_path, ("a.png", "front", "smart"))
    (tmp_path / "rois.coco.json").write_text("mine", encoding="utf-8")

    assert main(["--data", str(tmp_path)]) == 1
    assert (tmp_path / "rois.coco.json").read_text(encoding="utf-8") == "mine"
