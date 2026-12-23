"""Keep the real card images traceable: which card, which labels, which split (plan §7).

    python -m nid_originality.dataset inventory --data FOLDER
    python -m nid_originality.dataset split     --data FOLDER
    python -m nid_originality.dataset check     --data FOLDER [--only leakage,...]

FOLDER holds the images, their .gt.txt transcriptions and manifest.json (corners).
The tool writes only catalogue.csv and holdout.txt there. It never prints names, dates or card numbers.
"""

import argparse
import csv
import getpass
import hashlib
import json
import re
import subprocess
import sys
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, fields
from pathlib import Path, PurePosixPath
from typing import Any

CATALOGUE = "catalogue.csv"
HOLDOUT = "holdout.txt"
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}
UNSUPPORTED_SUFFIXES = {".webp", ".bmp", ".tif", ".tiff", ".heic", ".heif", ".jfif"}
IMAGE_NAME = re.compile(r"(nid_\d+(?:_\d+)?)_(front|back)")
LABEL_LINE = re.compile(r"\s*(#?)\s*([^:：]+?)\s*[:：]\s*(.*?)\s*$")
NUMBER_LABEL = re.compile(r"(ID|NID)\s*NO", re.IGNORECASE)
CARD_TYPES = {"smart": "smart", "regular": "old"}
NUMBER_LENGTHS = {"smart": {10}, "old": {10, 13, 17}}
HOLDOUT_CARDS = range(30, 41)
HOLDOUT_TARGET = 35
STRATUM_TOLERANCE = 0.15
PROJECT = Path(__file__).resolve().parents[2]
ENTERED_BY_PEOPLE = ("provenance", "consent", "consent_ref", "same_card_as", "split")
CHECKED_STATUSES = {"verified", "ai_checked"}
CONSENT_VALUES = {"", "granted", "refused"}
SPLITS = ("holdout", "train", "excluded")


@dataclass
class CatalogueRow:
    """One row of the catalogue."""

    image: str
    card_id: str
    """The physical card: the lowest label_id among all images known to show it."""
    label_id: str
    """The card number in the file's own label."""
    side: str
    card_type: str
    label_status: str
    corners: str
    sha256: str
    provenance: str = ""
    consent: str = ""
    consent_ref: str = ""
    same_card_as: str = ""
    split: str = ""
    on_disk: bool = field(default=True, init=False)
    """Not saved. False for a row whose file is missing: its consent and split are kept."""


COLUMNS = [f.name for f in fields(CatalogueRow) if f.name != "on_disk"]


@dataclass
class Transcription:
    header: dict[str, str] = field(default_factory=dict)
    text: dict[str, str] = field(default_factory=dict)

    @property
    def card_number(self) -> str:
        for label, value in self.text.items():
            if NUMBER_LABEL.match(label):
                return "".join(str(unicodedata.decimal(c)) for c in value if c.isdecimal())
        return ""


class DatasetError(Exception):
    """A problem the person running the command has to fix."""


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Catalogue, split and check the real card images.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, purpose in (
        ("inventory", "count the cards and refresh the catalogue"),
        ("split", "fix the static holdout and give new cards a split"),
        ("check", "fail if the dataset is not ready to use"),
    ):
        command = commands.add_parser(name, help=purpose)
        command.add_argument("--data", type=Path, required=True, help="folder of card images")
        if name == "check":
            command.add_argument(
                "--only", default=",".join(CHECKS), help=f"comma-separated: {', '.join(CHECKS)}"
            )
    args = parser.parse_args(argv)
    if not args.data.is_dir():
        parser.error(f"not a folder: {args.data}")
    try:
        if args.command == "inventory":
            return inventory(args.data)
        if args.command == "split":
            return split(args.data)
        chosen = args.only.split(",")
        if unknown := set(chosen) - set(CHECKS):
            parser.error(f"unknown check: {', '.join(sorted(unknown))}")
        return check(args.data, chosen)
    except DatasetError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


