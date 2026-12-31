"""
Central queue finish engine for Genesis Colonies.

Single entry point for due build/research jobs, score updates, and rank snapshots.
"""

from __future__ import annotations

import copy
import logging
import sqlite3
import threading
import time
from typing import Any, Dict, List, Optional, Set, Tuple

from .db import begin_write_transaction, commit, db, get_db_backend, in_transaction, rollback
from .models import (
    delete_build_job,
    get_build_queue_rows,
    get_planet_buildings,
    get_research_levels,
)

logger = logging.getLogger(__name__)

_ENGINE_LOCK = threading.RLock()

_MAX_FINISH_PASSES = 8
_SAVEPOINT_SEQ = 0
_SLOW_STEP_LOG_MS = 250


def _run_finish_step(conn: sqlite3.Connection, label: str, fn) -> Any:
    """
    Run one finish subsection. On Postgres, wrap in SAVEPOINT so a failure
    does not abort the whole finish transaction (GC-PERF-PG-PARITY-001).

    GC-PERF-QUEUE-TELEMETRY-001 logs only genuinely slow queue subsections so
    production completion spikes can be attributed without adding idle noise.
    """
    global _SAVEPOINT_SEQ
    step_started = time.perf_counter()
    use_sp = get_db_backend() == "postgres"
    sp = None
    if use_sp:
        _SAVEPOINT_SEQ = (_SAVEPOINT_SEQ + 1) % 1_000_000
        sp = f"qe_{_SAVEPOINT_SEQ}"
        conn.execute(f"SAVEPOINT {sp}")
    try:
        out = fn()
        if use_sp and sp is not None:
            try:
                conn.execute(f"RELEASE SAVEPOINT {sp}")
            except Exception:
                # Nested code may have left TX aborted; undo this step and re-raise.
                try:
                    conn.execute(f"ROLLBACK TO SAVEPOINT {sp}")
                    conn.execute(f"RELEASE SAVEPOINT {sp}")
                except Exception:
                    logger.exception(
                        "queue_engine savepoint recover-after-release failed (%s)", label
                    )
                raise
        return out
    except Exception:
        if use_sp and sp is not None:
            try:
                conn.execute(f"ROLLBACK TO SAVEPOINT {sp}")
                conn.execute(f"RELEASE SAVEPOINT {sp}")
            except Exception:
                logger.exception("queue_engine savepoint rollback failed (%s)", label)
        raise
    finally:
        elapsed_ms = int((time.perf_counter() - step_started) * 1000)
        if elapsed_ms >= int(_SLOW_STEP_LOG_MS):
            logger.info(
                "queue_engine slow-step label=%s duration_ms=%s backend=%s",
                label,
                elapsed_ms,
                get_db_backend(),
            )


def _run_optional_side_effect(conn: sqlite3.Connection, label: str, fn) -> None:
    """
    Best-effort side effect inside an open finish TX.
    On Postgres, isolate with SAVEPOINT so a failure (including errors swallowed
    inside ``fn``) cannot abort the parent TX.
    """
    global _SAVEPOINT_SEQ
    use_sp = get_db_backend() == "postgres"
    sp = None
    if use_sp:
        _SAVEPOINT_SEQ = (_SAVEPOINT_SEQ + 1) % 1_000_000
        sp = f"qe_side_{_SAVEPOINT_SEQ}"
        try:
            conn.execute(f"SAVEPOINT {sp}")
        except Exception:
            logger.exception("queue_engine could not open side-effect savepoint (%s)", label)
            sp = None
            # Still try fn on SQLite semantics; on aborted PG TX this will fail loudly.
    try:
        fn()
    except Exception:
        if use_sp and sp is not None:
            try:
                conn.execute(f"ROLLBACK TO SAVEPOINT {sp}")
                conn.execute(f"RELEASE SAVEPOINT {sp}")
            except Exception:
                logger.exception(
                    "queue_engine side-effect savepoint rollback failed (%s)", label
                )
        logger.exception("queue_engine optional side effect failed (%s)", label)
        return
    if use_sp and sp is not None:
        try:
            conn.execute(f"RELEASE SAVEPOINT {sp}")
        except Exception:
            # ``fn`` likely caught a Postgres error and left the TX aborted.
            try:
                conn.execute(f"ROLLBACK TO SAVEPOINT {sp}")
                conn.execute(f"RELEASE SAVEPOINT {sp}")
                logger.warning(
                    "queue_engine recovered aborted TX after side effect (%s)", label
                )
            except Exception:
                logger.exception(
                    "queue_engine could not recover aborted TX after side effect (%s)",
                    label,
                )

_BUILDING_KEYS = [
    "metal_mine", "crystal_mine", "solar_plant",
    "research_lab", "academy",
    "metal_storage", "crystal_storage", "fuel_storage",
    "command_center", "orbital_shipyard", "fuel_cell_plant", "defense_factory",
    "barracks", "radar_array", "shield_generator",
    "terraformer", "nanofactory", "geothermal_nexus",
    "planet_core_nexus",
]


