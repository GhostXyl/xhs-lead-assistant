import secrets
from hashlib import sha256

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
    import hmac

    key = get_settings().secret_key.encode("utf-8")
    normalized = value.strip().lower().encode("utf-8")
    return hmac.new(key, normalized, sha256).hexdigest()
