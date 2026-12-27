import ssl
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.services import email


@pytest.mark.parametrize("trusted_certificate", [True, False])
def test_smtp_verifies_certificate_before_authentication(monkeypatch, trusted_certificate):
    settings = SimpleNamespace(
        smtp_host="smtp.example.test",
        smtp_port=587,
        smtp_from="recaps@example.test",
        smtp_user="qa",
        smtp_password="fixture-password",
    )
    connection = MagicMock()
    transport = connection.return_value.__enter__.return_value

    def negotiate(*, context):
        assert context.check_hostname
        assert context.verify_mode == ssl.CERT_REQUIRED
        if not trusted_certificate:
            raise ssl.SSLCertVerificationError("untrusted QA certificate")

    transport.starttls.side_effect = negotiate
    monkeypatch.setattr(email, "get_settings", lambda: settings)
    monkeypatch.setattr(email.smtplib, "SMTP", connection)

    assert email.send_email("operator@example.test", "QA message", "QA body") is trusted_certificate
    if trusted_certificate:
        assert [call[0] for call in transport.method_calls] == ["starttls", "login", "send_message"]
    else:
        transport.login.assert_not_called()
        transport.send_message.assert_not_called()