def inventory(data: Path) -> int:
    images = scan(data)
    save_catalogue(data, images)

    absent = [row.image for row in images if not row.on_disk]
    images = [row for row in images if row.on_disk]
    cards = group_by_card(images)
    print(f"{len(images)} images, {len(cards)} cards")
    for card_type in ("smart", "old", "unknown"):
        sides = Counter(
            "+".join(side for side in ("front", "back") if side in {i.side for i in card})
            for card in cards.values()
            if type_of(card) == card_type
        )
        print(
            f"  {card_type}: {sides['front+back']} front+back, "
            f"{sides['front']} front only, {sides['back']} back only"
        )
    merged = {
        card_id: sorted({i.label_id for i in card})
        for card_id, card in cards.items()
        if len({i.label_id for i in card}) > 1
    }
    if merged:
        print("Labelled as different cards but the same card:")
        for label_ids in merged.values():
            print("  " + " = ".join(label_ids))
    if absent:
        print(f"Missing files, kept in the catalogue: {', '.join(absent)}")
    return 0


def split(data: Path) -> int:
    """Give every image a split. A split, once given, only changes to "excluded"."""
    images = scan(data)
    people = group_by_person(data, images)
    for person in people:
        if any(image.consent == "refused" for image in person):
            for image in person:
                image.split = "excluded"
    held_out = load_holdout(data)
    for image in images:
        if image.label_id in held_out:
            image.split = image.split or "holdout"
    if not held_out and not any(image.split == "holdout" for image in images):
        choose_holdout(data, images)
    for person in people:
        known = splits_in_use(person)
        if len(known) > 1:
            continue  # Already leaking: `check` reports it, a person decides.
        for image in person:
            image.split = image.split or (min(known) if known else "train")
    if not held_out:
        save_holdout(data, images)
    save_catalogue(data, images)

    for name in SPLITS:
        cards = group_by_card(image for image in images if image.split == name)
        types = Counter(type_of(card) for card in cards.values())
        print(f"{name}: {len(cards)} cards ({', '.join(f'{n} {t}' for t, n in sorted(types.items()))})")
    return 0


def choose_holdout(data: Path, images: list[CatalogueRow]) -> None:
    """Pick cards at random but repeatably, in proportion to each card type.

    Only cards with a front and a back qualify, because the cross-match needs both.
    """
    if any(image.split == "train" for image in images):
        raise DatasetError("cards are already in train, so a new holdout would not be unseen")
    eligible: dict[str, list[list[CatalogueRow]]] = {"smart": [], "old": []}
    for person in group_by_person(data, images):
        card_type = type_of(person)
        if (
            card_type in eligible
            and len(group_by_card(person)) == 1
            and {image.side for image in person} == {"front", "back"}
            and not any(image.split for image in person)
        ):
            eligible[card_type].append(person)
    total = sum(map(len, eligible.values()))
    if total < HOLDOUT_CARDS.start:
        raise DatasetError(
            f"the holdout needs at least {HOLDOUT_CARDS.start} cards of known type "
            f"with front and back; found {total}"
        )
    target = min(HOLDOUT_TARGET, total)
    smart = round(target * len(eligible["smart"]) / total)
    for card_type, count in (("smart", smart), ("old", target - smart)):
        shuffled = sorted(
            eligible[card_type],
            key=lambda card: hashlib.sha256(f"holdout {card[0].card_id}".encode()).digest(),
        )
        for card in shuffled[:count]:
            for image in card:
                image.split = "holdout"


def check(data: Path, chosen: Sequence[str]) -> int:
    images = scan(data)
    failed = False
    for name in chosen:
        problems = CHECKS[name](data, images)
        print(f"{'FAIL' if problems else 'ok  '} {name}")
        for problem, where in problems.items():
            failed = True
            more = f" and {len(where) - 5} more" if len(where) > 5 else ""
            print(f"       {problem} ({len(where)}): {', '.join(where[:5])}{more}")
    return 1 if failed else 0


Problems = dict[str, list[str]]
"""What is wrong, and the images, cards or folders it is wrong for."""


def problems_of(found: Iterable[tuple[str, str]]) -> Problems:
    problems = defaultdict(list)
    for problem, where in found:
        problems[problem].append(where)
    return dict(problems)


def check_leakage(data: Path, images: list[CatalogueRow]) -> Problems:
    def leaks(group: Iterable[CatalogueRow]) -> bool:
        return len(splits_in_use(group)) > 1

    cards = [("card in more than one split", c) for c, card in group_by_card(images).items() if leaks(card)]
    people = [
        ("cards of one person in more than one split", " + ".join(sorted(group_by_card(person))))
        for person in group_by_person(data, images)
        if leaks(person) and len(group_by_card(person)) > 1
    ]
    return problems_of(cards + people)