def _empty_result(source: str) -> Dict[str, Any]:
    return {
        "ok": True,
        "source": source,
        "finished": {
            "buildings": 0,
            "research": 0,
            "planet_research": 0,
            "ascension": 0,
            "shipyard": 0,
            "defense": 0,
            "troops": 0,
            "fleet_arrivals": 0,
            "fleet_returns": 0,
            "planet_relocations": 0,
        },
        "affected_players": [],
        "affected_planets": [],
        "score_updates": 0,
        "rank_recalculated": False,
        "duration_ms": 0,
        "errors": [],
        "skipped_due_to_dedup": False,
        "dedup_scope_key": None,
        "derived_sync_count": 0,
        "skipped_locked_planets": [],
    }


def _flask_request_active() -> bool:
    try:
        from flask import has_request_context

        return bool(has_request_context())
    except ImportError:
        return False


def clear_request_finish_dedup() -> None:
    """Reset request-level dedup (Flask teardown / tests)."""
    if not _flask_request_active():
        return
    from flask import g

    g.gc_finish_due_cache = None


def _get_dedup_state() -> Dict[str, Any]:
    from flask import g

    state = getattr(g, "gc_finish_due_cache", None)
    if state is None:
        state = {
            "completed_scopes": set(),
            "results_by_scope": {},
        }
        g.gc_finish_due_cache = state
    return state


def build_dedup_scope_key(
    player_id: Optional[int],
    planet_id: Optional[int],
) -> str:
    """
    Canonical scope for deduplication (source-independent).
    global | player:{id} | player:{id}:planet:{id}
    """
    if player_id is None and planet_id is None:
        return "global"
    if planet_id is not None:
        pid = int(player_id) if player_id is not None else 0
        return f"player:{pid}:planet:{int(planet_id)}"
    return f"player:{int(player_id)}"


def _scope_is_covered(scope_key: str, completed: Set[str]) -> bool:
    if scope_key in completed:
        return True
    # Planet scope covered when full player scope already ran this request.
    if ":planet:" in scope_key:
        player_prefix = scope_key.split(":planet:")[0]
        if player_prefix in completed:
            return True
    if scope_key == "global" and completed:
        return "global" in completed
    return False


def _register_scope_completed(scope_key: str, completed: Set[str]) -> None:
    completed.add(scope_key)


def _find_cached_result(
    scope_key: str,
    cache: Dict[str, Dict[str, Any]],
    completed: Set[str],
) -> Optional[Dict[str, Any]]:
    if not _scope_is_covered(scope_key, completed):
        return None
    if scope_key in cache:
        return cache[scope_key]
    if ":planet:" in scope_key:
        player_prefix = scope_key.split(":planet:")[0]
        if player_prefix in cache:
            return cache[player_prefix]
    return None


def _due_cutoff(now: float) -> float:
    """Finish cutoff aligned with UI remaining=int(finish−now) truncation."""
    from .queue_poll import due_cutoff_ts

    return float(due_cutoff_ts(now))


def finish_active_planet_due_work(
    player_id: int,
    planet_id: int,
    conn: sqlite3.Connection,
    *,
    source: str = "live_state",
    update_scores: bool = True,
    recalc_ranks: bool = True,
    manage_transaction: bool = True,
) -> Dict[str, Any]:
    """
    Finish due queue work on one planet, retrying while jobs remain due.

    Handles short build/research times and request-level dedup edge cases.
    """
    from .queue_poll import player_has_due_queue_work

    uid = int(player_id)
    pid = int(planet_id)
    src = str(source or "live_state")
    aggregate = _empty_result(src)
    last = aggregate

    for pass_idx in range(_MAX_FINISH_PASSES):
        last = finish_due_work_once(
            player_id=uid,
            planet_id=pid,
            conn=conn,
            source=src if pass_idx == 0 else f"{src}_retry",
            update_scores=update_scores,
            recalc_ranks=recalc_ranks if pass_idx == 0 else False,
            force=pass_idx > 0,
            manage_transaction=manage_transaction,
        )
        for key in aggregate["finished"]:
            aggregate["finished"][key] += int(last.get("finished", {}).get(key, 0) or 0)
        aggregate["score_updates"] += int(last.get("score_updates", 0) or 0)
        aggregate["derived_sync_count"] += int(last.get("derived_sync_count", 0) or 0)
        if last.get("errors"):
            aggregate["errors"].extend(last["errors"])
            aggregate["ok"] = False

        if not player_has_due_queue_work(uid, conn=conn, planet_id=pid):
            break
        finished_this_pass = sum(int(v or 0) for v in last.get("finished", {}).values())
        if finished_this_pass > 0:
            continue
        if last.get("skipped_due_to_dedup") and pass_idx + 1 < _MAX_FINISH_PASSES:
            continue
        break

    aggregate["dedup_scope_key"] = last.get("dedup_scope_key")
    return aggregate


