"""Client for the central Gurgenbaba Mail Hub.

The game never stores marketing consent locally. Consent state lives in the
Mail Hub and is queried on demand. All calls are fail-closed: a hub outage
must never break registration, login or gameplay.
"""

from __future__ import annotations

import hmac
import json
import logging
import os
import urllib.error
import urllib.request
from typing import Any, Dict, Iterable, Tuple

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT_SEC = 3.0


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def configured() -> bool:
    return bool(_env("MAIL_HUB_URL") and _env("MAIL_HUB_API_KEY"))


def callback_key_valid(supplied: str) -> bool:
    expected = _env("MAIL_HUB_API_KEY")
    candidate = str(supplied or "").strip()
    return bool(expected and candidate and hmac.compare_digest(candidate, expected))


def _identity(user_id: int) -> str:
    universe = _env("GC_UNIVERSE_KEY", "uni1") or "uni1"
    return f"{universe}:{int(user_id)}"


def _post(path: str, payload: Dict[str, Any], *, timeout: float = DEFAULT_TIMEOUT_SEC) -> Tuple[bool, Dict[str, Any]]:
    base = _env("MAIL_HUB_URL").rstrip("/")
    key = _env("MAIL_HUB_API_KEY")
    if not base or not key:
        return False, {"ok": False, "error": "mail_hub_unavailable"}

    req = urllib.request.Request(
        f"{base}{path}",
        data=json.dumps(payload, separators=(",", ":")).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "Genesis-Colonies-MailHub/1",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(128 * 1024)
            data = json.loads(raw.decode("utf-8")) if raw else {}
            return bool(data.get("ok")), data
    except urllib.error.HTTPError as exc:
        try:
            raw = exc.read(32 * 1024)
            data = json.loads(raw.decode("utf-8")) if raw else {}
        except Exception:
            data = {}
        logger.warning("mail hub HTTP %s path=%s", exc.code, path)
        return False, {"ok": False, "error": data.get("detail") or f"http_{exc.code}"}
    except Exception as exc:
        logger.warning("mail hub unavailable path=%s error=%s", path, exc)
        return False, {"ok": False, "error": "mail_hub_unavailable"}


def ask_state(user: Dict[str, Any]) -> str:
    """What the V2 hint needs to know without asking the hub: '' means no hint at all."""
    if not configured():
        return ""
    if not str(user.get("email") or "").strip():
        return "no_email"
    return "ask" if int(user.get("email_verified") or 0) else "email_unverified"


def status(user_id: int) -> Dict[str, Any]:
    if not configured():
        return {"ok": False, "status": "unavailable", "configured": False}
    ok, data = _post(
        "/api/v1/consents/status",
        {
            "project": "genesis",
            "external_user_id": _identity(user_id),
            "scope": "genesis_updates",
        },
    )
    return {
        "ok": ok,
        "status": str(data.get("status") or ("none" if ok else "unavailable")),
        "configured": True,
    }


def request_updates(
    user_id: int,
    email: str,
    *,
    locale: str = "de",
    email_verified: bool = False,
    source: str = "game",
) -> Tuple[bool, Dict[str, Any]]:
    return _post(
        "/api/v1/consents/request",
        {
            "project": "genesis",
            "external_user_id": _identity(user_id),
            "email": str(email or "").strip(),
            "locale": str(locale or "de")[:12],
            "email_verified": bool(email_verified),
            "scope": "genesis_updates",
            "source": str(source or "game")[:64],
        },
    )


def revoke_updates(user_id: int) -> Tuple[bool, Dict[str, Any]]:
    return _post(
        "/api/v1/consents/revoke",
        {
            "project": "genesis",
            "external_user_id": _identity(user_id),
            "scope": "genesis_updates",
        },
    )


CONTACT_BATCH = 250


def import_contacts(rows: Iterable[Tuple[int, str, str, bool]]) -> Dict[str, Any]:
    """Accounts as contacts: (user id, email, locale, verified). No mail is sent and no consent is created;
    update mails still need the player's own opt-in."""
    everyone = [
        {"external_user_id": _identity(uid), "email": email, "locale": locale[:12], "email_verified": verified}
        for uid, email, locale, verified in rows
    ]
    total = {"created": 0, "known": 0, "invalid": 0}
    for start in range(0, len(everyone), CONTACT_BATCH):
        ok, data = _post(
            "/api/v1/contacts/import",
            {"project": "genesis", "contacts": everyone[start:start + CONTACT_BATCH]},
            timeout=20.0,
        )
        if not ok:
            return {"ok": False, "error": str(data.get("error") or "mail_hub_unavailable"), **total}
        for key in total:
            total[key] += int(data.get(key) or 0)
    return {"ok": True, **total}


def forget_contact(user_id: int) -> None:
    """A deleted account leaves the hub as well."""
    if configured():
        _post("/api/v1/contacts/forget", {"project": "genesis", "external_user_id": _identity(user_id)})


_SUPPORT_CATEGORY_MAP = {
    "general": "support",
    "bug": "bug",
    "account": "account",
    "balance": "feature",
    "billing": "billing",
    "report": "other",
}


def _ticket_identity(ticket_id: int) -> str:
    universe = _env("GC_UNIVERSE_KEY", "uni1") or "uni1"
    return f"{universe}:{int(ticket_id)}"


def _office_ticket_category(category: str) -> str:
    return _SUPPORT_CATEGORY_MAP.get(str(category or "general").strip().lower(), "other")


def _support_reply_url() -> str:
    from .config import get_public_base_url

    base = get_public_base_url().rstrip("/")
    return f"{base}/api/office/support/reply" if base.startswith("https://") else ""


def sync_support_ticket(
    ticket_id: int,
    *,
    subject: str,
    message: str,
    category: str = "general",
    priority: str = "normal",
    player_name: str = "",
    player_email: str = "",
    player_id: int | None = None,
) -> Tuple[bool, Dict[str, Any]]:
    """Mirror a Genesis support ticket into Gurgenbaba Office.

    The local Genesis support DB remains authoritative for gameplay. This call is
    deliberately best-effort: callers must not fail a player action when Office
    is unavailable.
    """
    requester_external_id = _identity(player_id) if player_id is not None else ""
    return _post(
        "/api/v1/tickets/intake",
        {
            "project": "genesis",
            "external_ticket_id": _ticket_identity(ticket_id),
            "category": _office_ticket_category(category),
            "subject": str(subject or "")[:200],
            "body": str(message or "")[:10000],
            "requester_name": str(player_name or "")[:160],
            "requester_email": str(player_email or "").strip() or None,
            "requester_external_id": requester_external_id,
            "reply_url": _support_reply_url() if requester_external_id else "",
            "priority": str(priority or "normal"),
        },
    )


def sync_support_message(
    ticket_id: int,
    *,
    message: str,
    author: str = "",
    player_email: str = "",
    direction: str = "inbound",
) -> Tuple[bool, Dict[str, Any]]:
    if direction not in {"inbound", "outbound", "internal"}:
        direction = "internal"
    return _post(
        "/api/v1/tickets/message",
        {
            "project": "genesis",
            "external_ticket_id": _ticket_identity(ticket_id),
            "body": str(message or "")[:10000],
            "author": str(author or "")[:160],
            "requester_email": str(player_email or "").strip() or None,
            "direction": direction,
        },
    )


def sync_support_status(
    ticket_id: int,
    *,
    status: str,
    priority: str | None = None,
) -> Tuple[bool, Dict[str, Any]]:
    office_status = str(status or "open").strip().lower()
    if office_status not in {"open", "in_progress", "waiting", "closed"}:
        office_status = "open"
    payload: Dict[str, Any] = {
        "project": "genesis",
        "external_ticket_id": _ticket_identity(ticket_id),
        "status": office_status,
    }
    if priority in {"low", "normal", "high", "urgent"}:
        payload["priority"] = priority
    return _post("/api/v1/tickets/status-sync", payload)


def send_transactional_mail(
    to_email: str,
    subject: str,
    text_body: str,
    *,
    html_body: str | None = None,
    kind: str = "account_security",
) -> Tuple[bool, Dict[str, Any]]:
    """Send a non-marketing account/security email through ABBES Mail Hub."""
    if kind not in {"password_reset", "email_verification", "account_security"}:
        kind = "account_security"
    return _post(
        "/api/v1/transactional/send",
        {
            "project": "genesis",
            "kind": kind,
            "to_email": str(to_email or "").strip(),
            "subject": str(subject or "")[:200],
            "text_body": str(text_body or ""),
            "html_body": str(html_body or ""),
        },
    )
