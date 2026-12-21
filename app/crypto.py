"""Simplified double-envelope cryptography inspired by OSCI-Transport 1.2.

IMPORTANT: This module uses standard `cryptography` primitives (AES-256-GCM,
RSA-OAEP-SHA256, RSA-PSS-SHA256, X.509) to *demonstrate* the OSCI "Prinzip des
doppelten Umschlags" (inner content envelope unreadable by the intermediary,
outer transport envelope verified by the intermediary). It is NOT a KoSIT-
certified OSCI-Transport 1.2 implementation or XML-Enc/XML-DSig library.

All keys and certificates are generated ephemerally at runtime inside
`runtime_dir` (gitignored) and never committed to the repository.
"""

from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.x509.oid import NameOID


def sha256_hex(data: bytes | str) -> str:
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return hashlib.sha256(raw).hexdigest()


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def compute_audit_hash(
    prev_hash: str,
    event_type: str,
    actor: str,
    message_id: str,
    outcome: str,
    detail: str,
) -> str:
    payload = "|".join([prev_hash, event_type, actor, message_id, outcome, detail])
    return sha256_hex(payload)


@dataclass
class KeyIdentity:
    role: str
    common_name: str
    private_key: rsa.RSAPrivateKey
    certificate: x509.Certificate

    @property
    def fingerprint(self) -> str:
        return self.certificate.fingerprint(hashes.SHA256()).hex().upper()

    @property
    def not_before(self) -> dt.datetime:
        return self.certificate.not_valid_before_utc

    @property
    def not_after(self) -> dt.datetime:
        return self.certificate.not_valid_after_utc

    def public_key(self) -> rsa.RSAPublicKey:
        pub = self.certificate.public_key()
        assert isinstance(pub, rsa.RSAPublicKey)
        return pub


