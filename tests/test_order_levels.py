"""Build or research several levels with one order: exactly the number asked for, or nothing at all."""

from __future__ import annotations

import pytest

from game.db import db
from game.models import save_game_settings
from tests.test_fleet_send_once import game as game  # noqa: F401 - the fixture

KINDS = {
    "build": ("/api/buildings/upgrade", {"building_type": "crystal_mine"}, "/api/state?include_panel=1",
              "SELECT q.* FROM build_queue q JOIN planets p ON p.id = q.planet_id WHERE p.player_id = ? ORDER BY q.id;", "finish_time", "queue_full"),
    "research": ("/api/research/start", {"tech_key": "energy_tech"}, "/api/research",
                 "SELECT * FROM research_queue WHERE user_id = ? ORDER BY id;", "finish_at", "research_queue_full"),
}


@pytest.fixture(params=list(KINDS))
def order(request, game):  # noqa: F811
    url, body, _look, rows, end, full = KINDS[request.param]
    save_game_settings(queue_limit=5, research_queue_limit=5)
    p = game.player()
    p.sql("UPDATE planet_buildings SET research_lab = 5 WHERE planet_id = ?;", p.home)
    client = p.login()

    class Order:
        kind, end_col, full_reason, uid, home = request.param, end, full, p.uid, p.home

        @staticmethod
        def send(**extra):
            return client.post(url, json={**body, **extra}).get_json()

        @staticmethod
        def rows():
            conn = db()
            try:
                return [dict(r) for r in conn.execute(rows, (p.uid,)).fetchall()]
            finally:
                conn.close()

        @staticmethod
        def funds(metal=None, crystal=None):
            if metal is not None:
                p.sql("UPDATE planets SET metal = ?, crystal = ? WHERE id = ?;", metal, crystal, p.home)
            conn = db()
            try:
                r = conn.execute("SELECT metal, crystal FROM planets WHERE id = ?;", (p.home,)).fetchone()
                return int(r["metal"]), int(r["crystal"])
            finally:
                conn.close()

        @staticmethod
        def preview():
            if request.param == "build":
                from game.buildings import summarize_max_queueable_build_jobs as look
                from game.models import get_planet_buildings, get_research_levels

                conn = db()
                try:
                    m, c = Order.funds()
                    return look("crystal_mine", current_level=0, queued_same=0, max_level=100, metal=m, crystal=c, queue_free_slots=5, user_id=p.uid,
                                buildings=get_planet_buildings(p.home, conn=conn), research_levels=get_research_levels(p.uid, conn=conn), planet_id=p.home, conn=conn)
                finally:
                    conn.close()
            from game.models import get_planet_buildings, get_research_levels
            from game.research import summarize_max_queueable_research_jobs as look

            conn = db()
            try:
                m, c = Order.funds()
                return look("energy_tech", current_level=0, queued_same=0, metal=m, crystal=c, queue_free_slots=5, user_id=p.uid,
                            buildings=get_planet_buildings(p.home, conn=conn), levels=get_research_levels(p.uid, conn=conn), conn=conn)
            finally:
                conn.close()

    return Order


def test_three_levels_are_three_places_with_the_price_shown_before(order):
    order.funds(400000, 400000)
    seen, before = order.preview(), order.funds()
    assert seen["jobs"] == 5 and len(seen["steps"]) == 5
    assert seen["steps"][-1] == [seen["cost_metal"], seen["cost_crystal"], seen["time_seconds"]]
    got = order.send(levels=3)
    assert got["ok"] and got["job"]["jobs_queued"] == 3 and got["job"]["target_level"] == 3
    rows, after = order.rows(), order.funds()
    assert len(rows) == 3
    ends = [float(r[order.end_col]) for r in rows]
    assert ends == sorted(ends) and len(set(ends)) == 3, "one after the other"
    paid = (sum(int(r["cost_metal"]) for r in rows), sum(int(r["cost_crystal"]) for r in rows))
    assert list(paid) == seen["steps"][2][:2], "as shown"
    # a second of mining may have come in between
    assert 0 <= after[0] - (before[0] - paid[0]) < 500 and 0 <= after[1] - (before[1] - paid[1]) < 500


def test_too_little_for_all_levels_builds_none(order):
    m, c, _ = order.preview()["steps"][1] if order.funds(400000, 400000) else None
    order.funds(m + 1, c + 1)
    before = order.funds()
    got = order.send(levels=3)
    assert got["ok"] is False and got["reason"] == "not_enough_resources"
    after = order.funds()
    assert order.rows() == [] and after[0] >= before[0] and after[1] >= before[1], "nothing paid"
    assert order.send(levels=2)["ok"] and len(order.rows()) == 2


def test_the_queue_limit_still_counts(order):
    order.funds(400000, 400000)
    got = order.send(levels=6)
    assert got["ok"] is False and got["reason"] == order.full_reason and order.rows() == []
    assert order.send(levels=5)["ok"] and len(order.rows()) == 5
    assert order.send()["ok"] is False


@pytest.mark.parametrize("bad", [0, -1, "x", 65, 10**30, 2.5, [3], {}])
def test_an_unusable_number_does_nothing(order, bad):
    order.funds(400000, 400000)
    got = order.send(levels=bad)
    assert got["ok"] is False and got["reason"] == "invalid_amount" and order.rows() == []


def test_without_a_number_it_is_one_level_and_max_stays_max(order):
    order.funds(400000, 400000)
    assert order.send()["ok"] and len(order.rows()) == 1
    assert order.send(levels="")["ok"] and len(order.rows()) == 2
    assert order.send(queue_mode="max", levels=1)["ok"] and len(order.rows()) == 5


def test_both_views_send_the_number():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    live, main = (root / "static/v2/live.js").read_text(encoding="utf-8"), (root / "static/main.js").read_text(encoding="utf-8")
    assert "{ levels: amt }" in live and "...levels, request_id: rid()" in live
    assert "levels: orderLevels(upgradeEl)" in main and "levels: orderLevels(researchLink)" in main
    for page in ("buildings", "research"):
        assert "data-order-levels" in (root / f"templates/{page}.html").read_text(encoding="utf-8")
