"""The dataset commands, on made-up cards."""

import contextlib
import csv
import io
import json
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

import pytest

from nid_originality.dataset import main


class Result(NamedTuple):
    code: int
    out: str


def run(command: str, data: Path, *extra: str) -> Result:
    output = io.StringIO()
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
        code = main([command, "--data", str(data), *extra])
    return Result(code, output.getvalue())


def add_image(
    data: Path,
    label_id: str,
    side: str,
    version: str = "smart",
    number: str | None = None,
    name: str | None = None,
    status: str = "verified",
    content: bytes | None = None,
) -> str:
    stem = f"{label_id}_{side}"
    (data / f"{stem}.png").write_bytes(content or stem.encode())
    lines = [f"# card_id: {label_id}", f"# side: {side}", f"# nid_version: {version}", f"# label_status: {status}"]
    if side == "front":
        digits = label_id.replace("nid_", "").replace("_", "")
        lines += [
            f"Name: {name or 'PERSON ' + label_id}",
            "Date of Birth: 01 Jan 1990",
            f"ID NO: {number or digits.rjust(10 if version == 'smart' else 13, '5')}",
        ]
    (data / f"{stem}.gt.txt").write_text("\n".join(lines), encoding="utf-8")
    return f"{stem}.png"


def add_card(data: Path, label_id: str, version: str = "smart", **front: str) -> None:
    add_image(data, label_id, "front", version, **front)  # type: ignore[arg-type]
    add_image(data, label_id, "back", version)


def catalogue(data: Path) -> dict[str, dict[str, str]]:
    with (data / "catalogue.csv").open(encoding="utf-8-sig", newline="") as f:
        return {row["image"]: row for row in csv.DictReader(f)}


