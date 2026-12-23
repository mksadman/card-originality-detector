import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import zxingcpp
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from nid_originality.inspect_cards import main

PAYLOAD = "<pin>1234567890</pin><name>TEST PERSON</name><DOB>1974-08-12</DOB><ds>QUJD</ds>"
MRZ = [
    "I<UTOD231458907<<<<<<<<<<<<<<<",
    "7408122F1204159UTO<<<<<<<<<<<6",
    "ERIKSSON<<ANNA<MARIA<<<<<<<<<<",
]


def draw_card_back(path: Path, payload: str | bytes | None = PAYLOAD, mrz: list[str] = MRZ) -> None:
    card = Image.new("RGB", (1280, 807), "white")
    if payload is not None:
        symbol = zxingcpp.create_barcode(payload, zxingcpp.BarcodeFormat.PDF417)
        barcode = Image.fromarray(symbol.to_image(scale=3)).convert("RGB")
        barcode.thumbnail((1100, 380))
        card.paste(barcode, (90, 50))
    font = ImageFont.truetype("consola.ttf", 62)
    for row, line in enumerate(mrz):
        ImageDraw.Draw(card).text((110, 510 + row * 85), line, fill="black", font=font)
    card.save(path)


def replace_tesseract(
    monkeypatch: pytest.MonkeyPatch, reply: subprocess.CompletedProcess[bytes]
) -> None:
    def run(*_args: Any, **_kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        reply.check_returncode()
        return reply

    monkeypatch.setattr(subprocess, "run", run)


@pytest.fixture
def cards(tmp_path: Path) -> Path:
    folder = tmp_path / "cards"
    folder.mkdir()
    return folder


def test_shows_the_barcode_payload_with_the_length_of_each_field(
    cards: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    draw_card_back(cards / "a.png")

    assert main([str(cards)]) == 0

    out = capsys.readouterr().out
    assert PAYLOAD in out
    assert "pin: 10 characters, digits" in out
    assert "ds: 4 characters" in out


def test_shows_the_mrz_lines_and_what_they_say(
    cards: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    draw_card_back(cards / "a.png")

    main([str(cards)])

    out = capsys.readouterr().out
    assert all(line in out for line in MRZ)
    assert "document number: D23145890 (9 characters, no overflow)" in out
    assert "check digits: all pass" in out


def test_counts_cards_tried_and_decoded_and_names_files_it_cannot_open(
    cards: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    draw_card_back(cards / "a.png")
    draw_card_back(cards / "b.png", payload=None, mrz=[])
    (cards / "c.jpg").write_bytes(b"not an image")

    main([str(cards)])

    out = capsys.readouterr().out
    assert "c.jpg: could not be opened as an image" in out
    assert "Photos tried: 3" in out
    assert "PDF417 decoded: 1" in out
    assert "MRZ read with all check digits passing: 1" in out


def test_binary_payloads_are_escaped_so_every_byte_is_visible(
    cards: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    draw_card_back(cards / "a.png", payload=b"AB\x1b\x1d\xff12", mrz=[])

    main([str(cards)])

    out = capsys.readouterr().out
    assert r"AB\x1b\x1d\xff12" in out
    assert "\x1b" not in out


def test_a_person_can_replace_a_misread_mrz(
    cards: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    draw_card_back(cards / "a.png", mrz=[])
    typed: Iterator[str] = iter([line.lower() for line in MRZ])
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(typed))

    main([str(cards), "--confirm-mrz"])

    out = capsys.readouterr().out
    assert "MRZ (typed by a person)" in out
    assert "check digits: all pass" in out


def test_pressing_enter_confirms_the_mrz_as_read(
    cards: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    draw_card_back(cards / "a.png")
    monkeypatch.setattr("builtins.input", lambda _prompt="": "")

    main([str(cards), "--confirm-mrz"])

    assert "MRZ (confirmed by a person)" in capsys.readouterr().out


def test_opens_no_file_for_writing(cards: Path) -> None:
    draw_card_back(cards / "a.png")
    written: list[str] = []
    active = True

    def record_writes(event: str, args: tuple[Any, ...]) -> None:
        if active and event == "open" and isinstance(args[0], str) and args[0] != "nul":
            # os.open reports flags but no mode string.
            flags = args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT)
            if set(args[1] or "") & set("wax+") or flags:
                written.append(args[0])

    sys.addaudithook(record_writes)
    try:
        main([str(cards)])
    finally:
        active = False

    assert written == []
    assert [path.name for path in cards.iterdir()] == ["a.png"]


def test_a_missing_folder_is_a_usage_error(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as stopped:
        main([str(tmp_path / "nowhere")])
    assert stopped.value.code == 2


@pytest.mark.parametrize("angle", [90, 180, 270])
def test_reads_the_mrz_of_a_sideways_or_upside_down_card(
    cards: Path, capsys: pytest.CaptureFixture[str], angle: int
) -> None:
    draw_card_back(cards / "a.png")
    with Image.open(cards / "a.png") as card:
        card.rotate(angle, expand=True, fillcolor="white").save(cards / "a.png")

    main([str(cards)])

    assert "check digits: all pass" in capsys.readouterr().out


def test_keeps_a_one_letter_given_name_and_says_no_check_digit_covers_it(
    cards: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    draw_card_back(cards / "a.png")
    # What Tesseract really returned for this name, with a misread run of filler.
    seen = "\n".join([*MRZ[:2], "RAHMAN<<K<<<<<KKK<<<<"]).encode()
    replace_tesseract(monkeypatch, subprocess.CompletedProcess([], 0, stdout=seen, stderr=b""))

    main([str(cards)])

    assert "name: RAHMAN<<K (no check digit covers the name)" in capsys.readouterr().out


def test_shows_the_raw_document_number_positions(
    cards: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    draw_card_back(cards / "a.png")

    main([str(cards)])

    out = capsys.readouterr().out
    assert "line 1 positions 6-14: D23145890   15: 7   16-30: <<<<<<<<<<<<<<<" in out


def test_lists_barcode_fields_nested_inside_a_wrapper(
    cards: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    draw_card_back(cards / "a.png", payload="<card><pin>1234567890</pin></card>", mrz=[])

    main([str(cards)])

    assert "pin: 10 characters, digits" in capsys.readouterr().out


def test_an_oversized_image_does_not_stop_the_run(
    cards: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    draw_card_back(cards / "a.png")
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 1000)

    assert main([str(cards)]) == 0

    out = capsys.readouterr().out
    assert "a.png: could not be opened as an image" in out
    assert "Photos tried: 1" in out


def test_a_tesseract_failure_is_shown_and_the_barcode_is_still_decoded(
    cards: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    draw_card_back(cards / "a.png")
    failed = subprocess.CompletedProcess(["tesseract"], 1, stdout=b"", stderr=b"no eng data")
    replace_tesseract(monkeypatch, failed)

    assert main([str(cards)]) == 0

    out = capsys.readouterr().out
    assert "Tesseract failed: no eng data" in out
    assert "PDF417 decoded: 1" in out


def test_decodes_a_soft_barcode_by_sharpening_it(
    cards: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    draw_card_back(cards / "a.png", mrz=[])
    with Image.open(cards / "a.png") as card:
        card.filter(ImageFilter.GaussianBlur(2.0)).save(cards / "a.png")

    main([str(cards)])

    assert PAYLOAD in capsys.readouterr().out


def test_an_error_inside_the_barcode_library_does_not_stop_the_run(
    cards: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    draw_card_back(cards / "a.png", mrz=[])

    def broken(*_args: Any, **_kwargs: Any) -> None:
        raise ValueError("Codeword length exceeds field maximum")

    monkeypatch.setattr(zxingcpp, "read_barcodes", broken)

    assert main([str(cards)]) == 0

    assert "PDF417: not decoded" in capsys.readouterr().out


def test_reads_the_mrz_when_the_barcode_is_printed_upside_down(
    cards: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    draw_card_back(cards / "a.png")
    with Image.open(cards / "a.png") as card:
        top = (0, 0, card.width, 470)
        card.paste(card.crop(top).rotate(180), top)
        card.save(cards / "a.png")

    main([str(cards)])

    assert "check digits: all pass" in capsys.readouterr().out
