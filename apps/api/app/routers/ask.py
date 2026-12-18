"""Tanya rapat (SSE), tanya KB saja, feedback jawaban."""

import json

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.deps import client_ip, get_current_user, get_owned_meeting, get_owned_qa
from app.errors import quota_exceeded, rate_limited
from app.models import QaLog, User
from app.plans import plan_for
from app.schemas import AskIn, FeedbackIn
from app.services import quota
from app.services.qa import ask_stream
from app.services.state import hit_rate_limit

router = APIRouter(prefix="/api/v1", tags=["ask"])


def _check_ask_quota(db: Session, user: User, request: Request) -> None:
    if not hit_rate_limit(
        f"rl:ask:{user.id}:{client_ip(request)}",
        get_settings().ask_rate_per_minute,
        60,
    ):
        raise rate_limited()
    asks_today = db.execute(
        select(func.count(QaLog.id)).where(
            QaLog.user_id == user.id,
            QaLog.created_at >= quota.day_start_utc(),
        )
    ).scalar_one()
    if asks_today >= plan_for(user.plan)["asks_per_day"]:
        raise quota_exceeded("Kuota pertanyaan hari ini habis.")


def _sse_response(events) -> StreamingResponse:
    def generate():
        for event, data in events:
            yield f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/meetings/{meeting_id}/ask")
def ask_meeting(
    meeting_id: str,
    payload: AskIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    meeting = get_owned_meeting(db, user.id, meeting_id)
    _check_ask_quota(db, user, request)
    use_kb = payload.use_kb and meeting.use_kb
    return _sse_response(
        ask_stream(db, user, meeting, payload.question, use_kb, payload.mode)
    )


@router.post("/ask")
def ask_kb(
    payload: AskIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _check_ask_quota(db, user, request)
    return _sse_response(ask_stream(db, user, None, payload.question, True, "post"))


@router.post("/qa/{qa_id}/feedback")
def qa_feedback(
    qa_id: int,
    payload: FeedbackIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    qa_log = get_owned_qa(db, user.id, qa_id)
    qa_log.feedback = payload.feedback
    db.commit()
    return {"id": qa_log.id, "feedback": qa_log.feedback}
