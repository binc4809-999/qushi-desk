# -*- coding: utf-8 -*-
"""SMTP alerts. Credentials come from environment variables only.

Never log passwords or authorization codes.
"""
from __future__ import annotations

import os
import smtplib
import ssl
from email.message import EmailMessage
from typing import Callable, Optional

from interval_nest.config import SMTP_HOST_DEFAULT, SMTP_PORT_DEFAULT


class EmailConfigError(RuntimeError):
    pass


def _env(name: str) -> str:
    return (os.environ.get(name) or "").strip()


def load_mail_settings() -> dict:
    user = _env("ALERT_SMTP_USER")
    password = _env("ALERT_SMTP_PASSWORD")
    to_addr = _env("ALERT_EMAIL_TO")
    backup_user = _env("ALERT_SMTP_USER_BACKUP")
    backup_password = _env("ALERT_SMTP_PASSWORD_BACKUP")
    host = _env("ALERT_SMTP_HOST") or SMTP_HOST_DEFAULT
    port_s = _env("ALERT_SMTP_PORT")
    port = int(port_s) if port_s else SMTP_PORT_DEFAULT
    missing = [n for n, v in (
        ("ALERT_SMTP_USER", user),
        ("ALERT_SMTP_PASSWORD", password),
        ("ALERT_EMAIL_TO", to_addr),
    ) if not v]
    return {
        "user": user,
        "password": password,
        "to": to_addr,
        "backup_user": backup_user,
        "backup_password": backup_password,
        "host": host,
        "port": port,
        "missing": missing,
    }


def credentials_ready() -> bool:
    s = load_mail_settings()
    return not s["missing"]


def _send_one(host: str, port: int, user: str, password: str, to_addr: str, subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["From"] = user
    msg["To"] = to_addr
    msg["Subject"] = subject
    msg.set_content(body)
    context = ssl.create_default_context()
    with smtplib.SMTP_SSL(host, port, context=context, timeout=30) as smtp:
        smtp.login(user, password)
        smtp.send_message(msg)


def send_alert_email(
    subject: str,
    body: str,
    *,
    sender: Optional[Callable] = None,
) -> dict:
    """Send using primary creds, then backup. Does not return secret values."""
    settings = load_mail_settings()
    if settings["missing"]:
        return {"ok": False, "reason": "missing_env", "missing": list(settings["missing"])}
    send = sender or _send_one
    errors = []
    try:
        send(
            settings["host"],
            settings["port"],
            settings["user"],
            settings["password"],
            settings["to"],
            subject,
            body,
        )
        return {"ok": True, "via": "primary"}
    except Exception as exc:  # noqa: BLE001 — surface type only
        errors.append(type(exc).__name__)
    if settings["backup_user"] and settings["backup_password"]:
        try:
            send(
                settings["host"],
                settings["port"],
                settings["backup_user"],
                settings["backup_password"],
                settings["to"],
                subject,
                body,
            )
            return {"ok": True, "via": "backup"}
        except Exception as exc:  # noqa: BLE001
            errors.append(type(exc).__name__)
    return {"ok": False, "reason": "smtp_failed", "errors": errors}


def format_alert_body(ev: dict) -> str:
    lines = [
        "Interval-nest alert (hint only, not an order).",
        f"symbol: {ev.get('symbol')}",
        f"kind: {ev.get('kind')}",
        f"nest_stage: {ev.get('nest_stage')}",
        f"price: {ev.get('price')}",
        f"pivot_id: {(ev.get('pivot') or {}).get('id')}",
        f"reason: {ev.get('reason')}",
        f"signal_id: {ev.get('signal_id')}",
        f"ts: {ev.get('ts')}",
        "This message is not a trading instruction.",
    ]
    return "\n".join(lines)
