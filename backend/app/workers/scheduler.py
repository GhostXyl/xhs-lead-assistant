import time

from ..config import get_settings
from ..db import SessionLocal
from ..services.jobs.service import dispatch_outbox_once
from ..services.maintenance.retention import cleanup_expired_records
from ..services.outreach.recovery import mark_stale_sending


def main() -> None:
    settings = get_settings()
    iterations = 0
    while True:
        dispatch_outbox_once(queue_prefix=settings.queue_prefix)
        iterations += 1
        if iterations % 120 == 0:
            with SessionLocal() as db:
                mark_stale_sending(db)
                cleanup_expired_records(db)
                db.commit()
        time.sleep(0.5)


if __name__ == "__main__":
    main()
