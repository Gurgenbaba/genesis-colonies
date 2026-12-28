"""GC-PERF-MEM-001: processes give memory back and are replaced when they stay too big."""

import importlib.util
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from game import memory_guard as mg

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def clock(monkeypatch):
    monkeypatch.setattr(mg, "_started", 0.0)
    monkeypatch.setattr(mg, "_trimmed", 0.0)
    monkeypatch.setattr(mg, "trim", lambda: trims.append(1))
    monkeypatch.delenv("GC_WORKER_MAX_RSS_MB", raising=False)
    trims = []
    return trims


def test_big_process_is_reported_but_never_right_after_its_start(clock, monkeypatch):
    monkeypatch.setattr(mg, "rss_mb", lambda: 500.0)
    assert mg.tick("worker", now=100) == 0 and not clock
    assert mg.tick("worker", now=400) == 0 and len(clock) == 1
    assert mg.tick("worker", now=500) == 0 and len(clock) == 1
    assert mg.tick("worker", now=1900) == 500.0 and len(clock) == 2


def test_small_process_and_limit_zero_stay(clock, monkeypatch):
    monkeypatch.setattr(mg, "rss_mb", lambda: 159.0)
    assert mg.tick("worker", now=9000) == 0
    monkeypatch.setattr(mg, "rss_mb", lambda: 900.0)
    monkeypatch.setenv("GC_WORKER_MAX_RSS_MB", "0")
    assert mg.tick("worker", now=18000) == 0


@pytest.mark.parametrize("raw, want", [("", 220), ("300", 300), ("viel", 220), ("-5", 0)])
def test_limit_comes_from_the_environment(monkeypatch, raw, want):
    monkeypatch.setenv("GC_WEB_MAX_RSS_MB", raw)
    assert mg.max_mb("web") == want


def test_maintenance_worker_ends_when_it_is_too_big(monkeypatch):
    from game import internal_cron

    bags = []
    sizes = iter([0.0, 400.0])
    monkeypatch.setattr(internal_cron, "_acquire_embedded_leader_lock", lambda: True)
    monkeypatch.setattr(internal_cron, "run_maintenance_bag", lambda **kw: bags.append(kw))
    monkeypatch.setattr(internal_cron.time, "sleep", lambda s: None)
    monkeypatch.setattr(mg, "tick", lambda role: next(sizes))
    internal_cron.run_maintenance_worker_loop()
    assert len(bags) == 2


def test_gunicorn_hook_replaces_only_a_big_worker(monkeypatch):
    spec = importlib.util.spec_from_file_location("gc_gunicorn_conf", ROOT / "scripts" / "gunicorn_conf.py")
    conf = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(conf)

    class Worker:
        alive, pid = True, 7

        class log:
            info = staticmethod(lambda *a: None)

    worker = Worker()
    monkeypatch.setattr(mg, "tick", lambda role: 0.0)
    conf.post_request(worker, None, None, None)
    assert worker.alive is True
    monkeypatch.setattr(mg, "tick", lambda role: 400.0)
    conf.post_request(worker, None, None, None)
    assert worker.alive is False


def test_entrypoint_uses_the_hook():
    text = (ROOT / "scripts" / "docker-entrypoint.sh").read_text(encoding="utf-8")
    assert "-c scripts/gunicorn_conf.py" in text.split("exec gunicorn")[1]
    assert text.index("MALLOC_ARENA_MAX") < text.index("Starting maintenance worker sidecar")


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="reads /proc and needs glibc")
def test_freed_memory_goes_back_to_the_system():
    code = (
        "from game import memory_guard as mg\n"
        "keep = [bytes(1000) for _ in range(200000)]\n"
        "pins = keep[::50]\n"
        "full = mg.rss_mb(); del keep; before = mg.rss_mb(); mg.trim(); print(full, before, mg.rss_mb())\n"
    )
    env = {**os.environ, "PYTHONMALLOC": "malloc"}
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, check=True).stdout
    full, _before, after = map(float, out.split())
    assert full > 180 and after < full / 2


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="gunicorn runs on Linux only")
def test_no_request_is_lost_while_workers_are_replaced(tmp_path):
    (tmp_path / "tiny.py").write_text(
        "import os, time\n"
        "from game import memory_guard as mg\n"
        "mg.TRIM_EVERY_SEC, mg.MIN_AGE_SEC = 0.5, 1.0\n"
        "def app(environ, start):\n"
        "    time.sleep(0.01)\n"
        "    start('200 OK', [('Content-Type', 'text/plain')])\n"
        "    return [str(os.getpid()).encode()]\n",
        encoding="utf-8",
    )
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {**os.environ, "GC_WEB_MAX_RSS_MB": "1", "PYTHONPATH": f"{tmp_path}{os.pathsep}{ROOT}"}
    server = subprocess.Popen(
        [sys.executable, "-m", "gunicorn", "-k", "gthread", "-w", "2", "--threads", "4", "-b", f"127.0.0.1:{port}",
         "-c", "scripts/gunicorn_conf.py", "tiny:app"], cwd=ROOT, env=env)

    def ask(_):
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=20) as r:
            return r.read().decode()

    try:
        for _ in range(100):
            try:
                ask(0)
                break
            except OSError:
                time.sleep(0.1)
        seen, end = set(), time.monotonic() + 8
        with ThreadPoolExecutor(8) as pool:
            while time.monotonic() < end:
                seen.update(pool.map(ask, range(80)))  # raises on any failed request
        assert len(seen) >= 4, seen
    finally:
        server.send_signal(signal.SIGTERM)
        server.wait(timeout=40)
