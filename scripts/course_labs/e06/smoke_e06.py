#!/usr/bin/env python3
"""Chromium end-to-end smoke tests for E06 V2.0."""
from __future__ import annotations

import http.server
import json
import os
import socketserver
import threading
import shutil
import argparse
import re
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[3]
DOCS = ROOT / "docs"
APP = "/resources/course-labs/intelligent-perception/e06-app/index.html?rev=20261206-2"


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    """Serve MP4 byte ranges so Chromium can seek just like the public CDN."""

    def send_head(self):
        self._range_length = None
        range_header = self.headers.get("Range")
        if range_header and self.path.lower().endswith(".mp4"):
            path = self.translate_path(self.path)
            try:
                stream = open(path, "rb")
            except OSError:
                self.send_error(404, "File not found")
                return None
            size = os.fstat(stream.fileno()).st_size
            match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header.strip())
            if not match:
                stream.close()
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return None
            first, last = match.groups()
            if first == "":
                suffix = int(last or 0)
                start, end = max(size - suffix, 0), size - 1
            else:
                start = int(first)
                end = int(last) if last else size - 1
            if start >= size or end < start:
                stream.close()
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return None
            end = min(end, size - 1)
            self._range_length = end - start + 1
            stream.seek(start)
            self.send_response(206)
            self.send_header("Content-Type", self.guess_type(path))
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Content-Length", str(self._range_length))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Last-Modified", self.date_time_string(os.fstat(stream.fileno()).st_mtime))
            self.end_headers()
            return stream
        return super().send_head()

    def end_headers(self):
        if self.path.lower().endswith(".mp4") and not self.headers.get("Range"):
            self.send_header("Accept-Ranges", "bytes")
        super().end_headers()

    def copyfile(self, source, outputfile):
        remaining = getattr(self, "_range_length", None)
        if remaining is None:
            return super().copyfile(source, outputfile)
        while remaining > 0:
            chunk = source.read(min(64 * 1024, remaining))
            if not chunk:
                break
            outputfile.write(chunk)
            remaining -= len(chunk)

    def log_message(self, *_args):
        pass


def set_range(page, selector: str, value: int) -> None:
    page.locator(selector).evaluate(
        "(e, v) => { e.value = String(v); e.dispatchEvent(new Event('input', {bubbles:true})); }",
        value,
    )


def delay_seed_3001_fetches(page) -> None:
    page.evaluate(
        """() => {
          const originalFetch = window.fetch.bind(window);
          window.fetch = (input, init) => {
            const url = typeof input === 'string' ? input : input.url;
            if (url.includes('seed-3001')) {
              return new Promise((resolve, reject) => {
                window.setTimeout(() => originalFetch(input, init).then(resolve, reject), 1200);
              });
            }
            return originalFetch(input, init);
          };
        }"""
    )


