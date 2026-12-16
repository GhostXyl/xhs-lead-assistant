import time

from .config import get_settings
from .crm import sync_captured_leads
from .db import SessionLocal, init_db
from .outbox import process_outbox


def run_forever() -> None:
    settings = get_settings()
    init_db()
    print("Outbox worker started (mock/local)", flush=True)
    while True:
        try:
            with SessionLocal() as db:
                summary = process_outbox(db)
                crm_summary = sync_captured_leads(db)
                if any(summary.values()) or any(crm_summary.values()):
                    print({"outbox": summary, "crm": crm_summary}, flush=True)
        except Exception as error:
            print(f"Outbox worker error: {error}", flush=True)
        time.sleep(settings.outbox_poll_seconds)


if __name__ == "__main__":
    run_forever()
