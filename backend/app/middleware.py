from fastapi.responses import JSONResponse

from .errors import request_id_context


class PublicBodyLimitMiddleware:
    def __init__(self, app, limit: int | None = None):
        self.app = app
        self.limit = limit

    async def __call__(self, scope, receive, send):
        if (
            scope["type"] != "http"
            or scope["method"] not in {"POST", "PUT", "PATCH"}
            or not scope["path"].startswith("/api/public/v1/")
        ):
            await self.app(scope, receive, send)
            return
        limit = self.limit or 65536
        headers = dict(scope.get("headers", []))
        content_length = headers.get(b"content-length")
        if content_length:
            try:
                if int(content_length) > limit:
                    await self.reject(scope, send)
                    return
            except ValueError:
                await self.reject(scope, send)
                return
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            if message["type"] != "http.request":
                continue
            body.extend(message.get("body", b""))
            if len(body) > limit:
                await self.reject(scope, send)
                return
            if not message.get("more_body", False):
                break
        replayed = False

        async def replay():
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return {"type": "http.request", "body": b"", "more_body": False}

        await self.app(scope, replay, send)

    async def reject(self, scope, send):
        response = JSONResponse(
            status_code=413,
            content={
                "error": {
                    "code": "PAYLOAD_TOO_LARGE",
                    "message": "请求体超过大小限制",
                    "request_id": request_id_context.get() or "system",
                }
            },
        )
        await response(scope, receive_none, send)


async def receive_none():
    return {"type": "http.disconnect"}
