"""Email transaksional: SMTP bila dikonfigurasi.

Token tidak pernah ditulis ke log. Di dev tanpa SMTP, tautan hanya tersedia
bila EXPOSE_DEV_TOKENS=true (respons API menyertakan dev_token).
"""

import smtplib
import ssl
from email.message import EmailMessage

from app.config import get_settings
from app.observability import get_logger

log = get_logger("recaps.email")


def send_email(to: str, subject: str, body: str) -> bool:
    settings = get_settings()
    if not settings.smtp_host:
        log.info("email_skipped_no_smtp", kind=subject)
        return False
    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(message)
        return True
    except Exception:
        log.exception("email_send_failed")
        return False


def send_verify_email(email: str, raw_token: str) -> bool:
    origin = get_settings().allowed_origins[0] if get_settings().allowed_origins else ""
    return send_email(
        email,
        "Verifikasi email Recaps",
        f"Buka tautan ini untuk memverifikasi emailmu:\n{origin}/verify-email?token={raw_token}\n"
        "Tautan dan reservasi kursi berlaku 1 jam sejak pendaftaran.",
    )


def send_reset_email(email: str, raw_token: str) -> None:
    origin = get_settings().allowed_origins[0] if get_settings().allowed_origins else ""
    send_email(
        email,
        "Atur ulang kata sandi Recaps",
        f"Buka tautan ini untuk mengatur ulang kata sandimu:\n"
        f"{origin}/login?reset_token={raw_token}\n"
        "Tautan berlaku 1 jam. Abaikan bila kamu tidak memintanya.",
    )
