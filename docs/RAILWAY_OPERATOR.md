# Railway Operator Guide — Genesis Colonies Production

Operator-only runbook for `www.genesis-colonies.de` (Railway service `genesis-colonies`).  
Not a public self-hosting guide. Code deploy path: [`.railway/railway.ts`](../.railway/railway.ts) + [`Dockerfile`](../Dockerfile) + [`scripts/docker-entrypoint.sh`](../scripts/docker-entrypoint.sh).

---

## What is automatic (no external cron)

| Concern | How it runs |
|---------|-------------|
| Migrations | Entrypoint `python migrate.py` on every deploy start |
| Ranking / fleet / vote / account deletions | **Embedded cron** inside the web process (`GC_EMBEDDED_CRON`, default on in production) |
| SQLite backups | Daily online copy to `/data/backups/game-YYYYMMDD.db` (keep 7) |
| Health gate on deploy | `/healthz` via `.railway/railway.ts` |
| Noise deploys | `watchPatterns` skip docs/tests/.cursor |
| CI gate | GitHub Actions workflow `.github/workflows/ci.yml` — enable **Wait for CI** once in Railway UI |

**Do not** set Railway `cronSchedule` on the web service (that model expects the process to exit).  
**Do not** add a second Railway service for SQLite workers (volume is service-bound).

HTTP endpoints `POST /api/internal/cron/*` remain for manual/force runs (`GC_INTERNAL_CRON_TOKEN`).

---

## Architecture constraints (do not override in UI)

| Setting | Required value | Why |
|---------|----------------|-----|
| Builder | Dockerfile (`.railway/railway.ts`) | Reproducible prod image |
| Healthcheck | `/healthz`, timeout 180s | Deploy gate |
| Start | Dockerfile `CMD` → entrypoint | Migrate-on-start needs volume |
| `preDeployCommand` | **Unset** | Pre-deploy container has **no** volume mount |
| `cronSchedule` | **Unset** on web | Would break the always-on gunicorn process |
| Replicas | **1** | Volume + SQLite single-writer |
| Serverless / scale-to-zero | **Off** | Game + embedded cron must stay warm |
| `GUNICORN_WORKERS` | **1** (SQLite) | Multi-worker not used on SQLite production |
| `GUNICORN_WORKER_CLASS` | **gthread** (default) | GC-PROD-SQLITE-STALL-001: sync sqlite must not freeze the whole HTTP process. Galaxy live WS push is **off** under gthread (`ws_long_lived_safe`); client uses existing polling. Set `gevent` only if you intentionally want live WS push and accept event-loop stall risk |
| `GUNICORN_THREADS` | **4** (with gthread) | Entrypoint passes `--threads`; never use threads=1 as a fake gthread |
| Separate ranking worker service | **Do not create** | Volume is service-bound |

---

## One-time Railway / DNS checklist

Still manual (platform/registrar) — do once, then push-to-deploy is enough:

### 1. DNS & domains

- [ ] `dev.genesis-colonies.com` is the **canonical DEV/browser/auth origin** and is healthy on Railway.
- [ ] `www.genesis-colonies.de` stays attached to the authority service for old bookmarks/users.
- [ ] `genesis-colonies.com` stays attached to the authority service as the stable public/toplist entry URL.
- [ ] `GC_PUBLIC_ALIAS_HOSTS=www.genesis-colonies.de,genesis-colonies.com` on the authority service.
- [ ] Browser traffic hitting either legacy alias redirects with HTTP 308 to the same path/query on `dev.genesis-colonies.com` **before session/auth hooks run**.
- [ ] `/api/*` is deliberately exempt from alias redirects so existing vote/payment postbacks keep working.
- [ ] `PUBLIC_BASE_URL=https://dev.genesis-colonies.com`.
- [ ] New Discord OAuth / payment return URLs use the canonical DEV origin; legacy browser return URLs may redirect once to DEV.
- [ ] TLS green for DEV and all retained aliases.

The root `.com` address may remain listed on TopG/GTop100/Arena/GameToor and other directories. Human visitors take one canonical redirect; machine callbacks under `/api/*` remain accepted directly.


### Adding the next universe without code changes

1. Create/clone the isolated Railway universe service and database.
2. Attach `uniN.genesis-colonies.com` to that service.
3. Add `uniN` to `GC_NETWORK_UNIVERSES` on DEV and all participating universe services.
4. Example for UNI 2: set `GC_UNIVERSE_KEY=uni2`, `PUBLIC_BASE_URL=https://uni2.genesis-colonies.com`, and `GC_NETWORK_UNI2_OPEN=0`.
5. Deploy while closed, run that universe's launch/reset contract, then explicitly flip its OPEN flag when ready.

