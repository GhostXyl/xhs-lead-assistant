import asyncio
import os
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.errors import DomainError
from app.middleware import PublicBodyLimitMiddleware
from tests.conftest import IS_SQLITE, TestingSessionLocal


def test_streaming_body_limit_rejects_before_application_read():
    app_called = False

    async def app(scope, receive, send):
        nonlocal app_called
        app_called = True

    async def scenario():
        chunks = [b"123456", b"78901"]
        sent = []

        async def receive():
            return (
                {"type": "http.request", "body": chunks.pop(0), "more_body": bool(chunks)}
                if chunks
                else {"type": "http.disconnect"}
            )

        async def send(message):
            sent.append(message)

        middleware = PublicBodyLimitMiddleware(app, limit=10)
        scope = {"type": "http", "method": "POST", "path": "/api/public/v1/forms/demo/submissions", "headers": []}
        await middleware(scope, receive, send)
        assert sent[0]["status"] == 413

    asyncio.run(scenario())
    assert app_called is False


@pytest.mark.skipif(IS_SQLITE or os.name == "nt", reason="Concurrent upsert verification uses PostgreSQL")
def test_public_rate_limit_is_atomic_under_concurrency(db, monkeypatch):
    from app.config import get_settings
    from app.services.inbound.service import check_public_rate_limit

    monkeypatch.setattr(get_settings(), "public_form_rate_limit", 5)

    def attempt(_):
        with TestingSessionLocal() as session:
            try:
                check_public_rate_limit(session, "concurrent-form", "192.0.2.1")
                session.commit()
                return "accepted"
            except DomainError as error:
                session.rollback()
                return error.code

    with ThreadPoolExecutor(max_workers=12) as executor:
        results = list(executor.map(attempt, range(20)))

    assert results.count("accepted") == 5
    assert results.count("RATE_LIMITED") == 15
