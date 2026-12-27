"""Auth: register/login/logout, verifikasi email, reset password, Google OAuth."""

import secrets
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.deps import client_ip, get_current_user, user_out
from app.errors import ApiError, rate_limited
from app.models import ApiToken, Consent, EmailToken, PlanMeter, SessionRow, User
from app.schemas import (
    ChangePasswordIn,
    ForgotPasswordIn,
    LoginIn,
    RegisterIn,
    ResetPasswordIn,
    VerifyEmailIn,
)
from app.services import email as email_service
from app.services.security import hash_password, new_token, token_digest, verify_password
from app.services.state import clear_rate_limit, hit_rate_limit

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
BETA_SEATS = 20


def _set_session_cookie(response: Response, raw_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_token,
        max_age=settings.session_ttl_days * 24 * 3600,
        httponly=True,
        secure=not settings.is_dev,
        samesite="lax",
        path="/",
    )


def create_session(db: Session, user: User, response: Response) -> None:
    raw = new_token()
    db.add(
        SessionRow(
            user_id=user.id,
            token_hash=token_digest(raw),
            expires_at=datetime.now(UTC)
            + timedelta(days=get_settings().session_ttl_days),
        )
    )
    db.commit()
    _set_session_cookie(response, raw)


def _create_email_token(db: Session, user: User, kind: str, hours: int) -> str:
    raw = new_token()
    db.execute(
        delete(EmailToken).where(EmailToken.user_id == user.id, EmailToken.kind == kind)
    )
    db.add(
        EmailToken(
            user_id=user.id,
            kind=kind,
            token_hash=token_digest(raw),
            expires_at=datetime.now(UTC) + timedelta(hours=hours),
        )
    )
    db.commit()
    return raw


def _consume_email_token(db: Session, raw: str, kind: str) -> EmailToken:
    now = datetime.now(UTC)
    # Claim once, in the same transaction as the account change.
    row = db.execute(
        update(EmailToken)
        .where(
            EmailToken.token_hash == token_digest(raw),
            EmailToken.kind == kind,
            EmailToken.used_at.is_(None),
            EmailToken.expires_at > now,
        )
        .values(used_at=now)
        .returning(EmailToken)
    ).scalar_one_or_none()
    if row is None:
        raise ApiError(400, "invalid_token", "Tautan tidak valid atau sudah kedaluwarsa.")
    return row


def _require_registration_open() -> None:
    if not get_settings().registration_open:
        raise ApiError(403, "registration_closed", "Pendaftaran akun baru sedang ditutup.")


def _remaining_seats(db: Session) -> int:
    return max(0, BETA_SEATS - db.scalar(select(func.count()).select_from(User)))


def _require_seat(db: Session) -> None:
    # Serialize account creation through commit across all API workers.
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE"))
    else:
        # SQLite takes its writer lock even when this updates zero rows.
        db.execute(text("UPDATE users SET id = id WHERE 0"))
    if not _remaining_seats(db):
        raise ApiError(409, "registration_full", "Semua kursi beta sudah terisi.")


@router.post("/register", status_code=201)
def register(
    payload: RegisterIn, request: Request, response: Response,
    db: Session = Depends(get_db),
):
    _require_registration_open()
    if not hit_rate_limit(f"rl:register:{client_ip(request)}", 10, 3600):
        raise rate_limited()
    _require_seat(db)
    existing = db.execute(
        select(User).where(User.email == payload.email)
    ).scalar_one_or_none()
    if existing is not None:
        raise ApiError(409, "email_taken", "Email sudah terdaftar.")
    user = User(email=payload.email, password_hash=hash_password(payload.password),
                default_mode="private")
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(409, "email_taken", "Email sudah terdaftar.") from exc
    db.add(PlanMeter(user_id=user.id))
    if payload.accept_terms:
        db.add(Consent(user_id=user.id, kind="terms", version="1"))
        db.add(Consent(user_id=user.id, kind="privacy", version="1"))
    raw_verify = _create_email_token(db, user, "verify", hours=24)
    email_service.send_verify_email(user.email, raw_verify)
    create_session(db, user, response)
    body = {"user": user_out(user)}
    if get_settings().expose_dev_tokens and get_settings().is_dev:
        body["dev_verify_token"] = raw_verify
    return body