class DemoPKI:
    """Ephemeral demo CA + Sender, Intermediär, and Receiver identities."""

    def __init__(self, runtime_dir: Path) -> None:
        self.runtime_dir = runtime_dir
        self.pki_dir = runtime_dir / "pki"
        self.pki_dir.mkdir(parents=True, exist_ok=True)
        self.ca = self._load_or_create_ca()
        self.sender = self._load_or_create_leaf("sender", "DE-TEST-ABSENDER-001", valid_days=365)
        self.intermediary = self._load_or_create_leaf(
            "intermediary", "DE-TEST-INTERMEDIAER-LAB-01", valid_days=180
        )
        self.receiver = self._load_or_create_leaf(
            "receiver", "DE-TEST-EMPFAENGER-DSRV-DEMO", valid_days=240
        )

    def _paths(self, role: str) -> tuple[Path, Path]:
        return self.pki_dir / f"{role}.key.pem", self.pki_dir / f"{role}.crt.pem"

    def _write_key_cert(
        self,
        role: str,
        key: rsa.RSAPrivateKey,
        cert: x509.Certificate,
    ) -> None:
        key_path, crt_path = self._paths(role)
        key_bytes = key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
        crt_bytes = cert.public_bytes(serialization.Encoding.PEM)
        key_path.write_bytes(key_bytes)
        os.chmod(key_path, 0o600)
        crt_path.write_bytes(crt_bytes)

    def _load_key_cert(self, role: str, cn: str) -> KeyIdentity | None:
        key_path, crt_path = self._paths(role)
        if not (key_path.exists() and crt_path.exists()):
            return None
        key = serialization.load_pem_private_key(key_path.read_bytes(), password=None)
        cert = x509.load_pem_x509_certificate(crt_path.read_bytes())
        assert isinstance(key, rsa.RSAPrivateKey)
        return KeyIdentity(role=role, common_name=cn, private_key=key, certificate=cert)

    def _load_or_create_ca(self) -> KeyIdentity:
        existing = self._load_key_cert("ca", "OSCI-Demo-Test-CA")
        if existing:
            return existing
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        now = dt.datetime.now(dt.timezone.utc)
        subject = issuer = x509.Name(
            [
                x509.NameAttribute(NameOID.COUNTRY_NAME, "DE"),
                x509.NameAttribute(NameOID.ORGANIZATION_NAME, "OSCI-Ops-Lab-Synthetic-Only"),
                x509.NameAttribute(NameOID.COMMON_NAME, "OSCI-Demo-Test-CA"),
            ]
        )
        cert = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(issuer)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(minutes=5))
            .not_valid_after(now + dt.timedelta(days=730))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .sign(key, hashes.SHA256())
        )
        self._write_key_cert("ca", key, cert)
        return KeyIdentity(role="ca", common_name="OSCI-Demo-Test-CA", private_key=key, certificate=cert)

    def _load_or_create_leaf(self, role: str, cn: str, valid_days: int) -> KeyIdentity:
        existing = self._load_key_cert(role, cn)
        if existing:
            return existing
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        now = dt.datetime.now(dt.timezone.utc)
        subject = x509.Name(
            [
                x509.NameAttribute(NameOID.COUNTRY_NAME, "DE"),
                x509.NameAttribute(NameOID.ORGANIZATION_NAME, "OSCI-Ops-Lab-Synthetic-Only"),
                x509.NameAttribute(NameOID.COMMON_NAME, cn),
            ]
        )
        cert = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(self.ca.certificate.subject)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(minutes=5))
            .not_valid_after(now + dt.timedelta(days=valid_days))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .sign(self.ca.private_key, hashes.SHA256())
        )
        self._write_key_cert(role, key, cert)
        return KeyIdentity(role=role, common_name=cn, private_key=key, certificate=cert)

    def all_identities(self) -> list[KeyIdentity]:
        return [self.intermediary, self.sender, self.receiver]

    def seal_inner_envelope(self, payload: dict[str, Any]) -> dict[str, str]:
        """Encrypt payload end-to-end for the Receiver and sign with Sender key.

        The intermediary logic only stores the ciphertext, wrapped DEK, nonce,
        and author signature. Note: in this demo all roles (sender, intermediary,
        receiver) run in one process with keys in one runtime directory, so key
        separation is simulated, not enforced as in production.
        """
        plaintext = canonical_json(payload).encode("utf-8")
        dek = AESGCM.generate_key(bit_length=256)
        nonce = os.urandom(12)
        aesgcm = AESGCM(dek)
        ciphertext = aesgcm.encrypt(nonce, plaintext, None)

        wrapped_key = self.receiver.public_key().encrypt(
            dek,
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None,
            ),
        )
        author_sig = self.sender.private_key.sign(
            ciphertext,
            padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH),
            hashes.SHA256(),
        )
        return {
            "algorithm": "AES-256-GCM+RSA-OAEP-SHA256",
            "signatureAlgorithm": "RSA-PSS-SHA256",
            "senderCertFingerprint": self.sender.fingerprint,
            "recipientCertFingerprint": self.receiver.fingerprint,
            "encryptedKeyB64": base64.b64encode(wrapped_key).decode("ascii"),
            "nonceB64": base64.b64encode(nonce).decode("ascii"),
            "cipherValueB64": base64.b64encode(ciphertext).decode("ascii"),
            "authorSignatureB64": base64.b64encode(author_sig).decode("ascii"),
        }

    def open_inner_envelope(self, inner: dict[str, str]) -> dict[str, Any]:
        """Decrypt inner envelope using Receiver's private key and verify Sender signature."""
        ciphertext = base64.b64decode(inner["cipherValueB64"])
        author_sig = base64.b64decode(inner["authorSignatureB64"])
        self.sender.public_key().verify(
            author_sig,
            ciphertext,
            padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH),
            hashes.SHA256(),
        )
        wrapped_key = base64.b64decode(inner["encryptedKeyB64"])
        nonce = base64.b64decode(inner["nonceB64"])
        dek = self.receiver.private_key.decrypt(
            wrapped_key,
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None,
            ),
        )
        plaintext = AESGCM(dek).decrypt(nonce, ciphertext, None)
        return json.loads(plaintext.decode("utf-8"))

    def sign_transport_digest(self, digest_hex: str) -> str:
        sig = self.sender.private_key.sign(
            digest_hex.encode("ascii"),
            padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH),
            hashes.SHA256(),
        )
        return base64.b64encode(sig).decode("ascii")

    def verify_transport_digest(self, digest_hex: str, signature_b64: str) -> bool:
        try:
            sig = base64.b64decode(signature_b64, validate=True)
            self.sender.public_key().verify(
                sig,
                digest_hex.encode("ascii"),
                padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH),
                hashes.SHA256(),
            )
            return True
        except Exception:
            return False

    def sign_receipt(self, receipt_digest_hex: str) -> str:
        sig = self.intermediary.private_key.sign(
            receipt_digest_hex.encode("ascii"),
            padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH),
            hashes.SHA256(),
        )
        return base64.b64encode(sig).decode("ascii")