def check_catalogue(data: Path, images: list[CatalogueRow]) -> Problems:
    saved = {(row.image, row.sha256) for row in load_catalogue(data)}
    current = {(image.image, image.sha256) for image in images if image.on_disk}
    return problems_of(
        [("new or changed since the last inventory", name) for name, _ in sorted(current - saved)]
        + [("in the catalogue but not on disk", name) for name, _ in sorted(saved - current)]
    )


def check_labels(data: Path, images: list[CatalogueRow]) -> Problems:
    used = [image for image in images if image.on_disk and image.split != "excluded"]
    with_rois = images_with_rois(data)
    found = []
    for image in used:
        name = IMAGE_NAME.match(image.image)
        if image.label_status == "missing":
            found.append(("no transcription file", image.image))
        elif name is None or (name[1], name[2]) != (image.label_id, image.side):
            found.append(("file name and label disagree on card or side", image.image))
        if image.corners != "yes":
            found.append(("no corners in manifest.json", image.image))
        if image.image not in with_rois:
            found.append(("no ROI boxes in rois.coco.json", image.image))
    for card_id, card in group_by_card(used).items():
        if type_of(card) == "unknown":
            found.append(("card type unknown or contradictory", card_id))
    return problems_of(found)


def check_transcription(data: Path, images: list[CatalogueRow]) -> Problems:
    found = []
    for image in images:
        if image.split != "holdout" or image.side != "front" or not image.on_disk:
            continue
        transcription = read_transcription(data, Path(image.image).stem)
        if image.label_status not in CHECKED_STATUSES:
            found.append(("held-out front not checked against its image", image.image))
        if not (transcription.text.get("Name") and transcription.text.get("Date of Birth")):
            found.append(("held-out front without an English name or date of birth", image.image))
        if len(transcription.card_number) not in NUMBER_LENGTHS.get(image.card_type, set()):
            found.append(("held-out number has the wrong length for the card type", image.image))
    return problems_of(found)


def check_holdout(data: Path, images: list[CatalogueRow]) -> Problems:
    recorded = load_holdout(data)
    held_out = group_by_card(image for image in images if image.split == "holdout")
    found = [
        ("split is not train, holdout or excluded", image.image)
        for image in images
        if image.split not in SPLITS
    ]
    if not recorded:
        found.append(("no record of the fixed holdout; run split", HOLDOUT))
    found += [
        ("left the fixed holdout", image.image)
        for image in images
        if image.label_id in recorded and image.split == "train"
    ]
    found += [
        ("joined the fixed holdout", image.image)
        for person in group_by_person(data, images)
        if not recorded & {image.label_id for image in person}
        for image in person
        if image.split == "holdout"
    ]
    if len(held_out) not in HOLDOUT_CARDS:
        limits = f"{HOLDOUT_CARDS.start}-{HOLDOUT_CARDS.stop - 1}"
        found.append((f"the holdout must have {limits} cards", f"it has {len(held_out)}"))
    usable = group_by_card(image for image in images if image.split != "excluded")
    here, overall = smart_share(held_out.values()), smart_share(usable.values())
    if abs(here - overall) > STRATUM_TOLERANCE:
        found.append(("the holdout is not stratified", f"{here:.0%} smart, {overall:.0%} overall"))
    return problems_of(found)


def smart_share(cards: Iterable[list[CatalogueRow]]) -> float:
    types = Counter(type_of(card) for card in cards)
    return types["smart"] / ((types["smart"] + types["old"]) or 1)


def check_storage(data: Path, _: list[CatalogueRow]) -> Problems:
    folder = data.resolve()
    found = []
    if folder.is_relative_to(PROJECT):
        found.append(("card data is inside the project folder", str(folder)))
    for parent in (folder, *folder.parents):
        if (parent / ".git").exists():
            found.append(("card data is under version control", str(parent)))
    found += [("other accounts have access", account) for account in other_accounts(folder)]
    return problems_of(found)