The generic Network handoff resolves `uniN` from `GC_NETWORK_DOMAIN`; an explicit `GC_NETWORK_UNI2_URL` (and later the matching `GC_NETWORK_<KEY>_URL`) is only needed when a universe does not follow the standard hostname convention.

### 2. Wait for CI (one toggle)

Repo ships [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) (smoke on `push` to `main`).

- [ ] Railway → **Wait for CI → Enable** (a UI switch, `checkSuites` in `.railway/railway.ts`)
- [ ] GitHub Required Checks = app CI (`CI / smoke`), **not** GitHub Pages
- [ ] Prefer Pages Source: None — see [CONTRIBUTING.md](CONTRIBUTING.md)

### 3. Environment variables

| Variable | Expected |
|----------|----------|
| `APP_ENV` / `FLASK_ENV` | `production` |
| `FLASK_DEBUG` | `0` |
| `SECRET_KEY` | Strong random |
| `GC_DB_BACKEND` | `postgres` |
| `GC_DB_PATH` | `/data/game.db` |
| `GUNICORN_WORKERS` | **am besten unset** → SQLite `1`, PostgreSQL Production `2`; ein alter PG-Wert `1` wird automatisch auf `2` gefloort |
| `GUNICORN_WORKER_CLASS` | `gthread` (default; `gevent` only if live WS push required) |
| `GUNICORN_THREADS` | `4` (gthread) |
| `GC_WORKER_MAX_RSS_MB` | unset → `160`; a sidecar above this size is replaced at most every 30 minutes, `0` = never. All processes hand free memory back every 5 minutes and log their size as `[memory]` (GC-PERF-MEM-001) |
| `PUBLIC_BASE_URL` | `https://dev.genesis-colonies.com` on authority; `https://uni1.genesis-colonies.com` on UNI1 |
| `GC_PUBLIC_ALIAS_HOSTS` | authority: `www.genesis-colonies.de,genesis-colonies.com`; universe services: unset |
| `GC_NETWORK_DOMAIN` | `genesis-colonies.com` |
| `GC_NETWORK_UNIVERSES` | authority + universe services: `uni1` (later `uni1,uni2,...`) |
| `GC_UNIVERSE_KEY` | authority: `dev`; UNI1: `uni1`; future services: matching `uniN` |
| `GC_NETWORK_AUTHORITY_KEY` | `dev` |
| `GC_NETWORK_AUTHORITY_URL` | `https://dev.genesis-colonies.com` |
| `GC_NETWORK_UNI1_URL` | `https://uni1.genesis-colonies.com` |
| `GC_EMBEDDED_CRON` | unset or `1` (default on in production) |
| `GC_EMBEDDED_CRON_SEC` | unset → `60` |
| `GC_EMBEDDED_BACKUP` | unset or `1` |
| `GC_EMBEDDED_BACKUP_KEEP` | unset → `7` |
| `GC_INTERNAL_CRON_TOKEN` | Optional but recommended for manual force HTTP cron |
| `GC_ALLOW_POSTGRES_PROD` | `1` |
| Shop / Discord / SMTP / Vote | Live keys if features on |

Volume: mount **`/data`** on the **web** service only.

Disable embedded cron only if you intentionally use an external HTTP scheduler: `GC_EMBEDDED_CRON=0`.

### 4. CDN / Attack / Outbound IPs

- CDN: static `/static/*` only — never aggressive HTML/API cache
- Under Attack Mode: only during active floods
- Static Outbound IPs: only if a provider requires allowlisting

---

## Config-as-code (repo)

| File | Role |
|------|------|
| [`.railway/railway.ts`](../.railway/railway.ts) | Beta: Dockerfile, healthcheck, watchPatterns, volumes, domains |
| [`.railway/uni1/railway.ts`](../.railway/uni1/railway.ts) | The same for UNI1 (own Railway project) |
| [`.dockerignore`](../.dockerignore) | Smaller build context |
| [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) | Smoke CI for Wait for CI |
| Entrypoint | Migrate + seed + gunicorn |
| `game/internal_cron.py` | Embedded maintenance + backup + HTTP cron |

`railway.toml` is gone: Railway stops reading it on 2027-01-01. The settings live in Railway itself; the two files
describe them. A push does **not** apply them. To change one: link the right project, run
`railway config plan --file <file>`, read every line, then `railway config apply --file <file>`.
Never pass `--confirm-destructive`, and never plan one universe's file against the other project.

---

## Postgres / scaling

