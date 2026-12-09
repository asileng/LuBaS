"""Rebuild the static PDFs from their HTML sources.

Usage:
    python3 build_pdfs.py

Requires Playwright's Chromium headless shell (already present on this machine).
If the browser path changes, set CHROME_PATH to the chrome-headless-shell binary.
"""

from __future__ import annotations

import glob
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent

JOBS = [
    ("student-report-oo1-print.html", "student-report-oo1.pdf"),
    ("sample-oo1.html", "sample-oo1.pdf"),
    ("graph-oo1-large.html", "graph-oo1-large.pdf"),
]


def find_chrome() -> str:
    env = os.environ.get("CHROME_PATH")
    if env and Path(env).exists():
        return env
    patterns = [
        str(Path.home() / ".cache/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell"),
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
        "/usr/bin/google-chrome",
    ]
    for pattern in patterns:
        hits = glob.glob(pattern)
        if hits:
            return sorted(hits)[-1]
    raise SystemExit("找不到 Chromium；请设置 CHROME_PATH")


def main() -> None:
    exe = find_chrome()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=exe)
        for src, dst in JOBS:
            src_path = ROOT / src
            dst_path = ROOT / dst
            page = browser.new_page(viewport={"width": 1100, "height": 1300})
            page.goto(src_path.as_uri())
            page.wait_for_timeout(600)
            page.pdf(
                path=str(dst_path),
                print_background=True,
                prefer_css_page_size=True,
            )
            page.close()
            print(f"{dst}: {dst_path.stat().st_size/1024:.0f} KB")
        browser.close()


if __name__ == "__main__":
    main()
