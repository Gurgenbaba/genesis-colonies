"""V2 halls on phones, the first minutes of a new player, and functions the classic pages already had."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V2 = ROOT / "static" / "v2"
LOCALES = sorted((ROOT / "locales").glob("*.json"))


def _read(name):
    return (V2 / name).read_text(encoding="utf-8")


def test_portrait_halls_page_exactly_what_the_shelf_shows():
    """A page that counts more things than the shelf holds would hide the rest for good."""
    halls, decks = _read("halls.js"), _read("decks.js")
    assert "SHELF = ['bay', 'podium', 'council']" in halls
    assert "per = Halls.shelf, P = L.slice(H.page * per, H.page * per + per)" in halls
    assert "get bay() { return Halls.shelf; }" in decks
    assert "get podium() { return Halls.tall ? Halls.shelf : 15; }" in decks
    assert "get council() { return Halls.tall ? Halls.shelf : 20; }" in decks
    # seats share the shelf with everything else, so they count for the pages and for finding a thing
    assert decks.count("=== 'council' && !Halls.tall ?") == 2


def test_the_keyboard_never_turns_a_portrait_hall_into_a_wide_one():
    halls = _read("halls.js")
    assert "const tall = () => typing() && high !== null ? high :" in halls


def test_mail_question_waits_for_the_first_goals():
    src = _read("mailask.js")
    assert "calm = () => !fresh() &&" in src
    assert "step_index) < 6" in src


def test_goal_card_leaves_the_system_selector_free():
    css = _read("world.css")
    assert re.search(r"\[data-v=system\] #goal\{bottom:152px\}", css)


def test_functions_of_the_classic_pages_are_in_the_halls():
    decks = _read("decks.js")
    assert "'/api/alliance/profile/' + q.id" in decks  # who is in the other alliance
    assert "O + 'account-safety/repair'" in decks
    assert "a.blocker_details" in decks and "a.vacation_can_disable === false" in decks
    assert "open('story', { tab: 'shop' })" in decks  # Free Shop


def test_every_language_has_the_words_the_new_panels_use():
    keys = ["shop_tab_free", "options_safety_blockers_title", "options_vacation_modal_lead", "options_vacation_status_active",
            "options_vacation_disable_modal_lead", "options_vacation_repair", "alliance_tab_members"]
    keys += ["options_blocker_" + k for k in ("fleet_movements", "auction_bids", "build_queue", "research_queue", "shipyard_queue", "defense_queue", "planet_evolution_queue")]
    keys += ["alliance_role_" + k for k in ("leader", "officer", "member")]
    assert len(LOCALES) == 8
    for path in LOCALES:
        texts = json.loads(path.read_text(encoding="utf-8"))
        assert not [k for k in keys if not str(texts.get(k) or "").strip()], path.name


def test_german_alliance_texts_use_real_umlauts():
    texts = json.loads((ROOT / "locales" / "de.json").read_text(encoding="utf-8"))
    bad = re.compile(r"gruend|Buendnis|oeffn|Oeffent|waehl|Waehl|ungueltig|Ungueltig|zurueck|Zurueck|verfueg|moecht|uebertrag|aufloes|laeuft")
    assert not {k: v for k, v in texts.items() if k.startswith("alliance_") and bad.search(str(v))}
