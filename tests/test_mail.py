"""실제 SMTP 서버 없이 확인하는 메일 발송(send_mail) 테스트."""

import logging
import smtplib
from unittest.mock import MagicMock

import pytest

from app.core.config import settings
from app.domains.auth import clients
from app.domains.auth.clients import MailSendError, mask_email, send_mail

PASSWORD = "app-password-1234"


@pytest.fixture
def smtp(monkeypatch):
    """smtplib.SMTP를 mock으로 교체하고, with 블록 안에서 쓰는 객체를 반환."""
    smtp_class = MagicMock()
    monkeypatch.setattr(clients.smtplib, "SMTP", smtp_class)
    return smtp_class


@pytest.fixture
def mail_settings(monkeypatch):
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.gmail.com")
    monkeypatch.setattr(settings, "SMTP_PORT", 587)
    monkeypatch.setattr(settings, "SMTP_USER", "ctrlz.odumak@gmail.com")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", PASSWORD)
    monkeypatch.setattr(settings, "MAIL_FROM", "오두막 책방 <ctrlz.odumak@gmail.com>")


def _connection(smtp_class: MagicMock) -> MagicMock:
    return smtp_class.return_value.__enter__.return_value


async def test_send_mail_uses_starttls_login_and_send(smtp, mail_settings):
    await send_mail("reader@example.com", "[오두막 책방] 인증코드", "인증코드는 123456 입니다.")

    smtp.assert_called_once_with("smtp.gmail.com", 587, timeout=10)
    conn = _connection(smtp)
    conn.starttls.assert_called_once()
    conn.login.assert_called_once_with("ctrlz.odumak@gmail.com", PASSWORD)
    conn.send_message.assert_called_once()

    message = conn.send_message.call_args.args[0]
    assert message["To"] == "reader@example.com"
    assert message["From"] == "오두막 책방 <ctrlz.odumak@gmail.com>"
    assert message["Subject"] == "[오두막 책방] 인증코드"
    assert message.get_content_charset() == "utf-8"
    assert "인증코드는 123456 입니다." in message.get_content()


@pytest.mark.parametrize("missing", ["SMTP_USER", "SMTP_PASSWORD", "MAIL_FROM"])
async def test_send_mail_logs_only_without_settings(
    smtp, mail_settings, monkeypatch, caplog, missing
):
    monkeypatch.setattr(settings, missing, "")

    with caplog.at_level(logging.INFO, logger=clients.__name__):
        await send_mail("reader@example.com", "제목", "인증코드 123456")

    smtp.assert_not_called()
    assert "[메일 미발송]" in caplog.text
    assert "인증코드 123456" in caplog.text


@pytest.mark.parametrize(
    "error",
    [
        smtplib.SMTPAuthenticationError(535, b"Username and Password not accepted"),
        smtplib.SMTPRecipientsRefused({"reader@example.com": (550, b"no such user")}),
        smtplib.SMTPServerDisconnected("closed"),
    ],
)
async def test_send_mail_smtp_error_raises_mail_send_error(smtp, mail_settings, caplog, error):
    _connection(smtp).send_message.side_effect = error
    _connection(smtp).login.side_effect = (
        error if isinstance(error, smtplib.SMTPAuthenticationError) else None
    )

    with caplog.at_level(logging.WARNING, logger=clients.__name__):
        with pytest.raises(MailSendError):
            await send_mail("reader@example.com", "제목", "본문")

    assert "메일 발송 실패" in caplog.text
    assert PASSWORD not in caplog.text
    # 받는 사람 이메일은 가려서 기록
    assert "reader@example.com" not in caplog.text
    assert "re***@example.com" in caplog.text


async def test_send_mail_connection_error_raises_mail_send_error(smtp, mail_settings, caplog):
    smtp.side_effect = OSError("connection refused")

    with caplog.at_level(logging.WARNING, logger=clients.__name__):
        with pytest.raises(MailSendError):
            await send_mail("reader@example.com", "제목", "본문")

    assert PASSWORD not in caplog.text
    assert "reader@example.com" not in caplog.text


@pytest.mark.parametrize(
    ("email", "masked"),
    [
        ("juan1234@gmail.com", "ju***@gmail.com"),
        ("abc@gmail.com", "ab***@gmail.com"),
        ("ab@gmail.com", "a***@gmail.com"),
        ("a@gmail.com", "a***@gmail.com"),
        ("not-an-email", "***"),
        ("@gmail.com", "***"),
        ("", "***"),
    ],
)
def test_mask_email(email, masked):
    assert mask_email(email) == masked