@router.post("/login")
def login(
    payload: LoginIn, request: Request, response: Response,
    db: Session = Depends(get_db),
):
    key = f"rl:login:account:{token_digest(payload.email)}"
    if not hit_rate_limit(f"rl:login:ip:{client_ip(request)}", 30, 60):
        raise rate_limited()
    if not hit_rate_limit(key, 5, 60):
        raise rate_limited()
    user = db.execute(
        select(User).where(User.email == payload.email)
    ).scalar_one_or_none()
    if user is None or not verify_password(user.password_hash, payload.password):
        raise ApiError(401, "invalid_credentials", "Email atau kata sandi salah.")
    clear_rate_limit(key)
    create_session(db, user, response)
    return {"user": user_out(user)}


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    raw = request.cookies.get(get_settings().session_cookie_name)
    if raw:
        row = db.execute(
            select(SessionRow).where(SessionRow.token_hash == token_digest(raw))
        ).scalar_one_or_none()
        if row is not None:
            db.delete(row)
            db.commit()
    response.delete_cookie(get_settings().session_cookie_name, path="/")
    return {"ok": True}


@router.post("/verify-email")
def verify_email(payload: VerifyEmailIn, db: Session = Depends(get_db)):
    row = _consume_email_token(db, payload.token, "verify")
    user = db.get(User, row.user_id)
    if user is not None and user.email_verified_at is None:
        user.email_verified_at = datetime.now(UTC)
    db.commit()
    return {"ok": True}


@router.post("/forgot-password")
def forgot_password(
    payload: ForgotPasswordIn, request: Request, db: Session = Depends(get_db)
):
    if not hit_rate_limit(f"rl:forgot:ip:{client_ip(request)}", 20, 3600):
        raise rate_limited()
    if not hit_rate_limit(f"rl:forgot:account:{token_digest(payload.email)}", 5, 3600):
        raise rate_limited()
    user = db.execute(
        select(User).where(User.email == payload.email)
    ).scalar_one_or_none()
    body: dict = {
        "ok": True,
        "message": "Jika email terdaftar, tautan atur ulang sudah dikirim.",
    }
    if user is not None:
        raw = _create_email_token(db, user, "reset", hours=1)
        email_service.send_reset_email(user.email, raw)
        if get_settings().expose_dev_tokens and get_settings().is_dev:
            body["dev_reset_token"] = raw
    return body


@router.post("/reset-password")
def reset_password(payload: ResetPasswordIn, db: Session = Depends(get_db)):
    row = _consume_email_token(db, payload.token, "reset")
    user = db.get(User, row.user_id)
    if user is None:
        raise ApiError(400, "invalid_token", "Tautan tidak valid atau sudah kedaluwarsa.")
    _replace_password(db, user, payload.password)
    return {"ok": True}


