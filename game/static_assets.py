"""GC-V2-PERF-004: scripts, styles and mesh packs carry a fingerprint of their content in the address.

A browser may keep such a file for good: a changed file has another address. The long lifetime is only given
when the fingerprint in the address is the one of the file being sent, so two versions of the server running
side by side during a deploy can never pin an old file under a new address.
"""

from __future__ import annotations

import hashlib
import os
from typing import Any, Dict, Tuple

from flask import current_app, request, url_for
from flask.sessions import SecureCookieSessionInterface
from werkzeug.utils import safe_join

SUFFIXES = (".js", ".css", ".bin")
FOREVER = "public, max-age=31536000, immutable"

_KNOWN: Dict[str, Tuple[Tuple[int, int], str]] = {}


class PageSession(SecureCookieSessionInterface):
    """Pages renew the session cookie, files do not: an answer a browser keeps must not carry one."""

    def save_session(self, app: Any, session: Any, response: Any) -> None:
        if request.endpoint == "static" and not session.modified:
            return
        super().save_session(app, session, response)


def fingerprint(filename: str) -> str:
    """Short content hash of a file below ``static/``; empty when there is no such file."""
    path = safe_join(str(current_app.static_folder), filename)
    if not path:
        return ""
    try:
        stat = os.stat(path)
        state = (stat.st_mtime_ns, stat.st_size)
        known = _KNOWN.get(filename)
        if known is None or known[0] != state:
            with open(path, "rb") as handle:
                known = (state, hashlib.sha256(handle.read()).hexdigest()[:12])
            _KNOWN[filename] = known
        return known[1]
    except OSError:
        return ""


def asset(filename: str) -> str:
    """Address of a script, style or mesh pack for templates."""
    mark = fingerprint(filename)
    return url_for("static", filename=filename, v=mark) if mark else url_for("static", filename=filename)


def apply_asset_cache_header(response: Any) -> Any:
    path = str(request.path or "")
    if response.status_code in (200, 304) and path.startswith("/static/") and path.endswith(SUFFIXES):
        mark = request.args.get("v")
        if mark and mark == fingerprint(path[len("/static/"):]):
            response.headers["Cache-Control"] = FOREVER
    return response
