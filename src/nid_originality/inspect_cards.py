"""Show what the barcode and MRZ on real card backs contain (plan §11, Phase 0).

    python -m nid_originality.inspect_cards FOLDER [--confirm-mrz]

Everything runs locally and results go to the terminal only. The output contains
real personal data: do not redirect it to a file or paste it anywhere.
"""

import argparse
import io
import re
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import zxingcpp
from PIL import Image, ImageFilter, ImageOps

from nid_originality.mrz import TD1_LINE, Td1, parse_td1

PHOTO_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".heif"}
TAGGED_FIELD = re.compile(r"(?=<(\w+)>(.*?)</\1>)", re.DOTALL)  # lookahead finds nested tags
BICUBIC = Image.Resampling.BICUBIC
OCR_WIDTHS = (1000, 1600, 2400)
# Tesseract drops characters from long runs of "<" or reads them as K.
# Three "<" are required so that a one-letter given name such as RAHMAN<<K survives.
TRAILING_FILLER = re.compile(r"<<<[<K]*$")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Show the PDF417 and MRZ contents of card backs.",
        epilog="The output is real personal data: do not save it to a file or share it.",
    )
    parser.add_argument("folder", type=Path, help="folder of card backs, one photo per card")
    parser.add_argument(
        "--confirm-mrz", action="store_true", help="ask a person to confirm or retype each MRZ"
    )
    args = parser.parse_args(argv)
    if not args.folder.is_dir():
        parser.error(f"not a folder: {args.folder}")
    tesseract = shutil.which("tesseract")
    if tesseract is None:
        print("Tesseract is not installed, so MRZ lines must be typed with --confirm-mrz.")

    photos = sorted(p for p in args.folder.iterdir() if p.suffix.lower() in PHOTO_SUFFIXES)
    decoded = mrz_passed = 0
    for path in photos:
        try:
            with Image.open(path) as opened:
                photo = ImageOps.exif_transpose(opened).convert("RGB")
        except (OSError, Image.DecompressionBombError):
            print(f"\n{path.name}: could not be opened as an image (convert HEIC to JPEG)")
            continue
        print(f"\n=== {path.name} ({photo.width}x{photo.height})")
        barcodes = read_pdf417(photo)
        show_barcodes(barcodes)
        decoded += bool(barcodes)
        views = [photo]
        if barcodes and barcodes[0].rotation:
            # The MRZ runs parallel to the barcode but may face the other way, so also
            # try the photo as taken and levelled by the barcode's angle.
            views.append(photo.rotate(barcodes[0].rotation, expand=True, resample=BICUBIC))
        lines: list[str] = []
        if tesseract:
            try:
                lines = read_mrz(views, tesseract)
            except subprocess.CalledProcessError as error:
                print(f"Tesseract failed: {error.stderr.decode(errors='replace').strip()}")
        mrz_passed += show_mrz(lines, confirm=args.confirm_mrz)

    print(f"\nPhotos tried: {len(photos)}")
    print(f"PDF417 decoded: {decoded}")
    print(f"MRZ read with all check digits passing: {mrz_passed}")
    return 0


def read_pdf417(photo: Image.Image) -> list[zxingcpp.Barcode]:
    """Try the photo as it is, then sharpened; soft card photos often decode only sharpened."""
    grey = photo.convert("L")
    local, histogram = zxingcpp.Binarizer.LocalAverage, zxingcpp.Binarizer.GlobalHistogram
    attempts = (
        (1, None, local),
        (1, ImageFilter.UnsharpMask(radius=2, percent=100), local),
        (3, ImageFilter.UnsharpMask(radius=2, percent=250), histogram),
    )
    for scale, sharpen, binarizer in attempts:
        image = grey
        if scale > 1:
            image = grey.resize((grey.width * scale, grey.height * scale), Image.Resampling.LANCZOS)
        if sharpen:
            image = image.filter(sharpen)
        try:
            barcodes = zxingcpp.read_barcodes(
                image,
                formats=zxingcpp.BarcodeFormats(zxingcpp.BarcodeFormat.PDF417),
                binarizer=binarizer,
            )
        except ValueError:  # raised by zxing-cpp itself on some damaged symbols
            continue
        if barcodes:
            return barcodes
    return []


def show_barcodes(barcodes: Sequence[zxingcpp.Barcode]) -> None:
    if not barcodes:
        print("PDF417: not decoded")
    for barcode in barcodes:
        payload = barcode.bytes
        print(f"PDF417: {len(payload)} bytes")
        print(f"  {visible(payload)}")
        for name, value in TAGGED_FIELD.findall(payload.decode("latin-1")):
            print(f"  {name}: {len(value)} characters, {alphabet(value)}")


def visible(payload: bytes) -> str:
    """Printable ASCII as is, every other byte as \\xNN."""
    return "".join(chr(b) if 32 <= b < 127 else f"\\x{b:02x}" for b in payload)


