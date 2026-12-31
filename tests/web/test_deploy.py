"""Running the server somewhere other than a source checkout: settings, health, fairness."""

from __future__ import annotations

import json
import socket
import sys
import threading
import time
import urllib.error
import urllib.request

import pytest

from astroidentify.cli import build_parser, main
from astroidentify.config import AstrometryConfig
from astroidentify.web import server as server_module
from astroidentify.web.health import check_health
from astroidentify.web.jobs import JobRunner, JobStore
from astroidentify.web.limits import parse_networks
from astroidentify.web.server import AppServer
from astroidentify.web.settings import WebSettings

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 32


# ------------------------------------------------------------------------- settings


def test_environment_sets_serve_options_and_flags_win(monkeypatch, tmp_path):
    monkeypatch.setenv("ASTROIDENTIFY_PORT", "9001")
    monkeypatch.setenv("ASTROIDENTIFY_WEB_ROOT", str(tmp_path))
    monkeypatch.setenv("ASTROIDENTIFY_RETENTION_HOURS", "2.5")
    monkeypatch.setenv("ASTROIDENTIFY_TRUSTED_PROXY", "127.0.0.1,10.0.0.0/8")
    monkeypatch.setenv("ASTROIDENTIFY_MAX_QUEUED_JOBS", "")  # empty means not set
    args = build_parser().parse_args(["serve", "--port", "9002"])
    assert args.port == 9002 and args.web_root == tmp_path and args.retention_hours == 2.5
    assert [str(n) for n in args.trusted_proxy] == ["127.0.0.1/32", "10.0.0.0/8"]
    assert args.max_queued_jobs == WebSettings().max_queued_jobs


def test_serve_passes_every_option_on(monkeypatch, tmp_path):
    seen = {}
    monkeypatch.setattr(server_module, "serve", lambda s, host, port: seen.update(s=s, port=port))
    monkeypatch.setenv("ASTROIDENTIFY_JOB_TIMEOUT", "77")
    assert main(["serve", "--web-root", str(tmp_path), "--max-upload-mb", "3"]) == 0
    settings = seen["s"]
    assert settings.job_timeout_seconds == 77 and settings.web_root == tmp_path
    assert settings.max_upload_bytes == 3 * 1024 * 1024
    monkeypatch.delenv("ASTROIDENTIFY_JOB_TIMEOUT")
    main(["serve"])
    assert seen["s"] == WebSettings()  # the options' defaults are the settings' defaults


@pytest.mark.parametrize(
    ("name", "value"),
    [("PORT", "abc"), ("JOB_TIMEOUT", "0"), ("RETENTION_HOURS", "nan"), ("TRUSTED_PROXY", "me")],
)
def test_invalid_environment_values_stop_serve_only(monkeypatch, capsys, name, value):
    monkeypatch.setenv(f"ASTROIDENTIFY_{name}", value)
    with pytest.raises(SystemExit) as info:
        main(["serve"])
    assert info.value.code == 2
    assert "--" + name.lower().replace("_", "-") in capsys.readouterr().err
    build_parser().parse_args(["detect", "x.png"])  # other commands don't care


# --------------------------------------------------------------------------- health


def _solver(tmp_path) -> AstrometryConfig:
    solver = tmp_path / "solve-field"
    solver.write_text(f"#!{sys.executable}\nprint('0.98')\n")
    solver.chmod(0o755)
    (tmp_path / "indexes").mkdir()
    (tmp_path / "indexes" / "index-1.fits").touch()
    engine = tmp_path / "astrometry.cfg"
    engine.write_text(f"add_path {tmp_path / 'indexes'}\nautoindex\n")
    return AstrometryConfig(solve_field_path=str(solver), astrometry_config=str(engine))


def test_health_reports_what_is_missing_without_paths(tmp_path):
    config = _solver(tmp_path)
    queue = {"waiting": 0, "running": 0}
    healthy, report = check_health(tmp_path, queue, config=config)
    assert healthy and report["status"] == "ok" and report["solver"]["found"]
    assert report["index_files"] and report["data_dir_writable"] and report["queue"] == queue

    healthy, report = check_health(tmp_path, queue, 1 << 62, config)
    assert not healthy and not report["disk_space"] and report["index_files"]

    (tmp_path / "indexes" / "index-1.fits").unlink()
    healthy, report = check_health(tmp_path, queue, config=config)
    assert not healthy and not report["index_files"]

    (tmp_path / "solve-field").unlink()
    healthy, report = check_health(tmp_path / "missing", queue, config=config)
    assert not healthy and not report["solver"]["found"] and not report["data_dir_writable"]
    assert str(tmp_path) not in json.dumps(report)