**Current production:** **PostgreSQL** (`GC_DB_BACKEND=postgres`, `GC_ALLOW_POSTGRES_PROD=1`). The old SQLite file/volume is retained only as historical rollback evidence and is not the live authority.  
Technical readiness history: [GC-DB-POSTGRES-001-PHASE1.md](database/GC-DB-POSTGRES-001-PHASE1.md).  
Historical cutover procedure: [GC-DB-POSTGRES-002-CUTOVER.md](database/GC-DB-POSTGRES-002-CUTOVER.md).

**Web concurrency:** leave `GUNICORN_WORKERS` unset whenever possible. PostgreSQL Production resolves to at least **2** workers; a persisted legacy `GUNICORN_WORKERS=1` is automatically floored to `2` so an old Railway variable cannot reintroduce global HTTP head-of-line blocking.

**Database networking:** the web service must reference the Postgres service's private `DATABASE_URL`, not `DATABASE_PUBLIC_URL`. The public TCP proxy is for external clients and adds avoidable network latency/egress. `GET /health` reports the credential-free `checks.database.network_path`: Production should show `railway_private`; `railway_public_proxy` is an actionable performance warning.

**GC-PERF-PROD-002:** docker-entrypoint starts `scripts/run_maintenance_worker.py` by default (`GC_MAINTENANCE_WORKER=1`) and sets `GC_EMBEDDED_CRON=0` on gunicorn so Soft-On ticks do not share the web GIL. Opt out: `GC_MAINTENANCE_WORKER=0` (legacy in-process `[embedded-cron]`).

**GC-PERF-PROD-003:** With sidecar on, gunicorn `before_request` does **not** run global fleet tick / account-deletion piggyback (avoids SQLite writer races that freeze nav for up to `busy_timeout`).

**GC-RANK-CRON-001:** Sidecar uses a **respawn loop** + leader-lock **retry** so a deploy volume handoff (old container still holds `.gc_embedded_cron.lock`) cannot leave ranking/fleet without an owner. Admin → System → Runtime shows last ranking-worker run + dirty pending.

**GC-RANK-AUTO-001:** Runtime also shows a **maintenance bag heartbeat** (age + source). Auto ranking refreshes **all players' scores** every ~10 min, then rewrites ranks. Admin „Ranking jetzt neu berechnen“ = same full-universe reconcile on demand. If bag heartbeat is stale while Maintenance says Sidecar, check logs for `[maintenance-worker] started` / `waiting_for_leader_lock`.

After multi-writer DB (if ever): optional dedicated `scripts/run_game_worker.py` service + keep sidecar or HTTP cron.

Soft-Off A/B + `hold_ms` measurement: [GC_PERF_PROD_001.md](GC_PERF_PROD_001.md).

---

## Smoke after deploy

```bash
curl -sS https://dev.genesis-colonies.com/healthz
curl -sS https://dev.genesis-colonies.com/health
curl -I "https://genesis-colonies.com/login?network_target=uni1"
```

The alias smoke must return **308** with `Location: https://dev.genesis-colonies.com/login?network_target=uni1`. A repeated 302/308 to the same host is a release blocker.

Expect `/healthz` → HTTP 200 `"status":"alive"` (cheap liveness; Docker HEALTHCHECK). It also exposes the safe source `revision` when Railway provides `RAILWAY_GIT_COMMIT_SHA`.  
Expect `/health` → HTTP 200 `"status":"ok"` (deep readiness; Railway deploy gate). Verify after every performance deploy:

- top-level `revision` equals the intended GitHub commit;
- `checks.database.network_path == "railway_private"` for Railway-internal PostgreSQL;
- `checks.runtime.database_backend == "postgres"`;
- `checks.runtime.web_workers_policy >= 2` in PostgreSQL Production;
- `checks.runtime.postgres_multiworker_ready == true`.

The runtime block is intentionally credential-free: no DSN, password or database hostname is returned. `web_workers_policy` is the canonical count resolved by the same `get_gunicorn_workers()` policy used by the Docker entrypoint; it is not presented as an OS process census.  
Check Railway logs for `[maintenance-worker] started` (GC-PERF-PROD-002) or legacy `[embedded-cron] started`. Latency notes: [GC_PERF_PROD_001.md](GC_PERF_PROD_001.md).

---

## Related

- [CONTRIBUTING.md](CONTRIBUTING.md) — Production & CI
- [ARCHITECTURE.md](ARCHITECTURE.md) — HTTP cron / embedded bag
- [SECURITY.md](SECURITY.md) — `/health`
- [PAYMENT_SHOP.md](PAYMENT_SHOP.md) — `PUBLIC_BASE_URL`
- [CAPABILITY_STATUS.md](CAPABILITY_STATUS.md) — SQLite-first product path
- [GC_PERF_CORE.md](GC_PERF_CORE.md) — Performance / optional PG code path
