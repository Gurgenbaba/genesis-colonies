"""Gunicorn hooks (GC-PERF-MEM-001). Everything else is set in docker-entrypoint.sh."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from game import memory_guard  # noqa: E402


def post_request(worker, req, environ, resp):
    memory_guard.tick("web", worker.log.info)