def finish_player_due_work(
    player_id: int,
    conn: sqlite3.Connection,
    *,
    source: str = "live_state",
    update_scores: bool = True,
    recalc_ranks: bool = True,
    manage_transaction: bool = True,
) -> Dict[str, Any]:
    """
    Finish due queue work for one player (all colonies + account research).

    Prefer this over finish_active_planet_due_work for poll/page refresh so builds
    on inactive colonies still complete while the user is elsewhere.
    """
    from .queue_poll import player_has_due_queue_work

    uid = int(player_id)
    src = str(source or "live_state")
    aggregate = _empty_result(src)
    last = aggregate

    for pass_idx in range(_MAX_FINISH_PASSES):
        last = finish_due_work_once(
            player_id=uid,
            conn=conn,
            source=src if pass_idx == 0 else f"{src}_retry",
            update_scores=update_scores,
            recalc_ranks=recalc_ranks if pass_idx == 0 else False,
            force=pass_idx > 0,
            manage_transaction=manage_transaction,
        )
        for key in aggregate["finished"]:
            aggregate["finished"][key] += int(last.get("finished", {}).get(key, 0) or 0)
        aggregate["score_updates"] += int(last.get("score_updates", 0) or 0)
        aggregate["derived_sync_count"] += int(last.get("derived_sync_count", 0) or 0)
        if last.get("errors"):
            aggregate["errors"].extend(last["errors"])
            aggregate["ok"] = False

        if not player_has_due_queue_work(uid, conn=conn):
            break
        finished_this_pass = sum(int(v or 0) for v in last.get("finished", {}).values())
        if finished_this_pass > 0:
            continue
        if last.get("skipped_due_to_dedup") and pass_idx + 1 < _MAX_FINISH_PASSES:
            continue
        break

    aggregate["dedup_scope_key"] = last.get("dedup_scope_key")
    return aggregate


def finish_due_work_once(
    player_id: Optional[int] = None,
    planet_id: Optional[int] = None,
    now: Optional[float] = None,
    source: str = "system",
    conn: Optional[sqlite3.Connection] = None,
    *,
    update_scores: bool = True,
    recalc_ranks: bool = True,
    dedup: bool = True,
    force: bool = False,
    manage_transaction: bool = True,
) -> Dict[str, Any]:
    """
    Request-level deduplicated finish. Same canonical scope runs at most once per request.

    Uses Flask ``g.gc_finish_due_cache`` when a request context exists.
    Without Flask context: calls ``finish_due_work`` directly (no dedup).

    Skipped when dedup enabled and an equal or broader scope already finished.
    Bypass: force=True or dedup=False.
    """
    scope_key = build_dedup_scope_key(player_id, planet_id)

    if force or not dedup or not _flask_request_active():
        result = finish_due_work(
            player_id=player_id,
            planet_id=planet_id,
            now=now,
            source=source,
            conn=conn,
            update_scores=update_scores,
            recalc_ranks=recalc_ranks,
            manage_transaction=manage_transaction,
        )
        result["skipped_due_to_dedup"] = False
        result["dedup_scope_key"] = scope_key
        return result

    state = _get_dedup_state()
    completed: Set[str] = state["completed_scopes"]
    cache: Dict[str, Dict[str, Any]] = state["results_by_scope"]

    if _scope_is_covered(scope_key, completed):
        cached = _find_cached_result(scope_key, cache, completed)
        if cached is not None:
            out = copy.deepcopy(cached)
            out["skipped_due_to_dedup"] = True
            out["dedup_scope_key"] = scope_key
            out["source"] = str(source or out.get("source", "system"))
            out["duration_ms"] = 0
            logger.debug(
                "queue_engine dedup skip source=%s scope=%s",
                source,
                scope_key,
            )
            return out

    result = finish_due_work(
        player_id=player_id,
        planet_id=planet_id,
        now=now,
        source=source,
        conn=conn,
        update_scores=update_scores,
        recalc_ranks=recalc_ranks,
        manage_transaction=manage_transaction,
    )
    result["skipped_due_to_dedup"] = False
    result["dedup_scope_key"] = scope_key
    _register_scope_completed(scope_key, completed)
    cache[scope_key] = copy.deepcopy(result)
    return result


