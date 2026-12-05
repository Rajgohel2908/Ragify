"""
backend/auth/mailer.py — Mailer interface with ConsoleMailer and SmtpMailer implementations.

ConsoleMailer outputs tokens to application logs for local dev and testing.
SmtpMailer sends real messages via SMTP and fails fast if credentials or connectivity fail.
"""

import abc
import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional

import config

logger = logging.getLogger("locus.mailer")


class Mailer(abc.ABC):
    @abc.abstractmethod
    def send_email(
        self,
        to_email: str,
        subject: str,
        text_body: str,
        html_body: Optional[str] = None,
    ) -> None:
        """Send an email to the recipient."""
        pass


class ConsoleMailer(Mailer):
    """Dev/Test mailer that logs outgoing emails and tokens directly to the console."""

    def send_email(
        self,
        to_email: str,
        subject: str,
        text_body: str,
        html_body: Optional[str] = None,
    ) -> None:
        logger.info(
            "\n" + "=" * 60 + "\n"
            f"[Ragify ConsoleMailer] TO: {to_email}\n"
            f"SUBJECT: {subject}\n"
            f"BODY:\n{text_body}\n"
            + "=" * 60
        )
        print(f"\n[Ragify ConsoleMailer] Outgoing email to {to_email} | Subject: {subject}\n{text_body}\n")


class SmtpMailer(Mailer):
    """Production mailer using standard SMTP with STARTTLS and strict validation."""

    def __init__(self):
        if not config.LOCUS_SMTP_HOST:
            raise ValueError("LOCUS_SMTP_HOST must be configured when LOCUS_MAILER_BACKEND=smtp")
        self.host = config.LOCUS_SMTP_HOST
        self.port = config.LOCUS_SMTP_PORT
        self.user = config.LOCUS_SMTP_USER
        self.password = config.LOCUS_SMTP_PASSWORD
        self.from_addr = config.LOCUS_SMTP_FROM

    def send_email(
        self,
        to_email: str,
        subject: str,
        text_body: str,
        html_body: Optional[str] = None,
    ) -> None:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = self.from_addr
        msg["To"] = to_email

        msg.attach(MIMEText(text_body, "plain", "utf-8"))
        if html_body:
            msg.attach(MIMEText(html_body, "html", "utf-8"))

        try:
            with smtplib.SMTP(self.host, self.port, timeout=10) as server:
                server.ehlo()
                if server.has_extn("STARTTLS"):
                    server.starttls()
                    server.ehlo()
                if self.user and self.password:
                    server.login(self.user, self.password)
                server.sendmail(self.from_addr, [to_email], msg.as_string())
        except Exception as e:
            logger.error(f"Failed to send email to {to_email} via SMTP ({self.host}:{self.port}): {e}")
            raise RuntimeError(f"SMTP mail delivery failed: {e}") from e


def get_mailer() -> Mailer:
    """Factory returning the configured Mailer instance."""
    backend_mode = (config.LOCUS_MAILER_BACKEND or "console").strip().lower()
    if backend_mode == "smtp":
        return SmtpMailer()
    return ConsoleMailer()
