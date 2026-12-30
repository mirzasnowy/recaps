"""Auth: register/login/logout, verifikasi email, reset password, Google OAuth."""

import secrets
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import delete, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.deps import (
    authenticate,
    client_ip,
    email_verification_required,
    get_current_user,
    user_out,
)
from app.errors import ApiError, not_found, rate_limited, unauthorized
from app.models import ApiToken, Consent, EmailToken, PlanMeter, SessionRow, User
from app.observability import new_request_id, request_id_ctx
from app.plans import PLANS
from app.schemas import (
    ChangePasswordIn,
    ForgotPasswordIn,
    LoginIn,
    RegisterIn,
    ResetPasswordIn,
    VerifyEmailIn,
)
from app.services import email as email_service
from app.services.registration import (
    BETA_SEATS,
    RESERVATION_TTL,
    expired,
    lock_registration,
    next_seat_release_ms,
    remaining_seats,
    require_seat,
)
from app.services.security import hash_password, new_token, token_digest, verify_password
from app.services.state import clear_rate_limit, hit_rate_limit

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
VERIFICATION_COOKIE = "recaps_email_receipt"
WAITING_MARKER = "recaps_email_pending"
WAITING_COOKIE_TTL = 365 * 24 * 3600
MAX_BROWSER_SESSIONS = 10


def _waiting_receipt(db: Session, request: Request) -> EmailToken | None:
    value = request.cookies.get(VERIFICATION_COOKIE)
    if not value or len(value) != 36:
        return None
    try:
        receipt = db.get(EmailToken, UUID(value))
    except ValueError:
        return None
    return receipt if receipt and receipt.kind == "verify" else None


def _remember_verification(response: Response, receipt: EmailToken, *, pending: bool) -> None:
    # The UUID is independent of the emailed token. It can only check status.
    secure = not get_settings().is_dev
    response.set_cookie(
        VERIFICATION_COOKIE, str(receipt.id), httponly=True, secure=secure,
        samesite="lax", max_age=WAITING_COOKIE_TTL, path="/api/v1/auth",
    )
    if pending:
        response.set_cookie(
            WAITING_MARKER, "1", secure=secure, samesite="lax", max_age=WAITING_COOKIE_TTL,
        )
    else:
        response.delete_cookie(WAITING_MARKER, secure=secure, samesite="lax")


def _waiting_status(db: Session, request: Request) -> str:
    receipt = _waiting_receipt(db, request)
    if not receipt:
        return "expired" if request.cookies.get(VERIFICATION_COOKIE) else "unknown"
    user = db.get(User, receipt.user_id)
    if user and user.email_verified_at is not None:
        return "verified"
    if not user or expired(user):
        return "expired"
    return "waiting"


@router.get("/verification-status")
def verification_status(request: Request, response: Response, db: Session = Depends(get_db)):
    signed_in = authenticate(db, request)
    status = ("signed_in" if signed_in and signed_in.email_verified_at is not None
              else _waiting_status(db, request))
    if status in {"verified", "signed_in"}:
        response.delete_cookie(WAITING_MARKER, secure=not get_settings().is_dev, samesite="lax")
    return {"status": status}


