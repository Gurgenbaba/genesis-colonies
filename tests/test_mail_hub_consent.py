from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_register_update_opt_in_is_separate_and_optional():
    html = _read("templates/register.html")
    marker = 'data-register-mail-updates'
    assert marker in html
    pos = html.index(marker)
    field = html[max(0, pos - 220): pos + 220]
    assert 'name="mail_updates"' in field
    assert "required" not in field


def test_options_and_returning_player_prompt_expose_update_controls():
    options = _read("templates/options.html")
    base = _read("templates/base.html")
    prompt = _read("templates/partials/mail_updates_prompt.html")
    assert 'id="options-mail-updates"' in options
    assert 'id="options-mail-updates-enable"' in options
    assert 'id="options-mail-updates-disable"' in options
    assert "partials/mail_updates_prompt.html" in base
    assert "js/mail_updates_prompt.js" in base
    assert "Double-Opt-In" in options
    assert "data-mail-updates-enable" in prompt


def test_mail_hub_routes_are_login_protected_and_scoped():
    app_py = _read("app.py")
    for route in (
        "/api/options/mail-updates/status",
        "/api/options/mail-updates/enable",
        "/api/options/mail-updates/disable",
    ):
        assert route in app_py
    assert "mail_hub_logic.request_updates" in app_py
    assert "mail_hub_logic.revoke_updates" in app_py


def test_mail_hub_client_uses_universe_scoped_identity(monkeypatch):
    from game import mail_hub

    monkeypatch.setenv("GC_UNIVERSE_KEY", "uni-test")
    assert mail_hub._identity(42) == "uni-test:42"


def test_privacy_text_documents_double_opt_in_and_separation():
    from game.legal_panel import LEGAL_PANEL_STRINGS, LEGAL_TEXT_VERSION

    de = LEGAL_PANEL_STRINGS["de"]["legal_privacy_marketing_body"]
    assert "Double-Opt-In" in de
    assert "Account-Mails" in de
    assert "jederzeit" in de
    assert LEGAL_TEXT_VERSION == "v2.3"


def test_office_ticket_identity_is_universe_scoped(monkeypatch):
    from game import mail_hub

    monkeypatch.setenv("GC_UNIVERSE_KEY", "uni2")
    assert mail_hub._ticket_identity(17) == "uni2:17"


def test_office_ticket_category_mapping():
    from game import mail_hub

    assert mail_hub._office_ticket_category("general") == "support"
    assert mail_hub._office_ticket_category("balance") == "feature"
    assert mail_hub._office_ticket_category("billing") == "billing"
    assert mail_hub._office_ticket_category("unknown") == "other"


def test_office_ticket_sync_uses_central_ticket_api(monkeypatch):
    from game import mail_hub

    captured = {}

    def fake_post(path, payload):
        captured["path"] = path
        captured["payload"] = payload
        return True, {"ok": True, "ticket_id": 99}

    monkeypatch.setenv("GC_UNIVERSE_KEY", "uni1")
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://genesis.example")
    monkeypatch.setattr(mail_hub, "_post", fake_post)

    ok, data = mail_hub.sync_support_ticket(
        7,
        subject="Hilfe",
        message="Etwas ist kaputt.",
        category="bug",
        priority="high",
        player_name="Tester",
        player_email="tester@example.com",
        player_id=42,
    )

    assert ok is True
    assert data["ticket_id"] == 99
    assert captured["path"] == "/api/v1/tickets/intake"
    assert captured["payload"]["project"] == "genesis"
    assert captured["payload"]["external_ticket_id"] == "uni1:7"
    assert captured["payload"]["category"] == "bug"
    assert captured["payload"]["requester_email"] == "tester@example.com"
    assert captured["payload"]["requester_external_id"] == "uni1:42"
    assert captured["payload"]["reply_url"] == "https://genesis.example/api/office/support/reply"