def other_accounts(folder: Path) -> list[str]:
    """Accounts with access to the folder besides its user and the system's own."""
    if sys.platform != "win32":
        return ["group or others"] if folder.stat().st_mode & 0o077 else []
    listing = subprocess.run(["icacls", str(folder)], capture_output=True, text=True)
    if listing.returncode != 0:
        raise DatasetError(f"cannot read the permissions of {folder}")
    accounts = re.findall(r"^\s*(.+?):\(", listing.stdout.replace(str(folder), "", 1), re.MULTILINE)
    expected = {"system", "administrators", "owner rights", getpass.getuser().lower()}
    return sorted({a for a in accounts if a.split("\\")[-1].lower() not in expected})


CHECKS = {
    "leakage": check_leakage,
    "catalogue": check_catalogue,
    "labels": check_labels,
    "transcription": check_transcription,
    "holdout": check_holdout,
    "storage": check_storage,
}


def scan(data: Path) -> list[CatalogueRow]:
    """Describe the images on disk, keeping what people entered in the catalogue."""
    paths = sorted(p for p in data.iterdir() if p.suffix.lower() in IMAGE_SUFFIXES)
    stray = [
        p.relative_to(data).as_posix()
        for p in sorted(data.rglob("*"))
        if p.suffix.lower() in IMAGE_SUFFIXES | UNSUPPORTED_SUFFIXES and p not in paths
    ]
    if stray:
        raise DatasetError(f"images must be PNG or JPEG files directly in the folder: {', '.join(stray)}")
    unnamed = [p.name for p in paths if not IMAGE_NAME.match(p.name)]
    if unnamed:
        raise DatasetError(f"cannot tell the card and side from the name: {', '.join(unnamed)}")

    with_corners = images_with_corners(data)
    previous = load_catalogue(data)
    by_name = {row.image: row for row in previous}
    by_content = {row.sha256: row for row in previous}
    contents = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}
    kept = set()
    images = []
    same_card = Groups()
    for path in paths:
        name = IMAGE_NAME.match(path.name)
        assert name is not None
        transcription = read_transcription(data, path.stem)
        image = CatalogueRow(
            image=path.name,
            card_id="",
            label_id=transcription.header.get("card_id", name[1]),
            side=transcription.header.get("side", name[2]),
            card_type=CARD_TYPES.get(transcription.header.get("nid_version", ""), "unknown"),
            label_status=transcription.header.get("label_status", "missing"),
            corners="yes" if path.name in with_corners else "no",
            sha256=contents[path.name],
        )
        # Consent belongs to the picture, so the content decides before the name does.
        entered = by_name.get(image.image)
        if entered is None or entered.sha256 != image.sha256:
            if image.sha256 in by_content:
                entered = by_content[image.sha256]
            elif entered and entered.sha256 in contents.values():
                entered = None  # That picture now has another name.
        if entered:
            kept.add(entered.image)
            for column in ENTERED_BY_PEOPLE:
                setattr(image, column, getattr(entered, column))
        images.append(image)
        if len(transcription.card_number) >= 10:
            # A 17-digit number is the birth year followed by the 13-digit number.
            same_card.join(image.label_id, f"number {transcription.card_number[-13:]}")

    on_disk = {image.image for image in images}
    for row in previous:
        if row.image not in kept | on_disk:
            row.on_disk = False
            same_card.join(row.label_id, row.card_id)
            images.append(row)

    label_ids = {image.label_id for image in images}
    for image in images:
        same_card.join(image.label_id, f"content {image.sha256}")
        if image.same_card_as:
            if image.same_card_as not in label_ids:
                raise DatasetError(f"{image.image}: same_card_as {image.same_card_as} is not a label_id")
            same_card.join(image.label_id, image.same_card_as)

    lowest: dict[str, str] = {}
    for label_id in sorted(label_ids):
        lowest.setdefault(same_card.find(label_id), label_id)
    for image in images:
        image.card_id = lowest[same_card.find(image.label_id)]
    return images


class Groups:
    """Union-find over strings."""

    def __init__(self) -> None:
        self._parent: dict[str, str] = {}

    def find(self, item: str) -> str:
        while (parent := self._parent.get(item, item)) != item:
            item = parent
        return item

    def join(self, a: str, b: str) -> None:
        self._parent[self.find(a)] = self.find(b)


