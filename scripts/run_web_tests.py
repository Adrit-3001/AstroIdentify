"""Run the landing page's offline motion suite in Chromium."""

import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
URL = "http://127.0.0.1:8765/tests/"


def run_tests(server):
    with sync_playwright() as engine:
        browser = engine.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        page = browser.new_page()
        page.on("console", lambda msg: print(msg.type, msg.text))
        page.on("pageerror", lambda error: print("Page error:", error))
        for _ in range(100):
            if server.poll() is not None:
                raise SystemExit("Static server exited before the tests started")
            try:
                with urlopen(URL, timeout=1):
                    break
            except OSError:
                time.sleep(0.1)
        else:
            raise SystemExit("Static server did not become ready")
        try:
            page.goto(URL, timeout=15000)
            page.wait_for_function("['PASS', 'FAIL'].includes(document.title)", timeout=30000)
            return 0 if page.title() == "PASS" else 1
        finally:
            print(page.locator("body").inner_text(timeout=2000))
            browser.close()


def main():
    # Isolate the static server from any local installation of the science package.
    command = [sys.executable, "-I", "-S", "web/serve.py", "--port", "8765"]
    with subprocess.Popen(command, cwd=ROOT) as server:
        try:
            return run_tests(server)
        finally:
            server.terminate()


if __name__ == "__main__":
    sys.exit(main())
