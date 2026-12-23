"""One record per verification, without images or readable personal data (plan §9)."""

import hashlib
import hmac
import os
import secrets
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from nid_originality.contract import OperatorResponse
from nid_originality.engine import Verification


HMAC_KEY_BYTES = 32


@dataclass(frozen=True)
class AuditRecord:
    recorded_at: datetime
    nid_hmac: str | None
    """None if no NID number was decoded. Equal for two records about the same number."""
    response: OperatorResponse


def normalize_nid(number: str) -> str:
    """ASCII digits only, without the birth year that turns a 13-digit number into a 17-digit one."""
    digits = "".join(str(int(char)) for char in number if char.isdecimal())
    return digits[4:] if len(digits) == 17 else digits


def audit_database() -> Path:
    return Path(os.environ.get("NID_AUDIT_DB") or Path.home() / ".nid-originality" / "audit" / "audit.db")


def secrets_folder() -> Path:
    return Path(os.environ.get("NID_SECRETS") or Path.home() / ".nid-originality" / "secrets")


def load_hmac_key(folder: Path) -> bytes:
    """The key that links records about the same card. Created on first use; losing it breaks those links."""
    path = folder / "hmac.key"
    if not path.exists():
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.touch(mode=0o600)
        path.write_text(secrets.token_hex(HMAC_KEY_BYTES))
    try:
        key = bytes.fromhex(path.read_text())
    except ValueError:
        key = b""
    if len(key) != HMAC_KEY_BYTES:
        raise SystemExit(f"{path} is damaged. Restore it from a backup, or delete it to start a new one.")
    return key


class AuditLog:
    def __init__(self, path: Path, hmac_key: bytes) -> None:
        self._path = path
        self._hmac_key = hmac_key
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with closing(self._connect()) as database, database:
            database.execute(
                """CREATE TABLE IF NOT EXISTS verifications (
                    verification_id TEXT PRIMARY KEY,
                    recorded_at TEXT NOT NULL,
                    nid_hmac TEXT,
                    response TEXT NOT NULL
                ) STRICT"""
            )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._path)

    def _pseudonym(self, nid_number: str | None) -> str | None:
        digits = normalize_nid(nid_number or "")
        return hmac.new(self._hmac_key, digits.encode(), hashlib.sha256).hexdigest() if digits else None

    def write(self, verification: Verification) -> None:
        response = verification.response
        row = (
            response.verification_id,
            datetime.now(UTC).isoformat(),
            self._pseudonym(verification.nid_number),
            response.model_dump_json(),
        )
        with closing(self._connect()) as database, database:
            database.execute("INSERT INTO verifications VALUES (?, ?, ?, ?)", row)

    def find(self, verification_id: str) -> AuditRecord | None:
        with closing(self._connect()) as database:
            row = database.execute(
                "SELECT recorded_at, nid_hmac, response FROM verifications WHERE verification_id = ?",
                (verification_id,),
            ).fetchone()
        if row is None:
            return None
        recorded_at, nid_hmac, response = row
        return AuditRecord(
            datetime.fromisoformat(recorded_at), nid_hmac, OperatorResponse.model_validate_json(response)
        )
