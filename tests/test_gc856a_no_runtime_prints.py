"""
GC-856A — no print() in hot-path game runtime modules.

Run: python -m pytest tests/test_gc856a_no_runtime_prints.py -v
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Startup/CLI/background-worker modules may still print — they run outside the
# per-request hot path and gunicorn is launched without a logging.basicConfig,
# so plain logger.info() calls have no visible handler; print(flush=True) is
# the only way their status reaches Railway's captured stdout (GC-STABILIZE-002:
# fleet_worker/internal_cron/ranking_worker all follow the same worker-log +
# CLI-entrypoint pattern as the already-allowed tick_runner.py).
ALLOWED_PRINT_FILES = {
    "game/bootstrap.py",
    "game/config.py",
    "game/tick_runner.py",
    "game/fleet_worker.py",
    "game/internal_cron.py",
    "game/ranking_worker.py",
    "game/dev_singleton.py",  # local `python app.py` helper, never imported in production
    "game/pg_hotpath_indexes.py",  # deploy step (CREATE INDEX CONCURRENTLY), not a request path
}

# Individual guarded, off-by-default diagnostic prints inside otherwise
# hot-path modules, named by function so the rest of the file stays covered
# and unrelated edits do not move the exception (GC-STABILIZE-002).
ALLOWED_PRINT_FUNCTIONS: dict[str, set[str]] = {
    # Postgres cold-start progress reporter, only emits when
    # GC_PG_INIT_PROGRESS is explicitly set.
    "game/models.py": {"_pg_init_progress"},
}


def _iter_game_py_files():
    game_dir = ROOT / "game"
    for path in sorted(game_dir.rglob("*.py")):
        rel = path.relative_to(ROOT).as_posix()
        if rel in ALLOWED_PRINT_FILES:
            continue
        yield rel, path


def _print_calls(path: Path) -> list[tuple[str, int]]:
    """(enclosing function, line) of every print() call."""
    found: list[tuple[str, int]] = []

    def walk(node: ast.AST, func: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.Call) and getattr(child.func, "id", None) == "print":
                found.append((func, int(child.lineno)))
            is_func = isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
            walk(child, child.name if is_func else func)

    walk(ast.parse(path.read_text(encoding="utf-8")), "")
    return found


def test_gc856a_no_print_in_hot_path_game_modules():
    offenders: list[str] = []
    for rel, path in _iter_game_py_files():
        allowed = ALLOWED_PRINT_FUNCTIONS.get(rel, set())
        hits = [line for func, line in _print_calls(path) if func not in allowed]
        if hits:
            offenders.append(f"{rel}: lines {hits}")
    assert not offenders, "print() in runtime game modules:\n" + "\n".join(offenders)