@router.post("/resend-verification")
def resend_verification(
    request: Request, response: Response, payload: LoginIn | None = None,
    db: Session = Depends(get_db),
):
    if not hit_rate_limit(f"rl:verify-resend:ip:{client_ip(request)}", 16, 300):
        raise rate_limited()
    receipt = _waiting_receipt(db, request)
    user = db.get(User, receipt.user_id) if receipt else None
    if receipt is None and payload is not None:
        user = db.scalar(select(User).where(User.email == payload.email))
        if user and not verify_password(user.password_hash, payload.password):
            user = None
    if user is None or user.is_internal:
        raise ApiError(401, "invalid_credentials", "Reservasi tidak ditemukan atau sandi salah.")
    if expired(user):
        raise ApiError(409, "verification_expired", "Reservasi kursimu sudah kedaluwarsa.")
    if not email_verification_required(user):
        return {"status": "verified"}
    if not hit_rate_limit(f"rl:verify-resend:user:{user.id}", 1, 30):
        raise ApiError(429, "verification_resend_cooldown",
                       "Tunggu 30 detik sebelum meminta tautan lagi.")

    # Do not extend the reservation or invalidate a usable link on an SMTP failure.
    created = user.created_at
    deadline = (created if created.tzinfo else created.replace(tzinfo=UTC)) + RESERVATION_TTL
    raw = new_token()
    row = EmailToken(user_id=user.id, kind="verify", token_hash=token_digest(raw),
                     expires_at=deadline)
    db.add(row)
    db.commit()
    if not email_service.send_verify_email(user.email, raw):
        db.delete(row)
        db.commit()
        raise ApiError(503, "verification_delivery_failed", "Email belum terkirim. Coba lagi.")
    db.execute(update(EmailToken).where(
        EmailToken.user_id == user.id, EmailToken.kind == "verify", EmailToken.used_at.is_(None),
        EmailToken.created_at < row.created_at,
    ).values(used_at=datetime.now(UTC)).execution_options(synchronize_session=False))
    db.commit()
    _remember_verification(response, row, pending=True)
    return {"status": "sent"}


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


def _clear_verification_receipt(response: Response) -> None:
    secure = not get_settings().is_dev
    response.delete_cookie(VERIFICATION_COOKIE, path="/api/v1/auth", secure=secure,
                           httponly=True, samesite="lax")
    response.delete_cookie(WAITING_MARKER, secure=secure, samesite="lax")


def _device_label(user_agent: str) -> str:
    """Derive a display label from a bounded header and store only the label."""
    agent = user_agent[:512].lower()
    browser = next(
        (name for markers, name in (
            (("edg/", "edga/", "edgios/"), "Edge"),
            (("firefox/", "fxios/"), "Firefox"),
            (("opr/", "opios/"), "Opera"),
            (("chrome/", "crios/"), "Chrome"),
            (("safari/",), "Safari"),
        ) if any(value in agent for value in markers)),
        "Browser",
    )
    device = next(
        (name for marker, name in (
            ("iphone", "iPhone"), ("ipad", "iPad"), ("android", "Android"),
            ("windows", "Windows"), ("macintosh", "Mac"), ("linux", "Linux"),
        ) if marker in agent),
        None,
    )
    return f"{browser} di {device}" if device else browser


def _lock_user(db: Session, user_id: UUID) -> User | None:
    # Lock the account row before changing passwords, reset receipts or sessions.
    return db.scalar(select(User).where(User.id == user_id).with_for_update()
                     .execution_options(populate_existing=True))


def create_session(
    db: Session, user: User, response: Response, request: Request | None = None,
) -> None:
    user_id = user.id
    # All issuers, including Google and local preview, serialize per account.
    db.execute(select(User.id).where(User.id == user_id).with_for_update()).scalar_one()
    now = datetime.now(UTC)
    filters = [SessionRow.expires_at <= now]
    previous = request.cookies.get(get_settings().session_cookie_name) if request else None
    if previous:
        filters.append(SessionRow.token_hash == token_digest(previous))
    db.execute(delete(SessionRow).where(SessionRow.user_id == user_id, or_(*filters)))
    excess = (select(SessionRow.id).where(SessionRow.user_id == user_id)
              .order_by(SessionRow.created_at.desc(), SessionRow.id.desc())
              .offset(MAX_BROWSER_SESSIONS - 1))
    db.execute(delete(SessionRow).where(SessionRow.id.in_(excess)))
    raw = new_token()
    db.add(
        SessionRow(
            user_id=user_id,
            token_hash=token_digest(raw),
            device_label=_device_label(request.headers.get("user-agent", "")) if request else None,
            expires_at=now + timedelta(days=get_settings().session_ttl_days),
        )
    )
    db.commit()
    _set_session_cookie(response, raw)
    _clear_verification_receipt(response)


