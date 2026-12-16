import argparse
import os

import redis
from rq import Worker

from ...config import get_settings
from .queues import queue_names


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--burst", action="store_true")
    parser.add_argument("--queue-prefix", default=None)
    args = parser.parse_args()
    if os.name == "nt":
        raise SystemExit("RQ worker requires WSL2, Docker, or Linux; native Windows is unsupported")
    settings = get_settings()
    connection = redis.Redis.from_url(settings.redis_url)
    worker = Worker(queue_names(args.queue_prefix), connection=connection)
    worker.work(burst=args.burst)


if __name__ == "__main__":
    main()
