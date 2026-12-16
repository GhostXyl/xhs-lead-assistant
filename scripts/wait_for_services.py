import os
import socket
import sys
import time
import urllib.request


ports = {
    "PostgreSQL": int(os.getenv("POSTGRES_PORT", "5432")),
    "Redis": int(os.getenv("REDIS_PORT", "6379")),
    "Mailpit SMTP": int(os.getenv("MAILPIT_SMTP_PORT", "1025")),
}
deadline = time.monotonic() + 90
for name, port in ports.items():
    while True:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=2):
                break
        except OSError:
            if time.monotonic() >= deadline:
                raise SystemExit(f"{name} did not become ready")
            time.sleep(1)

mailpit_port = int(os.getenv("MAILPIT_UI_PORT", "8025"))
while True:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{mailpit_port}/readyz", timeout=2) as response:
            if response.status == 200:
                break
    except OSError:
        if time.monotonic() >= deadline:
            raise SystemExit("Mailpit UI did not become ready")
        time.sleep(1)

sys.exit(0)
