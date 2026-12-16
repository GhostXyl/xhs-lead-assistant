import base64
import hmac
import re
import secrets
import unicodedata
from hashlib import sha256

from cryptography.fernet import Fernet
from pwdlib import PasswordHash

from .config import get_settings

password_hasher = PasswordHash.recommended()


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, encoded: str) -> bool:
    try:
        return password_hasher.verify(password, encoded)
    except (ValueError, TypeError):
        return False


def token_digest(token: str) -> str:
    return sha256(token.encode("utf-8")).hexdigest()


def generate_token() -> tuple[str, str]:
    token = secrets.token_urlsafe(32)
    return token, token_digest(token)


def safe_identifier_hash(value: str) -> str:
    key = get_settings().secret_key.encode("utf-8")
    normalized = value.strip().lower().encode("utf-8")
    return hmac.new(key, normalized, sha256).hexdigest()


def normalize_email(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).strip().casefold()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized):
        raise ValueError("invalid email")
    return normalized


def normalize_phone(value: str) -> str:
    normalized = re.sub(r"[\s\-()]", "", unicodedata.normalize("NFKC", value).strip())
    if not re.fullmatch(r"\+?[0-9]{7,15}", normalized):
        raise ValueError("invalid phone")
    return normalized


def contact_value_hash(kind: str, normalized_value: str) -> str:
    return safe_identifier_hash(f"{kind}:{normalized_value}")


def contact_fernet() -> Fernet:
    digest = sha256(get_settings().secret_key.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_contact_value(value: str) -> str:
    return contact_fernet().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_contact_value(ciphertext: str) -> str:
    return contact_fernet().decrypt(ciphertext.encode("ascii")).decode("utf-8")


def mask_contact_value(kind: str, value: str) -> str:
    if kind == "email" and "@" in value:
        local, domain = value.rsplit("@", 1)
        return f"{local[:1]}***@{domain}"
    return f"{value[:2]}***{value[-2:]}" if len(value) > 4 else "***"
