"""ICAO Doc 9303 TD1 machine-readable zone (3 lines of 30 characters)."""

import re
from collections.abc import Sequence
from dataclasses import dataclass

TD1_LINE = re.compile(r"[A-Z0-9<]{30}")


@dataclass(frozen=True)
class Td1:
    document_code: str
    issuer: str
    document_number: str
    document_number_overflows: bool
    optional_1: str
    birth_date: str
    """YYMMDD as printed; the MRZ does not carry the century."""
    sex: str
    expiry_date: str
    nationality: str
    optional_2: str
    name: str
    failed_checks: list[str]


def check_digit(text: str) -> str:
    total = 0
    for position, char in enumerate(text):
        value = 0 if char == "<" else int(char, 36)
        total += value * (7, 3, 1)[position % 3]
    return str(total % 10)


def parse_td1(lines: Sequence[str]) -> Td1:
    """Parse a TD1 MRZ. Bad check digits are reported, not raised."""
    if len(lines) != 3 or not all(TD1_LINE.fullmatch(line) for line in lines):
        raise ValueError("A TD1 MRZ is 3 lines of 30 characters from A-Z, 0-9 and <")
    first, second, third = lines

    number, number_check, optional_1 = first[5:14], first[14], first[15:30]
    # A number longer than 9 characters puts "<" where its check digit would be
    # and continues, check digit last, in the optional field.
    continuation, _, rest = optional_1.partition("<")
    overflows = number_check == "<" and continuation != ""
    if overflows:
        number, number_check, optional_1 = number + continuation[:-1], continuation[-1], rest

    composite = first[5:30] + second[0:7] + second[8:15] + second[18:29]
    checks = [
        ("document number", number, number_check),
        ("birth date", second[0:6], second[6]),
        ("expiry date", second[8:14], second[14]),
        ("composite", composite, second[29]),
    ]
    return Td1(
        document_code=first[0:2].rstrip("<"),
        issuer=first[2:5].rstrip("<"),
        document_number=number.rstrip("<"),
        document_number_overflows=overflows,
        optional_1=optional_1.rstrip("<"),
        birth_date=second[0:6],
        sex=second[7],
        expiry_date=second[8:14],
        nationality=second[15:18].rstrip("<"),
        optional_2=second[18:29].rstrip("<"),
        name=third.rstrip("<"),
        failed_checks=[label for label, text, digit in checks if check_digit(text) != digit],
    )