def finish_planet_build_jobs(
    conn: sqlite3.Connection,
    planet_id: int,
    player_id: int,
    now: float,
) -> int:
    """
    Finish due build jobs for one planet, one head job per loop iteration (sequential queue).
    Does not update scores (engine handles batch score/rank).
    """
    cur = conn.cursor()
    due_cutoff = _due_cutoff(now)
    completed = 0
    build_completions: list[dict] = []
    # Nodebuster profile state/skills are immutable throughout build-queue
    # completion. Load them at most once so a long offline mine queue does not
    # add one Ascension DB read bundle per completed level.
    rebuild_profiles = None
    rebuild_profiles_loaded = False

    while True:
        rows = get_build_queue_rows(int(planet_id), conn=conn)
        if not rows:
            break
        head = rows[0]
        if float(head["finish_time"]) > due_cutoff:
            break

        btype = str(head["building_type"])
        job_id = int(head["id"])
        buildings = get_planet_buildings(int(planet_id), conn=conn)

        # Reconstruction Surge is a level-window effect. Settle production at
        # this job's exact completion boundary while the PRE-upgrade level is
        # still authoritative; otherwise an offline finish that crosses
        # best_depth(+25) would apply the post-upgrade 1.0x state retroactively
        # to time that was earned inside the purchased 1.30x window.
        from .mine_evolution.formulas import is_evolvable_mine
        from .mine_evolution.service import rebuild_production_multiplier_for

        pre_level = int(buildings.get(btype, 0) or 0)
        if is_evolvable_mine(btype):
            if not rebuild_profiles_loaded:
                from .mine_evolution.nodebuster import get_profiles_for_planet
                from .mine_evolution.ruleset import is_nodebuster_ruleset

                rebuild_profiles = (
                    get_profiles_for_planet(int(planet_id), conn=conn)
                    if is_nodebuster_ruleset()
                    else None
                )
                rebuild_profiles_loaded = True
            rebuild_prod = rebuild_production_multiplier_for(
                int(planet_id),
                btype,
                pre_level,
                conn=conn,
                profiles=rebuild_profiles,
            )
        else:
            rebuild_prod = 1.0
        if rebuild_prod > 1.0005:
            boundary = min(float(head["finish_time"]), float(now))
            cur.execute("SELECT * FROM planets WHERE id = ? LIMIT 1;", (int(planet_id),))
            planet_row = cur.fetchone()
            if planet_row:
                from .resources import update_planet_resources

                update_planet_resources(
                    dict(planet_row),
                    conn=conn,
                    skip_queue_finish=True,
                    persist=True,
                    as_of=boundary,
                )
                # Keep the mutation based on the canonical row after the
                # settlement hook (evolution/resource hooks may share this TX).
                buildings = get_planet_buildings(int(planet_id), conn=conn)

        if btype in buildings:
            buildings[btype] = int(buildings.get(btype, 0)) + 1
        delete_build_job(job_id, conn=conn)

        cur.execute(
            f"""
            UPDATE planet_buildings SET
            {", ".join(f"{k}=?" for k in _BUILDING_KEYS)}
            WHERE planet_id = ?;
            """,
            [int(buildings.get(k, 0)) for k in _BUILDING_KEYS] + [int(planet_id)],
        )
        completed += 1
        build_completions.append(
            {
                "building_type": btype,
                "source_event_id": f"build_finish:{job_id}",
            }
        )
        try:
            from .activity_xp import SOURCE_BUILDING_FINISH, grant_queue_job_activity_xp

            def _grant_build_xp() -> None:
                grant_queue_job_activity_xp(
                    int(player_id),
                    int(planet_id),
                    SOURCE_BUILDING_FINISH,
                    job_id,
                    conn=conn,
                    now=float(now),
                )

            _run_optional_side_effect(conn, f"axp_build:{job_id}", _grant_build_xp)
        except Exception:
            logger.exception(
                "activity_xp building grant failed player=%s planet=%s job=%s",
                player_id,
                planet_id,
                job_id,
            )

    if build_completions:
        def _emit_build() -> None:
            from .directives.progress import emit_build_complete_events

            emit_build_complete_events(
                int(player_id),
                build_completions,
                conn=conn,
                now=float(now),
            )

        _run_optional_side_effect(conn, f"dir_build:{planet_id}", _emit_build)

        def _sync_establishment() -> None:
            from .planet_evolution.expansion_protocol import sync_establishment_state

            sync_establishment_state(int(planet_id), conn=conn)

        _run_optional_side_effect(conn, f"est_sync:{planet_id}", _sync_establishment)

        if any(
            str(c.get("building_type") or "") == "orbital_shipyard"
            for c in build_completions
        ):
            def _sync_yard_queues() -> None:
                from .defense import sync_defense_queue_finish_times
                from .shipyard import get_shipyard_level
                from .shipyard_queue import sync_shipyard_queue_finish_times

                sy_level = get_shipyard_level(
                    int(player_id), int(planet_id), conn=conn
                )
                sync_shipyard_queue_finish_times(
                    int(planet_id),
                    int(sy_level),
                    conn=conn,
                    now=float(now),
                )
                sync_defense_queue_finish_times(
                    int(planet_id), conn=conn, now=float(now)
                )

            _run_optional_side_effect(conn, f"yard_sync:{planet_id}", _sync_yard_queues)

    return completed


def finish_planet_shipyard_jobs(
    conn: sqlite3.Connection,
    planet_id: int,
    player_id: int,
    now: float,
) -> int:
    """
    Deliver due ships for one planet's shipyard queue (progressive per unit).
    Returns count of fully completed queue jobs.
    """
    from .shipyard_queue import _finish_due_shipyard_jobs_impl

    return _finish_due_shipyard_jobs_impl(
        conn, int(planet_id), int(player_id), now=float(now)
    )


def finish_planet_defense_jobs(
    conn: sqlite3.Connection,
    planet_id: int,
    player_id: int,
    now: float,
) -> int:
    """
    Deliver due defense units for one planet's defense queue (progressive per unit).
    Returns count of fully completed queue jobs.
    """
    from .defense import _finish_due_defense_jobs_impl

    return _finish_due_defense_jobs_impl(
        conn, int(planet_id), int(player_id), now=float(now)
    )


def finish_planet_troop_jobs(conn, planet_id: int, now: float) -> int:
    """Deliver due Barracks troop training jobs for one planet."""
    from .troops import finish_planet_troop_jobs as _finish

    return int(_finish(int(planet_id), conn=conn, now=float(now)) or 0)


