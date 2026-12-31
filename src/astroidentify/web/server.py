"""HTTP server for the web interface: a small JSON API plus the static site.

API (JSON unless noted):

* ``GET  /healthz``                          200 when images can be analysed, else 503
* ``GET  /api/config``                       formats, size limit, retention
* ``POST /api/jobs``                         body = the file's bytes; header ``X-Filename``
                                             (URI-encoded). Answers 202 with the job at once.
* ``GET  /api/jobs/<id>``                    state, stage progress, queue place, result
* ``GET  /api/jobs/<id>/original.png``       the image as analysed (display orientation)
* ``GET  /api/jobs/<id>/view``               the result for display options (below)
* ``GET  /api/jobs/<id>/annotated.png``      the full-resolution annotated image
                                             (``?download=1`` saves it as a file)

Display options (query parameters of ``view`` and ``annotated.png``; see ``web.view``):
``types=galaxy,nebula,star`` (marker types to show; empty = none), ``brightest=N`` (name only
the N brightest), ``label=NAME`` (repeatable: name these particular objects too) and
``undetected=1`` (also name what the image doesn't show, at its estimated position). The
preview and the PNG for the same options are made from the same marker list.

Everything else is served from the static site directory; unknown pages get its ``404.html``.
Standard library only.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import re
import shutil
import sys
import time
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

from astroidentify.web.health import check_health
from astroidentify.web.jobs import (
    FINAL_STATES,
    QUEUED,
    STAGES,
    JobRunner,
    JobStore,
    read_json,
    start_cleanup,
)
from astroidentify.web.limits import ClientLimits, client_key
from astroidentify.web.settings import WebSettings
from astroidentify.web.validation import (
    UploadRejected,
    accepted_formats,
    check_request,
    display_name,
)
from astroidentify.web.view import TYPE_KEYS, ViewOptions, ViewOptionsError, make_view

logger = logging.getLogger(__name__)

_JOB_PATH = re.compile(r"^/api/jobs/([0-9a-f]{32})(?:/(original\.png|annotated\.png|view))?$")
_CHUNK = 1 << 16
_ENV_PREFIX = "ASTROIDENTIFY_"
_VIEW_PARAMS = ("types", "brightest", "label", "undetected")


class AppServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, settings: WebSettings, runner: JobRunner | None = None):
        self.settings = settings
        self.store = JobStore(settings.data_dir)
        self.store.mark_interrupted()
        self.runner = runner or JobRunner(self.store, settings)
        self.limits = ClientLimits(settings.max_jobs_per_client, settings.uploads_per_hour)
        self._job_clients: dict[str, str] = {}
        self.runner.on_finished = self._job_finished
        super().__init__(address, Handler)

    def submit(self, job_id: str, client: str) -> int:
        """Queue a stored job for an admitted ``client``; its place is freed when it ends."""
        self._job_clients[job_id] = client  # first: the job may finish before submit returns
        try:
            return self.runner.submit(job_id)
        except UploadRejected:
            del self._job_clients[job_id]
            self.store.discard(job_id)
            raise

    def _job_finished(self, job_id: str) -> None:
        client = self._job_clients.pop(job_id, None)
        if client is not None:
            self.limits.release(client)


class Handler(SimpleHTTPRequestHandler):
    server: AppServer
    server_version = "AstroIdentify"
    protocol_version = "HTTP/1.1"
    _said_close = False  # whether the current answer has a Connection header

    def __init__(self, *args, **kwargs):
        # Per read or write, not per request: a slow upload that keeps moving is fine.
        self.timeout = args[2].settings.request_timeout_seconds
        super().__init__(*args, directory=str(args[2].settings.web_root), **kwargs)

    # ----------------------------------------------------------------- plumbing

    def parse_request(self) -> bool:
        if not super().parse_request():
            return False
        # Most handlers never read a body. Left on a reused connection it would be read as the
        # start of the next request, which behind a proxy can be another visitor's.
        if "Transfer-Encoding" in self.headers or self.headers.get("Content-Length", "0") != "0":
            self.close_connection = True
        return True

    def send_response(self, code, message=None) -> None:
        self._said_close = False
        super().send_response(code, message)

    def send_header(self, keyword, value) -> None:
        if keyword.lower() == "connection":  # the standard error page sends it too
            self._said_close = True
        super().send_header(keyword, value)

    def end_headers(self) -> None:
        if self.close_connection and not self._said_close:
            self.send_header("Connection", "close")
        # Always fresh: avoids a browser mixing old and new versions of the site's files.
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def address_string(self) -> str:
        return "-"  # visitors' addresses are never logged (see web/privacy.html)

    def log_request(self, code="-", size="-") -> None:
        # Status polling would flood the log; keep uploads, errors and page loads.
        path = urlsplit(self.path).path
        if str(code) == "200" and (_JOB_PATH.match(path) or path == "/healthz"):
            return
        super().log_request(code, size)

    def _json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def send_error(self, code, message=None, explain=None) -> None:
        # Static files only: API errors go through _error and stay JSON.
        page = Path(self.directory) / "404.html"
        if code != HTTPStatus.NOT_FOUND or not page.is_file():
            return super().send_error(code, message, explain)
        body = page.read_bytes()
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _error(self, status: int, message: str) -> None:
        self._json(status, {"error": message})

    # ----------------------------------------------------------------- routes

    def do_GET(self) -> None:
        url = urlsplit(self.path)
        if url.path == "/healthz":
            return self._health()
        if url.path == "/api/config":
            return self._config()
        match = _JOB_PATH.match(url.path)
        if match:
            job_id, asset = match.groups()
            params = parse_qs(url.query, keep_blank_values=True)
            if asset == "view":
                return self._view(job_id, params)
            if asset:
                return self._asset(job_id, asset, params)
            return self._status(job_id)
        if url.path.startswith("/api/"):
            return self._error(HTTPStatus.NOT_FOUND, "Unknown API endpoint.")
        return super().do_GET()

    def do_HEAD(self) -> None:
        path = urlsplit(self.path).path
        if path == "/healthz" or path.startswith("/api/"):
            return self.do_GET()
        return super().do_HEAD()

    def do_POST(self) -> None:
        if urlsplit(self.path).path != "/api/jobs":
            return self._error(HTTPStatus.NOT_FOUND, "Unknown API endpoint.")
        try:
            job, position = self._receive_upload()
        except UploadRejected as exc:
            # The body may be unread (e.g. too large): answer, then drop the connection.
            self.close_connection = True
            return self._error(exc.status, str(exc))
        logger.info("job %s queued", job["id"])
        self._json(
            HTTPStatus.ACCEPTED,
            {"id": job["id"], "state": job["state"], "queue_ahead": max(0, position - 1)},
        )

    # ----------------------------------------------------------------- handlers

    def _health(self) -> None:
        healthy, report = check_health(
            self.server.store.root,
            self.server.runner.counts(),
            self.server.settings.min_free_disk_bytes,
        )
        self._json(HTTPStatus.OK if healthy else HTTPStatus.SERVICE_UNAVAILABLE, report)

    def _config(self) -> None:
        s = self.server.settings
        self._json(
            HTTPStatus.OK,
            {
                "formats": accepted_formats(),
                "max_upload_bytes": s.max_upload_bytes,
                "retention_hours": s.retention_hours,
                "max_jobs_per_client": s.max_jobs_per_client,
                "uploads_per_hour": s.uploads_per_hour,
                "stages": [{"key": k, "label": label} for k, label in STAGES],
                "view_types": list(TYPE_KEYS),
            },
        )

    def _receive_upload(self) -> tuple[dict[str, Any], int]:
        """Check, store and queue the upload; return the job and its place in the queue."""
        server, settings = self.server, self.server.settings
        raw_name = self.headers.get("X-Filename")
        filename = unquote(raw_name) if raw_name else None
        length = self.headers.get("Content-Length")
        try:
            size = int(length) if length is not None else None
        except ValueError:
            size = None
        ext = check_request(filename, size, settings.max_upload_bytes)
        client = client_key(
            self.client_address[0],
            ",".join(self.headers.get_all("X-Forwarded-For") or ()),
            settings.trusted_proxies,
        )
        try:
            server.runner.check_capacity()
            if shutil.disk_usage(server.store.root).free < settings.min_free_disk_bytes + size:
                logger.warning("upload refused: the data disk is almost full")
                raise UploadRejected(
                    "The server is out of storage space. Please try again later.", status=503
                )
            server.limits.admit(client)
        except UploadRejected:
            # Browsers only show the answer once they have finished sending.
            self._skip_body(size)
            raise
        try:
            job = server.store.create(display_name(filename), ext, self.rfile, size)
            return job, server.submit(job["id"], client)
        except BaseException:
            server.limits.release(client)
            raise

    def _skip_body(self, size: int) -> None:
        while size > 0:
            chunk = self.rfile.read(min(_CHUNK, size))
            if not chunk:
                return
            size -= len(chunk)

    def _status(self, job_id: str) -> None:
        job = self.server.store.read(job_id)
        if job is None:
            return self._error(
                HTTPStatus.NOT_FOUND,
                "This analysis doesn't exist or has expired "
                f"(results are kept for {self.server.settings.retention_hours:g} hours).",
            )
        payload = {
            "id": job["id"],
            "filename": job.get("filename"),
            "state": job["state"],
            "progress": job.get("progress"),
            "error": job.get("error"),
            "elapsed_seconds": _elapsed(job),
            "queue_ahead": None,
            "result": None,
        }
        if job["state"] == QUEUED:
            position = self.server.runner.position(job_id)
            payload["queue_ahead"] = max(0, position - 1) if position else 0
        if job["state"] in FINAL_STATES:
            directory = self.server.store.directory(job_id)
            payload["result"] = read_json(directory / "result" / "result.json")
        self._json(HTTPStatus.OK, payload)

    def _options_view(self, job_id: str, params: dict[str, list[str]]):
        """``(view, directory)`` for the display options in ``params``, or ``None`` after
        answering with an error."""
        try:
            options = ViewOptions.from_query(params)
        except ViewOptionsError as exc:
            self._error(HTTPStatus.BAD_REQUEST, f"Invalid display options: {exc}.")
            return None
        directory = self.server.store.directory(job_id)
        analysis = read_json(directory / "result" / "analysis.json") if directory else None
        if analysis is None:
            message = "This analysis doesn't exist or has expired."
            if directory and (directory / "result" / "result.json").is_file():
                message = (
                    "This analysis was made by an earlier version of AstroIdentify, so its "
                    "display options can't be changed. Analyze the image again to use them."
                )
            self._error(HTTPStatus.NOT_FOUND, message)
            return None
        return make_view(analysis, options), directory

    def _view(self, job_id: str, params: dict[str, list[str]]) -> None:
        made = self._options_view(job_id, params)
        if made is not None:
            self._json(HTTPStatus.OK, made[0])

    def _asset(self, job_id: str, asset: str, params: dict[str, list[str]]) -> None:
        directory = self.server.store.directory(job_id)
        path = directory / "result" / asset if directory else None
        if path is None or not path.is_file():
            return self._error(HTTPStatus.NOT_FOUND, "This image isn't available.")
        if asset == "annotated.png" and any(k in params for k in _VIEW_PARAMS):
            made = self._options_view(job_id, params)
            if made is None:
                return None
            data = _render_png(made[0], directory / "result" / "original.png")
        else:
            data = path.read_bytes()
        download = "download" in params
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(data)))
        if download:
            job = self.server.store.read(job_id) or {}
            stem = Path(job.get("filename") or "image").stem.split(".")[0] or "image"
            suffix = "annotated" if asset.startswith("annotated") else "original"
            name = re.sub(r"[^A-Za-z0-9._-]+", "_", f"{stem}-{suffix}.png")
            self.send_header("Content-Disposition", f'attachment; filename="{name}"')
        self.end_headers()
        if self.command != "HEAD":
            # In pieces, because the connection timeout applies to each write.
            for start in range(0, len(data), _CHUNK):
                self.wfile.write(data[start : start + _CHUNK])


def _render_png(view: dict[str, Any], original: Path) -> bytes:
    """The annotated PNG for a view, drawn on the saved original (display orientation)."""
    import io

    import numpy as np
    from PIL import Image

    from astroidentify.web.annotations import render_annotated

    with Image.open(original) as image:
        pixels = np.asarray(image)
    buffer = io.BytesIO()
    render_annotated(pixels, view).save(buffer, format="PNG")
    return buffer.getvalue()


def _elapsed(job: dict[str, Any]) -> float | None:
    start = job.get("started_ts")
    if not start:
        return None
    end = job.get("finished_ts") or time.time()
    return round(end - start, 1)


def _describe(settings: WebSettings) -> str:
    """The effective settings, and which environment variables were seen, for the log."""
    s = settings
    proxies = ", ".join(map(str, s.trusted_proxies)) or "none"
    seen = ", ".join(sorted(k for k, v in os.environ.items() if k.startswith(_ENV_PREFIX) and v))
    return (
        f"site {s.web_root}; cache {s.catalog_cache_dir}; uploads up to "
        f"{s.max_upload_bytes / 2**20:g} MiB; solver {s.solve_attempt_timeout_seconds:g} s per "
        f"attempt, {s.solve_total_timeout_seconds:g} s in total; job limit "
        f"{s.job_timeout_seconds:g} s; queue {s.max_queued_jobs}; per visitor "
        f"{s.max_jobs_per_client} unfinished jobs, {s.uploads_per_hour} uploads per hour; "
        f"connection timeout {s.request_timeout_seconds:g} s; trusted proxies: {proxies}. "
        f"From the environment (options win over these): {seen or 'nothing'}"
    )


def serve(settings: WebSettings, host: str = "127.0.0.1", port: int = 8765) -> None:
    """Run the web interface until interrupted."""
    if not (Path(settings.web_root) / "index.html").is_file():
        raise SystemExit(f"astroidentify serve: static site not found at {settings.web_root}")
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stderr)
    server = AppServer((host, port), settings)
    start_cleanup(server.store, settings)
    shown = "127.0.0.1" if host in ("0.0.0.0", "") else host
    print(
        f"AstroIdentify is running at http://{shown}:{port}/  (analyze: /analyze.html)\n"
        f"Jobs: {server.store.root}  (kept {settings.retention_hours:g} h after finishing)\n"
        f"Settings: {_describe(settings)}\n"
        "Press Ctrl+C to stop.",
        file=sys.stderr,
    )
    try:
        with contextlib.suppress(KeyboardInterrupt):
            server.serve_forever()
    finally:
        server.server_close()
