import secrets
from pathlib import Path


root = Path(__file__).resolve().parents[1]
target = root / ".env"
if target.exists():
    raise SystemExit(0)
password = secrets.token_urlsafe(24)
secret = secrets.token_urlsafe(48)
content = (root / ".env.example").read_text(encoding="utf-8")
content = content.replace("REPLACE_WITH_LOCAL_PASSWORD", password)
content = content.replace("REPLACE_WITH_LOCAL_RANDOM_SECRET", secret)
target.write_text(content, encoding="utf-8")
