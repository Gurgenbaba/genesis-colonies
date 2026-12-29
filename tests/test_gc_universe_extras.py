"""What DEV tries first stays off in every other universe until the owner switches it on."""

import pytest

from game import config

SWITCHES = ("GC_DNA_LAB", "GC_DISCORD_ASK", "GC_SEASON_AUTO_START")


@pytest.mark.parametrize("name", SWITCHES)
@pytest.mark.parametrize(
    "universe,value,expected",
    [("dev", "", True), ("", "", True), ("uni1", "", False), ("uni1", "on", True), ("uni1", "onn", False), ("dev", "off", False)],
)
def test_only_dev_has_it_without_being_told(monkeypatch, name, universe, value, expected):
    monkeypatch.setenv("GC_UNIVERSE_KEY", universe)
    monkeypatch.setenv(name, value)
    assert config.dev_first(name) is expected


def test_discord_window_and_season_use_the_same_rule(monkeypatch):
    from game import battle_pass, discord_auth

    monkeypatch.setenv("GC_UNIVERSE_KEY", "uni1")
    for name in SWITCHES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(discord_auth, "discord_oauth_configured", lambda: True)
    monkeypatch.setattr(discord_auth, "db", lambda: pytest.fail("no read while it is off"))
    assert discord_auth.discord_ask_needed(1) is False
    assert battle_pass.season_auto_start() is False


def test_a_switched_off_dna_lab_takes_no_resources(monkeypatch):
    from game.planet_evolution import dna_analysis

    monkeypatch.setenv("GC_UNIVERSE_KEY", "uni1")
    monkeypatch.delenv("GC_DNA_LAB", raising=False)
    monkeypatch.setattr(dna_analysis, "db", lambda: pytest.fail("no write while it is off"))
    assert dna_analysis.perform_scan(1, player_id=1) == (False, "disabled", {})
