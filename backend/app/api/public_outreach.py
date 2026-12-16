from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..schemas.outreach import UnsubscribeRequest
from ..services.outreach.service import unsubscribe_with_token

router = APIRouter(prefix="/api/public/v1", tags=["public-outreach"])


@router.get("/unsubscribe")
def unsubscribe_page(token: str):
    if len(token) < 20:
        return {"valid": False, "message": "退订链接无效"}
    return {"valid": True, "message": "确认退订"}


@router.post("/unsubscribe")
def unsubscribe(payload: UnsubscribeRequest, db: Session = Depends(get_db)):
    unsubscribe_with_token(db, payload.token)
    db.commit()
    return {"status": "success", "message": "您的退订请求已处理"}