def _create_email_token(db: Session, user: User, kind: str, hours: int) -> tuple[str, EmailToken]:
    raw = new_token()
    db.execute(
        delete(EmailToken).where(EmailToken.user_id == user.id, EmailToken.kind == kind)
    )
    row = EmailToken(
        user_id=user.id, kind=kind, token_hash=token_digest(raw),
        expires_at=datetime.now(UTC) + timedelta(hours=hours),
    )
    db.add(row)
    db.commit()
    return raw, row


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
        .execution_options(synchronize_session=False, populate_existing=True)
    ).scalar_one_or_none()
    if row is None:
        raise ApiError(400, "invalid_token", "Tautan tidak valid atau sudah kedaluwarsa.")
    return row


def _require_registration_open() -> None:
    if not get_settings().registration_open:
        raise ApiError(403, "registration_closed", "Pendaftaran akun baru sedang ditutup.")


@router.post("/register", status_code=201)
def register(
    payload: RegisterIn, request: Request, response: Response,
    db: Session = Depends(get_db),
):
    _require_registration_open()
    if not hit_rate_limit(f"rl:register:{client_ip(request)}", 10, 3600):
        raise rate_limited()
    require_seat(db, payload.email)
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
    raw_verify, receipt = _create_email_token(db, user, "verify", hours=1)
    verification_sent = email_service.send_verify_email(user.email, raw_verify)
    verification_required = email_verification_required(user)
    if verification_required:
        _remember_verification(response, receipt, pending=True)
    else:
        create_session(db, user, response, request)
    body = {"user": user_out(user), "verification_required": verification_required,
            "verification_sent": bool(verification_sent)}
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
        select(User).where(User.email == payload.email).with_for_update()
    ).scalar_one_or_none()
    if user is None or expired(user) or not verify_password(user.password_hash, payload.password):
        raise ApiError(401, "invalid_credentials", "Email atau kata sandi salah.")
    if email_verification_required(user):
        waiting = JSONResponse(status_code=403, content={"error": {
            "code": "email_verification_required",
            "message": "Cek email untuk memverifikasi akunmu.",
            "request_id": request_id_ctx.get() or new_request_id(),
        }})
        token = db.scalar(select(EmailToken).where(
            EmailToken.user_id == user.id, EmailToken.kind == "verify",
            EmailToken.used_at.is_(None),
        ).order_by(EmailToken.created_at.desc()).limit(1))
        if token:
            _remember_verification(waiting, token, pending=True)
        return waiting
    clear_rate_limit(key)
    create_session(db, user, response, request)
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
    _clear_verification_receipt(response)
    return {"ok": True}


