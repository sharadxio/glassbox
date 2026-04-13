"""Tests for certificate.py."""
import json
from pathlib import Path

import pytest

from glassbox.certificate import (
    CertificateInvalid,
    create_certificate,
    load_certificate,
    save_certificate,
    verify_certificate,
)


def _make_bundle() -> dict:
    return create_certificate(
        agent_sha256="abc123",
        policy_sha256="def456",
        lean_file_text="theorem foo : True := trivial",
        lean_version="4.x.y",
        ops_count=2,
    )


def test_create_and_verify() -> None:
    bundle = _make_bundle()
    # Should not raise
    verify_certificate(bundle)


def test_tampered_agent_sha_fails() -> None:
    bundle = _make_bundle()
    bundle["agent_sha256"] = "tampered"
    with pytest.raises(CertificateInvalid):
        verify_certificate(bundle)


def test_tampered_policy_sha_fails() -> None:
    bundle = _make_bundle()
    bundle["policy_sha256"] = "tampered"
    with pytest.raises(CertificateInvalid):
        verify_certificate(bundle)


def test_missing_signature_fails() -> None:
    bundle = _make_bundle()
    del bundle["signature"]
    with pytest.raises(CertificateInvalid):
        verify_certificate(bundle)


def test_save_and_load(tmp_path: Path) -> None:
    bundle = _make_bundle()
    p = tmp_path / "cert.json"
    save_certificate(bundle, p)
    loaded = load_certificate(p)
    assert loaded["agent_sha256"] == "abc123"
    verify_certificate(loaded)


def test_load_invalid_json(tmp_path: Path) -> None:
    p = tmp_path / "bad.json"
    p.write_text("not json")
    with pytest.raises(CertificateInvalid):
        load_certificate(p)


def test_bundle_contains_expected_fields() -> None:
    bundle = _make_bundle()
    for field in ("agent_sha256", "policy_sha256", "lean_sha256", "lean_version",
                  "timestamp", "public_key", "signature", "ops_count"):
        assert field in bundle, f"Missing field: {field}"
