"""Tanya rapat (SSE), tanya KB saja, feedback jawaban."""

import json

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.deps import (
    check_extension_meeting,
    client_ip,
    get_current_user,
    get_owned_meeting,
    get_owned_qa,
)
from app.errors import ApiError, rate_limited
from app.models import User
from app.routers.account_llm import request_connection
from app.schemas import AskIn, FeedbackIn
from app.services import quota
from app.services.http_streams import LimitedStream, stream_slot
from app.services.qa import ask_stream
from app.services.state import hit_rate_limit

router = APIRouter(prefix="/api/v1", tags=["ask"])


def _check_ask_quota(db: Session, user: User, request: Request, *, byok: bool) -> None:
    if not get_settings().cloud_ask_enabled:
        raise ApiError(503, "ask_paused", "Tanya AI cloud sedang dijeda.")
    if not hit_rate_limit(
        f"rl:ask:{user.id}",
        get_settings().ask_rate_per_minute,
        60,
    ) or not hit_rate_limit(f"rl:ask:ip:{client_ip(request)}", 120, 60):
        raise rate_limited()
    if byok:
        quota.verify_ai(user)
    else:
        quota.reserve_request(db, user)


def _sse_response(events) -> StreamingResponse:
    def generate():
        for event, data in events:
            yield f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    return LimitedStream(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/meetings/{meeting_id}/ask", dependencies=[Depends(stream_slot)])
def ask_meeting(
    meeting_id: str,
    payload: AskIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    meeting = get_owned_meeting(db, user.id, meeting_id)
    check_extension_meeting(request, db, meeting.id)
    provider = request_connection(db, user, request)
    _check_ask_quota(db, user, request, byok=provider is not None)
    use_kb = payload.use_kb and meeting.use_kb
    return _sse_response(
        ask_stream(db, user, meeting, payload.question, use_kb, payload.mode, provider=provider)
    )


@router.post("/ask", dependencies=[Depends(stream_slot)])
def ask_kb(
    payload: AskIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    provider = request_connection(db, user, request)
    _check_ask_quota(db, user, request, byok=provider is not None)
    return _sse_response(
        ask_stream(db, user, None, payload.question, True, "post", provider=provider)
    )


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