def alphabet(value: str) -> str:
    """The narrowest alphabet that covers the value, as a hint to its encoding."""
    for name, pattern in (
        ("digits", r"[0-9]+"),
        ("hex", r"[0-9A-F]+|[0-9a-f]+"),
        ("base64 alphabet", r"[A-Za-z0-9+/]+={0,2}"),
        ("printable ASCII", r"[ -~]+"),
    ):
        if re.fullmatch(pattern, value):
            return name
    return "empty" if not value else "binary or non-ASCII"


def read_mrz(views: Sequence[Image.Image], tesseract: str) -> list[str]:
    """Try each view and its lower half at several sizes; keep the most consistent MRZ."""
    best: list[str] = []
    fewest_failures = sys.maxsize
    for width in OCR_WIDTHS:
        for view in views:
            lower_half = view.crop((0, view.height // 2, view.width, view.height))
            for region in (view, lower_half):
                lines = find_mrz_lines(ocr(region, width, tesseract))
                if not lines:
                    continue
                failures = len(parse_td1(lines).failed_checks)
                if failures == 0:
                    return lines
                if failures < fewest_failures:
                    best, fewest_failures = lines, failures
    return best


def ocr(image: Image.Image, width: int, tesseract: str) -> str:
    grey = ImageOps.autocontrast(image.convert("L"))
    grey = grey.resize((width, max(1, round(grey.height * width / grey.width))))
    png = io.BytesIO()
    grey.save(png, "PNG")
    # stdin/stdout keep the image and the text off the disk.
    result = subprocess.run(
        [tesseract, "stdin", "stdout", "--psm", "6",
         "-c", "tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789<"],
        input=png.getvalue(), capture_output=True, check=True,
    )  # fmt: skip
    return result.stdout.decode("utf-8")


def find_mrz_lines(text: str) -> list[str]:
    rows = [tidy_filler(row) for row in text.replace(" ", "").splitlines() if row]
    for start in range(len(rows) - 2):
        candidate = rows[start : start + 3]
        if all(TD1_LINE.fullmatch(row) for row in candidate):
            return candidate
    return []


def tidy_filler(row: str) -> str:
    """Restore a run of "<" that ends a line; anything else misread is left as it is."""
    kept = TRAILING_FILLER.sub("", row)
    return row if kept == row else kept.ljust(30, "<")


def show_mrz(lines: list[str], confirm: bool) -> bool:
    source = "read by OCR, trailing < filler tidied, not confirmed"
    if lines or not confirm:
        print(f"MRZ ({source}):" if lines else "MRZ: not read")
        for line in lines:
            print(f"  {line}")
    if confirm:
        typed = ask_for_mrz(lines)
        if typed:
            lines, source = typed, "typed by a person"
        elif lines:
            source = "confirmed by a person"
        print(f"MRZ ({source}):" if lines else "MRZ: skipped")
    if not lines:
        return False
    mrz = parse_td1(lines)
    print(f"  line 1 positions 6-14: {lines[0][5:14]}   15: {lines[0][14]}   16-30: {lines[0][15:]}")
    show_mrz_fields(mrz)
    return not mrz.failed_checks


def ask_for_mrz(read: list[str]) -> list[str]:
    """Three typed lines, or nothing if the person just presses Enter."""
    choice = "accept the lines above" if read else "skip"
    while True:
        first = input(f"Type MRZ line 1 of 3, or press Enter to {choice}: ").strip()
        if not first:
            return []
        rest = [input(f"Type MRZ line {number} of 3: ").strip() for number in (2, 3)]
        lines = [line.replace(" ", "").upper() for line in (first, *rest)]
        if all(TD1_LINE.fullmatch(line) for line in lines):
            return lines
        lengths = ", ".join(str(len(line)) for line in lines)
        print(f"Each line needs 30 characters from A-Z, 0-9 and <. You typed {lengths}.")


def show_mrz_fields(mrz: Td1) -> None:
    number = mrz.document_number
    overflow = "overflows into optional field 1" if mrz.document_number_overflows else "no overflow"
    print(f"  document number: {number} ({len(number)} characters, {overflow})")
    print(f"  document code / issuer / nationality: "
          f"{mrz.document_code} / {mrz.issuer} / {mrz.nationality}")  # fmt: skip
    print(f"  optional field 1: {mrz.optional_1 or '(empty)'}")
    print(f"  optional field 2: {mrz.optional_2 or '(empty)'}")
    print(f"  birth date YYMMDD: {mrz.birth_date}   expiry date YYMMDD: {mrz.expiry_date}")
    print(f"  name: {mrz.name} (no check digit covers the name)")
    failed = ", ".join(mrz.failed_checks)
    print(f"  check digits: {'FAILED for ' + failed if failed else 'all pass'}")


if __name__ == "__main__":
    sys.exit(main())
