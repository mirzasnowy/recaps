"""Skema Pydantic request/response (Bagian 7)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class RegisterIn(BaseModel):
    email: str
    password: str = Field(min_length=10, max_length=256)
    accept_terms: bool = False

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        value = value.strip().lower()
        if "@" not in value or "." not in value.rsplit("@", 1)[-1]:
            raise ValueError("email tidak valid")
        return value


class LoginIn(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=256)

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        return value.strip().lower()


class VerifyEmailIn(BaseModel):
    token: str


class ForgotPasswordIn(BaseModel):
    email: str

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        return value.strip().lower()


class ResetPasswordIn(BaseModel):
    token: str
    password: str = Field(min_length=10, max_length=256)


class UserOut(BaseModel):
    id: str
    email: str
    plan: str
    default_mode: str
    profile_text: str
    audio_retention_days: int
    transcript_retention_days: int | None
    email_verified: bool
    created_at: datetime


class MePatchIn(BaseModel):
    profile_text: str | None = Field(default=None, max_length=10000)
    default_mode: Literal["cloud", "private"] | None = None
    audio_retention_days: int | None = Field(default=None, ge=0, le=3650)
    transcript_retention_days: int | None = Field(default=None, ge=1, le=3650)
    clear_transcript_retention: bool = False


class DeleteMeIn(BaseModel):
    password: str | None = Field(default=None, max_length=256)
    email: str | None = Field(default=None, max_length=320)


class ChangePasswordIn(BaseModel):
    current_password: str = Field(max_length=256)
    password: str = Field(min_length=10, max_length=256)


class TaskPatchIn(BaseModel):
    done: bool


class ApiTokenCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class MeetingCreateIn(BaseModel):
    title: str = Field(default="Rapat tanpa judul", max_length=300)
    source: Literal["upload", "live"] = "upload"
    language: Literal["auto", "id", "en", "mixed"] = "auto"
    use_kb: bool = True
    mode: Literal["cloud", "private"] = "cloud"
    content_fingerprint: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    allow_duplicate: bool = False


class MeetingPatchIn(BaseModel):
    title: str | None = Field(default=None, max_length=300)
    language: Literal["auto", "id", "en", "mixed"] | None = None
    use_kb: bool | None = None


class UploadUrlIn(BaseModel):
    filename: str = Field(max_length=300)
    content_type: str = Field(max_length=200)
    size_bytes: int = Field(gt=0)
    content_fingerprint: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    allow_duplicate: bool = False


class SegmentPatchIn(BaseModel):
    text: str = Field(min_length=1, max_length=20000)


class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    use_kb: bool = True
    mode: Literal["post", "live"] = "post"


class FeedbackIn(BaseModel):
    feedback: int | None = None
    value: int | None = None

    @model_validator(mode="after")
    def _one_of(self):
        chosen = self.feedback if self.feedback is not None else self.value
        if chosen not in (-1, 1):
            raise ValueError("feedback harus -1 atau 1")
        self.feedback = chosen
        return self


class NoteIn(BaseModel):
    title: str = Field(default="Catatan", max_length=300)
    text: str = Field(min_length=1, max_length=500_000)
    allow_duplicate: bool = False


class WsTicketIn(BaseModel):
    meeting_id: str


class ConsentIn(BaseModel):
    kind: Literal["terms", "privacy", "recording_notice"]
    version: str = Field(min_length=1, max_length=50)
    meeting_id: str | None = None


class CheckoutIn(BaseModel):
    plan: Literal["plus"] = "plus"
