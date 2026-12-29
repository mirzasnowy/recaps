"""Review user-owned cloud transcripts. No recording or transcript leaves this service."""

import re
import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user, get_owned_meeting
from app.errors import ApiError, not_found
from app.jobs.common import rebuild_chunks_from_segments
from app.models import GlossaryTerm, Summary, TranscriptChange, TranscriptSegment, User
from app.services.llm.account import is_account_model
from app.services.llm.extractive import extract_action_items, summarize_text

router = APIRouter(prefix="/api/v1", tags=["corrections"])


def plus(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    db.refresh(user, with_for_update=True)
    if user.plan != "plus":
        raise ApiError(403, "plus_required", "Koreksi berbantuan tersedia untuk Plus.")
    return user


def locked(db, user, mid):
    meeting = get_owned_meeting(db, user.id, mid)
    db.refresh(meeting, with_for_update=True)
    if meeting.mode != "cloud" or meeting.status != "done":
        raise ApiError(409, "not_available", "Gunakan rapat Cloud yang sudah selesai.")
    return meeting


def revision(db, mid):
    return db.scalar(select(func.count(TranscriptChange.id)).where(
        TranscriptChange.meeting_id == mid, TranscriptChange.confirmed.is_not(None))) or 0


class SpeakerEdit(BaseModel):
    previous: str = Field(min_length=1, max_length=60)
    name: str = Field(min_length=1, max_length=60)

    @field_validator("name")
    @classmethod
    def valid_name(cls, value):
        name = " ".join(value.split())
        if not any(c.isalpha() for c in name) or any(
            not c.isalnum() and c not in " .'-" for c in name
        ):
            raise ValueError("Gunakan nama tanpa simbol khusus.")
        return name


@router.patch("/meetings/{mid}/speaker")
def rename_speaker(mid: str, body: SpeakerEdit, user=Depends(get_current_user),
                   db: Session = Depends(get_db)):
    meeting = locked(db, user, mid)
    segments = db.scalars(select(TranscriptSegment).where(
        TranscriptSegment.meeting_id == meeting.id, TranscriptSegment.user_id == user.id,
        TranscriptSegment.speaker.is_not(None),
    )).all()
    selected = [s for s in segments if s.speaker == body.previous]
    if not selected:
        raise not_found("Pembicara")
    if any(s.speaker != body.previous and s.speaker.casefold() == body.name.casefold()
           for s in segments):
        raise ApiError(409, "speaker_exists", "Nama ini sudah dipakai pembicara lain.")
    for s in selected:
        s.speaker = body.name
    summary = db.scalar(select(Summary).where(
        Summary.meeting_id == meeting.id, Summary.user_id == user.id
    ).with_for_update())
    if summary:
        summary.action_items = [
            {**task, "owner": body.name} if task.get("owner") == body.previous else task
            for task in summary.action_items
        ]
    db.commit()
    return {"updated": len(selected)}


class Term(BaseModel):
    heard: str = Field(min_length=2, max_length=80)
    preferred: str = Field(min_length=2, max_length=80)
    kind: Literal["technical", "name", "number", "date", "other"] = "other"

    @field_validator("heard", "preferred")
    @classmethod
    def clean(cls, value):
        value = " ".join(value.split())
        if len(value) < 2 or not any(c.isalnum() for c in value):
            raise ValueError("Istilah kosong")
        return value


@router.get("/glossary")
def terms(user=Depends(plus), db: Session = Depends(get_db)):
    return {"items": [{"id": str(t.id), "heard": t.heard, "preferred": t.preferred,
                       "kind": t.kind} for t in db.scalars(select(GlossaryTerm).where(
                           GlossaryTerm.user_id == user.id).order_by(GlossaryTerm.heard))]}


@router.post("/glossary", status_code=201)
def add_term(body: Term, user=Depends(plus), db: Session = Depends(get_db)):
    existing = list(db.scalars(select(GlossaryTerm).where(GlossaryTerm.user_id == user.id)))
    if len(existing) >= 100 or any(t.heard == body.heard.lower() for t in existing):
        raise ApiError(409, "term_conflict", "Istilah sudah ada atau glosarium penuh.")
    row = GlossaryTerm(user_id=user.id, heard=body.heard.lower(),
                       preferred=body.preferred, kind=body.kind)
    db.add(row)
    db.commit()
    return {"id": str(row.id)}


@router.delete("/glossary/{term_id}", status_code=204)
def remove_term(term_id: uuid.UUID, user=Depends(plus), db: Session = Depends(get_db)):
    term = db.get(GlossaryTerm, term_id)
    if not term or term.user_id != user.id:
        raise not_found("Istilah")
    db.delete(term)
    db.commit()


def propose(text, term):
    # A glossary entry authorizes an exact replacement proposal, never a silent edit.
    pattern = r"(?<!\w)" + re.escape(term.heard) + r"(?!\w)"
    after = re.sub(pattern, lambda _: term.preferred, text, flags=re.I)
    if text == after or len(after) > 4000:
        return None
    safe = (term.kind == "technical" and not re.search(r"\d", text + after)
            and re.sub(r"\W", "", term.heard) == re.sub(r"\W", "", term.preferred.lower()))
    return after, 95 if safe else 60


@router.post("/meetings/{mid}/corrections")
def suggest(mid: str, user=Depends(plus), db: Session = Depends(get_db)):
    meeting = locked(db, user, mid)
    glossary = list(db.scalars(select(GlossaryTerm).where(
        GlossaryTerm.user_id == user.id).order_by(GlossaryTerm.heard)))
    seen = set(db.execute(select(TranscriptChange.segment_id, TranscriptChange.before,
                                 TranscriptChange.proposed).where(
        TranscriptChange.meeting_id == meeting.id)).all())
    pending = set(db.scalars(select(TranscriptChange.segment_id).where(
        TranscriptChange.meeting_id == meeting.id, TranscriptChange.state == "pending")))
    count = 0
    if glossary and len(pending) < 50:
        for segment in db.scalars(select(TranscriptSegment).where(
            TranscriptSegment.meeting_id == meeting.id,
            TranscriptSegment.user_id == user.id).order_by(TranscriptSegment.idx)):
            if segment.id in pending:
                continue
            for term in glossary:
                proposal = propose(segment.text, term)
                if proposal and (segment.id, segment.text, proposal[0]) not in seen:
                    db.add(TranscriptChange(
                        meeting_id=meeting.id, user_id=user.id, segment_id=segment.id,
                        before=segment.text, proposed=proposal[0], confidence=proposal[1],
                        reason="Ejaan sesuai glosarium pribadi", source="glossary",
                        state="pending"))
                    count += 1
                    break
            if count + len(pending) >= 50:
                break
    db.commit()
    return {"created": count}


@router.get("/meetings/{mid}/corrections")
def review(mid: str, user=Depends(plus), db: Session = Depends(get_db)):
    meeting = locked(db, user, mid)
    rows = db.execute(select(TranscriptChange, TranscriptSegment).join(
        TranscriptSegment, TranscriptChange.segment_id == TranscriptSegment.id).where(
        TranscriptChange.meeting_id == meeting.id,
        TranscriptChange.user_id == user.id).order_by(
            (TranscriptChange.state == "pending").desc(), TranscriptChange.id.desc()).limit(100))
    return {"version": revision(db, meeting.id), "items": [
        # Pending first so history cannot displace open decisions.
        {"id": c.id, "idx": s.idx, "start_ms": s.start_ms, "end_ms": s.end_ms,
         "before": c.before, "proposed": c.proposed, "confirmed": c.confirmed,
         "source": c.source, "reason": c.reason, "confidence": c.confidence,
         "state": c.state} for c, s in rows]}


class Review(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=50)
    decision: Literal["accept", "reject", "edit"]
    text: str | None = Field(default=None, max_length=4000)
    version: int = Field(ge=0)


def save_revision(db, meeting, segment, text, change=None):
    now = datetime.now(UTC)
    if change is None:
        change = TranscriptChange(
            user_id=meeting.user_id, meeting_id=meeting.id, segment_id=segment.id,
            before=segment.text, proposed=text, reason="Edit manual", source="manual",
            confidence=0, state="edited")
        db.add(change)
    summary = db.get(Summary, meeting.id)
    if summary:
        change.previous_summary = dict(summary_md=summary.summary_md, model=summary.model,
                                       action_items=summary.action_items)
    change.confirmed = text
    change.decided_at = now
    segment.text = text
    segment.edited = True
    db.flush()
    for other in db.scalars(select(TranscriptChange).where(
            TranscriptChange.segment_id == segment.id, TranscriptChange.state == "pending")):
        other.state = "stale"
        other.decided_at = now


def reindex(db, meeting):
    rebuild_chunks_from_segments(db, meeting)
    summary = db.get(Summary, meeting.id)
    # Editing is local. Never replace a paid/provider result with an extractive
    # summary or send an edited transcript to the provider implicitly.
    if summary and not is_account_model(summary.model):
        text = " ".join(db.scalars(select(TranscriptSegment.text).where(
            TranscriptSegment.meeting_id == meeting.id).order_by(TranscriptSegment.idx)))
        prior = {t["task"]: t for t in summary.action_items}
        summary.summary_md = summarize_text(text)
        summary.action_items = [prior.get(t["task"], t) for t in extract_action_items(text)]
        summary.model = "extractive-fallback"
        summary.prompt_version = "revision-local-v1"


@router.post("/meetings/{mid}/corrections/review")
def decide(mid: str, body: Review, user=Depends(plus), db: Session = Depends(get_db)):
    meeting = locked(db, user, mid)
    if body.version != revision(db, meeting.id) or len(set(body.ids)) != len(body.ids):
        raise ApiError(409, "stale", "Transkrip berubah. Muat ulang dan periksa lagi.")
    if body.decision == "edit" and (len(body.ids) != 1 or not (body.text or "").strip()):
        raise ApiError(422, "invalid_edit", "Periksa teks koreksi.")
    for cid in body.ids:
        change = db.get(TranscriptChange, cid)
        if not change or change.user_id != user.id or change.meeting_id != meeting.id:
            raise not_found("Usulan")
        segment = db.get(TranscriptSegment, change.segment_id)
        if change.state != "pending" or change.before != segment.text:
            raise ApiError(409, "stale", "Usulan sudah berubah. Muat ulang.")
        if len(body.ids) > 1 and (body.decision != "accept" or change.confidence < 90):
            raise ApiError(422, "review_required", "Tinjau satu per satu.")
        change.decided_at = datetime.now(UTC)
        if body.decision == "reject":
            change.state = "rejected"
            continue
        change.state = "edited" if body.decision == "edit" else "accepted"
        value = body.text.strip() if body.decision == "edit" else change.proposed
        save_revision(db, meeting, segment, value, change)
    if body.decision != "reject":
        reindex(db, meeting)
    db.commit()
    return {"version": revision(db, meeting.id)}