# --------------------------------------------------------------------------- limits


@pytest.fixture
def start(tmp_path):
    """Start a server whose analyses last until ``release()``; yields ``start(**settings)``."""
    apps = []
    flag = tmp_path / "go"
    code = (
        "import pathlib, sys, time\n"
        "while not pathlib.Path(sys.argv[1]).exists(): time.sleep(0.02)\n"
    )

    def _start(**settings):
        settings = WebSettings(data_dir=tmp_path / "jobs", web_root=tmp_path, **settings)
        runner = JobRunner(
            JobStore(settings.data_dir),
            settings,
            command=lambda *_: [sys.executable, "-c", code, str(flag)],
        )
        app = AppServer(("127.0.0.1", 0), settings, runner=runner)
        threading.Thread(target=app.serve_forever, daemon=True).start()
        apps.append(app)
        return app

    _start.release = flag.touch
    yield _start
    flag.touch()
    for app in apps:
        app.shutdown()
        app.server_close()


def _upload(app, forwarded=None, data=PNG):
    headers = {"X-Filename": "a.png"}
    if forwarded:
        headers["X-Forwarded-For"] = forwarded
    url = f"http://127.0.0.1:{app.server_address[1]}/api/jobs"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data, headers), timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def _wait_until(condition):
    deadline = time.time() + 10
    while not condition():
        assert time.time() < deadline
        time.sleep(0.02)


def test_one_visitor_cannot_fill_the_queue(start):
    app = start(trusted_proxies=parse_networks("127.0.0.1"))
    assert [_upload(app, "198.51.100.1")[0] for _ in range(2)] == [202, 202]
    status, body = _upload(app, "9.9.9.9, 198.51.100.1")  # a forged entry doesn't help
    assert status == 429 and "wait" in body["error"]
    assert _upload(app, "198.51.100.2")[0] == 202
    assert len(list(app.store.root.iterdir())) == 3  # nothing stored for the refused upload
    start.release()
    _wait_until(lambda: app.runner.counts() == {"waiting": 0, "running": 0})
    _wait_until(lambda: not app.limits._active)
    assert _upload(app, "198.51.100.1")[0] == 202


def test_forwarded_header_is_ignored_without_a_trusted_proxy(start):
    app = start()
    assert [_upload(app, f"198.51.100.{i}")[0] for i in range(3)] == [202, 202, 429]


def test_refused_uploads_give_their_place_back(start):
    app = start(max_queued_jobs=1)
    for _ in range(3):
        assert _upload(app, data=b"not a png")[0] == 415
    assert not app.limits._active and not list(app.store.root.iterdir())
    assert _upload(app)[0] == 202
    assert _upload(app)[0] == 503  # queue full: refused before anything is stored
    assert len(list(app.store.root.iterdir())) == 1
    assert sum(app.limits._active.values()) == 1


def test_uploads_are_refused_when_the_disk_is_almost_full(start):
    app = start(min_free_disk_bytes=1 << 62)
    status, body = _upload(app)
    assert status == 503 and "storage" in body["error"]


def test_stalled_connections_are_closed(start):
    app = start(request_timeout_seconds=0.3)
    with socket.create_connection(app.server_address, timeout=5) as idle:
        assert idle.recv(1) == b""
    with socket.create_connection(app.server_address, timeout=5) as stalled:
        stalled.sendall(
            b"POST /api/jobs HTTP/1.1\r\nX-Filename: a.png\r\nContent-Length: 999\r\n\r\n"
        )
        stalled.sendall(PNG)
        assert stalled.recv(1) == b""
    _wait_until(lambda: not app.limits._active)
    assert not list(app.store.root.iterdir())


def test_slow_but_moving_uploads_are_accepted(start):
    app = start(request_timeout_seconds=0.5)
    with socket.create_connection(app.server_address, timeout=5) as slow:
        head = f"POST /api/jobs HTTP/1.1\r\nX-Filename: a.png\r\nContent-Length: {len(PNG)}\r\n\r\n"
        slow.sendall(head.encode())
        for start_at in range(0, len(PNG), 8):
            time.sleep(0.2)
            slow.sendall(PNG[start_at : start_at + 8])
        assert b"202" in slow.recv(100)
