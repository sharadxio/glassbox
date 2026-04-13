"""
certificate.py — sign and verify proof certificates.

A certificate is a JSON bundle:
  {
    "agent_sha256":   "<hex>",
    "policy_sha256":  "<hex>",
    "lean_sha256":    "<hex>",
    "lean_version":   "<string>",
    "timestamp":      "<ISO-8601>",
    "public_key":     "<base64-encoded ed25519 public key>",
    "signature":      "<base64-encoded ed25519 signature over canonical payload>"
  }

The signature covers sha256(canonical_json(payload_without_signature)).
Key lives at ~/.glassbox/signing.key (ed25519 private key, PEM).
"""
from __future__ import annotations

import base64
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

KEY_DIR = Path.home() / ".glassbox"
KEY_FILE = KEY_DIR / "signing.key"
PUB_FILE = KEY_DIR / "signing.pub"


# ---------------------------------------------------------------------------
# Key management
# ---------------------------------------------------------------------------


def _load_or_create_key() -> Ed25519PrivateKey:
    KEY_DIR.mkdir(parents=True, exist_ok=True)
    if KEY_FILE.exists():
        pem = KEY_FILE.read_bytes()
        key = serialization.load_pem_private_key(pem, password=None)
        assert isinstance(key, Ed25519PrivateKey)
        return key
    # Generate
    key = Ed25519PrivateKey.generate()
    KEY_FILE.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    KEY_FILE.chmod(0o600)
    pub = key.public_key()
    PUB_FILE.write_bytes(
        pub.public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    )
    return key


def public_key_fingerprint() -> str:
    """SHA-256 fingerprint of the public key (first 16 bytes, hex)."""
    key = _load_or_create_key()
    pub_bytes = key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    return hashlib.sha256(pub_bytes).hexdigest()[:32]


def public_key_b64() -> str:
    """Base64 of the raw public key bytes."""
    key = _load_or_create_key()
    pub_bytes = key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    return base64.b64encode(pub_bytes).decode()


# ---------------------------------------------------------------------------
# Certificate creation
# ---------------------------------------------------------------------------


def _canonical_payload(bundle: dict) -> bytes:
    """Stable serialisation of the payload (without 'signature' key)."""
    payload = {k: v for k, v in bundle.items() if k != "signature"}
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()


def create_certificate(
    *,
    agent_sha256: str,
    policy_sha256: str,
    lean_file_text: str,
    lean_version: str,
    ops_count: int,
) -> dict:
    """Create and sign a certificate bundle."""
    key = _load_or_create_key()

    lean_sha256 = hashlib.sha256(lean_file_text.encode()).hexdigest()

    bundle: dict = {
        "agent_sha256": agent_sha256,
        "policy_sha256": policy_sha256,
        "lean_sha256": lean_sha256,
        "lean_version": lean_version,
        "ops_count": ops_count,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "public_key": public_key_b64(),
    }

    sig = key.sign(_canonical_payload(bundle))
    bundle["signature"] = base64.b64encode(sig).decode()
    return bundle


# ---------------------------------------------------------------------------
# Certificate verification
# ---------------------------------------------------------------------------


class CertificateInvalid(Exception):
    pass


def verify_certificate(bundle: dict) -> None:
    """
    Verify the ed25519 signature in `bundle`.
    Raises CertificateInvalid on failure.
    """
    try:
        sig_b64 = bundle["signature"]
        pub_b64 = bundle["public_key"]
    except KeyError as exc:
        raise CertificateInvalid(f"Missing field: {exc}") from exc

    try:
        sig = base64.b64decode(sig_b64)
        pub_bytes = base64.b64decode(pub_b64)
        pub: Ed25519PublicKey = Ed25519PublicKey.from_public_bytes(pub_bytes)
        payload = _canonical_payload(bundle)
        pub.verify(sig, payload)
    except Exception as exc:
        raise CertificateInvalid(f"Signature verification failed: {exc}") from exc


def load_certificate(path: Path) -> dict:
    """Load and parse a certificate JSON file."""
    try:
        return json.loads(path.read_text())
    except (json.JSONDecodeError, OSError) as exc:
        raise CertificateInvalid(f"Cannot read certificate: {exc}") from exc


def save_certificate(bundle: dict, path: Path) -> None:
    path.write_text(json.dumps(bundle, indent=2))
