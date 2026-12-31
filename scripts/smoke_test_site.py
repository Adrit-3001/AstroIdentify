"""Check a running AstroIdentify site from the outside: pages, health and one analysis.

    python scripts/smoke_test_site.py http://127.0.0.1:8765                    # made-up stars
    python scripts/smoke_test_site.py https://astro.example.com my-image.jpg   # a real image

With an image, every step of the analysis must succeed. Without one, a small made-up star
field is uploaded; it has no real sky position, so the analysis only has to end cleanly.
``--allow-unhealthy`` accepts a server without index files (used in CI). Standard library only.
"""

import argparse
import json
import random
import struct
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from pathlib import Path


def request(url, data=None, headers=None):
    req = urllib.request.Request(
        url, data=data, headers={"User-Agent": "astroidentify-smoke-test", **(headers or {})}
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def star_field(width=480, height=360, stars=40):
    """A small greyscale PNG with noise and round stars (always the same)."""
    rng = random.Random(1)
    pixels = [[20 + rng.gauss(0, 2) for _ in range(width)] for _ in range(height)]
    for _ in range(stars):
        cx, cy = rng.uniform(10, width - 10), rng.uniform(10, height - 10)
        peak = rng.uniform(60, 200)
        for y in range(int(cy) - 6, int(cy) + 7):
            for x in range(int(cx) - 6, int(cx) + 7):
                pixels[y][x] += peak * 2.718 ** (-((x - cx) ** 2 + (y - cy) ** 2) / 4.5)
    raw = b"".join(b"\0" + bytes(max(0, min(255, round(v))) for v in row) for row in pixels)

    def chunk(kind, body):
        return (
            struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
        )

    header = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("site")
    parser.add_argument("image", nargs="?", type=Path)
    parser.add_argument("--allow-unhealthy", action="store_true")
    parser.add_argument("--timeout", type=float, default=1800, help="seconds for the analysis")
    args = parser.parse_args()
    site = args.site.rstrip("/")

    for attempt in range(60):
        try:
            status, body = request(f"{site}/healthz")
        except OSError as exc:
            status, body = None, str(exc).encode()
        if status in (200, 503):
            break
        if attempt == 59:
            sys.exit(f"FAIL: {site} doesn't answer: {status} {body.decode(errors='replace')}")
        time.sleep(1)  # still starting (the proxy answers 502 until the app is up)
    print(f"/healthz {status}: {body.decode(errors='replace')}")
    if status != 200 and not (args.allow_unhealthy and status == 503 and b'"queue"' in body):
        sys.exit("FAIL: the server says it can't analyse images")

    for path, expected in (("/", 200), ("/analyze.html", 200), ("/privacy.html", 200),
                           ("/serve.py", 404), ("/nothing-here", 404)):  # fmt: skip
        status, _ = request(site + path)
        print(f"{path} {status}")
        if status != expected:
            sys.exit(f"FAIL: expected {expected}")

    data = args.image.read_bytes() if args.image else star_field()
    name = args.image.name if args.image else "smoke-test.png"
    started = time.monotonic()
    status, body = request(f"{site}/api/jobs", data, {"X-Filename": urllib.parse.quote(name)})
    if status != 202:
        sys.exit(f"FAIL: upload refused ({status}): {body.decode(errors='replace')}")
    job_id = json.loads(body)["id"]
    print(f"uploaded {name}: {site}/analyze.html#job={job_id}")
    while True:
        job = json.loads(request(f"{site}/api/jobs/{job_id}")[1])
        if job["state"] in ("done", "failed"):
            break
        if time.monotonic() - started > args.timeout:
            sys.exit(f"FAIL: still {job['state']} after {args.timeout:g} s")
        time.sleep(2)
    outcome = (job.get("result") or {}).get("outcome") or {}
    print(f"{job['state']} after {time.monotonic() - started:.0f} s: {job['progress']}")
    print(json.dumps(outcome or job.get("error"), indent=2, ensure_ascii=False))
    if job["state"] != "done":
        sys.exit("FAIL: the analysis crashed")
    if args.image and job["progress"]["failed"]:
        sys.exit(f"FAIL: the step {job['progress']['failed']!r} didn't succeed (see above)")
    print("PASS")


if __name__ == "__main__":
    main()
