import argparse
import hashlib
import hmac
import json
import os
import time
import uuid
from datetime import UTC, datetime
from urllib.error import HTTPError
from urllib.request import Request, urlopen

BASE_URL = os.getenv("DEMO_API_BASE_URL", "http://127.0.0.1:8000")
SECRET = os.getenv("MOCK_WEBHOOK_SECRET", "local-mock-secret")


def request(path, method="GET", payload=None, headers=None):
    body = json.dumps(payload, ensure_ascii=False).encode() if payload is not None else None
    req = Request(BASE_URL + path, data=body, method=method, headers={
        "Content-Type": "application/json",
        "X-Actor-Id": "local-supervisor",
        "X-Demo-Role": "supervisor",
        **(headers or {}),
    })
    try:
        with urlopen(req, timeout=10) as response:
            return json.load(response)
    except HTTPError as error:
        detail = error.read().decode(errors="replace")
        raise RuntimeError(f"{method} {path} -> {error.code}: {detail}") from error


def send_event(event):
    body = json.dumps(event, ensure_ascii=False, separators=(",", ":")).encode()
    timestamp = str(int(time.time()))
    signature = hmac.new(SECRET.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    req = Request(BASE_URL + "/webhooks/mock", data=body, method="POST", headers={
        "Content-Type": "application/json",
        "X-Mock-Timestamp": timestamp,
        "X-Mock-Signature": f"sha256={signature}",
    })
    with urlopen(req, timeout=10) as response:
        return json.load(response)


def event(event_id, user_ref, text=None, event_type="dm.message.created", lead_fields=None):
    return {
        "event_id": event_id,
        "provider": "mock",
        "platform": "xiaohongshu",
        "account_ref": "mock-account",
        "event_type": event_type,
        "occurred_at": datetime.now(UTC).isoformat(),
        "contact": {"external_ref": user_ref, "display_name": "本地测试用户"},
        "conversation": {"external_ref": f"conversation-{event_id}"},
        "message": None if text is None else {
            "external_ref": f"provider-{event_id}",
            "type": "text",
            "text": text,
        },
        "attribution": {"content_ref": "note_001"},
        "lead_fields": lead_fields or {},
    }


def main():
    parser = argparse.ArgumentParser(description="通过真实 HTTP 接口演示授权私信、评论审核与人工发送闭环")
    parser.add_argument("--inject-only", action="store_true", help="仅注入演示私信、评论和留资事件")
    args = parser.parse_args()
    run_id = uuid.uuid4().hex[:8]
    dm_id = f"demo-dm-{run_id}"
    user_ref = f"demo-user-{run_id}"

    health = request("/health")
    assert health["status"] == "ok"
    created = send_event(event(dm_id, user_ref, "我在上海，这个课程适合谁？"))
    duplicate = send_event(event(dm_id, user_ref, "我在上海，这个课程适合谁？"))
    assert duplicate["duplicate"] is True
    comment = send_event(event(f"demo-comment-{run_id}", f"comment-user-{run_id}", "想了解一下", "comment.created"))
    form = send_event(event(
        f"demo-form-{run_id}", f"form-user-{run_id}", None, "lead.form.submitted",
        {"phone": "13800138000", "city": "深圳"},
    ))

    if args.inject_only:
        print(json.dumps({"dm": created, "comment": comment, "form": form}, ensure_ascii=False, indent=2))
        return

    conversation_id = created["conversation_id"]
    detail = request(f"/api/v1/conversations/{conversation_id}")
    assert detail["ai_runs"], "应生成可追溯的 AI 建议"
    assert detail["messages"][-1]["direction"] == "INBOUND", "默认建议模式不得自动发送"

    takeover = request(
        f"/api/v1/conversations/{conversation_id}/takeover", "POST",
        {"version": detail["version"], "reason": "端到端人工接待验证"},
    )
    queued = request(
        f"/api/v1/conversations/{conversation_id}/messages", "POST",
        {"version": takeover["version"], "text": "您好，已看到您的咨询。我会结合您的城市与需求进一步确认。"},
    )
    sender = request("/api/v1/outbox/process", "POST")
    assert sender["sent"] == 1
    detail = request(f"/api/v1/conversations/{conversation_id}")
    outbound = next(item for item in detail["messages"] if item["id"] == queued["message_id"])
    assert outbound["delivery_status"] == "SENT"
    assert outbound["provider_message_id"].startswith("mock-msg-")
    metrics = request("/api/v1/metrics/overview")
    print(json.dumps({
        "result": "PASS",
        "webhook_deduplicated": True,
        "ai_run_id": detail["ai_runs"][0]["id"],
        "conversation_id": conversation_id,
        "outbound_provider_id": outbound["provider_message_id"],
        "comment_review_lead_id": comment["conversation_id"],
        "form_lead_id": form["lead_id"],
        "metrics": metrics,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
