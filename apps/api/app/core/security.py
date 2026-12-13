"""Cryptographic token encryption, hashing, and CSRF/webhook helpers."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import secrets
from urllib.parse import urlparse

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings
from app.core.errors import AppError


def encrypt_secret(plaintext: str) -> str:
    """Encrypt a sensitive credential using Fernet."""
    settings = get_settings()
    fernet = Fernet(settings.derived_fernet_key)
    return fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    """Decrypt a stored sensitive credential."""
    settings = get_settings()
    fernet = Fernet(settings.derived_fernet_key)
    try:
        return fernet.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Unable to decrypt stored credential") from exc


def hash_token(token: str) -> str:
    """Hash session or state tokens using SHA-256."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_random_token(nbytes: int = 32) -> str:
    """Generate a URL-safe random token."""
    return secrets.token_urlsafe(nbytes)


def verify_github_webhook_signature(payload: bytes, signature_header: str | None, secret: str) -> bool:
    """Verify GitHub X-Hub-Signature-256 HMAC header using constant-time comparison."""
    if not secret or not signature_header:
        return False
    if not signature_header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header)


def validate_safe_github_clone_url(url: str) -> str:
    """Allow only HTTPS GitHub repository URLs (prevents Git ext:: and file:// RCE)."""
    cleaned = url.strip()
    if not cleaned:
        return ""
    parsed = urlparse(cleaned)
    if parsed.scheme != "https" or not parsed.netloc:
        raise AppError("unsafe_clone_url", "Only HTTPS repository clone URLs are permitted.", 400)
    host = (parsed.hostname or "").lower()
    if host not in {"github.com", "www.github.com"}:
        raise AppError("unsafe_clone_url", "Clone URL host must be github.com.", 400)
    if any(ch in cleaned for ch in ("\x00", "\n", "\r", " ")):
        raise AppError("unsafe_clone_url", "Invalid characters in clone URL.", 400)
    return cleaned


def validate_safe_http_url(url: str, *, allow_localhost: bool = False, field_name: str = "URL") -> str:
    """Validate HTTP(S) URLs and block SSRF access to cloud metadata / private ranges when disallowed."""
    cleaned = url.strip()
    if not cleaned:
        return ""
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise AppError("invalid_url", f"{field_name} must be a valid http(s) URL.", 400)

    host = parsed.hostname.lower()
    # Always block link-local / cloud metadata endpoints (e.g. 169.254.169.254)
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_link_local or ip.is_multicast or ip.is_unspecified:
            raise AppError("unsafe_url", f"{field_name} points to a blocked network range.", 400)
        if not allow_localhost and (ip.is_private or ip.is_loopback):
            raise AppError("unsafe_url", f"{field_name} cannot target private or loopback addresses.", 400)
    except ValueError:
        if not allow_localhost and host in {"localhost", "metadata.google.internal"}:
            raise AppError("unsafe_url", f"{field_name} cannot target internal hostnames.", 400) from None
        if host == "metadata.google.internal":
            raise AppError(
                "unsafe_url", f"{field_name} cannot target cloud metadata hostnames.", 400
            ) from None

    return cleaned


def validate_git_ref_name(ref: str) -> str:
    """Prevent Git argument injection (e.g., branch names starting with '-')."""
    cleaned = ref.strip()
    bad_chars = ("\x00", " ", "~", "^", ":")
    if not cleaned or cleaned.startswith("-") or ".." in cleaned or any(c in cleaned for c in bad_chars):
        raise AppError("invalid_branch_name", "Invalid Git branch or ref name.", 400)
    return cleaned