def finish_player_research_jobs(
    conn: sqlite3.Connection,
    user_id: int,
    now: float,
) -> int:
    """
    Finish due research jobs for one player, one head job per loop iteration (sequential queue).
    Does not update scores.
    """
    cur = conn.cursor()
    due_cutoff = _due_cutoff(now)
    completed = 0
    research_completions: list[dict] = []

    if get_db_backend() == "postgres":
        # GC-PG-DEADLOCK-190: this deletes account rows and grants XP on the homeworld. Claim both
        # without waiting; a contended pass leaves the job queued for the worker's next beat.
        cur.execute(
            "SELECT 1 FROM research_queue WHERE user_id = ? AND finish_at <= ? LIMIT 1;",
            (int(user_id), due_cutoff),
        )
        if not cur.fetchone():
            return 0
        from .db import try_claim_player_queue_finish, try_lock_planet_for_update
        from .models import get_homeworld

        if not try_claim_player_queue_finish(conn, int(user_id)):
            return 0
        homeworld_id = int((get_homeworld(int(user_id), conn=conn) or {}).get("id") or 0)
        if homeworld_id and not try_lock_planet_for_update(conn, homeworld_id):
            return 0

    while True:
        cur.execute(
            "SELECT * FROM research_queue WHERE user_id = ? ORDER BY finish_at ASC, id ASC;",
            (int(user_id),),
        )
        rows = cur.fetchall()
        if not rows:
            break
        head = rows[0]
        if float(head["finish_at"]) > due_cutoff:
            break

        levels = get_research_levels(int(user_id), conn=conn)
        tech_key = str(head["tech_key"])
        job_id = int(head["id"])
        levels[tech_key] = int(levels.get(tech_key, 0)) + 1
        cur.execute("DELETE FROM research_queue WHERE id = ?;", (job_id,))

        for tkey, lvl in levels.items():
            cur.execute(
                """
                INSERT INTO research_levels (user_id, tech_key, level)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id, tech_key) DO UPDATE SET level = excluded.level;
                """,
                (int(user_id), str(tkey), int(lvl)),
            )
        completed += 1
        research_completions.append(
            {
                "tech_key": tech_key,
                "source_event_id": f"research_finish:{job_id}",
            }
        )
        try:
            from .activity_xp import grant_account_research_activity_xp

            def _grant_research_xp() -> None:
                grant_account_research_activity_xp(
                    int(user_id),
                    job_id,
                    conn=conn,
                    now=float(now),
                )

            _run_optional_side_effect(conn, f"axp_research:{job_id}", _grant_research_xp)
        except Exception:
            logger.exception(
                "activity_xp account research grant failed player=%s job=%s",
                user_id,
                job_id,
            )

    if research_completions:
        def _emit_research() -> None:
            from .directives.progress import emit_research_complete_events

            emit_research_complete_events(
                int(user_id),
                research_completions,
                conn=conn,
                now=float(now),
            )

        _run_optional_side_effect(conn, f"dir_research:{user_id}", _emit_research)

    return completed


# GC-PG-DEADLOCK-190: how long a single-planet (user action) finish retries a contended claim.
# Holding locks while waiting without a limit is what closes a deadlock cycle.
_FINISH_CLAIM_WAIT_S = 1.5
_FINISH_CLAIM_POLL_S = 0.025


def _claim_with_retry(claim, wait_s: float) -> bool:
    deadline = time.monotonic() + max(0.0, float(wait_s))
    while True:
        if claim():
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(_FINISH_CLAIM_POLL_S)


def _queue_tables_by_planet(conn, planet_ids: List[int]) -> Dict[int, Set[str]]:
    """Queue tables with a row, per planet. Idle planets are never locked by a finish pass (PostgreSQL)."""
    if not planet_ids:
        return {}
    from .queue_poll import _optional_due_queue_readiness

    evolution_ready, shipyard_ready, defense_ready, troop_ready = _optional_due_queue_readiness(conn)
    tables = ["build_queue"]
    if evolution_ready:
        tables += ["planet_research_queue", "planet_ascension_queue"]
    if shipyard_ready:
        tables.append("shipyard_queue")
    if defense_ready:
        tables.append("defense_queue")
    if troop_ready:
        tables.append("troop_queue")
    found: Dict[int, Set[str]] = {}
    for offset in range(0, len(planet_ids), 500):
        chunk = [int(pid) for pid in planet_ids[offset : offset + 500]]
        marks = ",".join("?" for _ in chunk)
        rows = conn.execute(
            " UNION ".join(f"SELECT planet_id, '{t}' AS queue_table FROM {t} WHERE planet_id IN ({marks})" for t in tables) + ";",
            tuple(chunk * len(tables)),
        ).fetchall()
        for r in rows:
            found.setdefault(int(r["planet_id"]), set()).add(str(r["queue_table"]))
    return found