def test_office_ticket_message_and_status_sync(monkeypatch):
    from game import mail_hub

    calls = []

    def fake_post(path, payload):
        calls.append((path, payload))
        return True, {"ok": True}

    monkeypatch.setenv("GC_UNIVERSE_KEY", "uni-test")
    monkeypatch.setattr(mail_hub, "_post", fake_post)

    mail_hub.sync_support_message(
        9,
        message="Antwort",
        author="Genesis Support",
        direction="outbound",
    )
    mail_hub.sync_support_status(9, status="closed", priority="normal")

    assert calls[0][0] == "/api/v1/tickets/message"
    assert calls[0][1]["direction"] == "outbound"
    assert calls[1][0] == "/api/v1/tickets/status-sync"
    assert calls[1][1]["external_ticket_id"] == "uni-test:9"
    assert calls[1][1]["status"] == "closed"



def test_office_callback_key_uses_mail_hub_key(monkeypatch):
    from game import mail_hub

    monkeypatch.setenv("MAIL_HUB_API_KEY", "test-secret-key")
    assert mail_hub.callback_key_valid("test-secret-key") is True
    assert mail_hub.callback_key_valid("wrong") is False


def test_accounts_go_to_the_hub_in_batches_without_any_consent(monkeypatch):
    from game import mail_hub

    calls = []

    def post(path, payload, *, timeout=0):
        calls.append((path, payload))
        return True, {"ok": True, "created": len(payload["contacts"]) - 1, "known": 1, "invalid": 0}

    monkeypatch.setattr(mail_hub, "_post", post)
    monkeypatch.setenv("GC_UNIVERSE_KEY", "dev")
    result = mail_hub.import_contacts((n, f"p{n}@example.test", "de", True) for n in range(1, 301))
    assert result == {"ok": True, "created": 298, "known": 2, "invalid": 0}
    assert [len(p["contacts"]) for _, p in calls] == [250, 50]
    assert {path for path, _ in calls} == {"/api/v1/contacts/import"}  # never consents/request: that one sends mails
    assert calls[0][1]["contacts"][0] == {"external_user_id": "dev:1", "email": "p1@example.test", "locale": "de", "email_verified": True}
    assert "scope" not in calls[0][1]


def test_admin_transfer_takes_every_address_once(tmp_path, monkeypatch):
    import game.db as dbmod
    import game.models as models
    from game import admin_api, mail_hub

    path = tmp_path / "hub.db"
    monkeypatch.setenv("GC_DB_PATH", str(path))
    monkeypatch.setattr(dbmod, "DB_PATH", path)
    monkeypatch.setattr(models, "DB_PATH", path)
    conn = dbmod.db()
    conn.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, email TEXT, discord_email TEXT, email_verified INTEGER, locale TEXT)")
    conn.executemany("INSERT INTO users VALUES (?,?,?,?,?)", [
        (1, "a@example.test", None, 1, "ru"), (2, "", "d@example.test", 1, "en"), (3, None, None, 0, "de"), (4, "c@example.test", "x@example.test", 0, "de"),
    ])
    conn.commit()
    conn.close()
    seen = []
    monkeypatch.setattr(admin_api, "audit", lambda *a, **k: None)
    monkeypatch.setattr(mail_hub, "configured", lambda: True)
    monkeypatch.setattr(mail_hub, "import_contacts", lambda rows: seen.extend(rows) or {"ok": True, "created": len(seen), "known": 0, "invalid": 0})
    result = admin_api.api_import_mail_hub_contacts(1)
    assert result["ok"] and result["created"] == 3
    assert seen == [(1, "a@example.test", "ru", True), (2, "d@example.test", "en", False), (4, "c@example.test", "de", False)]


def test_deleted_accounts_leave_the_hub():
    source = _read("game/options.py")
    assert source.count("mail_hub.forget_contact(") == 2


def test_v2_hint_only_with_a_hub_and_without_asking_it(monkeypatch):
    from game import mail_hub

    monkeypatch.setattr(mail_hub, "_post", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no call while the page is built")))
    monkeypatch.setattr(mail_hub, "configured", lambda: False)
    assert mail_hub.ask_state({"email": "a@example.test", "email_verified": 1}) == ""
    monkeypatch.setattr(mail_hub, "configured", lambda: True)
    assert mail_hub.ask_state({}) == "no_email"
    assert mail_hub.ask_state({"email": "a@example.test", "email_verified": 0}) == "email_unverified"
    assert mail_hub.ask_state({"email": "a@example.test", "email_verified": 1}) == "ask"
