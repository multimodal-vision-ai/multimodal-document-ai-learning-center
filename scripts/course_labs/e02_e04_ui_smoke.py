#!/usr/bin/env python3
"""Browser regression checks for the E02–E04 compact teaching-page redesign."""
from __future__ import annotations

import functools
import sys
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright


def main(site_dir: str) -> None:
    site = Path(site_dir).resolve()
    if not (site / "resources/course-labs/intelligent-perception/index.html").is_file():
        raise SystemExit(f"Built course site is missing: {site}")

    handler = functools.partial(SimpleHTTPRequestHandler, directory=str(site))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}/resources/course-labs/intelligent-perception"
    failures: list[str] = []

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True, args=["--no-sandbox"])
            page = browser.new_page(viewport={"width": 1440, "height": 1000})
            page.on("pageerror", lambda error: failures.append(str(error)))

            # E02: Notebook units, browser-lab preview, and deep link.
            page.goto(f"{base}/e02-notebook.html", wait_until="domcontentloaded")
            page.wait_for_function(
                "() => document.querySelector('#notebook-status')?.textContent.includes('已加载')",
                timeout=60000,
            )
            assert page.locator("#toc .lesson-nav-item").count() >= 5
            assert page.locator("#cells .chapter.active").count() == 1
            page.locator("#toc .lesson-nav-item").nth(1).click()
            assert page.locator("#cells .chapter.active").count() == 1
            page.locator("#interactTab").click()
            page.locator('[data-lab-exp="hough"]').click()
            assert "exp=hough" in (page.locator("#e02PreviewOpen").get_attribute("href") or "")
            assert page.locator("#e02PreviewImage").evaluate("(img) => img.complete && img.naturalWidth > 0")
            assert page.locator("#hero-img").evaluate("(img) => img.complete && img.naturalWidth > 0")
            print("E02 compact Notebook and five-item interactive preview: PASS", flush=True)

            # E03: all seven original Notebook sections remain reachable; five lab tabs are linked.
            page.goto(f"{base}/e03-notebook.html", wait_until="domcontentloaded")
            page.wait_for_function(
                "() => document.querySelector('#notebook-status')?.textContent.includes('Python 代码单元')",
                timeout=60000,
            )
            assert page.locator("#notebook-lesson-nav .lesson-nav-item").count() == 7
            assert page.locator("#lessonPreview > .chapter.active").count() == 1
            page.locator("#notebook-lesson-nav .lesson-nav-item").nth(3).click()
            assert page.locator("#lessonPreview > .chapter.active").count() == 1
            page.locator('.learning-tabs a[data-mode="interactive"]').click()
            page.locator('[data-e03-lab="perspective"]').click()
            assert "tab=perspective" in (page.locator("#e03PreviewOpen").get_attribute("href") or "")
            assert page.locator("#e03PreviewImage").evaluate("(img) => img.complete && img.naturalWidth > 0")
            assert page.locator(".hero-img").evaluate("(img) => img.complete && img.naturalWidth > 0")
            print("E03 seven Notebook sections and five-item interactive preview: PASS", flush=True)

            # Verify the E03 deep link selects the requested existing tab.
            page.goto(f"{base}/interactive/e03.html?tab=threshold", wait_until="domcontentloaded")
            page.wait_for_function(
                "() => document.querySelector('[data-tab=threshold]')?.classList.contains('active')",
                timeout=30000,
            )
            print("E03 interactive tab deep link: PASS", flush=True)

            # E04 is generated into the built site after MkDocs finishes.
            page.goto(f"{base}/e04-app/index.html", wait_until="domcontentloaded")
            page.wait_for_function(
                "() => document.querySelector('#nbStatus')?.textContent.includes('已加载同一份标准 Notebook')",
                timeout=60000,
            )
            assert page.locator("#e04LessonNav .lesson-nav-item").count() == 5
            assert page.locator("#e04LessonPreview > .chapter.active").count() == 1
            page.locator("#e04LessonNav .lesson-nav-item").nth(1).click()
            assert page.locator("#e04LessonPreview > .chapter.active").count() == 1
            page.locator('[data-mode="interactive"]').click()
            page.locator('[data-e04-lab="3"]').click()
            assert "tab=3" in (page.locator("#e04PreviewOpen").get_attribute("href") or "")
            assert page.locator("#e04PreviewImage").evaluate("(img) => img.complete && img.naturalWidth > 0")
            assert page.locator(".hero-media img").evaluate("(img) => img.complete && img.naturalWidth > 0")
            print("E04 five Notebook units and five-item interactive preview: PASS", flush=True)

            # Narrow-screen layout must not introduce horizontal page overflow.
            page.set_viewport_size({"width": 390, "height": 844})
            for url in ("e02-notebook.html", "e03-notebook.html", "e04-app/index.html"):
                page.goto(f"{base}/{url}", wait_until="domcontentloaded")
                page.wait_for_timeout(250)
                overflow = page.evaluate(
                    "() => document.documentElement.scrollWidth > document.documentElement.clientWidth + 2"
                )
                if overflow:
                    raise AssertionError(f"Mobile horizontal overflow: {url}")
            print("E02–E04 mobile layout: PASS", flush=True)

            if failures:
                raise AssertionError("Browser page errors: " + " | ".join(failures))
            browser.close()
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: e02_e04_ui_smoke.py BUILT_SITE_DIRECTORY")
    main(sys.argv[1])
