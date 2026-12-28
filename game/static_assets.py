"""GC-V2-PERF-004: scripts, styles and mesh packs carry a fingerprint of their content in the address.

A browser may keep such a file for good: a changed file has another address. The long lifetime is only given
when the fingerprint in the address is the one of the file being sent, so two versions of the server running
side by side during a deploy can never pin an old file under a new address.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
from typing import Any, Dict, Tuple

from flask import Response, abort, current_app, request, url_for
from flask.sessions import SecureCookieSessionInterface
from werkzeug.utils import safe_join

from .i18n import SUPPORTED_LOCALES, get_locale_dict

SUFFIXES = (".js", ".css", ".bin")
FOREVER = "public, max-age=31536000, immutable"

_KNOWN: Dict[str, Tuple[Tuple[int, int], str]] = {}
_TEXTS: Dict[str, Tuple[Dict[str, str], str, bytes]] = {}


class PageSession(SecureCookieSessionInterface):
    """Pages renew the session cookie, files do not: an answer a browser keeps must not carry one."""

    def save_session(self, app: Any, session: Any, response: Any) -> None:
        if request.endpoint in ("static", "locale_texts") and not session.modified:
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


def _texts(locale: str) -> Tuple[str, bytes]:
    """Fingerprint and packed script of one language, built once per loaded language file."""
    words = get_locale_dict(locale)
    known = _TEXTS.get(locale)
    if known is None or known[0] is not words:
        script = "window.GC_LOCALE = JSON.parse(" + json.dumps(json.dumps(words, ensure_ascii=False), ensure_ascii=False) + ");"
        body = script.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029").encode("utf-8")
        known = _TEXTS[locale] = (words, hashlib.sha256(body).hexdigest()[:12], gzip.compress(body, 6, mtime=0))
    return known[1], known[2]


def texts_url(locale: str) -> str:
    return url_for("locale_texts", locale=locale, v=_texts(locale)[0])


def texts_answer(locale: str) -> Response:
    if locale not in SUPPORTED_LOCALES:
        abort(404)
    mark, packed = _texts(locale)
    kept = request.args.get("v") == mark
    plain = request.accept_encodings["gzip"] <= 0
    answer = Response(gzip.decompress(packed) if plain else packed, mimetype="text/javascript")
    if not plain:
        answer.headers["Content-Encoding"] = "gzip"
    answer.vary.add("Accept-Encoding")
    answer.headers["Cache-Control"] = FOREVER if kept else "no-cache"
    answer.set_etag(mark, weak=True)
    return answer.make_conditional(request)
