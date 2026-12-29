"""
Genesis Colonies – central configuration from environment variables.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT_DIR / ".env"
ENV_EXAMPLE = ROOT_DIR / ".env.example"
VERSION_FILE = ROOT_DIR / "VERSION"

INSECURE_SECRET_KEYS = frozenset({
    "",
    "change-me-dev-secret",
    "change-me",
    "dev",
    "development",
    "secret",
    "admin",
    "test",
    "changeme",
})


def _load_dotenv() -> None:
    try:
        from dotenv import load_dotenv
        load_dotenv(ENV_FILE, override=False)
    except ImportError:
        if ENV_FILE.exists():
            for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, val = line.partition("=")
                key = key.strip()
                val = val.strip().strip('"').strip("'")
                os.environ.setdefault(key, val)


def _normalize_database_url() -> None:
    """Map DATABASE_URL -> GC_DB_PATH for SQLite deployments."""
    if os.environ.get("GC_DB_PATH", "").strip():
        return
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        legacy = os.environ.get("DATABASE_PATH", "").strip()
        if legacy:
            p = Path(legacy)
            if not p.is_absolute():
                p = ROOT_DIR / p
            os.environ["GC_DB_PATH"] = str(p.resolve())
        return
    if url.startswith("sqlite:///"):
        raw = url[len("sqlite:///"):]
        p = Path(raw)
        if not p.is_absolute() and len(raw) > 1 and raw[1] != ":":
            p = ROOT_DIR / raw
        os.environ["GC_DB_PATH"] = str(p.resolve())
    elif url.startswith("sqlite://"):
        raw = url[len("sqlite://"):]
        p = Path(raw)
        if not p.is_absolute():
            p = ROOT_DIR / raw
        os.environ["GC_DB_PATH"] = str(p.resolve())


def get_app_version() -> str:
    try:
        if VERSION_FILE.exists():
            v = VERSION_FILE.read_text(encoding="utf-8").strip()
            if v:
                return v
    except OSError:
        pass
    return "0.0.0-dev"


def get_deploy_revision() -> str:
    """Return the current source revision from platform metadata, never from git."""
    for key in ("RAILWAY_GIT_COMMIT_SHA", "GC_GIT_SHA", "SOURCE_COMMIT", "GIT_COMMIT"):
        value = str(os.environ.get(key, "") or "").strip()
        if value:
            return value[:128]
    return ""


def is_production() -> bool:
    env = (
        os.environ.get("APP_ENV")
        or os.environ.get("FLASK_ENV")
        or "development"
    ).strip().lower()
    return env in ("production", "prod")


def is_debug_enabled() -> bool:
    val = os.environ.get("FLASK_DEBUG", os.environ.get("DEBUG", "0"))
    return str(val).strip().lower() in ("1", "true", "yes", "on")


def classify_postgres_network_path(database_url: str | None = None) -> str:
    """Classify PostgreSQL transport without exposing credentials or hostnames."""
    raw = str(database_url if database_url is not None else os.environ.get("DATABASE_URL", "")).strip()
    if not raw:
        return "unset"
    try:
        from urllib.parse import urlparse

        parsed = urlparse(raw)
        scheme = str(parsed.scheme or "").lower()
        host = str(parsed.hostname or "").strip().lower()
    except Exception:
        return "unknown"
    if scheme not in ("postgres", "postgresql"):
        return "not_postgres"
    if host in ("localhost", "127.0.0.1", "::1"):
        return "local"
    if host.endswith(".railway.internal") or host == "railway.internal":
        return "railway_private"
    if host.endswith(".proxy.rlwy.net") or host == "proxy.rlwy.net":
        return "railway_public_proxy"
    return "external"


def get_secret_key() -> str:
    return os.environ.get("SECRET_KEY", "").strip()


def get_internal_cron_token() -> str:
    """Bearer token for POST /api/internal/cron/* (ranking + vote re-engagement)."""
    return _env_str("GC_INTERNAL_CRON_TOKEN")


def is_maintenance_worker_sidecar_enabled() -> bool:
    """
    GC-PERF-PROD-002: run ``run_maintenance_bag`` in a sibling OS process.

    Default off (dev / flask run keep in-process embedded cron when enabled).
    Production docker-entrypoint sets ``GC_MAINTENANCE_WORKER=1`` unless ops
    explicitly sets ``GC_MAINTENANCE_WORKER=0`` to keep the old in-thread cron.
    """
    raw = os.environ.get("GC_MAINTENANCE_WORKER", "").strip().lower()
    return raw in ("1", "true", "yes", "on")


def is_embedded_cron_enabled() -> bool:
    """
    In-process maintenance loop on the web service (Railway SQLite — no external cron).

    Default: on in production, off otherwise. Override with GC_EMBEDDED_CRON=0|1.

    GC-PERF-PROD-002: when the maintenance sidecar owns the bag
    (``is_maintenance_worker_sidecar_enabled``), in-process cron stays off so
    gunicorn does not share GIL/CPU with the maintenance loop.
    """
    if is_maintenance_worker_sidecar_enabled():
        return False
    raw = os.environ.get("GC_EMBEDDED_CRON", "").strip().lower()
    if raw in ("0", "false", "no", "off"):
        return False
    if raw in ("1", "true", "yes", "on"):
        return True
    return is_production()


def get_embedded_cron_interval_sec() -> float:
    """Seconds between embedded maintenance ticks (fleet ~60s; ranking/vote self-throttle)."""
    return _env_float("GC_EMBEDDED_CRON_SEC", 60.0, minimum=15.0, maximum=3600.0)


def is_embedded_backup_enabled() -> bool:
    """Daily SQLite copy under <db-parent>/backups/ — default on with maintenance in production."""
    raw = os.environ.get("GC_EMBEDDED_BACKUP", "").strip().lower()
    if raw in ("0", "false", "no", "off"):
        return False
    if raw in ("1", "true", "yes", "on"):
        return True
    # GC-PERF-PROD-002: sidecar owns the bag (incl. backup); treat like embedded cron.
    return is_embedded_cron_enabled() or is_maintenance_worker_sidecar_enabled()


def get_embedded_backup_keep() -> int:
    """How many dated SQLite backup files to retain."""
    return _env_int("GC_EMBEDDED_BACKUP_KEEP", 7, minimum=1)


def is_game_worker_primary() -> bool:
    """
    GC-PERF-WORKER-001: when true, periodic poll queue-finish is disabled.

    Due jobs still finish on poll as a safety net; the external game worker
    (HTTP cron / scripts/run_game_worker.py) owns the regular finish cadence.
    """
    val = os.environ.get("GC_GAME_WORKER_PRIMARY", "0")
    return str(val).strip().lower() in ("1", "true", "yes", "on")


def get_resource_persist_interval_sec() -> float:
    """
    GC-PERF-RES-001: minimum idle seconds before poll may persist projected resources.

    Default 600s (was hardcoded 120). Writes still happen on queue finish / fleet dirty.
    """
    return _env_float("GC_RESOURCE_PERSIST_SEC", 600.0, minimum=30.0, maximum=86_400.0)


def get_definition_cache_ttl_sec() -> float:
    """GC-PERF-CACHE-001: process-local definition cache TTL."""
    return _env_float("GC_DEFINITION_CACHE_TTL_SEC", 300.0, minimum=1.0, maximum=86_400.0)


def get_redis_url() -> str:
    """Optional Redis URL for ephemeral cache (never source of truth)."""
    return (os.environ.get("GC_REDIS_URL") or os.environ.get("REDIS_URL") or "").strip()


def _env_int(name: str, default: int, *, minimum: int = 1) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return max(minimum, int(raw))
    except ValueError:
        return default


def get_gunicorn_workers() -> int:
    """
    Canonical Gunicorn worker policy.

    SQLite remains single-worker by default. PostgreSQL defaults to two workers
    so one slow request cannot head-of-line block every game interaction.
    In production PostgreSQL, legacy GUNICORN_WORKERS=1 is floored to 2; higher
    explicit overrides remain supported.
    """
    backend = os.environ.get("GC_DB_BACKEND", "sqlite").strip().lower()
    default = 1 if backend == "sqlite" else 2
    workers = _env_int("GUNICORN_WORKERS", default, minimum=1)
    if backend in ("postgres", "postgresql") and is_production():
        return max(2, workers)
    return workers


def is_command_map_dev_mode() -> bool:
    """When True, Command Map shows DEV PREVIEW badge and disclaimer (GC-597D)."""
    val = os.environ.get("GC_COMMAND_MAP_DEV_MODE", "0")
    return str(val).strip().lower() in ("1", "true", "yes", "on")


def is_command_map_accessible(*, dev_query: str | None = None) -> bool:
    """Command Map is dev-only unless env flag or ?dev=1 (GC-593)."""
    if is_command_map_dev_mode():
        return True
    dev = str(dev_query or "").strip().lower()
    return dev in ("1", "true", "yes", "on")


def _env_str(name: str) -> str:
    val = str(os.environ.get(name) or "").strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
        val = val[1:-1].strip()
    return val


def get_discord_support_webhook_url() -> str:
    """Optional webhook for #ticket-feed (GC-656). Never commit the URL."""
    return _env_str("DISCORD_SUPPORT_WEBHOOK_URL")


def get_discord_bot_token() -> str:
    """Bot token for Discord API (forum threads). Never commit."""
    return _env_str("DISCORD_BOT_TOKEN")


def get_discord_support_forum_channel_id() -> str:
    """Forum channel ID for ingame support tickets (#tickets)."""
    return _env_str("DISCORD_SUPPORT_FORUM_CHANNEL_ID")


def get_discord_user_agent() -> str:
    custom = _env_str("DISCORD_USER_AGENT")
    if custom:
        return custom
    return "Genesis-Colonies/1.0 (+https://www.genesis-colonies.de)"


def get_discord_support_forum_tag_id(tag_key: str) -> str:
    """
    Forum tag snowflake by logical key: cheater, payments, anything, in_progress, done.
    Env: DISCORD_SUPPORT_TAG_CHEATER, DISCORD_SUPPORT_TAG_PAYMENTS, etc.
    """
    key = str(tag_key or "").strip().lower().replace("-", "_")
    env_name = f"DISCORD_SUPPORT_TAG_{key.upper()}"
    return _env_str(env_name)


def get_public_base_url() -> str:
    """Canonical public site URL for browser-facing links and auth/payment returns."""
    base = str(os.environ.get("PUBLIC_BASE_URL") or os.environ.get("GC_PUBLIC_URL") or "").strip()
    return base.rstrip("/")


def _normalize_public_host(value: str) -> str:
    """Return a lowercase hostname from a host or URL, without a port."""
    raw = str(value or "").strip()
    if not raw:
        return ""
    try:
        parsed = urlsplit(raw if "://" in raw else f"//{raw}")
        return str(parsed.hostname or "").strip().lower().rstrip(".")
    except (TypeError, ValueError):
        return ""


def get_canonical_public_host() -> str:
    """Hostname owned by PUBLIC_BASE_URL."""
    return _normalize_public_host(get_public_base_url())


def get_public_alias_hosts() -> tuple[str, ...]:
    """
    Browser-facing aliases that must never own an independent login session.

    Example production authority value:
      GC_PUBLIC_ALIAS_HOSTS=www.genesis-colonies.de,genesis-colonies.com

    API/postback routes are intentionally not redirected by the app hook so
    third-party callbacks can keep using a historical alias while browser
    traffic is consolidated onto PUBLIC_BASE_URL.
    """
    raw = _env_str("GC_PUBLIC_ALIAS_HOSTS")
    if not raw:
        return ()
    hosts: list[str] = []
    seen: set[str] = set()
    for item in raw.replace(";", ",").split(","):
        host = _normalize_public_host(item)
        if host and host not in seen:
            seen.add(host)
            hosts.append(host)
    return tuple(hosts)


def canonical_public_redirect_target(
    *,
    request_host: str,
    path: str,
    query_string: str = "",
) -> str:
    """Build the canonical browser URL for a configured alias, else empty."""
    req_path = str(path or "/")
    if req_path in {"/health", "/healthz"} or req_path.startswith("/api/"):
        return ""

    incoming = _normalize_public_host(request_host)
    canonical = get_public_base_url()
    canonical_host = get_canonical_public_host()
    if not incoming or not canonical or not canonical_host:
        return ""
    if incoming == canonical_host or incoming not in set(get_public_alias_hosts()):
        return ""
    parsed = urlsplit(canonical)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return ""
    if not req_path.startswith("/"):
        req_path = f"/{req_path}"
    target = f"{parsed.scheme}://{parsed.netloc}{req_path}"
    query = str(query_string or "")
    return f"{target}?{query}" if query else target


def canon_shop_host(host: str) -> str:
    """Normalize shop host: lowercase, strip port, treat www as apex."""
    h = (host or "").strip().lower().split(":")[0]
    if h.startswith("www."):
        return h[4:]
    return h


def public_shop_host() -> str:
    """Host part of PUBLIC_BASE_URL (empty if unset)."""
    from urllib.parse import urlparse

    return canon_shop_host(urlparse(get_public_base_url() or "").netloc)


def get_canonical_shop_url() -> str:
    """Official /shop URL for live PayPal host redirects."""
    base = get_public_base_url()
    if base:
        return f"{base.rstrip('/')}/shop"
    return "/shop"


def resolve_shop_checkout_base_url(
    *,
    request_url_root: str,
    paypal_live: bool,
) -> str:
    """
    Absolute site base for PayPal/Stripe return + cancel URLs.

    Live: always PUBLIC_BASE_URL when set (provider must return to prod).
    Sandbox/dev: prefer the request host when PUBLIC_BASE_URL points elsewhere
    (local .env often still has production PUBLIC_BASE_URL).
    """
    from urllib.parse import urlparse

    req = (request_url_root or "").strip().rstrip("/")
    pub = get_public_base_url()
    if paypal_live:
        return pub or req
    if not pub:
        return req
    pub_host = canon_shop_host(urlparse(pub).netloc)
    req_host = canon_shop_host(urlparse(req).netloc)
    if pub_host and req_host and pub_host != req_host:
        return req
    return pub


def session_cookie_domain() -> str | None:
    """
    Optional shared cookie domain (apex ↔ www after PayPal return).

    Only when explicitly set via GC_SESSION_COOKIE_DOMAIN / SESSION_COOKIE_DOMAIN.
    Never auto-derive from PUBLIC_BASE_URL — flipping Domain mid-flight creates
    duplicate session cookies and empty carts (Flask #5462).
    """
    explicit = _env_str("GC_SESSION_COOKIE_DOMAIN") or _env_str("SESSION_COOKIE_DOMAIN")
    if not explicit:
        return None
    if explicit.startswith(".") or explicit == "localhost":
        return explicit
    return f".{explicit.lstrip('.')}"


def is_shop_enabled() -> bool:
    """EPIC-23 kill-switch for real-money shop checkout."""
    val = os.environ.get("SHOP_ENABLED", "0")
    return str(val).strip().lower() in ("1", "true", "yes", "on")


def dev_first(name: str) -> bool:
    """A switch that is on by itself in the DEV universe only: ``name`` = ``on`` | ``off``. Read per call.

    Any other universe keeps what its players know until the owner sets an explicit ``on``.
    """
    raw = str(os.environ.get(name, "") or "").strip().lower()
    if raw:
        return raw in ("1", "true", "yes", "on")
    return (str(os.environ.get("GC_UNIVERSE_KEY", "") or "").strip().lower() or "dev") == "dev"


def dna_lab_enabled() -> bool:
    """Trait atlas, trait overview and the paid DNA analysis on the planet page: ``GC_DNA_LAB``."""
    return dev_first("GC_DNA_LAB")


def combat_types_enabled() -> bool:
    """GC-COMBAT-TYPES-001 feature flag: ``GC_COMBAT_TYPES`` = ``off`` (default) | ``on``.

    Read per call, so a restart with a new value is the kill switch. ``off``: nothing is stored,
    read or shown, and every fight (also of fleets sent while it was on) runs as before.
    """
    raw = str(os.environ.get("GC_COMBAT_TYPES", "off") or "off").strip().lower()
    return raw in ("1", "true", "yes", "on")


def combat_honor_mode() -> str:
    """GC-COMBAT-HONOR-001 feature flag: ``GC_COMBAT_HONOR`` = ``off`` (default) | ``test`` | ``on``.

    Read per call. ``test`` limits it to attackers in ``GC_COMBAT_HONOR_USER_IDS`` (comma separated).
    """
    raw = str(os.environ.get("GC_COMBAT_HONOR", "off") or "off").strip().lower()
    if raw in ("1", "true", "yes", "on", "all"):
        return "on"
    if raw in ("test", "allowlist", "beta"):
        return "test"
    return "off"


def is_combat_honor_enabled_for(player_id: int | None = None) -> bool:
    mode = combat_honor_mode()
    if mode != "test" or player_id is None:
        return mode == "on"
    raw = str(os.environ.get("GC_COMBAT_HONOR_USER_IDS", "") or "").replace(";", ",")
    return str(int(player_id)) in {part.strip() for part in raw.split(",")}


def fleet_evade_mode() -> str:
    """GC-FLEET-EVADE-001 feature flag: ``GC_FLEET_EVADE`` = ``off`` (default) | ``test`` | ``on``.

    Read per call. ``test`` limits it to defenders in ``GC_FLEET_EVADE_USER_IDS`` (comma separated).
    """
    raw = str(os.environ.get("GC_FLEET_EVADE", "off") or "off").strip().lower()
    if raw in ("1", "true", "yes", "on", "all"):
        return "on"
    if raw in ("test", "allowlist", "beta"):
        return "test"
    return "off"


def is_fleet_evade_enabled_for(player_id: int | None = None) -> bool:
    mode = fleet_evade_mode()
    if mode != "test" or player_id is None:
        return mode == "on"
    raw = str(os.environ.get("GC_FLEET_EVADE_USER_IDS", "") or "").replace(";", ",")
    return str(int(player_id)) in {part.strip() for part in raw.split(",")}


def reserve_next_purchase_mode() -> str:
    """GC-RESERVE-001 feature flag for the building reservation: ``off`` | ``test`` | ``on``.

    ``GC_RESERVE_NEXT_PURCHASE`` is read per call, so a restart with a new value is the kill switch.
    Default ``off``: no route arms, no worker starts, the autoplay guard stays silent and every armed
    row (if any) is simply left to expire. ``test`` limits it to the accounts in
    ``GC_RESERVE_NEXT_PURCHASE_USER_IDS`` (comma separated player ids); ``on`` is everyone.
    """
    raw = str(os.environ.get("GC_RESERVE_NEXT_PURCHASE", "off") or "off").strip().lower()
    if raw in ("1", "true", "yes", "on", "all"):
        return "on"
    if raw in ("test", "allowlist", "beta"):
        return "test"
    return "off"


def reserve_next_purchase_user_ids() -> frozenset[int]:
    ids: set[int] = set()
    for part in str(os.environ.get("GC_RESERVE_NEXT_PURCHASE_USER_IDS", "") or "").replace(";", ",").split(","):
        part = part.strip()
        if part.isdigit():
            ids.add(int(part))
    return frozenset(ids)


def is_reserve_next_purchase_enabled_for(player_id: int | None = None) -> bool:
    mode = reserve_next_purchase_mode()
    if mode == "on":
        return True
    if mode == "test" and player_id is not None:
        return int(player_id) in reserve_next_purchase_user_ids()
    return False


def shop_success_url(*, checkout_base: str | None = None) -> str:
    explicit = _env_str("SHOP_SUCCESS_URL")
    if explicit:
        return explicit
    base = (checkout_base or get_public_base_url() or "").rstrip("/")
    return f"{base}/shop/return" if base else "/shop/return"


def shop_cancel_url(*, checkout_base: str | None = None) -> str:
    explicit = _env_str("SHOP_CANCEL_URL")
    if explicit:
        return explicit
    base = (checkout_base or get_public_base_url() or "").rstrip("/")
    return f"{base}/shop?cancelled=1" if base else "/shop?cancelled=1"


def is_action_perf_debug_enabled() -> bool:
    """GC-841: optional action latency profiling (server logs + client console)."""
    val = os.environ.get("GC_PERF_DEBUG", "0")
    return str(val).strip().lower() in ("1", "true", "yes", "on")


def is_nav_perf_debug_enabled() -> bool:
    """GC-PERF-002: browser PJAX navigation timing (console, debug only)."""
    val = os.environ.get("GC_NAV_PERF_DEBUG", "0")
    return str(val).strip().lower() in ("1", "true", "yes", "on")


def is_ssr_perf_debug_enabled() -> bool:
    """GC-853: optional SSR page render profiling (server logs only)."""
    val = os.environ.get("GC_SSR_PERF_DEBUG", "0")
    return str(val).strip().lower() in ("1", "true", "yes", "on")


def _env_float(
    name: str,
    default: float,
    *,
    minimum: float = 0.0,
    maximum: float = 1.0,
) -> float:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return min(maximum, max(minimum, float(raw)))
    except ValueError:
        return default


def is_request_perf_debug_enabled() -> bool:
    """GC-PERF-REQUEST-TRACE: global slow-request profiling (server logs only)."""
    if is_action_perf_debug_enabled():
        return True
    val = os.environ.get("GC_REQUEST_PERF_DEBUG", "0")
    return str(val).strip().lower() in ("1", "true", "yes", "on")


def get_request_perf_slow_ms() -> float:
    """Minimum total_ms before emitting a slow-request log line."""
    # Prefer shared GC_PERF_SLOW_MS when set; keep REQUEST alias.
    if os.environ.get("GC_PERF_SLOW_MS") is not None:
        return _env_float("GC_PERF_SLOW_MS", 500.0, minimum=0.0, maximum=600_000.0)
    return _env_float("GC_REQUEST_PERF_SLOW_MS", 500.0, minimum=0.0, maximum=600_000.0)


def get_request_perf_sample() -> float:
    """Fraction of requests to measure detail spans (0.0–1.0)."""
    return _env_float("GC_REQUEST_PERF_SAMPLE", 1.0, minimum=0.0, maximum=1.0)


def is_perf_intel_enabled() -> bool:
    """GC-PERF-AUTO: always-on in-memory performance aggregator (default on)."""
    val = os.environ.get("GC_PERF_INTEL", "1")
    return str(val).strip().lower() not in ("0", "false", "no", "off")


def get_perf_intel_sample() -> float:
    """Detail span/SQL sample rate for perf intel (0.0–1.0). Default 1.0."""
    return _env_float("GC_PERF_INTEL_SAMPLE", 1.0, minimum=0.0, maximum=1.0)


def get_perf_slow_query_ms() -> float:
    """Slow-query threshold for DB profiler (ms)."""
    return _env_float("GC_PERF_SLOW_QUERY_MS", 100.0, minimum=0.0, maximum=600_000.0)


def get_perf_budgets() -> dict[str, float]:
    """
    GC-PERF-CORE-001: hard performance budgets (see docs/GC_PERF_CORE.md).

    Used by request-perf logging and scripts/perf_baseline.py.
    Env overrides: GC_PERF_BUDGET_<KEY> (e.g. GC_PERF_BUDGET_DIET_POLL_MS=40).
    """
    defaults: dict[str, float] = {
        "pjax_ssr_ms": 100.0,
        "pjax_html_bytes": 220_000.0,  # GC-PERF-PJAX-BYTES-HEAVY-001 soft ceiling for heavy mains
        "action_ms": 120.0,
        "diet_poll_ms": 40.0,
        "diet_payload_bytes": 15_360.0,  # 15 KB
        "definition_lookup_ms": 1.0,
        "diet_sql_count": 5.0,
        "diet_sql_write_count": 0.0,
    }
    out: dict[str, float] = {}
    for key, default in defaults.items():
        env_key = "GC_PERF_BUDGET_" + key.upper()
        out[key] = _env_float(env_key, default, minimum=0.0, maximum=10_000_000.0)
    return out


def is_perf_budget_assert_enabled() -> bool:
    """When set, tests may fail on budget misses (never on by default in prod)."""
    val = os.environ.get("GC_PERF_BUDGET_ASSERT", "0")
    return str(val).strip().lower() in ("1", "true", "yes", "on")


def get_client_runtime_config() -> dict[str, int | bool]:
    """
    Client poll intervals (ms) injected into templates as GC_CLIENT_CONFIG.

    Production defaults are slower to reduce SQLite lock pressure on small hosts.
    Override: GC_POLL_ACTIVE_MS, GC_POLL_IDLE_MS, GC_POLL_HIDDEN_MS.
    """
    if is_production():
        defaults = {
            "poll_active_ms": 5000,  # GC-PERF-STATE-004: closer to server finish cadence
            "poll_idle_ms": 12000,
            "poll_hidden_ms": 30000,
        }
    else:
        defaults = {
            "poll_active_ms": 3000,
            "poll_idle_ms": 5000,
            "poll_hidden_ms": 15000,
        }
    return {
        "poll_active_ms": _env_int("GC_POLL_ACTIVE_MS", defaults["poll_active_ms"], minimum=2000),
        "poll_idle_ms": _env_int("GC_POLL_IDLE_MS", defaults["poll_idle_ms"], minimum=3000),
        "poll_hidden_ms": _env_int("GC_POLL_HIDDEN_MS", defaults["poll_hidden_ms"], minimum=10000),
        "command_map_dev_mode": is_command_map_dev_mode(),
        "action_perf_debug": is_action_perf_debug_enabled(),
        "nav_perf_debug": is_nav_perf_debug_enabled(),
    }



def _network_env_truthy(name: str) -> bool:
    return _env_str(name).lower() in ("1", "true", "yes", "on")


_NETWORK_UNIVERSE_KEY_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")


def _network_universe_keys() -> tuple[str, ...]:
    authority = (_env_str("GC_NETWORK_AUTHORITY_KEY") or "dev").lower()
    raw = _env_str("GC_NETWORK_UNIVERSES") or "uni1"
    keys: list[str] = []
    seen: set[str] = set()
    for item in raw.replace(";", ",").split(","):
        key = item.strip().lower()
        if not key or key == authority or key in seen:
            continue
        if _NETWORK_UNIVERSE_KEY_RE.fullmatch(key):
            seen.add(key)
            keys.append(key)
    return tuple(keys)


def _network_url_for_key(key: str, *, authority: str, authority_url: str) -> str:
    k = str(key or "").strip().lower()
    if not _NETWORK_UNIVERSE_KEY_RE.fullmatch(k):
        return ""
    if k == authority:
        return authority_url.rstrip("/")
    token = k.upper().replace("-", "_")
    explicit = _env_str(f"GC_NETWORK_{token}_URL")
    if explicit:
        return explicit.rstrip("/")
    domain = (_env_str("GC_NETWORK_DOMAIN") or "genesis-colonies.com").strip().lower().strip(".")
    if re.fullmatch(r"uni\d+", k) and domain:
        return f"https://{k}.{domain}"
    return ""


def _validate_network_runtime_config() -> list[str]:
    """Fail closed for production multi-universe deployments."""
    network_names = (
        "GC_UNIVERSE_KEY",
        "GC_NETWORK_AUTHORITY_KEY",
        "GC_NETWORK_AUTHORITY_URL",
        "GC_NETWORK_AUTH_SECRET",
        "GC_NETWORK_DOMAIN",
        "GC_NETWORK_UNIVERSES",
        "GC_NETWORK_UNI1_URL",
        "GC_NETWORK_UNI1_OPEN",
    )
    if not any(os.environ.get(name) is not None for name in network_names) and not any(
        name.startswith("GC_NETWORK_") for name in os.environ
    ):
        return []

    errors: list[str] = []
    universe = (_env_str("GC_UNIVERSE_KEY") or "dev").lower()
    authority = (_env_str("GC_NETWORK_AUTHORITY_KEY") or "dev").lower()
    authority_url = _env_str("GC_NETWORK_AUTHORITY_URL")
    secret = _env_str("GC_NETWORK_AUTH_SECRET")
    configured_universes = _network_universe_keys()
    universe_urls = {
        key: _network_url_for_key(key, authority=authority, authority_url=authority_url)
        for key in configured_universes
    }
    current_open = (
        True
        if universe == authority
        else _network_env_truthy(f"GC_NETWORK_{universe.upper().replace('-', '_')}_OPEN")
    )

    if not _env_str("GC_UNIVERSE_KEY"):
        errors.append(
            "Genesis Network is configured in production but GC_UNIVERSE_KEY is not explicit."
        )

    if universe != authority and universe not in configured_universes:
        errors.append(
            "GC_UNIVERSE_KEY must be listed in GC_NETWORK_UNIVERSES on non-authority services "
            f"(universe={universe})."
        )

    if len(secret) < 32:
        errors.append(
            "Genesis Network production requires GC_NETWORK_AUTH_SECRET with at least 32 characters."
        )

    if not authority_url.lower().startswith("https://"):
        errors.append(
            "Genesis Network production requires an explicit HTTPS GC_NETWORK_AUTHORITY_URL."
        )

    all_urls = {authority: authority_url, **universe_urls}
    all_hosts: dict[str, str] = {}
    for key, url in all_urls.items():
        if not str(url or "").lower().startswith("https://"):
            token = key.upper().replace("-", "_")
            errors.append(
                f"Universe {key} requires an explicit HTTPS GC_NETWORK_{token}_URL "
                "or the GC_NETWORK_DOMAIN naming convention."
            )
            continue
        host = _normalize_public_host(url)
        if not host:
            errors.append(f"Universe {key} has an invalid public URL.")
            continue
        previous = all_hosts.get(host)
        if previous and previous != key:
            errors.append(
                f"Genesis Network universe hosts must be distinct ({previous} and {key} both use {host})."
            )
        else:
            all_hosts[host] = key

    public_base_url = get_public_base_url()
    public_host = get_canonical_public_host()

    if not public_base_url.lower().startswith("https://") or not public_host:
        errors.append(
            "Genesis Network production requires PUBLIC_BASE_URL to be an explicit HTTPS origin."
        )

    expected_public_url = _network_url_for_key(
        universe,
        authority=authority,
        authority_url=authority_url,
    )
    expected_public_host = _normalize_public_host(expected_public_url)
    if expected_public_host and public_host and public_host != expected_public_host:
        errors.append(
            "PUBLIC_BASE_URL host must match the configured URL for GC_UNIVERSE_KEY "
            f"(universe={universe}, public={public_host}, expected={expected_public_host})."
        )

    aliases = set(get_public_alias_hosts())
    if public_host and public_host in aliases:
        errors.append(
            "GC_PUBLIC_ALIAS_HOSTS must not contain the PUBLIC_BASE_URL host."
        )

    if universe != authority and current_open:
        maintenance_ready = (
            is_maintenance_worker_sidecar_enabled() or is_embedded_cron_enabled()
        )
        if not maintenance_ready:
            errors.append(
                "Open non-authority universes require GC_MAINTENANCE_WORKER=1 "
                "or GC_EMBEDDED_CRON=1 so fleet/live-ops maintenance cannot stall."
            )

    if universe == "uni1" and current_open:
        speed_profile = _env_str("GC_UNIVERSE_SPEED_PROFILE").lower()
        if speed_profile not in ("x1", "custom"):
            errors.append(
                "UNI 1 requires GC_UNIVERSE_SPEED_PROFILE=x1 or custom."
            )

        if _env_str("GC_ENDGAME_ECONOMY_MODE").lower() != "active":
            errors.append(
                "UNI 1 launch requires GC_ENDGAME_ECONOMY_MODE=active."
            )
        if _env_str("GC_ENDGAME_PRODUCTION_PIVOT") != "120":
            errors.append(
                "UNI 1 launch requires GC_ENDGAME_PRODUCTION_PIVOT=120."
            )
        if _env_str("GC_ENDGAME_PRODUCTION_TAIL_POWER") != "3":
            errors.append(
                "UNI 1 launch requires GC_ENDGAME_PRODUCTION_TAIL_POWER=3."
            )

        if _env_str("GC_NETWORK_START_RESOURCE_MULTIPLIER") != "10":
            errors.append(
                "UNI 1 launch requires GC_NETWORK_START_RESOURCE_MULTIPLIER=10."
            )
        if _env_str("GC_NETWORK_START_TIMEKEEPER_SECONDS") != "259200":
            errors.append(
                "UNI 1 launch requires GC_NETWORK_START_TIMEKEEPER_SECONDS=259200."
            )

        if _network_env_truthy("GC_INACTIVE_AUTOPLAY_ENABLED"):
            errors.append(
                "UNI 1 launch requires GC_INACTIVE_AUTOPLAY_ENABLED=0."
            )
        if _network_env_truthy("GC_PIRATE_AI_ENABLED"):
            errors.append(
                "UNI 1 launch requires GC_PIRATE_AI_ENABLED=0."
            )

        if not _network_env_truthy("SHOP_ENABLED"):
            errors.append("UNI 1 launch requires SHOP_ENABLED=1.")
        if _env_str("PAYPAL_MODE").lower() != "live":
            errors.append("UNI 1 launch requires PAYPAL_MODE=live.")
        for paypal_name in (
            "PAYPAL_CLIENT_ID",
            "PAYPAL_CLIENT_SECRET",
            "PAYPAL_WEBHOOK_ID",
        ):
            if not _env_str(paypal_name):
                errors.append(f"UNI 1 launch requires {paypal_name}.")

        try:
            from game.mine_evolution.ruleset import ASCENSION_RULESET

            if ASCENSION_RULESET != "nodebuster-v1":
                errors.append(
                    "UNI 1 launch requires Nodebuster mine Ascension ruleset "
                    "(ASCENSION_RULESET=nodebuster-v1)."
                )
        except Exception:
            errors.append(
                "UNI 1 launch requires the Nodebuster mine Ascension ruleset."
            )

    return errors


def validate_config(*, strict: bool | None = None) -> list[str]:
    """
    Validate environment. Returns list of error strings (empty = OK).
    strict=True in production; strict=False logs warnings only in dev.
    """
    if strict is None:
        strict = is_production()

    errors: list[str] = []
    warnings: list[str] = []

    secret = get_secret_key()
    if not secret:
        msg = "SECRET_KEY is not set. Set a long random value in .env"
        if strict:
            errors.append(msg)
        else:
            warnings.append(msg + " (using ephemeral key for this process)")

    elif secret.lower() in INSECURE_SECRET_KEYS:
        msg = "SECRET_KEY is an insecure default. Change it before production."
        if strict:
            errors.append(msg)
        else:
            warnings.append(msg)

    if is_production() and is_debug_enabled():
        msg = "FLASK_DEBUG/DEBUG must be off in production (APP_ENV=production)."
        if strict:
            errors.append(msg)
        else:
            warnings.append(msg)

    backend = os.environ.get("GC_DB_BACKEND", "sqlite").strip().lower()
    if backend not in ("sqlite", "postgres"):
        errors.append(f"Unsupported GC_DB_BACKEND: {backend}")

    if backend == "postgres":
        db_url = os.environ.get("DATABASE_URL", "").strip()
        if not db_url:
            errors.append(
                "GC_DB_BACKEND=postgres requires DATABASE_URL=postgresql://…"
            )
        else:
            try:
                import psycopg  # noqa: F401
                import psycopg_pool  # noqa: F401
            except ImportError:
                errors.append(
                    "GC_DB_BACKEND=postgres requires: pip install 'psycopg[binary]' psycopg_pool"
                )
        # Cutover guard: never silently run production on Postgres.
        if is_production():
            allow_prod = os.environ.get("GC_ALLOW_POSTGRES_PROD", "").strip().lower() in (
                "1",
                "true",
                "yes",
                "on",
            )
            if not allow_prod:
                errors.append(
                    "GC_DB_BACKEND=postgres is blocked in production until cutover. "
                    "Set GC_DB_BACKEND=sqlite (and GC_DB_PATH=/data/game.db). "
                    "Only set GC_ALLOW_POSTGRES_PROD=1 for an intentional Postgres cutover."
                )

    if is_production():
        errors.extend(_validate_network_runtime_config())

    if strict and is_production():
        db_url = os.environ.get("DATABASE_URL", "").strip().lower()
        if backend == "sqlite" and (
            db_url.startswith("postgres://") or db_url.startswith("postgresql://")
        ):
            warnings.append(
                "DATABASE_URL points to PostgreSQL but GC_DB_BACKEND=sqlite — "
                "Postgres URL is ignored. Set GC_DB_BACKEND=postgres to use it, "
                "or unset DATABASE_URL for SQLite-only deploys."
            )
        if backend == "postgres":
            network_path = classify_postgres_network_path(db_url)
            if network_path == "railway_public_proxy":
                warnings.append(
                    "DATABASE_URL uses Railway's public PostgreSQL proxy. "
                    "Use the Postgres service private DATABASE_URL for production "
                    "to avoid per-query network latency on SQL-heavy game pages."
                )
        if not get_internal_cron_token():
            warnings.append(
                "GC_INTERNAL_CRON_TOKEN is not set — ranking HTTP cron "
                "(POST /api/internal/cron/ranking) is disabled."
            )

    for w in warnings:
        print(f"[GC config] WARNING: {w}", file=sys.stderr)

    return errors


def init_config() -> None:
    """Load .env and normalize paths. Call once at process start."""
    _load_dotenv()
    _normalize_database_url()
    if not is_production():
        try:
            from game.discord_auth import discord_oauth_configured

            if not discord_oauth_configured():
                print(
                    "[GC config] Discord OAuth disabled — set DISCORD_CLIENT_ID and "
                    "DISCORD_CLIENT_SECRET in .env (optional: DISCORD_REDIRECT_URI or PUBLIC_BASE_URL).",
                    file=sys.stderr,
                )
        except Exception:
            pass
