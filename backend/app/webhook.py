import json

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .channels.registry import get_adapter
from .channels.schemas import NormalizedEvent
from .db import get_db
from .models import RawEvent
from .time import utcnow

router = APIRouter(prefix="/webhooks", tags=["webhook"])


@router.post("/{provider}")
async def receive_webhook(provider: str, request: Request, db: Session = Depends(get_db)):
    body = await request.body()
    if len(body) > 1_000_000:
        return {"accepted": False, "error": "PAYLOAD_TOO_LARGE"}
    adapter = get_adapter(provider)
    headers = {key.lower(): value for key, value in request.headers.items()}
    if not adapter.verify_webhook(headers, body):
        from fastapi import HTTPException

        raise HTTPException(401, {"code": "invalid_signature", "message": "签名或时间戳无效"})
    event = adapter.parse_event(body)
    existing = db.scalar(select(RawEvent).where(RawEvent.provider == provider, RawEvent.event_id == event.event_id))
    if existing:
        return {"accepted": True, "duplicate": True, "raw_event_id": existing.id}

    raw = RawEvent(provider=provider, event_id=event.event_id, payload=json.loads(body), process_status="RECEIVED")
    db.add(raw)
    db.commit()
    db.refresh(raw)

    from .conversations import ingest_event

    try:
        result = ingest_event(db, event, raw.id)
    except Exception as error:
        db.rollback()
        failed = db.get(RawEvent, raw.id)
        failed.process_status = "FAILED"
        failed.error = str(error)[:1000]
        failed.processed_at = utcnow()
        db.commit()
        raise
    raw.process_status = "PROCESSED"
    raw.processed_at = utcnow()
    db.commit()
    return {"accepted": True, "duplicate": False, "raw_event_id": raw.id, **result}
