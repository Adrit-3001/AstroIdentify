"""Serve the AstroIdentify website locally (landing page + image analysis).

    python3 web/serve.py                       # http://127.0.0.1:8765/
    python3 web/serve.py --port 9000 --bind 0.0.0.0

This is a shortcut for ``astroidentify serve`` (run it with the project's virtual
environment, where the ``astroidentify`` package is installed). Every response is sent with
``Cache-Control: no-store``, so a normal reload always gets the current files.

If the package isn't importable (e.g. plain system Python), the static pages are still served,
without the analysis API, so the landing page can be previewed on its own.
"""

import argparse
import contextlib
import functools
import http.server
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent


_CSP = (
    "default-src 'self'; script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
    "connect-src 'self'; font-src 'self' data:; object-src 'none'; "
    "base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
)


def _is_site_file(rel: Path, dev: bool) -> bool:
    # Keep in sync with astroidentify.web.server._is_site_file.
    parts, suffix = rel.parts, rel.suffix.lower()
    if not parts or any(part.startswith(".") for part in parts):
        return False
    if dev and parts[0] == "tests":
        return suffix in {".html", ".js", ".css"}
    if len(parts) == 1:
        return (
            suffix in {".html", ".css", ".ico", ".png", ".svg", ".webmanifest"}
            or rel.name == "robots.txt"
        )
    if parts[0] == "src":
        return suffix in {".js", ".css", ".json"}
    if parts[0] in {"assets", "images", "img", "fonts"}:
        return suffix in {
            ".css",
            ".js",
            ".json",
            ".png",
            ".jpg",
            ".jpeg",
            ".gif",
            ".svg",
            ".webp",
            ".avif",
            ".ico",
            ".woff",
            ".woff2",
        }
    return False


class NoCacheHandler(http.server.SimpleHTTPRequestHandler):
    dev = False
    _cache_control = "no-store"

    def end_headers(self) -> None:
        self.send_header("Cache-Control", self._cache_control)
        self.send_header("Content-Security-Policy", _CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        super().end_headers()

    def _serve_static(self, head_only: bool = False) -> None:
        rel = Path(unquote(urlsplit(self.path).path).lstrip("/"))
        if str(rel) in ("", "."):
            rel = Path("index.html")
        root = Path(self.directory).resolve()
        candidate = (root / rel).resolve()
        if candidate.is_dir():
            candidate, rel = candidate / "index.html", rel / "index.html"
        if (
            not candidate.is_relative_to(root)
            or not candidate.is_file()
            or not _is_site_file(rel, self.dev)
        ):
            self.send_error(404, "not found")
            return
        if self.dev:
            self._cache_control = "no-store"
        elif rel.suffix.lower() == ".html":
            self._cache_control = "no-cache"
        else:
            self._cache_control = "public, max-age=3600"
        super().do_HEAD() if head_only else super().do_GET()

    def do_GET(self) -> None:
        self._serve_static()

    def do_HEAD(self) -> None:
        self._serve_static(head_only=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument(
        "--dev", action="store_true", help="also serve web/tests/ (local development)"
    )
    args, rest = parser.parse_known_args()
    NoCacheHandler.dev = args.dev
    if args.dev:
        rest.append("--dev")
    try:
        from astroidentify.cli import main as cli_main
    except ImportError:
        print(
            "astroidentify isn't importable here, so only the static pages are served (no image "
            "analysis). Use the project's virtual environment: .venv/bin/python web/serve.py",
            file=sys.stderr,
        )
    else:
        sys.exit(cli_main(["serve", "--host", args.bind, "--port", str(args.port), *rest]))

    handler = functools.partial(NoCacheHandler, directory=str(ROOT))
    with http.server.ThreadingHTTPServer((args.bind, args.port), handler) as server:
        print(f"Serving {ROOT} at http://{args.bind}:{args.port}/ (static only). Ctrl+C to stop.")
        with contextlib.suppress(KeyboardInterrupt):
            server.serve_forever()


if __name__ == "__main__":
    main()
