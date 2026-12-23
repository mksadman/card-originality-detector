"""A service that keeps its files in a temporary folder."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nid_originality.api import create_app, create_review_app
from nid_originality.audit import load_hmac_key


@dataclass(frozen=True)
class Service:
    secrets: Path
    audit_db: Path

    @property
    def hmac_key(self) -> bytes:
        return load_hmac_key(self.secrets)

    def start(self, ip: str = "192.0.2.1", **options: Any) -> TestClient:
        """Use in a with statement."""
        app = create_app(secrets=self.secrets, audit_db=self.audit_db, **options)
        return TestClient(app, client=(ip, 50000))

    def start_review(self) -> TestClient:
        """The local review port. Use in a with statement."""
        return TestClient(create_review_app(secrets=self.secrets, audit_db=self.audit_db))


@pytest.fixture
def service(tmp_path: Path) -> Service:
    return Service(tmp_path / "secrets", tmp_path / "audit" / "audit.db")
