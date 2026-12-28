"""GC-V2-PERF-002: gzip for API answers and the large text files of the game.

HTML stays uncompressed on purpose: it carries CSRF tokens next to reflected input (BREACH). When a proxy in
front already compresses, it passes these answers through as they are.
``GC_HTTP_GZIP=off`` switches it off.
"""

from __future__ import annotations

import gzip
import os
import threading
from collections import OrderedDict
from typing import Any, Tuple

MIN_BYTES = 1024
JSON_LEVEL = 4  # built for one player, sent once
FILE_LEVEL = 6  # built once per process and file version
STATIC_SUFFIXES = (".js", ".css", ".json", ".svg")  # .bin meshes are packed already

# Compressed static files of this process. The key holds the ETag, so a changed file is a new entry.
_FILES: "OrderedDict[Tuple[str, str], bytes]" = OrderedDict()
_FILES_MAX_BYTES = 24 * 1024 * 1024
_FILES_LOCK = threading.Lock()


def _wanted(request: Any, response: Any) -> str:
    if response.status_code != 200 or request.method not in ("GET", "POST") or response.headers.get("Content-Encoding"):
        return ""
    if os.environ.get("GC_HTTP_GZIP", "on").strip().lower() in ("0", "off", "false", "no"):
        return ""
    path = str(request.path or "")
    if path.startswith("/static/"):
        return "file" if path.lower().endswith(STATIC_SUFFIXES) and response.headers.get("ETag") else ""
    return "json" if response.mimetype == "application/json" and not response.is_streamed else ""


def _file_bytes(path: str, etag: str, response: Any) -> bytes:
    key = (path, etag)
    with _FILES_LOCK:
        known = _FILES.get(key)
        if known is not None:
            _FILES.move_to_end(key)
            return known
    response.direct_passthrough = False
    packed = gzip.compress(response.get_data(), FILE_LEVEL, mtime=0)
    with _FILES_LOCK:
        for old in [k for k in _FILES if k[0] == path]:
            del _FILES[old]
        _FILES[key] = packed
        while len(_FILES) > 1 and sum(map(len, _FILES.values())) > _FILES_MAX_BYTES:
            _FILES.popitem(last=False)
    return packed


def compress_response(request: Any, response: Any) -> Any:
    kind = _wanted(request, response)
    if not kind:
        return response
    response.vary.add("Accept-Encoding")
    if request.accept_encodings["gzip"] <= 0:
        return response
    size = response.content_length
    if size is None and kind == "json":
        size = len(response.get_data())
    if (size or 0) < MIN_BYTES:
        return response
    if kind == "file":
        etag, _weak = response.get_etag()
        packed = _file_bytes(request.path, str(etag), response)
        response.close()  # the opened file; its bytes are already packed
        response.direct_passthrough = False
        response.set_etag(str(etag), weak=True)  # other bytes than the plain file, same version
        response.headers.pop("Accept-Ranges", None)
    else:
        packed = gzip.compress(response.get_data(), JSON_LEVEL, mtime=0)
    response.set_data(packed)
    response.headers["Content-Encoding"] = "gzip"
    return response
