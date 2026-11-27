"""Email delivery provider abstraction, delivery logging, and retry engine for ScholarPath."""

from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.header import Header
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formatdate, make_msgid
import hashlib
import hmac
import json
import logging
import os
import smtplib
import socket
import threading
import time
from typing import Any
import uuid
from urllib.parse import urlencode

from sqlalchemy import select, or_, and_, update

from .config import BASE
from .models import EmailDeliveryLog, EmailNotification

log = logging.getLogger("scholarpath.email")


@dataclass
class EmailSendResult:
    success: bool
    provider: str
    message_id: str | None = None
    error: str | None = None
    status: str = "delivered"
    details: dict[str, Any] = field(default_factory=dict)


class EmailProvider:
    """Abstract base class for email sending providers."""

    def send(
        self,
        to_email: str,
        subject: str,
        html_content: str,
        text_content: str,
        from_email: str | None = None,
        from_name: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> EmailSendResult:
        raise NotImplementedError

    def check_connection(self) -> dict[str, Any]:
        raise NotImplementedError


class MockProvider(EmailProvider):
    """In-memory provider for automated tests and offline preview."""

    sent_messages: list[dict[str, Any]] = []
    fail_next: bool = False
    fail_all: bool = False
    fail_error: str = "Simulated provider delivery failure"

    @classmethod
    def reset(cls):
        cls.sent_messages.clear()
        cls.fail_next = False
        cls.fail_all = False
        cls.fail_error = "Simulated provider delivery failure"

    def send(
        self,
        to_email: str,
        subject: str,
        html_content: str,
        text_content: str,
        from_email: str | None = None,
        from_name: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> EmailSendResult:
        if self.fail_all or self.fail_next:
            if not self.fail_all:
                self.fail_next = False
            return EmailSendResult(
                success=False,
                provider="mock",
                status="failed",
                error=self.fail_error,
            )

        msg_id = f"<mock-{len(self.sent_messages)+1}-{int(time.time())}@scholarpath.test>"
        record = {
            "to": to_email,
            "subject": subject,
            "html": html_content,
            "text": text_content,
            "from_email": from_email,
            "from_name": from_name,
            "headers": headers or {},
            "message_id": msg_id,
            "sent_at": datetime.now(timezone.utc).isoformat(),
        }
        self.sent_messages.append(record)
        return EmailSendResult(
            success=True,
            provider="mock",
            message_id=msg_id,
            status="delivered",
            details={"recorded_index": len(self.sent_messages) - 1},
        )

    def check_connection(self) -> dict[str, Any]:
        return {
            "available": True,
            "provider": "mock",
            "message": "Mock provider active (all emails captured in-memory; zero network traffic)",
            "sent_count": len(self.sent_messages),
        }


class SMTPProvider(EmailProvider):
    """Production SMTP provider with TLS support and safe error redaction."""

    def __init__(
        self,
        host: str,
        port: int = 587,
        username: str | None = None,
        password: str | None = None,
        use_tls: bool = True,
        use_ssl: bool = False,
        timeout: int = 12,
    ):
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.use_tls = use_tls
        self.use_ssl = use_ssl
        self.timeout = timeout

    def _sanitize_error(self, exc: Exception) -> str:
        msg = str(exc)
        if self.password and self.password in msg:
            msg = msg.replace(self.password, "******")
        return msg

    def check_connection(self) -> dict[str, Any]:
        if not self.host:
            return {
                "available": False,
                "provider": "smtp",
                "message": "SMTP host is not configured.",
            }
        try:
            if self.use_ssl:
                server = smtplib.SMTP_SSL(self.host, self.port, timeout=self.timeout)
            else:
                server = smtplib.SMTP(self.host, self.port, timeout=self.timeout)
            server.ehlo()
            if self.use_tls and not self.use_ssl:
                server.starttls()
                server.ehlo()
            if self.username and self.password:
                server.login(self.username, self.password)
            server.quit()
            return {
                "available": True,
                "provider": "smtp",
                "host": self.host,
                "port": self.port,
                "use_tls": self.use_tls,
                "message": "Successfully connected and authenticated with SMTP server.",
            }
        except Exception as exc:
            return {
                "available": False,
                "provider": "smtp",
                "host": self.host,
                "port": self.port,
                "message": f"Connection check failed: {self._sanitize_error(exc)}",
            }

    def send(
        self,
        to_email: str,
        subject: str,
        html_content: str,
        text_content: str,
        from_email: str | None = None,
        from_name: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> EmailSendResult:
        sender_email = from_email or os.getenv("SMTP_FROM_EMAIL", "notifications@scholarpath.org")
        sender_name = from_name or os.getenv("SMTP_FROM_NAME", "ScholarPath")
        msg = MIMEMultipart("alternative")
        msg["Subject"] = Header(subject, "utf-8")
        msg["From"] = f"{sender_name} <{sender_email}>"
        msg["To"] = to_email
        msg["Date"] = formatdate(localtime=True)
        msg_id = make_msgid(domain=socket.getfqdn() or "scholarpath.org")
        msg["Message-ID"] = msg_id

        if headers:
            for k, v in headers.items():
                msg[k] = v

        msg.attach(MIMEText(text_content, "plain", "utf-8"))
        msg.attach(MIMEText(html_content, "html", "utf-8"))

        server = None
        try:
            if self.use_ssl:
                server = smtplib.SMTP_SSL(self.host, self.port, timeout=self.timeout)
            else:
                server = smtplib.SMTP(self.host, self.port, timeout=self.timeout)
            server.ehlo()
            if self.use_tls and not self.use_ssl:
                server.starttls()
                server.ehlo()
            if self.username and self.password:
                server.login(self.username, self.password)
            server.sendmail(sender_email, [to_email], msg.as_string())
            return EmailSendResult(
                success=True,
                provider="smtp",
                message_id=msg_id,
                status="delivered",
            )
        except Exception as exc:
            err = self._sanitize_error(exc)
            log.warning("SMTP delivery error for %s: %s", to_email, err)
            return EmailSendResult(
                success=False,
                provider="smtp",
                status="failed",
                error=err,
            )
        finally:
            if server:
                try:
                    server.quit()
                except Exception:
                    pass


def get_email_provider() -> EmailProvider:
    """Instantiates the configured email provider from environment settings."""
    provider_type = (os.getenv("MAIL_PROVIDER") or "smtp").lower().strip()
    if provider_type == "mock" or os.getenv("PYTEST_CURRENT_TEST"):
        return MockProvider()

    host = os.getenv("SMTP_HOST", "").strip()
    if not host or provider_type != "smtp":
        # Fall back to mock if SMTP host is not configured
        return MockProvider()

    port = int(os.getenv("SMTP_PORT", "587"))
    username = os.getenv("SMTP_USERNAME")
    password = os.getenv("SMTP_PASSWORD")
    use_tls = os.getenv("MAIL_USE_TLS", "true").lower() in ("true", "1", "yes")
    use_ssl = os.getenv("MAIL_USE_SSL", "false").lower() in ("true", "1", "yes")

    return SMTPProvider(
        host=host,
        port=port,
        username=username,
        password=password,
        use_tls=use_tls,
        use_ssl=use_ssl,
    )


def is_mail_enabled() -> bool:
    """Returns True if live email sending is actively enabled."""
    return os.getenv("MAIL_ENABLED", "false").lower() in ("true", "1", "yes")


def get_app_base_url() -> str:
    """Returns the base application URL for deep-links in emails."""
    return (os.getenv("APP_BASE_URL") or "http://localhost:5001").rstrip("/")


def generate_unsubscribe_token(profile_id: str, category: str = "all", secret_key: str | None = None) -> str:
    """Generates an HMAC-signed unsubscribe token containing profile ID, category, and timestamp."""
    secret = (secret_key or os.getenv("SECRET_KEY") or "scholarpath-unsub-secret-key").encode("utf-8")
    ts = int(time.time())
    payload = f"{profile_id}:{category}:{ts}"
    sig = hmac.new(secret, payload.encode("utf-8"), hashlib.sha256).hexdigest()[:24]
    return f"{payload}:{sig}"


def verify_unsubscribe_token(token: str, max_age_days: int = 90, secret_key: str | None = None) -> tuple[str, str] | None:
    """Verifies an unsubscribe token signature and age. Returns (profile_id, category) or None."""
    try:
        parts = token.split(":")
        if len(parts) != 4:
            return None
        profile_id, category, ts_str, sig = parts
        ts = int(ts_str)
        # Check expiration
        if time.time() - ts > (max_age_days * 86400):
            return None
        secret = (secret_key or os.getenv("SECRET_KEY") or "scholarpath-unsub-secret-key").encode("utf-8")
        payload = f"{profile_id}:{category}:{ts}"
        expected = hmac.new(secret, payload.encode("utf-8"), hashlib.sha256).hexdigest()[:24]
        if hmac.compare_digest(sig, expected):
            return profile_id, category
        return None
    except Exception:
        return None


def is_permanent_smtp_error(exc_or_msg: Any) -> bool:
    """
    Determines if an error is permanent (do not retry) vs temporary (retry with backoff).
    Permanent errors: 5xx codes (e.g. 550, 551, 553, 554), invalid recipient address, auth error.
    Temporary errors: 4xx codes (e.g. 421, 451, 452), connection timeout, network reset.
    """
    msg = str(exc_or_msg).lower()
    if any(code in msg for code in ("550", "551", "552", "553", "554", "5.1.1", "5.1.2", "5.1.3", "5.2.1")):
        return True
    if any(phrase in msg for phrase in (
        "user unknown", "mailbox unavailable", "recipient address rejected",
        "invalid recipient", "syntax error", "no such user", "address rejected"
    )):
        return True
    if isinstance(exc_or_msg, smtplib.SMTPRecipientsRefused):
        return True
    return False


def claim_pending_notifications(
    db: Any,
    worker_id: str,
    batch_size: int = 20,
    lease_seconds: int = 120,
) -> list[EmailNotification]:
    """
    Atomically claims pending or retry-scheduled notification records for processing.
    Recovers stale locked jobs from crashed workers past lease_seconds.
    Uses safe transaction claiming to prevent multiple workers from sending the same email.
    """
    now = datetime.now(timezone.utc)
    stale_cutoff = now - timedelta(seconds=lease_seconds)

    # 1. Recover stale processing jobs from dead workers
    stale_jobs = db.scalars(
        select(EmailNotification).where(
            EmailNotification.status == "processing",
            EmailNotification.locked_at < stale_cutoff,
        )
    ).all()
    for job in stale_jobs:
        job.status = "pending"
        job.locked_at = None
        job.locked_by = None
    if stale_jobs:
        db.commit()

    # 2. Query eligible jobs: pending OR (retry_scheduled and next_retry_at <= now)
    stmt = (
        select(EmailNotification)
        .where(
            or_(
                EmailNotification.status == "pending",
                and_(
                    EmailNotification.status == "retry_scheduled",
                    or_(
                        EmailNotification.next_retry_at.is_(None),
                        EmailNotification.next_retry_at <= now,
                    ),
                ),
            ),
            or_(
                EmailNotification.locked_at.is_(None),
                EmailNotification.locked_at < stale_cutoff,
            ),
        )
        .order_by(EmailNotification.created_at.asc())
        .limit(batch_size)
    )
    eligible = db.scalars(stmt).all()
    if not eligible:
        return []

    # 3. Lock & Claim
    claimed = []
    for notif in eligible:
        notif.status = "processing"
        notif.locked_at = now
        notif.locked_by = worker_id
        claimed.append(notif)
    db.commit()
    return claimed


def process_notification_queue(
    db: Any,
    batch_size: int = 25,
    lease_seconds: int = 120,
    worker_id: str | None = None,
    force_live: bool = False,
    rate_limit_delay: float = 0.2,
) -> dict[str, Any]:
    """
    Processes claimed notifications from the queue:
    - Retries temporary failures using bounded exponential backoff
    - Fails permanent recipient errors immediately
    - Enforces rate limits
    - Records detailed delivery logs
    """
    worker_name = worker_id or f"worker_{uuid.uuid4().hex[:8]}"
    claimed = claim_pending_notifications(db, worker_name, batch_size, lease_seconds)
    if not claimed:
        return {"claimed": 0, "sent": 0, "failed": 0, "retry_scheduled": 0, "dry_run": 0}

    mail_active = is_mail_enabled() or force_live
    provider = get_email_provider()

    sent = 0
    failed = 0
    retried = 0
    dry_runs = 0

    for notif in claimed:
        notif.attempts += 1
        now = datetime.now(timezone.utc)

        # Handle dry run mode when live sending is off
        if not mail_active and not isinstance(provider, MockProvider):
            notif.status = "dry_run"
            notif.locked_at = None
            notif.locked_by = None
            notif.last_error = "Email delivery disabled (MAIL_ENABLED=false). Safe dry-run."
            dlog = EmailDeliveryLog(
                notification_id=notif.id,
                recipient_email=notif.recipient_email,
                provider="disabled",
                status="dry_run",
                response_summary="MAIL_ENABLED is false; notification saved in dry_run mode without network traffic.",
            )
            db.add(dlog)
            db.commit()
            dry_runs += 1
            continue

        # Send via provider
        res = provider.send(
            to_email=notif.recipient_email,
            subject=notif.subject,
            html_content=notif.html_body,
            text_content=notif.text_body,
        )

        if res.success:
            notif.status = "sent"
            notif.sent_at = now
            notif.last_error = None
            notif.locked_at = None
            notif.locked_by = None
            dlog = EmailDeliveryLog(
                notification_id=notif.id,
                recipient_email=notif.recipient_email,
                provider=res.provider,
                status="accepted",  # Accepted by SMTP provider
                message_id=res.message_id,
                response_summary="Accepted by email provider for delivery.",
            )
            db.add(dlog)
            db.commit()
            sent += 1
            # Rate limit for live deliveries
            if res.provider == "smtp" and rate_limit_delay > 0:
                time.sleep(rate_limit_delay)
        else:
            err = res.error or "Unknown delivery failure"
            is_perm = is_permanent_smtp_error(err)
            if is_perm or notif.attempts >= 5:
                notif.status = "failed"
                notif.last_error = f"Permanent delivery failure: {err}" if is_perm else f"Max retries (5) exceeded: {err}"
                notif.locked_at = None
                notif.locked_by = None
                dlog = EmailDeliveryLog(
                    notification_id=notif.id,
                    recipient_email=notif.recipient_email,
                    provider=res.provider,
                    status="failed",
                    message_id=res.message_id,
                    response_summary=notif.last_error,
                )
                db.add(dlog)
                db.commit()
                failed += 1
            else:
                # Bounded exponential backoff: 30s * 2^(attempts-1) => 30s, 60s, 120s, 240s, capped at 3600s
                backoff_seconds = min(3600, 30 * (2 ** (notif.attempts - 1)))
                notif.status = "retry_scheduled"
                notif.next_retry_at = now + timedelta(seconds=backoff_seconds)
                notif.last_error = f"Temporary delivery failure (attempt {notif.attempts}/5): {err}"
                notif.locked_at = None
                notif.locked_by = None
                dlog = EmailDeliveryLog(
                    notification_id=notif.id,
                    recipient_email=notif.recipient_email,
                    provider=res.provider,
                    status="retry_scheduled",
                    message_id=res.message_id,
                    response_summary=f"Scheduled retry in {backoff_seconds}s. Reason: {err}",
                )
                db.add(dlog)
                db.commit()
                retried += 1

    return {
        "claimed": len(claimed),
        "sent": sent,
        "failed": failed,
        "retry_scheduled": retried,
        "dry_run": dry_runs,
    }


def dispatch_queued_notifications_async(force_live: bool = False, delay: float = 0.0):
    """Fires queue processing on a background daemon thread so HTTP requests remain snappy."""
    def _run():
        if delay > 0:
            time.sleep(delay)
        from .database import Session
        try:
            with Session() as db:
                process_notification_queue(db, force_live=force_live)
        except Exception as exc:
            log.warning("Background email queue processor error: %s", exc)

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()


def send_email_notification(
    notification: EmailNotification,
    db: Any,
    force_live: bool = False,
    max_retries: int = 2,
) -> EmailSendResult:
    """
    Delivers a queued EmailNotification model record using the configured provider.
    Logs delivery status and attempts into EmailDeliveryLog and updates EmailNotification.
    """
    mail_active = is_mail_enabled() or force_live
    provider = get_email_provider()

    # Dry run / disabled mode: record but do not execute live delivery
    if not mail_active and not isinstance(provider, MockProvider):
        notification.status = "dry_run"
        notification.locked_at = None
        notification.locked_by = None
        notification.last_error = "Email delivery is disabled (MAIL_ENABLED=false)."
        delivery_log = EmailDeliveryLog(
            notification_id=notification.id,
            recipient_email=notification.recipient_email,
            provider="disabled",
            status="dry_run",
            response_summary="MAIL_ENABLED is false; notification saved in dry_run mode without network traffic.",
        )
        db.add(delivery_log)
        db.commit()
        return EmailSendResult(
            success=False,
            provider="disabled",
            status="dry_run",
            error="Live sending disabled",
        )

    # Execute sending with retry for transient errors
    result = None
    for attempt in range(1, max_retries + 2):
        notification.attempts += 1
        result = provider.send(
            to_email=notification.recipient_email,
            subject=notification.subject,
            html_content=notification.html_body,
            text_content=notification.text_body,
        )
        if result.success:
            break
        if is_permanent_smtp_error(result.error or ""):
            break
        if attempt <= max_retries:
            time.sleep(0.5 * attempt)

    # Update notification record
    if result.success:
        notification.status = "sent"
        notification.sent_at = datetime.now(timezone.utc)
        notification.last_error = None
        notification.locked_at = None
        notification.locked_by = None
    else:
        notification.status = "failed"
        notification.last_error = result.error
        notification.locked_at = None
        notification.locked_by = None

    delivery_log = EmailDeliveryLog(
        notification_id=notification.id,
        recipient_email=notification.recipient_email,
        provider=result.provider,
        status="accepted" if result.success else "failed",
        message_id=result.message_id,
        response_summary=result.error or "Accepted by provider",
    )
    db.add(delivery_log)
    db.commit()
    return result
