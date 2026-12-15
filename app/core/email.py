"""Email delivery (ADR-0011, FR-AUTH-11, D6 §9). Callers never log a message, its body, or
its address (SEC-AUTH-07, NFR-OBS-02)."""

import smtplib
from dataclasses import dataclass, field
from email.message import EmailMessage
from typing import Protocol

from fastapi import Request

from app.core.config import Settings


class EmailSender(Protocol):
    def send(self, to: str, subject: str, body: str) -> None: ...


@dataclass
class InMemoryEmailSender:
    """For tests and local runs; refused in production by Settings."""

    sent: list[EmailMessage] = field(default_factory=list)

    def send(self, to: str, subject: str, body: str) -> None:
        self.sent.append(_message("test@localhost", to, subject, body))


@dataclass(frozen=True)
class SmtpEmailSender:
    host: str
    port: int
    sender: str
    starttls: bool
    username: str | None
    password: str | None

    def send(self, to: str, subject: str, body: str) -> None:
        with smtplib.SMTP(self.host, self.port, timeout=10) as smtp:
            if self.starttls:
                smtp.starttls()
            if self.username and self.password:
                smtp.login(self.username, self.password)
            smtp.send_message(_message(self.sender, to, subject, body))


def _message(sender: str, to: str, subject: str, body: str) -> EmailMessage:
    message = EmailMessage()
    message["From"] = sender
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    return message


def build_email_sender(settings: Settings) -> EmailSender:
    if settings.email_backend == "memory":
        return InMemoryEmailSender()
    assert settings.smtp_host is not None  # noqa: S101  (Settings requires it for smtp)
    return SmtpEmailSender(
        host=settings.smtp_host,
        port=settings.smtp_port,
        sender=settings.email_from,
        starttls=settings.smtp_starttls,
        username=settings.smtp_username,
        password=settings.smtp_password.get_secret_value() if settings.smtp_password else None,
    )


def get_email_sender(request: Request) -> EmailSender:
    sender: EmailSender = request.app.state.email_sender
    return sender
