import time

from ...config import get_settings
from ...services.jobs.service import dispatch_outbox_once


def main() -> None:
    settings = get_settings()
    while True:
        dispatch_outbox_once(queue_prefix=settings.queue_prefix)
        time.sleep(0.5)


if __name__ == "__main__":
    main()
