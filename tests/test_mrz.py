"""Expected values are the TD1 specimens published in ICAO Doc 9303 part 5."""

import pytest

from nid_originality.mrz import parse_td1

SPECIMEN = [
    "I<UTOD231458907<<<<<<<<<<<<<<<",
    "7408122F1204159UTO<<<<<<<<<<<6",
    "ERIKSSON<<ANNA<MARIA<<<<<<<<<<",
]
OVERFLOW_SPECIMEN = [
    "I<UTOD23145890<7349<<<<<<<<<<<",
    "3407127M9507122UTO<<<<<<<<<<<2",
    "STEVENSON<<PETER<JOHN<<<<<<<<<",
]


def test_reads_the_fields_of_the_icao_specimen() -> None:
    mrz = parse_td1(SPECIMEN)

    assert mrz.document_number == "D23145890"
    assert mrz.document_number_overflows is False
    assert mrz.birth_date == "740812"
    assert mrz.expiry_date == "120415"
    assert mrz.name == "ERIKSSON<<ANNA<MARIA"
    assert mrz.failed_checks == []


def test_joins_a_document_number_that_overflows_into_the_optional_field() -> None:
    mrz = parse_td1(OVERFLOW_SPECIMEN)

    assert mrz.document_number == "D23145890734"
    assert mrz.document_number_overflows is True
    assert mrz.failed_checks == []


@pytest.mark.parametrize(
    ("line", "position", "expected"),
    [
        (0, 14, ["document number", "composite"]),
        (1, 6, ["birth date", "composite"]),
        (1, 14, ["expiry date", "composite"]),
        (1, 29, ["composite"]),
    ],
)
def test_names_every_check_digit_that_fails(line: int, position: int, expected: list[str]) -> None:
    lines = list(SPECIMEN)
    wrong = "1" if lines[line][position] != "1" else "2"
    lines[line] = lines[line][:position] + wrong + lines[line][position + 1 :]

    assert parse_td1(lines).failed_checks == expected


def test_an_overflow_marker_with_nothing_after_it_fails_the_number_check() -> None:
    lines = ["I<UTOD23145890<<<<<<<<<<<<<<<<", *SPECIMEN[1:]]

    assert "document number" in parse_td1(lines).failed_checks


@pytest.mark.parametrize("lines", [SPECIMEN[:2], [SPECIMEN[0][:-1], *SPECIMEN[1:]], ["é" * 30] * 3])
def test_refuses_text_that_is_not_three_lines_of_thirty_mrz_characters(lines: list[str]) -> None:
    with pytest.raises(ValueError, match="3 lines of 30"):
        parse_td1(lines)
