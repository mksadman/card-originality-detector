"""What the service answers: everything to an operator, the minimum to a client (plan §8.2, §8.3)."""

from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

RETRY_LIMIT = 3

Risk = Annotated[float, Field(ge=0, le=1)]
"""Higher is more suspicious."""


class Verdict(StrEnum):
    AUTHENTIC = "AUTHENTIC"
    MANUAL_REVIEW = "MANUAL_REVIEW"
    REJECT = "REJECT"
    CAPTURE_RETRY = "CAPTURE_RETRY"


class PillarStatus(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    INCONCLUSIVE = "INCONCLUSIVE"


class ReasonCode(StrEnum):
    """A closed list, so that no text read from a card can reach the audit log as a reason."""

    NOT_IMPLEMENTED = "NOT_IMPLEMENTED"


class CardType(StrEnum):
    SMART_NID = "SMART_NID"
    OLD_NID = "OLD_NID"
    UNKNOWN = "UNKNOWN"


class Contract(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", protected_namespaces=(), hide_input_in_errors=True)


class PillarResult(Contract):
    status: PillarStatus
    risk: Risk | None
    """None when the pillar measured nothing."""
    reason_codes: list[ReasonCode]


class Pillars(Contract):
    optical_tilt: PillarResult
    presentation_attack: PillarResult
    layout_security: PillarResult
    machine_readable: PillarResult
    tamper_portrait: PillarResult


class MachineReadableChecks(Contract):
    """None means the check did not run."""

    pdf417_decoded: bool | None = None
    mrz_decoded: bool | None = None
    mrz_checksum_valid: bool | None = None
    sg_signature: Literal["NOT_CRYPTOGRAPHICALLY_VERIFIED"] = "NOT_CRYPTOGRAPHICALLY_VERIFIED"
    front_back_dob_match: bool | None = None
    front_back_name_match: bool | None = None
    portrait_ghost_similarity: float | None = None


class OperatorResponse(Contract):
    verification_id: str
    verdict: Verdict
    card_type: CardType
    template_version: str | None
    overall_risk_score: Risk | None
    pillars: Pillars
    machine_readable_checks: MachineReadableChecks
    model_versions: dict[str, str]
    policy_version: str
    review_vault_ref: str | None

    @model_validator(mode="after")
    def authentic_needs_every_pillar(self) -> Self:
        statuses = [pillar.status for _, pillar in self.pillars]
        if self.verdict is Verdict.AUTHENTIC and any(status is not PillarStatus.PASS for status in statuses):
            raise ValueError("AUTHENTIC requires every pillar to pass")
        return self


class ClientResponse(Contract):
    """Leaves out scores and reason codes, which would tell an attacker what to fix."""

    verification_id: str
    verdict: Verdict
    capture_guidance: str | None
    retries_remaining: int
    status_url: str

    @classmethod
    def from_operator(cls, result: OperatorResponse) -> Self:
        return cls(
            verification_id=result.verification_id,
            verdict=result.verdict,
            capture_guidance=None,
            retries_remaining=RETRY_LIMIT,
            status_url=f"/v1/verifications/{result.verification_id}/status",
        )