def _replace_password(db: Session, user: User, password: str):
    user.password_hash = hash_password(password)
    # Sesi lama dicabut saat password diganti (checklist keamanan).
    db.execute(delete(SessionRow).where(SessionRow.user_id == user.id))
    db.execute(
        update(ApiToken)
        .where(ApiToken.user_id == user.id, ApiToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    db.execute(
        delete(EmailToken).where(EmailToken.user_id == user.id, EmailToken.kind == "reset")
    )
    db.commit()


@router.post("/change-password")
def change_password(
    payload: ChangePasswordIn, request: Request, response: Response,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    if not request.cookies.get(get_settings().session_cookie_name):
        raise ApiError(403, "forbidden", "Masuk kembali melalui browser.")
    if not hit_rate_limit(f"rl:change-password:{user.id}", 5, 300):
        raise rate_limited()
    if not verify_password(user.password_hash, payload.current_password):
        raise ApiError(403, "invalid_credentials", "Kata sandi saat ini salah.")
    _replace_password(db, user, payload.password)
    create_session(db, user, response)
    return {"ok": True}


# --- Google OAuth (env-configured) ---
def _google_configured() -> bool:
    settings = get_settings()
    return bool(settings.google_client_id and settings.google_client_secret)


@router.get("/options")
def auth_options(request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    remaining = _remaining_seats(db) if settings.registration_open else None
    return {
        "google": _google_configured(),
        "registration_open": settings.registration_open and remaining != 0,
        "registration_limit": BETA_SEATS,
        "registration_remaining": remaining,
        "mail": bool(settings.smtp_host),
        "billing": settings.billing_ready,
        "billing_live": settings.billing_live,
        "preview": bool(settings.is_dev and getattr(request.app.state, "preview", False)),
        "sample_audio": settings.asr_engine == "fake",
        "extractive": not settings.llm_api_key,
    }


@router.get("/google")
def google_start():
    if not _google_configured():
        raise ApiError(503, "oauth_not_configured", "Login Google belum dikonfigurasi.")
    settings = get_settings()
    state = secrets.token_urlsafe(24)
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "access_type": "online",
        "prompt": "select_account",
    }
    response = RedirectResponse(
        "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params),
        status_code=302,
    )
    response.set_cookie(
        "recaps_oauth_state", state, max_age=600, httponly=True,
        secure=not settings.is_dev, samesite="lax", path="/",
    )
    return response


@router.get("/google/callback")
def google_callback(
    request: Request, code: str = "", state: str = "", db: Session = Depends(get_db)
):
    if not _google_configured():
        raise ApiError(503, "oauth_not_configured", "Login Google belum dikonfigurasi.")
    cookie_state = request.cookies.get("recaps_oauth_state", "")
    if not code or not state or not secrets.compare_digest(state, cookie_state):
        raise ApiError(400, "oauth_state_mismatch", "State OAuth tidak cocok.")
    settings = get_settings()
    try:
        with httpx.Client(timeout=httpx.Timeout(15.0, connect=5.0)) as client:
            token_resp = client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "code": code,
                    "client_id": settings.google_client_id,
                    "client_secret": settings.google_client_secret,
                    "redirect_uri": settings.google_redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            token_resp.raise_for_status()
            access_token = token_resp.json()["access_token"]
            info_resp = client.get(
                "https://openidconnect.googleapis.com/v1/userinfo",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            info_resp.raise_for_status()
            info = info_resp.json()
    except (httpx.HTTPError, KeyError) as exc:
        raise ApiError(502, "oauth_provider_error", "Login Google gagal.") from exc

    google_id = str(info.get("sub", ""))
    email = str(info.get("email", "")).strip().lower()
    if not google_id or not email or info.get("email_verified") is not True:
        raise ApiError(502, "oauth_provider_error", "Profil Google tidak lengkap.")
    user = db.execute(
        select(User).where(User.google_id == google_id)
    ).scalar_one_or_none()
    if user is None:
        _require_registration_open()
        _require_seat(db)
        user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
        if user is not None:
            raise ApiError(409, "email_taken", "Masuk dengan metode akun yang sudah ada.")
    if user is None:
        user = User(
            email=email,
            google_id=google_id,
            default_mode="private",
            email_verified_at=datetime.now(UTC) if info.get("email_verified") else None,
        )
        db.add(user)
        db.flush()
        db.add(PlanMeter(user_id=user.id))
        db.commit()
        db.refresh(user)
    else:
        user.google_id = google_id
        if user.email_verified_at is None and info.get("email_verified"):
            user.email_verified_at = datetime.now(UTC)
        db.commit()

    origin = settings.allowed_origins[0] if settings.allowed_origins else "/"
    response = RedirectResponse(
        f"{origin}/app/private" if user.default_mode == "private" else f"{origin}/app",
        status_code=302,
    )
    response.delete_cookie("recaps_oauth_state", path="/")
    create_session(db, user, response)
    return response


@router.get("/me-check", include_in_schema=False)
def me_check(user: User = Depends(get_current_user)):
    return {"user": user_out(user)}