def _resolve_planet_targets(
    conn: sqlite3.Connection,
    player_id: Optional[int],
    planet_id: Optional[int],
) -> List[Tuple[int, int]]:
    cur = conn.cursor()
    if planet_id is not None:
        cur.execute(
            "SELECT id, player_id FROM planets WHERE id = ? AND player_id IS NOT NULL LIMIT 1;",
            (int(planet_id),),
        )
        row = cur.fetchone()
        return [(int(row["id"]), int(row["player_id"]))] if row else []

    if player_id is not None:
        cur.execute(
            "SELECT id, player_id FROM planets WHERE player_id = ? ORDER BY id ASC;",
            (int(player_id),),
        )
        return [(int(r["id"]), int(r["player_id"])) for r in cur.fetchall()]

    cur.execute(
        """
        SELECT id AS planet_id, player_id
        FROM planets
        WHERE player_id IS NOT NULL
        ORDER BY id ASC;
        """
    )
    return [(int(r["planet_id"]), int(r["player_id"])) for r in cur.fetchall()]


def _resolve_research_targets(
    conn: sqlite3.Connection,
    player_id: Optional[int],
    planet_id: Optional[int],
) -> List[int]:
    if player_id is not None:
        return [int(player_id)]

    if planet_id is not None:
        cur = conn.cursor()
        cur.execute(
            "SELECT player_id FROM planets WHERE id = ? AND player_id IS NOT NULL LIMIT 1;",
            (int(planet_id),),
        )
        row = cur.fetchone()
        return [int(row["player_id"])] if row else []

    cur = conn.cursor()
    cur.execute("SELECT DISTINCT user_id FROM research_queue ORDER BY user_id ASC;")
    return [int(r["user_id"]) for r in cur.fetchall()]


