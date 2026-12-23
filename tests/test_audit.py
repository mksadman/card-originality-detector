"""What a verification leaves behind: an audit record, and no readable personal data anywhere."""

import dataclasses
import hashlib
import hmac
import logging
import subprocess
import sys
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from conftest import Service
from nid_originality.audit import AuditLog, AuditRecord
from nid_originality.engine import Verification, verify
from synthetic import photos

NID = "1234567890"
PRIVATE = [NID, "MOHAMMAD SPECIMEN", "<pin>5550001112223</pin>"]


def verified_with(nid_number: str | None) -> Callable[[bytes, bytes], Verification]:
    return lambda front, back: dataclasses.replace(verify(front, back), nid_number=nid_number)


def record_of(service: Service, nid_number: str | None) -> AuditRecord:
    with service.start(verify=verified_with(nid_number)) as client:
        answer = client.post("/v1/verifications", files=photos()).json()
    record = AuditLog(service.audit_db, service.hmac_key).find(answer["verification_id"])
    assert record is not None
    return record


def test_every_verification_leaves_a_record(service: Service) -> None:
    def verify_with_model(front: bytes, back: bytes) -> Verification:
        result = verify(front, back)
        response = result.response.model_copy(update={"model_versions": {"pad": "sha256:ab12"}})
        return dataclasses.replace(result, response=response)

    with service.start(verify=verify_with_model) as client:
        ids = [client.post("/v1/verifications", files=photos()).json()["verification_id"] for _ in range(2)]

    log = AuditLog(service.audit_db, service.hmac_key)
    for verification_id in ids:
        record = log.find(verification_id)
        assert record is not None
        assert timedelta(0) <= datetime.now(UTC) - record.recorded_at < timedelta(minutes=1)
        assert record.response.verdict == "MANUAL_REVIEW"
        assert record.response.pillars.layout_security.status == "INCONCLUSIVE"
        assert record.response.pillars.layout_security.reason_codes == ["NOT_IMPLEMENTED"]
        assert record.response.model_versions == {"pad": "sha256:ab12"}
        assert record.response.policy_version == "stub"


def test_the_evidence_of_a_verification_can_be_read(service: Service) -> None:
    with service.start() as client, service.start_review() as review:
        answer = client.post("/v1/verifications", files=photos()).json()
        evidence = review.get(f"/v1/operator/verifications/{answer['verification_id']}")
        unknown = review.get("/v1/operator/verifications/ver_unknown")

    assert "pillars" not in answer
    assert evidence.json()["verification_id"] == answer["verification_id"]
    assert evidence.json()["pillars"]["optical_tilt"]["reason_codes"] == ["NOT_IMPLEMENTED"]
    assert unknown.status_code == 404
    assert unknown.json() == {"detail": "UNKNOWN_VERIFICATION"}


def test_the_public_port_does_not_serve_the_evidence(service: Service) -> None:
    with service.start() as client:
        answer = client.post("/v1/verifications", files=photos()).json()
        response = client.get(f"/v1/operator/verifications/{answer['verification_id']}")

    assert response.status_code == 404
    assert response.json() == {"detail": "Not Found"}


def test_the_hmac_key_survives_a_restart(service: Service) -> None:
    assert record_of(service, NID).nid_hmac == record_of(service, NID).nid_hmac


@pytest.mark.parametrize("damaged", ["", "ab12", "not hex"])
def test_a_damaged_hmac_key_is_refused(service: Service, damaged: str) -> None:
    service.secrets.mkdir()
    (service.secrets / "hmac.key").write_text(damaged)

    with pytest.raises(SystemExit, match=r"hmac\.key"):
        service.start()


def test_the_nid_field_is_empty_until_a_number_is_decoded(service: Service) -> None:
    assert record_of(service, None).nid_hmac is None


