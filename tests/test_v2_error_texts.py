"""A refusal of the server reaches the player as a sentence, in every language."""
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
LOCALES = ("de", "en", "es", "fr", "pl", "pt", "ru", "tr")
CODES = (
    "world_boss_defeated",
    "world_boss_no_damage",
    "world_boss_wave_limit",
    "world_boss_unavailable",
    "already_owned",
    "mail_hub_unavailable",
)
BUSY = ("db_busy", "database_locked", "queue_busy", "busy")


@pytest.mark.parametrize("locale", LOCALES)
def test_refusals_have_a_sentence(locale):
    text = json.loads((ROOT / "locales" / f"{locale}.json").read_text(encoding="utf-8"))
    for key in ["v2_busy", *("v2_" + code for code in CODES)]:
        assert " " in text[key].strip(), key


def test_every_busy_answer_uses_the_same_sentence():
    source = (ROOT / "static" / "v2" / "live.js").read_text(encoding="utf-8")
    say = re.search(r"const SAY = \{(.*?)\};", source, re.S).group(1)
    for code in BUSY:
        assert re.search(rf"\b{code}: 'v2_busy'", say), code


def test_an_unknown_message_falls_back_to_the_error_code():
    # the mail hub says "Forbidden"; the player reads the sentence for mail_hub_unavailable
    source = (ROOT / "static" / "v2" / "live.js").read_text(encoding="utf-8")
    why = next(line for line in source.splitlines() if line.startswith("const why = "))
    assert "why({ error: r.error })" in why


def _live():
    return (ROOT / "static" / "v2" / "live.js").read_text(encoding="utf-8")


@pytest.mark.parametrize("locale", LOCALES)
def test_mail_and_referral_refusals_have_their_own_sentence(locale):
    from game.v2_pages import V2_PAGE_TEXTS

    text = json.loads((ROOT / "locales" / f"{locale}.json").read_text(encoding="utf-8"))
    for key in ("cooldown", "recipient_not_found", "recipient_ambiguous", "validation"):
        assert " " in text["messages.error_" + key], key
    assert "messages.error_cooldown".startswith(V2_PAGE_TEXTS["messages"])
    for code, key in re.findall(r"(\w*referral\w*): '(referral_err_\w+)'", _live()):
        assert text[key].strip(), code


def test_expeditions_are_only_offered_at_the_expedition_slot():
    # the server refuses them on every other position (mission_blocked_not_expedition_slot)
    block = _live().split("function missions(p)", 1)[1].split("const BEST", 1)[0]
    assert block.count("'expedition'") == 1 and "s.position === 16) return ['expedition']" in block


def test_a_refused_alliance_broadcast_is_an_answer_not_a_crash(monkeypatch):
    import app as gc_app

    def refuse(user_id, source, mutate):
        return gc_app.jsonify({"ok": False, "reason": "no_recipients"}), 400

    monkeypatch.setattr(gc_app, "_run_alliance_mutation", refuse)
    with gc_app.app.test_request_context("/api/alliance/broadcast", method="POST", json={"subject": "Orders", "body": "Hello all"}):
        gc_app.session["user_id"] = 1
        view = gc_app.api_alliance_broadcast
        while hasattr(view, "__wrapped__"):
            view = view.__wrapped__
        body, status = view()
    assert status == 400 and body.get_json()["reason"] == "no_recipients"


def test_the_refresh_after_an_order_waits_for_a_running_one():
    # skipped before: the new order and its cancel button then stayed hidden for about ten seconds
    after = _live().split("async function after(r, k)", 1)[1].splitlines()[0]
    assert "if (G.busy) tidyT = setTimeout(tidy" in after
    # the answer to the order already carries the list of its queue: shown at once
    assert all(k in after for k in ("s.shipyard_queue", "s.defense?.queue", "s.defense?.troops"))


def test_v2_fits_an_iphone():
    """Below 16px Safari zooms the page into a field, and viewport-fit=cover puts buttons behind the notch."""
    root = Path(__file__).resolve().parents[1]
    css = (root / "static/v2/world.css").read_text(encoding="utf-8")
    assert "@media(pointer:coarse){input:not([type=range]):not([type=checkbox]),select,textarea{font-size:16px!important}}" in css
    for page in ("v2_world.html", "partials/v2_gate_head.html"):
        assert "viewport-fit=cover" not in (root / "templates" / page).read_text(encoding="utf-8")
