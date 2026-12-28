"""Gunicorn hooks (GC-PERF-MEM-001). Everything else is set in docker-entrypoint.sh."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from game import memory_guard  # noqa: E402


def post_request(worker, req, environ, resp):
    size = memory_guard.tick("web")
    if size and worker.alive:
        # Same way out as gunicorn's own max_requests: open requests finish, the master starts a new worker.
        worker.log.info("Worker %s uses %.0f MB, replacing it", worker.pid, size)
        worker.alive = False