@pytest.mark.parametrize("unreadable", ["", " - "])
def test_a_number_without_digits_leaves_the_field_empty(service: Service, unreadable: str) -> None:
    assert record_of(service, unreadable).nid_hmac is None


def test_the_nid_number_is_stored_only_as_an_hmac(service: Service) -> None:
    record = record_of(service, NID)

    assert record.nid_hmac == hmac.new(service.hmac_key, NID.encode(), hashlib.sha256).hexdigest()
    stored = b"".join(file.read_bytes() for file in service.audit_db.parent.iterdir())
    assert record.nid_hmac.encode() in stored
    assert NID.encode() not in stored
    assert service.hmac_key not in stored
    assert service.hmac_key.hex().encode() not in stored


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (NID, "123 456 7890"),
        (NID, " 123-456-7890\n"),
        (NID, "১২৩৪৫৬৭৮৯০"),
        ("5550001112223", "19905550001112223"),
    ],
    ids=["spaces", "hyphens", "Bangla digits", "with the birth year"],
)
def test_one_number_in_two_formats_gives_one_hmac(service: Service, first: str, second: str) -> None:
    assert record_of(service, first).nid_hmac == record_of(service, second).nid_hmac


def test_different_numbers_give_different_hmacs(service: Service) -> None:
    assert record_of(service, NID).nid_hmac != record_of(service, "1234567891").nid_hmac


def test_private_text_stays_out_of_logs_and_tracebacks(
    service: Service, caplog: pytest.LogCaptureFixture, capfd: pytest.CaptureFixture[str]
) -> None:
    number, name, barcode = PRIVATE

    def leaky_verify(front: bytes, back: bytes) -> Verification:
        log = logging.getLogger("some.ocr.library")
        log.warning("read %s", name)
        log.warning(f"decoded {barcode}")
        try:
            int(name)
        except ValueError as error:
            log.exception("cannot parse %s", number)
            raise RuntimeError(f"bad card {number} {barcode}") from error
        raise AssertionError

    with caplog.at_level(logging.DEBUG), service.start(verify=leaky_verify) as client:
        response = client.post("/v1/verifications", files=photos())

    assert response.status_code == 500
    assert response.json() == {"detail": "VERIFICATION_FAILED"}
    logged = caplog.text + "".join(capfd.readouterr()) + response.text
    for private in PRIVATE:
        assert private not in logged
    # What is left still leads to the fault.
    assert "some.ocr.library" in logged
    assert "RuntimeError" in logged
    assert "ValueError" in logged
    assert "in leaky_verify" in logged


def test_threads_warnings_and_panics_do_not_leak_private_text(service: Service) -> None:
    script = Path(__file__).with_name("leaky_service.py")
    run = subprocess.run(
        [sys.executable, script, service.secrets, service.audit_db],
        capture_output=True,
        text=True,
        timeout=60,
    )

    output = run.stdout + run.stderr
    assert "VERIFICATION_FAILED" in run.stdout, output
    assert "PRIVATE" not in output.replace('"PRIVATE-', "")  # source lines in a traceback quote the literals
    for origin in ("some.ocr.library", "UserWarning", "in crash", "ValueError", "Panic"):
        assert origin in output


def test_other_log_messages_are_kept(service: Service, caplog: pytest.LogCaptureFixture) -> None:
    with service.start():
        logging.getLogger("service").warning("disk is %s", "full")

    assert "disk is full" in caplog.text


def test_a_decoded_number_is_hidden_when_a_result_is_printed() -> None:
    card = photos()
    result = dataclasses.replace(verify(card["front"][1], card["back"][1]), nid_number=NID)

    assert NID not in repr(result)


def test_an_answer_is_withheld_if_it_cannot_be_recorded(service: Service) -> None:
    with service.start() as client:
        service.audit_db.unlink()
        response = client.post("/v1/verifications", files=photos())

    assert response.status_code == 500
    assert response.json() == {"detail": "VERIFICATION_FAILED"}
