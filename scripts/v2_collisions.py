"""GC-V2-WORLD-001 - does anything that moves in the colony touch anything?

Local tool: needs a running development server with GC_V2_WORLD=on and Playwright.
    python scripts/v2_collisions.py --port 5191 --user 2 --level 33
Exit code 1 when a vehicle, drone or ship touches a building, the ground or another one.
The fast checks for the same rule run in tests/test_gc_v2_world_001.py.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=5191)
    ap.add_argument("--user", type=int, required=True, help="player id in the local database")
    ap.add_argument("--level", type=int, default=33, help="show every building on this level")
    ap.add_argument("--seconds", type=int, default=200)
    ap.add_argument("--browser", default=None, help="path of the Chromium to use")
    args = ap.parse_args()
    from flask import Flask
    from flask.sessions import SecureCookieSessionInterface
    from playwright.sync_api import sync_playwright

    app = Flask("v2_collisions")
    app.secret_key = os.environ.get("SECRET_KEY") or "local-test-secret-key-not-for-production"
    cookie = SecureCookieSessionInterface().get_signing_serializer(app).dumps({"user_id": args.user})
    place = (HERE.parent / "static/v2/models.js").read_text(encoding="utf-8")
    keys = set(re.findall(r"([a-z_]+): \[", re.search(r"const PLACE = \{(.*?)\n\};", place, re.S).group(1)))

    def level(o):
        if isinstance(o, list):
            return [level(x) for x in o]
        if isinstance(o, dict):
            return {k: args.level if k == "level" and o.get("key") in keys else level(v) for k, v in o.items()}
        return o

    def data(route):
        r = route.fetch()
        text = r.text()
        if "/api/" in route.request.url:
            text = json.dumps(level(json.loads(text)))
        else:
            text = re.sub(r'(<script[^>]*id="gc-v2"[^>]*>)(.*?)(</script>)', lambda m: m[1] + json.dumps(level(json.loads(m[2]))).replace("<", "\\u003c") + m[3], text, flags=re.S)
        route.fulfill(response=r, body=text)

    def patch(old, new):
        def run(route):
            r = route.fetch()
            text = r.text()
            assert text.count(old) == 1, old
            route.fulfill(response=r, body=text.replace(old, new))
        return run

    base = f"http://localhost:{args.port}"
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=args.browser, args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
        c = b.new_context(viewport={"width": 640, "height": 400})
        c.add_cookies([{"name": "session", "value": cookie, "url": base}])
        g = c.new_page()
        g.add_init_script("localStorage.setItem('gc_v2_quality','high')")
        g.route(re.compile(r"/api/game-state|/v2$"), data)
        g.route(re.compile(r"v2/world\.js"), patch("    thumb, thumbSoon, pic:", "    _x: { col, hgt, air, tick: (t, dt) => TICK[view](t, dt), pause: v => { paused = v; }, dig: () => Dig._w?.(), convoys }, thumb, thumbSoon, pic:"))
        g.route(re.compile(r"v2/dig\.js"), patch("  return { ", "  return { _w: () => W, "))
        g.goto(base + "/v2", wait_until="domcontentloaded")
        g.wait_for_function("getComputedStyle(document.getElementById('load')).opacity<0.1", timeout=60000)
        g.wait_for_timeout(1500)
        g.evaluate("s => { window.__dur = s; }", args.seconds)
        out = json.loads(g.evaluate((HERE / "v2_collisions.js").read_text(encoding="utf-8")))
        g.unroute_all(behavior="ignoreErrors")
        b.close()
    print(f"level {args.level}: {out['movers']} moving, {out['air']} fleets, {len(out['hits'])} collisions")
    for name, hit in out["hits"].items():
        print("  ", name, hit)
    return 1 if out["hits"] or not out["movers"] else 0


if __name__ == "__main__":
    sys.exit(main())
