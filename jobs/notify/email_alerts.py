"""Email digest of new alert matches (and the weekly digest when it is written).

Sends one plain-text email through the user's own SMTP account. Needs, in ``.env``: ALERT_EMAIL_TO plus either RESEND_API_KEY (easiest) or SMTP: SMTP_HOST, SMTP_PORT (465 = SSL, default), SMTP_USER, SMTP_PASSWORD
(for Gmail use an "app password"). Without them nothing is sent. Each document is
emailed once: ids already sent are remembered in ``storage/email_sent.json``.
"""

from __future__ import annotations

import json
import smtplib
import ssl
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from pathlib import Path

import httpx
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.services import radar_queries as queries
from intelligence.alerts.matcher import document_authors, load_alerts

LOOKBACK_DAYS = 3
MAX_PER_ALERT = 15
KEEP_IDS = 5000


def is_configured() -> bool:
    if not settings.alert_email_to:
        return False
    smtp = settings.smtp_host and settings.smtp_user and settings.smtp_password
    return bool(settings.resend_api_key or smtp)


def _state_path() -> Path:
    return Path(settings.storage_dir) / "email_sent.json"


def _load_sent() -> list[str]:
    try:
        return list(json.loads(_state_path().read_text()))
    except (OSError, ValueError):
        return []


def _save_sent(ids: list[str]) -> None:
    _state_path().write_text(json.dumps(ids[-KEEP_IDS:]))


def collect(session: Session, sent: set[str]) -> dict[str, list]:
    """New matches per alert, skipping documents already emailed."""
    items = queries.documents_since(
        session, datetime.now(UTC) - timedelta(days=LOOKBACK_DAYS)
    )
    found: dict[str, list] = {}
    for alert in load_alerts():
        hits = [
            item
            for item in items
            if str(item.document.id) not in sent
            and alert.matches(
                item.document.title,
                item.document.abstract,
                document_authors(item.document.raw_metadata),
            )
        ]
        if hits:
            found[alert.name] = hits[:MAX_PER_ALERT]
    return found


def build_message(found: dict[str, list], weekly: str | None = None) -> EmailMessage:
    lines: list[str] = []
    total = 0
    for name, hits in found.items():
        lines.append(f"## {name} ({len(hits)})")
        for item in hits:
            doc = item.document
            lines.append(f"- {doc.title}")
            if doc.canonical_url:
                lines.append(f"  {doc.canonical_url}")
        lines.append("")
        total += len(hits)
    if weekly:
        lines += ["## Resumen semanal", weekly, ""]
    message = EmailMessage()
    parts = []
    if total:
        parts.append(f"{total} novedades en tus alertas")
    if weekly:
        parts.append("resumen semanal")
    message["Subject"] = "AI & Data Radar: " + " + ".join(parts)
    message["From"] = (
        settings.alert_email_from if settings.resend_api_key else settings.smtp_user
    )
    message["To"] = settings.alert_email_to
    message.set_content("\n".join(lines))
    return message


def send_resend(message: EmailMessage) -> None:
    response = httpx.post(
        "https://api.resend.com/emails",
        headers={"Authorization": f"Bearer {settings.resend_api_key}"},
        json={
            "from": message["From"],
            "to": [message["To"]],
            "subject": message["Subject"],
            "text": message.get_content(),
        },
        timeout=30,
    )
    if response.status_code >= 400:
        raise RuntimeError(f"Resend rejected the email ({response.status_code})")


def send(message: EmailMessage) -> None:
    if settings.resend_api_key:
        send_resend(message)
        return
    context = ssl.create_default_context()
    port = settings.smtp_port
    if port == 465:
        with smtplib.SMTP_SSL(
            settings.smtp_host, port, context=context, timeout=30
        ) as smtp:
            smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(message)
    else:
        with smtplib.SMTP(settings.smtp_host, port, timeout=30) as smtp:
            smtp.starttls(context=context)
            smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(message)


def send_weekly(markdown: str) -> None:
    message = build_message({}, weekly=markdown)
    send(message)


def run(session: Session, weekly: str | None = None) -> str:
    if not is_configured():
        return "skipped: email not configured"
    sent = _load_sent()
    found = collect(session, set(sent))
    if not found and not weekly:
        return "nothing new"
    send(build_message(found, weekly))
    _save_sent(sent + [str(i.document.id) for hits in found.values() for i in hits])
    return f"emailed {sum(len(h) for h in found.values())} matches"