@router.get("/sessions")
def list_sessions(
    request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    rows = db.scalars(select(SessionRow).where(
        SessionRow.user_id == user.id, SessionRow.expires_at > datetime.now(UTC),
    ).order_by(SessionRow.created_at.desc()))
    return {"sessions": [
        {"id": row.id, "created_at": row.created_at, "expires_at": row.expires_at,
         "device_label": row.device_label,
         "current": row.id == request.state.session_id}
        for row in rows
    ]}


def _require_current_session(db: Session, request: Request, user_id: UUID) -> UUID:
    # Rechecking after the account lock prevents a concurrently revoked session
    # from changing the account or revoking the replacement session.
    row_id = getattr(request.state, "session_id", None)
    if row_id is None or db.scalar(select(SessionRow.id).where(
        SessionRow.id == row_id, SessionRow.user_id == user_id,
        SessionRow.expires_at > datetime.now(UTC),
    )) is None:
        raise unauthorized()
    return row_id


@router.delete("/sessions", status_code=204)
def revoke_other_sessions(
    request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    _lock_user(db, user.id)
    current = _require_current_session(db, request, user.id)
    db.execute(delete(SessionRow).where(
        SessionRow.user_id == user.id, SessionRow.id != current,
    ))
    db.commit()
    return Response(status_code=204)


@router.delete("/sessions/{session_id}", status_code=204)
def revoke_session(
    session_id: UUID, request: Request,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    _lock_user(db, user.id)
    if session_id == _require_current_session(db, request, user.id):
        raise ApiError(409, "current_session", "Gunakan Keluar untuk menutup sesi ini.")
    removed = db.execute(delete(SessionRow).where(
        SessionRow.id == session_id, SessionRow.user_id == user.id,
    ))
    if not removed.rowcount:
        raise not_found("Sesi")
    db.commit()
    return Response(status_code=204)


@router.post("/verify-email")
def verify_email(
    payload: VerifyEmailIn, request: Request, response: Response, db: Session = Depends(get_db),
):
    lock_registration(db)
    pending = _waiting_receipt(db, request)
    row = _consume_email_token(db, payload.token, "verify")
    user = db.get(User, row.user_id)
    if user is None or expired(user):
        raise ApiError(400, "invalid_token", "Tautan verifikasi sudah kedaluwarsa.")
    if user.email_verified_at is None:
        user.email_verified_at = datetime.now(UTC)
    db.execute(update(EmailToken).where(
        EmailToken.user_id == user.id, EmailToken.kind == "verify", EmailToken.used_at.is_(None),
    ).values(used_at=datetime.now(UTC)))
    matched = pending is None or pending.user_id == row.user_id
    db.commit()
    if matched:
        _remember_verification(response, row, pending=False)
    return {"ok": True, "matches_pending": matched}


@router.post("/forgot-password")
def forgot_password(
    payload: ForgotPasswordIn, request: Request, db: Session = Depends(get_db)
):
    if not hit_rate_limit(f"rl:forgot:ip:{client_ip(request)}", 20, 3600):
        raise rate_limited()
    if not hit_rate_limit(f"rl:forgot:account:{token_digest(payload.email)}", 5, 3600):
        raise rate_limited()
    # Match the account-first lock order used when consuming reset receipts.
    user = db.execute(
        select(User).where(User.email == payload.email).with_for_update()
    ).scalar_one_or_none()
    body: dict = {
        "ok": True,
        "message": "Jika email terdaftar, tautan atur ulang sudah dikirim.",
    }
    if user is not None and not expired(user):
        raw, _ = _create_email_token(db, user, "reset", hours=1)
        email_service.send_reset_email(user.email, raw)
        if get_settings().expose_dev_tokens and get_settings().is_dev:
            body["dev_reset_token"] = raw
    return body


@router.post("/reset-password")
def reset_password(payload: ResetPasswordIn, db: Session = Depends(get_db)):
    owner = db.scalar(select(EmailToken.user_id).where(
        EmailToken.token_hash == token_digest(payload.token), EmailToken.kind == "reset",
    ))
    user = _lock_user(db, owner) if owner is not None else None
    if user is None or expired(user):
        raise ApiError(400, "invalid_token", "Tautan tidak valid atau sudah kedaluwarsa.")
    _consume_email_token(db, payload.token, "reset")
    _replace_password(db, user, payload.password)
    db.commit()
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


@router.post("/change-password")
def change_password(
    payload: ChangePasswordIn, request: Request, response: Response,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    if not hit_rate_limit(f"rl:change-password:{user.id}", 5, 300):
        raise rate_limited()
    user = _lock_user(db, user.id)
    if user is None:
        raise unauthorized()
    _require_current_session(db, request, user.id)
    if not verify_password(user.password_hash, payload.current_password):
        raise ApiError(403, "invalid_credentials", "Kata sandi saat ini salah.")
    _replace_password(db, user, payload.password)
    create_session(db, user, response, request)
    return {"ok": True}


# --- Google OAuth (env-configured) ---
def _google_configured() -> bool:
    settings = get_settings()
    return bool(settings.google_client_id and settings.google_client_secret)


@router.get("/options")
def auth_options(request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    now = datetime.now(UTC)
    remaining = remaining_seats(db, now=now) if settings.registration_open else None
    release_ms = next_seat_release_ms(db, now) if settings.registration_open else None
    return {
        "google": _google_configured(),
        "registration_open": settings.registration_open and remaining != 0,
        "registration_limit": BETA_SEATS,
        "registration_remaining": remaining,
        "registration_release_ms": release_ms,
        "mail": bool(settings.smtp_host),
        "billing": settings.billing_ready,
        "billing_live": settings.billing_live,
        "plans": PLANS,
        "max_upload_bytes": settings.max_upload_bytes,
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
        require_seat(db, email)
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
    create_session(db, user, response, request)
    return response


@router.get("/me-check", include_in_schema=False)
def me_check(user: User = Depends(get_current_user)):
    return {"user": user_out(user)}