def assert_latest_case_wins(page, select_selector: str, status_selector: str) -> None:
    delay_seed_3001_fetches(page)
    page.locator(select_selector).select_option("3001")
    page.wait_for_function(
        f"() => document.querySelector('{status_selector}')?.textContent.includes('Seed 3001')",
        timeout=5000,
    )
    page.locator(select_selector).select_option("3000")
    page.wait_for_function(
        f"() => document.querySelector('{status_selector}')?.textContent.includes('已加载 Seed 3000')",
        timeout=15000,
    )
    page.wait_for_timeout(1500)
    status = page.locator(status_selector).inner_text()
    assert "已加载 Seed 3000" in status, f"stale Seed 3001 response overwrote the latest selection: {status}"
    assert page.locator(select_selector).input_value() == "3000"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("app_dir", nargs="?", type=Path)
    args = parser.parse_args()
    if args.app_dir:
        app_dir = args.app_dir.expanduser().resolve()
        root = app_dir.parents[3]
    else:
        root = DOCS
        app_dir = root / "resources/course-labs/intelligent-perception/e06-app"
    preview_dir = app_dir / "assets/card-previews"
    for name in ("replay.jpg", "state-channels.png", "action-control.png", "risk-monitoring.png", "training-return.png"):
        preview = preview_dir / name
        assert preview.is_file() and preview.stat().st_size > 1000, f"Missing real E06 card preview: {preview}"
    os.chdir(root)
    server = socketserver.TCPServer(("127.0.0.1", 0), QuietHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    errors: list[str] = []
    try:
        with sync_playwright() as p:
            launch_options = {"headless": True, "args": ["--no-sandbox", "--disable-dev-shm-usage"]}
            system_chrome = shutil.which("google-chrome") or shutil.which("google-chrome-stable")
            system_chromium = shutil.which("chromium")
            if system_chrome:
                launch_options["executable_path"] = system_chrome
            elif system_chromium:
                launch_options["executable_path"] = system_chromium
            else:
                # The workflow installs the official Chrome channel so H.264 MP4 playback is testable.
                launch_options["channel"] = "chrome"
            browser = p.chromium.launch(**launch_options)
            page = browser.new_page(viewport={"width": 1440, "height": 1000})
            page.on("pageerror", lambda error: errors.append(str(error)))

            page.goto(base + APP, wait_until="domcontentloaded")
            page.wait_for_url("**/e06-lab.html*", timeout=15000)
            assert page.locator(".mode-tab").count() == 2, "E06 must expose only the two approved learning carriers"
            assert page.locator(".lab-card").count() == 5, "E06 must expose five independent experiment pages"
            visible_text = page.locator("body").inner_text()
            assert "ONE NOTEBOOK" not in visible_text and "在线学习 Notebook" not in visible_text
            assert "在线实验探索" in visible_text and "Notebook 下载与运行" in visible_text
            card_images = page.locator(".lab-card img").evaluate_all(
                """async images => {
                    await Promise.all(images.map(async img => { img.loading = "eager"; try { await img.decode(); } catch (_) {} }));
                    return images.map(img => ({src: img.currentSrc || img.src, ok: img.complete && img.naturalWidth > 0}));
                }"""
            )
            assert len(card_images) == 5 and all(item["ok"] for item in card_images), (
                "E06 real-data card previews failed: " + json.dumps(card_images, ensure_ascii=False)
            )
            assert len({item["src"] for item in card_images}) == 5, "E06 must show five distinct experiment previews"
            page.locator('.mode-tab[data-mode="download"]').click()
            assert page.locator("#mode-download").is_visible()
            assert page.locator("#mode-download a[download]").count() >= 2
            assert "E06_MetaDrive_Notebook_V2.0.ipynb" in page.locator("#mode-download").inner_text()
            assert "E06_MetaDrive_Teaching_Assets.zip" in page.locator("#mode-download").inner_text()
            for rel in (
                "/resources/course-labs/intelligent-perception/e06-app/downloads/E06_MetaDrive_Notebook_V2.0.ipynb",
                "/resources/course-labs/intelligent-perception/e06-app/downloads/E06_MetaDrive_Teaching_Assets.zip",
            ):
                response = page.request.get(base + rel)
                assert response.ok and len(response.body()) > 1000, f"E06 download failed: {rel}"
            page.locator('.mode-tab[data-mode="explore"]').click()
            assert page.locator(".lab-card").count() == 5

            replay = base + "/resources/course-labs/intelligent-perception/e06-app/labs/replay.html"
            page.goto(replay, wait_until="domcontentloaded")
            assert page.locator(".topbar a").get_attribute("href") == "../../e06-lab.html?rev=20261206-2"
            assert page.locator(".page-head a.btn").get_attribute("href") == "../../e06-lab.html?rev=20261206-2"
            assert page.locator(".mode-tab").count() == 0
            assert "ONE NOTEBOOK" not in page.locator("body").inner_text()
            assert "在线学习 Notebook" not in page.locator("body").inner_text()
            page.locator(".page-head a.btn").click()
            page.wait_for_url("**/e06-lab.html?rev=20261206-2", timeout=15000)
            assert page.locator(".mode-tab").count() == 2
            assert "Notebook 下载与运行" in page.locator("body").inner_text()
            assert "在线学习 Notebook" not in page.locator("body").inner_text()
            page.goto(replay, wait_until="domcontentloaded")
            assert page.locator(".page-head a.btn").get_attribute("href") == "../../e06-lab.html?rev=20261206-2"
            page.wait_for_function("() => document.querySelector('#replay-load-status')?.textContent.includes('已加载')", timeout=60000)
            page.wait_for_function("() => document.querySelector('#replay-video')?.readyState >= 1", timeout=30000)
            assert page.locator("#episode-select option").count() == 4
            assert float(page.locator("#replay-video").evaluate("(v) => v.duration")) > 0
            set_range(page, "#replay-step", 35)
            page.wait_for_function("() => document.querySelector('#replay-step-label')?.textContent.includes('Frame 35')", timeout=15000)
            assert page.locator("#replay-events .event-button").count() >= 1
            first_event = page.locator("#replay-events .event-button").first
            event_frame = int(first_event.get_attribute("data-frame"))
            first_event.click()
            page.wait_for_function(f"() => Number(document.querySelector('#replay-step').value) === {event_frame}", timeout=15000)
            assert_latest_case_wins(page, "#episode-select", "#replay-load-status")
            assert "seed-3000" in page.locator("#replay-video").get_attribute("poster")
            page.locator("#episode-select").select_option("3105")
            page.wait_for_function("() => document.querySelector('#replay-load-status')?.textContent.includes('Seed 3105')", timeout=15000)

            state = base + "/resources/course-labs/intelligent-perception/e06-app/labs/state.html"
            page.goto(state, wait_until="domcontentloaded")
            page.wait_for_function("() => document.querySelector('#state-load-status')?.textContent.includes('已加载 Seed 3000')", timeout=60000)
            assert page.locator("#state-episode").input_value() == "3000"
            assert page.locator("#state-channel-grid canvas").count() == 5
            assert page.locator(".state-tile").count() == 5
            assert page.locator(".state-tile").first.evaluate("(el) => el.tagName === 'BUTTON' && el.type === 'button'")
            assert_latest_case_wins(page, "#state-episode", "#state-load-status")
            set_range(page, "#state-step", 10)
            assert "Frame 10" in page.locator("#state-frame-label").inner_text()
            page.locator(".state-tile").nth(2).focus()
            page.locator(".state-tile").nth(2).press("Enter")
            assert "当前交通流" in page.locator("#state-channel-title").inner_text()
            assert page.locator(".state-tile").nth(2).get_attribute("aria-pressed") == "true"
            page.locator(".state-tile").nth(3).focus()
            page.locator(".state-tile").nth(3).press("Space")
            assert "前一帧交通流" in page.locator("#state-channel-title").inner_text()
            assert page.locator(".state-tile").nth(3).get_attribute("aria-pressed") == "true"

            action = base + "/resources/course-labs/intelligent-perception/e06-app/labs/action.html"
            page.goto(action, wait_until="domcontentloaded")
            page.wait_for_function("() => document.querySelector('#action-load-status')?.textContent.includes('已加载 Seed 3000')", timeout=60000)
            assert_latest_case_wins(page, "#action-episode", "#action-load-status")
            assert page.locator("#steering-chart path").count() == 1
            assert page.locator("#throttle-chart path").count() == 1
            assert page.locator("#speed-chart path").count() == 1
            set_range(page, "#action-step", 20)
            assert "Step 21" in page.locator("#action-frame-label").inner_text()
            assert "seed=3000" in page.locator("#action-open-replay").get_attribute("href")

            risk = base + "/resources/course-labs/intelligent-perception/e06-app/labs/risk.html"
            page.goto(risk, wait_until="domcontentloaded")
            page.wait_for_function("() => document.querySelector('#risk-load-status')?.textContent.includes('已加载 Seed 3000')", timeout=60000)
            assert_latest_case_wins(page, "#risk-episode", "#risk-load-status")
            assert page.locator("#gap-chart path").count() == 1
            assert page.locator("#ttc-chart path").count() == 1
            assert page.locator("#thw-chart path").count() == 1
            assert page.locator("#risk-strip span").count() >= 1
            risk_event = page.locator("#risk-events .event-button").first
            risk_frame = int(risk_event.get_attribute("data-frame"))
            risk_event.click()
            page.wait_for_function(
                f"() => location.pathname.endsWith('/labs/replay.html') && new URLSearchParams(location.search).get('seed') === '3000' && new URLSearchParams(location.search).get('frame') === '{risk_frame}'",
                timeout=15000,
            )
            page.wait_for_function("() => document.querySelector('#replay-load-status')?.textContent.includes('已加载')", timeout=60000)

            training = base + "/resources/course-labs/intelligent-perception/e06-app/labs/training.html"
            page.goto(training, wait_until="domcontentloaded")
            page.wait_for_function("() => document.querySelectorAll('#training-kpis .kpi').length === 8", timeout=30000)
            page.wait_for_function("() => document.querySelectorAll('#holdout-table tbody tr').length === 5", timeout=15000)
            assert page.locator("#density-table tbody tr").count() == 3
            assert page.locator("#validation-table tbody tr").count() == 4
            assert page.locator("#extended-summary .kpi").count() == 4
            page.wait_for_function("() => document.querySelector('#training-return-image')?.complete && document.querySelector('#training-return-image')?.naturalWidth > 0", timeout=15000)
            page.wait_for_function("() => document.querySelector('#training-outcomes-image')?.complete && document.querySelector('#training-outcomes-image')?.naturalWidth > 0", timeout=15000)

            page.set_viewport_size({"width": 390, "height": 844})
            course_path = "/resources/course-labs/intelligent-perception/e06-lab.html"
            page.goto(base + course_path, wait_until="domcontentloaded")
            assert page.locator(".mode-tab").count() == 2
            assert page.locator(".lab-card").count() == 5
            page.locator('.mode-tab[data-mode="download"]').click()
            mobile_overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            assert mobile_overflow <= 2, f"mobile horizontal overflow in E06 download panel: {mobile_overflow}px"
            mobile_paths = [
                APP,
                course_path,
                "/resources/course-labs/intelligent-perception/e06-app/labs/replay.html",
                "/resources/course-labs/intelligent-perception/e06-app/labs/state.html",
                "/resources/course-labs/intelligent-perception/e06-app/labs/action.html",
                "/resources/course-labs/intelligent-perception/e06-app/labs/risk.html",
                "/resources/course-labs/intelligent-perception/e06-app/labs/training.html",
            ]
            for path in mobile_paths:
                page.goto(base + path, wait_until="domcontentloaded")
                page.wait_for_timeout(250)
                overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                assert overflow <= 2, f"mobile horizontal overflow on {path}: {overflow}px"

            assert not errors, "JavaScript page errors: " + "; ".join(errors)
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    print("E06 Chromium smoke tests passed: two-mode course directory, five distinct real-data thumbnails, Notebook/package downloads, five independent lab pages, synchronized replay, state tensors, charts, risk events, training evaluation, and mobile layout.")


if __name__ == "__main__":
    main()
