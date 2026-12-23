"""Runs the checks on one capture. No pillar exists yet, so every verdict is a stub."""

import io
import secrets
from dataclasses import dataclass, field

from PIL import Image

from nid_originality.contract import (
    CardType,
    MachineReadableChecks,
    OperatorResponse,
    PillarResult,
    Pillars,
    PillarStatus,
    ReasonCode,
    Verdict,
)

NOT_IMPLEMENTED = PillarResult(status=PillarStatus.INCONCLUSIVE, risk=None, reason_codes=[ReasonCode.NOT_IMPLEMENTED])
MAX_PHOTO_PIXELS = 50_000_000


class UnreadablePhoto(ValueError):
    pass


@dataclass(frozen=True)
class Verification:
    response: OperatorResponse
    nid_number: str | None = field(default=None, repr=False)
    """As decoded from the card. Only its HMAC may be stored."""


def open_photo(data: bytes) -> Image.Image:
    try:
        photo = Image.open(io.BytesIO(data), formats=["JPEG"])
        if photo.width * photo.height > MAX_PHOTO_PIXELS:
            raise UnreadablePhoto("too many pixels")
        photo.load()
    except (OSError, Image.DecompressionBombError) as error:
        raise UnreadablePhoto("not a complete JPEG") from error
    return photo


def verify(front: bytes, back: bytes) -> Verification:
    """Raises UnreadablePhoto unless both are JPEG photos."""
    for photo in (front, back):
        open_photo(photo)
    response = OperatorResponse(
        verification_id=f"ver_{secrets.token_hex(16)}",
        verdict=Verdict.MANUAL_REVIEW,
        card_type=CardType.UNKNOWN,
        template_version=None,
        overall_risk_score=None,
        pillars=Pillars(
            optical_tilt=NOT_IMPLEMENTED,
            presentation_attack=NOT_IMPLEMENTED,
            layout_security=NOT_IMPLEMENTED,
            machine_readable=NOT_IMPLEMENTED,
            tamper_portrait=NOT_IMPLEMENTED,
        ),
        machine_readable_checks=MachineReadableChecks(),
        model_versions={},
        policy_version="stub",
        review_vault_ref=None,
    )
    return Verification(response)