def edit(data: Path, images: list[str] | None = None, **values: str) -> None:
    rows = catalogue(data)
    for image in images or list(rows):
        rows[image].update(values)
    with (data / "catalogue.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(next(iter(rows.values()))))
        writer.writeheader()
        writer.writerows(rows.values())


# --- inventory ---------------------------------------------------------------


def test_inventory_counts_cards_by_type_and_sides(tmp_path: Path) -> None:
    add_card(tmp_path, "nid_0001")
    add_card(tmp_path, "nid_0002", "regular")
    add_image(tmp_path, "nid_0003", "front", "regular")

    result = run("inventory", tmp_path)

    assert result.code == 0
    assert "5 images, 3 cards" in result.out
    assert "smart: 1 front+back, 0 front only, 0 back only" in result.out
    assert "old: 1 front+back, 1 front only, 0 back only" in result.out


def test_differently_numbered_copies_of_one_card_become_one_card(tmp_path: Path) -> None:
    add_card(tmp_path, "nid_0001", number="1234567890")
    add_card(tmp_path, "nid_0002", number="1234567890")  # same number, different photo
    add_image(tmp_path, "nid_0003", "back", content=b"identical")
    add_image(tmp_path, "nid_0004", "back", content=b"identical")

    result = run("inventory", tmp_path)

    rows = catalogue(tmp_path)
    assert rows["nid_0002_front.png"]["card_id"] == "nid_0001"
    assert rows["nid_0004_back.png"]["card_id"] == "nid_0003"
    assert "nid_0001 = nid_0002" in result.out


def test_old_card_number_with_and_without_birth_year_is_one_card(tmp_path: Path) -> None:
    add_card(tmp_path, "nid_0001", "regular", number="1234567890123")
    add_card(tmp_path, "nid_0002", "regular", number="19901234567890123")
    run("inventory", tmp_path)
    assert catalogue(tmp_path)["nid_0002_front.png"]["card_id"] == "nid_0001"


def test_a_person_can_mark_two_cards_as_the_same(tmp_path: Path) -> None:
    add_card(tmp_path, "nid_0001")
    add_card(tmp_path, "nid_0002")
    run("inventory", tmp_path)
    edit(tmp_path, ["nid_0002_front.png"], same_card_as="nid_0001")

    run("inventory", tmp_path)

    assert {r["card_id"] for r in catalogue(tmp_path).values()} == {"nid_0001"}


def test_rerunning_inventory_keeps_what_people_entered(tmp_path: Path) -> None:
    add_card(tmp_path, "nid_0001")
    run("inventory", tmp_path)
    edit(tmp_path, provenance="donated", consent="granted", consent_ref="C-1", split="train")
    (tmp_path / "nid_0001_front.png").rename(tmp_path / "nid_0001_front_02.png")
    add_card(tmp_path, "nid_0005")

    run("inventory", tmp_path)

    rows = catalogue(tmp_path)
    for image in ("nid_0001_back.png", "nid_0001_front_02.png"):
        assert (rows[image]["provenance"], rows[image]["consent"], rows[image]["split"]) == ("donated", "granted", "train")
    assert rows["nid_0005_front.png"]["consent"] == ""


def test_output_and_catalogue_contain_no_names_or_numbers(tmp_path: Path) -> None:
    add_card(tmp_path, "nid_0001", number="9876543210", name="SECRET NAME")
    add_card(tmp_path, "nid_0002", number="9876543210", name="SECRET NAME")
    output = run("inventory", tmp_path).out + run("split", tmp_path).out + run("check", tmp_path).out
    output += (tmp_path / "catalogue.csv").read_text(encoding="utf-8-sig")
    assert "9876543210" not in output
    assert "SECRET" not in output


# --- split -------------------------------------------------------------------


@pytest.fixture
def cards(tmp_path: Path) -> Path:
    """40 smart and 40 old cards, front and back, fully labelled and consented, split."""
    for n in range(1, 81):
        add_card(tmp_path, f"nid_{n:04}", "smart" if n <= 40 else "regular")
    images = sorted(p.name for p in tmp_path.glob("*.png"))
    corners = [[0, 0], [9, 0], [9, 5], [0, 5]]
    manifest = [{"source": "a.jpg", "outputs": [{"path": f"x/{i}", "quad": corners} for i in images]}]
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    rois = {
        "images": [{"id": n, "file_name": i} for n, i in enumerate(images)],
        "annotations": [{"image_id": n, "category_id": 1} for n in range(len(images))],
    }
    (tmp_path / "rois.coco.json").write_text(json.dumps(rois))
    assert run("split", tmp_path).code == 0
    edit(tmp_path, provenance="donated", consent="granted", consent_ref="C-1")
    return tmp_path


def version_of(card: str) -> str:
    """The nid_version the `cards` fixture gave this card."""
    return "smart" if card <= "nid_0040" else "regular"


def cards_in(data: Path, split: str) -> list[str]:
    return sorted(card for card, names in split_of(data).items() if names == {split})


def split_of(data: Path) -> dict[str, set[str]]:
    splits: dict[str, set[str]] = {}
    for row in catalogue(data).values():
        splits.setdefault(row["card_id"], set()).add(row["split"])
    return splits


def test_split_holds_out_35_whole_cards_in_proportion_to_type(cards: Path) -> None:
    splits = split_of(cards)
    held_out = cards_in(cards, "holdout")
    smart = sum(version_of(card) == "smart" for card in held_out)

    assert all(len(names) == 1 for names in splits.values())
    assert len(held_out) == 35
    assert smart in (17, 18)


def test_split_stays_fixed_when_cards_are_added(cards: Path) -> None:
    before = split_of(cards)
    add_card(cards, "nid_0100")
    add_image(cards, "nid_0101", "front", number="0000000001".rjust(10, "5"), name="PERSON nid_0001")

    run("split", cards)

    after = split_of(cards)
    assert {card: after[card] for card in before} == before
    assert after["nid_0100"] == {"train"}


def test_another_photo_of_a_held_out_card_is_held_out_too(cards: Path) -> None:
    held_out = cards_in(cards, "holdout")[0]
    number = held_out[-4:].rjust(10 if version_of(held_out) == "smart" else 13, "5")
    add_image(cards, "nid_0900", "front", version_of(held_out), number=number)

    run("split", cards)

    assert catalogue(cards)["nid_0900_front.png"]["split"] == "holdout"


def test_cards_of_the_same_person_share_a_split(cards: Path) -> None:
    held_out = cards_in(cards, "holdout")[0]
    add_image(cards, "nid_0900", "front", number="9999999999", name=f"Person {held_out}")

    run("split", cards)

    row = catalogue(cards)["nid_0900_front.png"]
    assert (row["card_id"], row["split"]) == ("nid_0900", "holdout")


def test_refused_consent_excludes_the_whole_card(cards: Path) -> None:
    edit(cards, ["nid_0001_front.png"], consent="Refused")
    run("split", cards)
    assert split_of(cards)["nid_0001"] == {"excluded"}


def test_split_refuses_when_there_are_too_few_cards(tmp_path: Path) -> None:
    add_card(tmp_path, "nid_0001")
    result = run("split", tmp_path)
    assert result.code == 2
    assert "30" in result.out


# --- check -------------------------------------------------------------------


def test_check_passes_on_a_complete_dataset(cards: Path) -> None:
    result = run("check", cards)
    assert result.code == 0, result.out


def test_check_fails_when_a_card_is_in_two_splits(cards: Path) -> None:
    edit(cards, ["nid_0001_front.png"], split="train")
    edit(cards, ["nid_0001_back.png"], split="holdout")
    result = run("check", cards, "--only", "leakage")
    assert result.code == 1
    assert "nid_0001" in result.out


def test_check_finds_leakage_the_catalogue_does_not_know_about(cards: Path) -> None:
    """The same card photographed twice under two numbers, one copy in each split."""
    train = cards_in(cards, "train")[0]
    held_out = cards_in(cards, "holdout")[0]
    (cards / f"{train}_back.png").write_bytes((cards / f"{held_out}_back.png").read_bytes())

    result = run("check", cards, "--only", "leakage")

    assert result.code == 1


def test_check_accepts_a_holdout_front_checked_by_ai(cards: Path) -> None:
    held_out = cards_in(cards, "holdout")[0]
    add_image(cards, held_out, "front", version_of(held_out), status="ai_checked")
    assert run("check", cards, "--only", "transcription").code == 0


def test_check_fails_on_unverified_transcriptions_in_the_holdout_only(cards: Path) -> None:
    train = cards_in(cards, "train")[-1]
    held_out = cards_in(cards, "holdout")[-1]
    for card in (train, held_out):
        add_image(cards, card, "front", "regular", status="tesseract_draft")

    result = run("check", cards)

    assert result.code == 1
    assert f"{held_out}_front.png" in result.out
    assert train not in result.out


def test_check_fails_on_a_held_out_number_of_impossible_length(cards: Path) -> None:
    held_out = cards_in(cards, "holdout")[0]
    add_image(cards, held_out, "front", number="123456789012")
    assert run("check", cards, "--only", "transcription").code == 1


@pytest.mark.parametrize("damage", ["corners", "rois", "type", "transcription file"])
def test_check_fails_on_missing_labels(cards: Path, damage: str) -> None:
    if damage == "corners":
        (cards / "manifest.json").unlink()
    elif damage == "rois":
        (cards / "rois.coco.json").unlink()
    elif damage == "type":
        add_card(cards, "nid_0001", "unknown", number="5555550001")
    else:
        (cards / "nid_0001_back.gt.txt").unlink()
    assert run("check", cards, "--only", "labels").code == 1


def test_check_fails_on_images_missing_from_the_catalogue(cards: Path) -> None:
    add_card(cards, "nid_0100")
    result = run("check", cards, "--only", "catalogue")
    assert result.code == 1
    assert "nid_0100_front.png" in result.out


def test_check_fails_when_the_holdout_is_too_small(cards: Path) -> None:
    edit(cards, split="train")
    assert run("check", cards, "--only", "holdout").code == 1


def test_check_fails_when_data_is_under_version_control(cards: Path) -> None:
    assert run("check", cards, "--only", "storage").code == 0
    (cards / ".git").mkdir()
    assert run("check", cards, "--only", "storage").code == 1


@pytest.mark.skipif(sys.platform != "win32", reason="uses Windows permissions")
def test_check_fails_when_other_people_can_read_the_data(cards: Path) -> None:
    everyone = "*S-1-1-0:(OI)(CI)R"
    subprocess.run(["icacls", str(cards), "/grant", everyone], check=True, capture_output=True)
    assert run("check", cards, "--only", "storage").code == 1


# --- protecting what was decided ---------------------------------------------


def test_a_temporarily_missing_image_keeps_its_consent_and_split(cards: Path) -> None:
    held_out = cards_in(cards, "holdout")[0]
    image = cards / f"{held_out}_front.png"
    content = image.read_bytes()
    image.unlink()
    run("inventory", cards)
    assert run("check", cards, "--only", "catalogue").code == 1

    image.write_bytes(content)
    run("inventory", cards)

    row = catalogue(cards)[image.name]
    assert (row["split"], row["consent"]) == ("holdout", "granted")
    assert run("check", cards).code == 0


def test_check_fails_when_a_card_leaves_the_fixed_holdout(cards: Path) -> None:
    held_out = cards_in(cards, "holdout")[0]
    edit(cards, [f"{held_out}_front.png", f"{held_out}_back.png"], split="train")
    result = run("check", cards, "--only", "holdout")
    assert result.code == 1
    assert held_out in result.out


def test_check_fails_when_a_card_joins_the_fixed_holdout(cards: Path) -> None:
    train = cards_in(cards, "train")[0]
    edit(cards, [f"{train}_front.png", f"{train}_back.png"], split="holdout")
    assert run("check", cards, "--only", "holdout").code == 1


def test_a_lost_catalogue_does_not_change_the_holdout(cards: Path) -> None:
    before = cards_in(cards, "holdout")
    (cards / "catalogue.csv").unlink()
    for n in range(100, 110):
        add_card(cards, f"nid_{n:04}")
    run("split", cards)
    assert cards_in(cards, "holdout") == before


def test_check_fails_when_the_holdout_is_not_stratified(cards: Path) -> None:
    for card in cards_in(cards, "holdout"):
        if version_of(card) == "regular" and card < "nid_0075":
            for side in ("front", "back"):
                add_image(cards, card, side, "smart")
    run("inventory", cards)
    assert run("check", cards, "--only", "holdout").code == 1


def test_consent_follows_the_image_when_files_are_swapped(cards: Path) -> None:
    edit(cards, ["nid_0001_front.png"], consent_ref="FIRST")
    edit(cards, ["nid_0002_front.png"], consent_ref="SECOND")
    first, second = cards / "nid_0001_front.png", cards / "nid_0002_front.png"
    a, b = first.read_bytes(), second.read_bytes()
    first.write_bytes(b)
    second.write_bytes(a)
    run("inventory", cards)
    assert catalogue(cards)["nid_0002_front.png"]["consent_ref"] == "FIRST"


def test_numbers_match_across_bangla_and_ascii_digits(tmp_path: Path) -> None:
    add_card(tmp_path, "nid_0001", number="1234567890")
    add_card(tmp_path, "nid_0002", number="১২৩৪৫৬৭৮৯০")
    run("inventory", tmp_path)
    assert catalogue(tmp_path)["nid_0002_front.png"]["card_id"] == "nid_0001"


@pytest.mark.parametrize("column, value", [("same_card_as", "nid_9999"), ("consent", "yes")])
def test_mistyped_entries_are_refused(tmp_path: Path, column: str, value: str) -> None:
    add_card(tmp_path, "nid_0001")
    run("inventory", tmp_path)
    edit(tmp_path, ["nid_0001_front.png"], **{column: value})
    for command in ("inventory", "check"):
        result = run(command, tmp_path)
        assert result.code == 2
        assert value in result.out


def test_columns_the_tool_would_drop_are_refused(tmp_path: Path) -> None:
    add_card(tmp_path, "nid_0001")
    run("inventory", tmp_path)
    edit(tmp_path, notes="keep me")
    assert run("inventory", tmp_path).code == 2
    assert catalogue(tmp_path)["nid_0001_front.png"]["notes"] == "keep me"


@pytest.mark.parametrize("name", ["more/nid_0002_front.png", "nid_0002_front.webp"])
def test_images_the_tool_cannot_catalogue_are_reported(tmp_path: Path, name: str) -> None:
    add_card(tmp_path, "nid_0001")
    (tmp_path / name).parent.mkdir(exist_ok=True)
    (tmp_path / name).write_bytes(b"x")
    result = run("inventory", tmp_path)
    assert result.code == 2
    assert "nid_0002_front" in result.out