def finish_due_work(
    player_id: Optional[int] = None,
    planet_id: Optional[int] = None,
    now: Optional[float] = None,
    source: str = "system",
    conn: Optional[sqlite3.Connection] = None,
    *,
    update_scores: bool = True,
    recalc_ranks: bool = True,
    manage_transaction: bool = True,
    include_planet_queues: bool = True,
    include_account_research: bool = True,
    include_fleet: Optional[bool] = None,
    include_relocations: Optional[bool] = None,
    skip_locked_planets: bool = False,
    queue_domains: Optional[Set[str]] = None,
) -> Dict[str, Any]:
    """
    Central finish pipeline: due build + research jobs, batch score, single rank pass.

    Scope:
      - planet_id set: that planet (+ owner research)
      - player_id set: all planets of player + their research
      - neither: global (all planets + users in research_queue) — admin/cron

    The ``include_*`` switches let the dedicated queue worker execute the exact
    scope discovered by its read-only candidate scan. Fleet/relocation default
    to disabled only for caller-owned ``source="action"`` transactions; all
    other historical request/admin/worker behavior stays unchanged.
    """
    started = time.perf_counter()
    result = _empty_result(str(source or "system"))
    owns_conn = conn is None
    if owns_conn:
        conn = db()

    # GC-FLEET-PG-ABORT-003: action mutations already own a gameplay/account
    # transaction. Fleet movement completion and planet relocation are separate
    # domains with their own workers / safety nets and must not be pulled into
    # an unrelated caller-owned action TX. Explicit True remains an opt-in for
    # deliberately coupled maintenance code.
    action_owned_tx = (
        str(source or "").strip().lower() == "action"
        and not owns_conn
        and in_transaction(conn)
    )
    if include_fleet is None:
        include_fleet = not action_owned_tx
    if include_relocations is None:
        include_relocations = not action_owned_tx

    if now is None:
        now = time.time()

    domain_filter = (
        None
        if queue_domains is None
        else {
            str(name or "").strip().lower()
            for name in queue_domains
            if str(name or "").strip()
        }
    )

    def _domain_enabled(name: str) -> bool:
        return domain_filter is None or str(name) in domain_filter

    run_build = _domain_enabled("build")
    run_planet_research = _domain_enabled("planet_research")
    run_ascension = _domain_enabled("ascension")
    run_shipyard = _domain_enabled("shipyard")
    run_defense = _domain_enabled("defense")
    run_troops = _domain_enabled("troops")
    run_research = _domain_enabled("research")

    affected_players: Set[int] = set()
    affected_planets: Set[int] = set()

    def _execute_finish() -> None:
        nonlocal result, affected_players, affected_planets

        planet_targets = (
            _resolve_planet_targets(conn, player_id, planet_id)
            if include_planet_queues
            and (
                run_build
                or run_planet_research
                or run_ascension
                or run_shipyard
                or run_defense
                or run_troops
            )
            else []
        )
        research_targets = (
            _resolve_research_targets(conn, player_id, planet_id)
            if include_account_research and run_research
            else []
        )

        from .db import try_claim_player_queue_finish, try_lock_planet_for_update
        from .options import vacation_freezes_account_progress

        on_postgres = get_db_backend() == "postgres"
        # GC-PG-QUEUE-LOCK-001 / GC-PG-DEADLOCK-190: claim planet, then player, and never wait
        # for another planet while holding one. Workers and account-wide passes skip a contended
        # scope (the next beat retries); a single-planet pass retries for a bounded time.
        claim_wait_s = (
            _FINISH_CLAIM_WAIT_S if planet_id is not None and not skip_locked_planets else 0.0
        )
        player_claims: Dict[int, bool] = {}

        def _claim_player(uid: int) -> bool:
            if uid not in player_claims:
                player_claims[uid] = _claim_with_retry(
                    lambda: try_claim_player_queue_finish(conn, uid), claim_wait_s
                )
            return player_claims[uid]

        pending: Optional[Dict[int, Set[str]]] = None
        if on_postgres and planet_targets:
            pending = _queue_tables_by_planet(conn, [p for p, _ in planet_targets])
            planet_targets = [t for t in planet_targets if t[0] in pending]

        def _has_rows(pid: int, *tables: str) -> bool:
            # A job added after this look can not be due yet; the next pass sees it.
            return pending is None or not pending[pid].isdisjoint(tables)

        for pid_planet, pid_player in planet_targets:
            if on_postgres or skip_locked_planets:
                if not _claim_with_retry(
                    lambda: try_lock_planet_for_update(conn, pid_planet), claim_wait_s
                ) or not _claim_player(pid_player):
                    result["skipped_locked_planets"].append(int(pid_planet))
                    continue
            if vacation_freezes_account_progress(pid_player, conn=conn):
                continue
            try:
                def _build():
                    return finish_planet_build_jobs(conn, pid_planet, pid_player, float(now))

                n = (
                    _run_finish_step(conn, f"build:{pid_planet}", _build)
                    if run_build and _has_rows(pid_planet, "build_queue")
                    else 0
                )
                if n > 0:
                    result["finished"]["buildings"] += n
                    affected_players.add(pid_player)
                    affected_planets.add(pid_planet)
            except Exception as exc:
                result["ok"] = False
                msg = f"build planet={pid_planet} player={pid_player}: {exc}"
                result["errors"].append(msg)
                logger.exception("queue_engine build finish failed: %s", msg)

            try:
                def _pe():
                    from .planet_evolution.repository import evolution_schema_ready

                    if not evolution_schema_ready(conn):
                        return
                    from .planet_evolution.planet_research import finish_planet_research_jobs
                    from .planet_evolution.ascension import finish_ascension_jobs

                    if run_planet_research:
                        n_pr = finish_planet_research_jobs(conn, pid_planet, float(now))
                        if n_pr > 0:
                            result["finished"]["planet_research"] += n_pr
                            affected_players.add(pid_player)
                            affected_planets.add(pid_planet)
                    if run_ascension:
                        n_as = finish_ascension_jobs(conn, pid_planet, float(now))
                        if n_as > 0:
                            result["finished"]["ascension"] += n_as
                            affected_players.add(pid_player)
                            affected_planets.add(pid_planet)

                if (run_planet_research or run_ascension) and _has_rows(
                    pid_planet, "planet_research_queue", "planet_ascension_queue"
                ):
                    _run_finish_step(conn, f"pe:{pid_planet}", _pe)
            except Exception as exc:
                result["ok"] = False
                msg = f"planet_evolution planet={pid_planet}: {exc}"
                result["errors"].append(msg)
                logger.exception("queue_engine planet evolution finish failed: %s", msg)

            try:
                def _sy():
                    return finish_planet_shipyard_jobs(
                        conn, pid_planet, pid_player, float(now)
                    )

                n_sy = (
                    _run_finish_step(conn, f"sy:{pid_planet}", _sy)
                    if run_shipyard and _has_rows(pid_planet, "shipyard_queue")
                    else 0
                )
                if n_sy > 0:
                    result["finished"]["shipyard"] += n_sy
                    affected_players.add(pid_player)
                    affected_planets.add(pid_planet)
            except Exception as exc:
                result["ok"] = False
                msg = f"shipyard planet={pid_planet}: {exc}"
                result["errors"].append(msg)
                logger.exception("queue_engine shipyard finish failed: %s", msg)

            try:
                def _df():
                    return finish_planet_defense_jobs(
                        conn, pid_planet, pid_player, float(now)
                    )

                n_def = (
                    _run_finish_step(conn, f"def:{pid_planet}", _df)
                    if run_defense and _has_rows(pid_planet, "defense_queue")
                    else 0
                )
                if n_def > 0:
                    result["finished"]["defense"] += n_def
                    affected_players.add(pid_player)
                    affected_planets.add(pid_planet)
            except Exception as exc:
                result["ok"] = False
                msg = f"defense planet={pid_planet}: {exc}"
                result["errors"].append(msg)
                logger.exception("queue_engine defense finish failed: %s", msg)

            try:
                def _tr():
                    return finish_planet_troop_jobs(conn, pid_planet, float(now))

                n_tr = (
                    _run_finish_step(conn, f"troops:{pid_planet}", _tr)
                    if run_troops and _has_rows(pid_planet, "troop_queue")
                    else 0
                )
                if n_tr > 0:
                    result["finished"]["troops"] += n_tr
                    affected_players.add(pid_player)
                    affected_planets.add(pid_planet)
            except Exception as exc:
                result["ok"] = False
                msg = f"troops planet={pid_planet}: {exc}"
                result["errors"].append(msg)
                logger.exception("queue_engine troops finish failed: %s", msg)

        for uid in research_targets:
            if vacation_freezes_account_progress(uid, conn=conn):
                continue
            try:
                def _res():
                    return finish_player_research_jobs(conn, uid, float(now))

                n = _run_finish_step(conn, f"research:{uid}", _res)
                if n > 0:
                    result["finished"]["research"] += n
                    affected_players.add(uid)
            except Exception as exc:
                result["ok"] = False
                msg = f"research user={uid}: {exc}"
                result["errors"].append(msg)
                logger.exception("queue_engine research finish failed: %s", msg)

        try:
            def _fleet():
                from .fleet import fleet_schema_ready, process_fleet_tick

                if not fleet_schema_ready(conn):
                    return
                fleet_player = int(player_id) if player_id is not None else None
                from .live_state import perf_span

                with perf_span("finish_fleet"):
                    fleet_result = process_fleet_tick(
                        player_id=fleet_player, now=float(now), conn=conn
                    )
                result["finished"]["fleet_arrivals"] += int(fleet_result.get("processed_arrivals") or 0)
                result["finished"]["fleet_returns"] += int(fleet_result.get("processed_returns") or 0)
                if fleet_result.get("errors"):
                    for err in fleet_result["errors"]:
                        result["errors"].append(f"fleet: {err}")

            if include_fleet:
                _run_finish_step(conn, "fleet", _fleet)
        except Exception as exc:
            result["ok"] = False
            msg = f"fleet tick: {exc}"
            result["errors"].append(msg)
            logger.exception("queue_engine fleet tick failed: %s", msg)

        try:
            def _reloc():
                from .galaxy import finish_due_relocations, relocation_schema_ready

                if not relocation_schema_ready(conn):
                    return
                reloc_player = int(player_id) if player_id is not None else None
                n_reloc = finish_due_relocations(
                    conn, player_id=reloc_player, now=float(now)
                )
                if n_reloc > 0:
                    result["finished"]["planet_relocations"] += n_reloc
                    if player_id is not None:
                        affected_players.add(int(player_id))
                    elif planet_id is not None:
                        cur = conn.cursor()
                        cur.execute(
                            "SELECT player_id FROM planets WHERE id = ? LIMIT 1;",
                            (int(planet_id),),
                        )
                        prow = cur.fetchone()
                        if prow:
                            affected_players.add(int(prow["player_id"]))
                            affected_planets.add(int(planet_id))

            if include_relocations:
                _run_finish_step(conn, "reloc", _reloc)
        except Exception as exc:
            result["ok"] = False
            msg = f"planet relocation: {exc}"
            result["errors"].append(msg)
            logger.exception("queue_engine planet relocation finish failed: %s", msg)

        try:
            def _scores():
                from .score_events import apply_score_updates_for_players

                # GC-SCORE-PERF-001: finish TX only marks dirty; worker recomputes.
                result["score_updates"] = apply_score_updates_for_players(
                    affected_players,
                    conn=conn,
                    recalc_ranks=False,
                    reason=str(source or "queue_finish"),
                )
                result["rank_recalculated"] = False

            if update_scores and affected_players:
                _run_finish_step(conn, "scores", _scores)
        except Exception as exc:
            result["ok"] = False
            msg = f"score updates: {exc}"
            result["errors"].append(msg)
            logger.exception("queue_engine score updates failed: %s", msg)

        try:
            def _derived():
                account_wide_sync = (
                    int(result["finished"]["research"]) > 0
                    or int(result["finished"]["planet_research"]) > 0
                    or int(result["finished"]["ascension"]) > 0
                )
                if not (affected_planets or (affected_players and account_wide_sync)):
                    return
                from .resources import sync_derived_state_after_queue_finish

                if account_wide_sync:
                    synced = sync_derived_state_after_queue_finish(
                        player_ids=sorted(affected_players),
                        conn=conn,
                        skip_locked=True,
                    )
                else:
                    synced = sync_derived_state_after_queue_finish(
                        planet_ids=sorted(affected_planets),
                        conn=conn,
                        skip_locked=True,
                    )
                result["derived_sync_count"] = int(synced)

            _run_finish_step(conn, "derived", _derived)
        except Exception as exc:
            result["ok"] = False
            msg = f"derived sync: {exc}"
            result["errors"].append(msg)
            logger.exception("queue_engine derived sync failed: %s", msg)

    try:
        if manage_transaction:
            if in_transaction(conn):
                _execute_finish()
            else:
                with _ENGINE_LOCK:
                    begin_write_transaction(conn)
                    _execute_finish()
                    if owns_conn:
                        commit(conn)
        else:
            _execute_finish()

    except Exception as exc:
        if manage_transaction:
            if owns_conn:
                rollback(conn)
            else:
                from .db import recover_aborted_transaction

                recover_aborted_transaction(conn)
        result["ok"] = False
        result["errors"].append(str(exc))
        logger.exception("queue_engine.finish_due_work failed source=%s", source)
        raise
    finally:
        if owns_conn and conn is not None:
            conn.close()

    result["affected_players"] = sorted(affected_players)
    result["affected_planets"] = sorted(affected_planets)
    result["duration_ms"] = int((time.perf_counter() - started) * 1000)
    result.setdefault("skipped_due_to_dedup", False)
    result.setdefault("dedup_scope_key", build_dedup_scope_key(player_id, planet_id))
    return result
