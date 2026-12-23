"""The full answer an operator gets."""

import pytest
from pydantic import ValidationError

from nid_originality.contract import OperatorResponse, PillarStatus
from nid_originality.engine import verify
from synthetic import synthetic_card

PILLARS = ["optical_tilt", "presentation_attack", "layout_security", "machine_readable", "tamper_portrait"]


def stub_result() -> OperatorResponse:
    return verify(synthetic_card("front"), synthetic_card("back")).response


def test_every_check_that_does_not_exist_yet_is_inconclusive() -> None:
    result = stub_result().model_dump(mode="json")

    assert result["verdict"] == "MANUAL_REVIEW"
    assert result["pillars"] == {
        pillar: {"status": "INCONCLUSIVE", "risk": None, "reason_codes": ["NOT_IMPLEMENTED"]} for pillar in PILLARS
    }


def test_the_operator_response_has_the_fields_of_the_plan() -> None:
    assert set(stub_result().model_dump()) == {
        "verification_id",
        "verdict",
        "card_type",
        "template_version",
        "overall_risk_score",
        "pillars",
        "machine_readable_checks",
        "model_versions",
        "policy_version",
        "review_vault_ref",
    }


@pytest.mark.parametrize("pillar", PILLARS)
@pytest.mark.parametrize("status", [PillarStatus.INCONCLUSIVE, PillarStatus.FAIL])
def test_a_card_cannot_be_authentic_unless_every_pillar_passed(pillar: str, status: PillarStatus) -> None:
    pillars: dict[str, dict[str, object]] = {
        name: {"status": "PASS", "risk": 0.1, "reason_codes": []} for name in PILLARS
    }
    result = stub_result().model_dump() | {"verdict": "AUTHENTIC", "pillars": pillars}
    OperatorResponse.model_validate(result)

    pillars[pillar]["status"] = status

    with pytest.raises(ValidationError, match="AUTHENTIC"):
        OperatorResponse.model_validate(result)


@pytest.mark.parametrize("risk", [-0.1, 1.1])
def test_risk_runs_from_0_to_1(risk: float) -> None:
    result = stub_result().model_dump()
    result["pillars"]["optical_tilt"]["risk"] = risk

    with pytest.raises(ValidationError, match="risk"):
        OperatorResponse.model_validate(result)


@pytest.mark.parametrize("private", ["1234567890", "KARIM", "<pin>1</pin>"])
def test_a_reason_code_cannot_carry_text_from_the_card(private: str) -> None:
    result = stub_result().model_dump()
    result["pillars"]["machine_readable"]["reason_codes"] = [private]

    with pytest.raises(ValidationError, match="reason_codes") as refusal:
        OperatorResponse.model_validate(result)

    assert private not in str(refusal.value)
