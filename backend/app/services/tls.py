"""Self-signed cert generation for the admin UI's TLS endpoint.

The frontend container mounts `/etc/proxyforge/certs/` read-write and
runs an `inotifywait`-based watcher that calls `nginx -s reload` whenever
a file under that directory changes. So all this service has to do is
write the cert atomically and the frontend picks it up — no container
restart needed.

Let's Encrypt issuance still lives in `bin/certs.sh` (needs port 80,
better run from the host). The UI surfaces this as a note.
"""

from __future__ import annotations

import datetime as dt
import ipaddress
import os
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from ..config import settings

CERT_DIR = Path("/etc/proxyforge/certs")
FULLCHAIN = CERT_DIR / "fullchain.pem"
PRIVKEY = CERT_DIR / "privkey.pem"
MODE_FILE = CERT_DIR / ".mode"


def _atomic_write(dest: Path, data: bytes, mode: int) -> None:
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.chmod(tmp, mode)
    os.replace(tmp, dest)


def generate_self_signed(hostname: str) -> dict[str, str]:
    """Mint a fresh 825-day self-signed cert for ``hostname`` and write it
    to the certs directory. Returns the cert's subject/expiry for the UI."""
    hostname = hostname.strip()
    if not hostname:
        raise ValueError("hostname is required")

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    subject = issuer = x509.Name([
        x509.NameAttribute(NameOID.COMMON_NAME, hostname),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "proxyforge (self-signed)"),
    ])

    san_entries: list[x509.GeneralName] = [x509.DNSName(hostname), x509.DNSName("localhost")]
    # IP SAN so curl/browsers hitting https://<ip>:8443 work too.
    try:
        san_entries.append(x509.IPAddress(ipaddress.ip_address(hostname)))
    except ValueError:
        pass
    san_entries.append(x509.IPAddress(ipaddress.ip_address("127.0.0.1")))

    now = dt.datetime.now(dt.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(minutes=5))
        .not_valid_after(now + dt.timedelta(days=825))
        .add_extension(x509.SubjectAlternativeName(san_entries), critical=False)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                key_encipherment=True,
                content_commitment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),
            critical=False,
        )
        .sign(private_key=key, algorithm=hashes.SHA256())
    )

    CERT_DIR.mkdir(parents=True, exist_ok=True)
    _atomic_write(
        FULLCHAIN,
        cert.public_bytes(serialization.Encoding.PEM),
        mode=0o644,
    )
    _atomic_write(
        PRIVKEY,
        key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        ),
        mode=0o600,
    )
    try:
        MODE_FILE.write_text(f"self-signed {hostname}\n")
    except OSError:
        pass

    return status()


def status() -> dict[str, str]:
    """Read the installed cert and return subject/expiry for the UI.

    Returns an empty dict if no cert is installed (shouldn't happen once
    the frontend's bootstrap runs, but defensive)."""
    out: dict[str, str] = {
        "ssl_mode": settings.ssl_mode,
        "public_proxy_host": settings.public_proxy_host,
    }
    if MODE_FILE.exists():
        try:
            out["mode"] = MODE_FILE.read_text().strip()
        except OSError:
            pass
    if not FULLCHAIN.exists():
        out["installed"] = "false"
        return out

    try:
        pem = FULLCHAIN.read_bytes()
        cert = x509.load_pem_x509_certificate(pem)
    except (OSError, ValueError):
        out["installed"] = "false"
        return out

    out["installed"] = "true"
    out["subject"] = cert.subject.rfc4514_string()
    out["issuer"] = cert.issuer.rfc4514_string()
    out["not_before"] = cert.not_valid_before_utc.isoformat()
    out["not_after"] = cert.not_valid_after_utc.isoformat()
    try:
        ext = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName)
        sans = ext.value.get_values_for_type(x509.DNSName)
        out["sans"] = ",".join(sans)
    except x509.ExtensionNotFound:
        pass
    return out