def read_transcription(data: Path, stem: str) -> Transcription:
    result = Transcription()
    path = data / f"{stem}.gt.txt"
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            if match := LABEL_LINE.match(line):
                (result.header if match[1] else result.text)[match[2]] = match[3]
    return result


def base_name(path: str) -> str:
    """The file name in a path written on any operating system."""
    return PurePosixPath(path.replace("\\", "/")).name


def images_with_corners(data: Path) -> set[str]:
    path = data / "manifest.json"
    if not path.exists():
        return set()
    entries: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8-sig"))
    return {
        base_name(output["path"])
        for entry in entries
        for output in entry["outputs"]
        if len(output.get("quad", [])) == 4
    }


def images_with_rois(data: Path) -> set[str]:
    """Images with at least one box in a COCO export from CVAT or Label Studio."""
    path = data / "rois.coco.json"
    if not path.exists():
        return set()
    coco: dict[str, Any] = json.loads(path.read_text(encoding="utf-8-sig"))
    boxed = {annotation["image_id"] for annotation in coco["annotations"]}
    return {
        base_name(image["file_name"])
        for image in coco["images"]
        if image["id"] in boxed
    }


def load_catalogue(data: Path) -> list[CatalogueRow]:
    path = data / CATALOGUE
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if set(reader.fieldnames or ()) != set(COLUMNS):
            raise DatasetError(f"{path} must have exactly these columns: {', '.join(COLUMNS)}")
        rows = [CatalogueRow(**{c: (row[c] or "").strip() for c in COLUMNS}) for row in reader]
    for row in rows:
        row.consent = row.consent.lower()
        row.split = row.split.lower()
        if row.consent not in CONSENT_VALUES:
            raise DatasetError(f"{row.image}: consent must be granted, refused or empty, not {row.consent}")
    return rows


def save_catalogue(data: Path, images: Iterable[CatalogueRow]) -> None:
    path = data / CATALOGUE
    draft = path.with_suffix(".tmp")
    # The byte order mark makes Excel read the file as UTF-8.
    with draft.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(COLUMNS)
        writer.writerows([getattr(image, column) for column in COLUMNS] for image in images)
    try:
        draft.replace(path)
    except PermissionError as error:
        draft.unlink()
        raise DatasetError(f"cannot write {path}; is it open in Excel?") from error


def load_holdout(data: Path) -> set[str]:
    """The label_ids that were held out when the holdout was fixed."""
    path = data / HOLDOUT
    return set(path.read_text(encoding="utf-8").split()) if path.exists() else set()


def save_holdout(data: Path, images: Iterable[CatalogueRow]) -> None:
    label_ids = sorted({image.label_id for image in images if image.split == "holdout"})
    (data / HOLDOUT).write_text("\n".join(label_ids) + "\n", encoding="utf-8")


def splits_in_use(images: Iterable[CatalogueRow]) -> set[str]:
    """More than one means leakage. Excluded images are never used, so they cannot leak."""
    return {image.split for image in images} - {"", "excluded"}


def group_by_card(images: Iterable[CatalogueRow]) -> dict[str, list[CatalogueRow]]:
    cards = defaultdict(list)
    for image in images:
        cards[image.card_id].append(image)
    return dict(cards)


def group_by_person(data: Path, images: Iterable[CatalogueRow]) -> list[list[CatalogueRow]]:
    """Group the cards that carry the same English name and date of birth.

    They may be two cards (say an old one and its replacement), but they share a
    portrait and text, so they must not be in different splits.
    """
    images = list(images)
    same_person = Groups()
    for image in images:
        text = read_transcription(data, Path(image.image).stem).text
        name, born = (re.sub(r"\W", "", text.get(k, "")).lower() for k in ("Name", "Date of Birth"))
        if name and born:
            same_person.join(image.card_id, f"person {name} {born}")
    people = defaultdict(list)
    for image in images:
        people[same_person.find(image.card_id)].append(image)
    return list(people.values())


def type_of(card: Iterable[CatalogueRow]) -> str:
    """The card's type, or "unknown" when its images are unlabelled or disagree."""
    types = {image.card_type for image in card}
    return types.pop() if len(types) == 1 else "unknown"


if __name__ == "__main__":
    sys.exit(main())
