#!/usr/bin/env python3
"""Chromium end-to-end smoke tests for E06 V2.0."""
from __future__ import annotations

import http.server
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
APP = "/resources/course-labs/intelligent-perception/e06-app/index.html"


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


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("app_dir", nargs="?", type=Path)
    args = parser.parse_args()
    if args.app_dir:
        app_dir = args.app_dir.expanduser().resolve()
        root = app_dir.parents[3]
    else:
        root = DOCS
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

            page.goto(base + APP, wait_until="networkidle")
            try:
                page.wait_for_function("() => document.querySelector('#notebook-status')?.textContent.includes('6 个教学单元')", timeout=60000)
            except Exception:
                print("E06 Notebook status:", page.locator("#notebook-status").inner_text())
                print("E06 Notebook error:", page.locator("#notebook-error").inner_text())
                print("E06 browser errors:", errors)
                raise
            assert page.locator(".lesson-card").count() == 6
            assert page.locator(".nb-markdown-cell").count() == 29
            assert page.locator(".nb-code-cell").count() == 26
            assert page.locator(".nb-cell").count() == 55
            code_state = page.locator(".nb-code-cell details.code-cell").evaluate_all("(els) => els.map(el => ({open:el.open,hasOpen:el.hasAttribute('open')}))")
            assert len(code_state) == 26 and all(not item["open"] and not item["hasOpen"] for item in code_state), f"Python cells must start collapsed: {code_state}"
            assert page.locator(".lesson-notebook-details").count() == 0, "Notebook markdown and saved outputs should be visible without a second outer accordion"
            assert page.locator(".output-details").count() >= 1, "Very long saved logs should be collapsed separately"
            assert page.locator(".output-details:not([open])").count() >= 1
            assert any("13,221 行" in item for item in page.locator(".output-details summary").all_inner_texts()), "long training log should report its real line count"
            assert page.locator("#lesson-state-action .lesson-channel-cell").count() == 5
            assert page.locator("#lesson-evaluation .lesson-evaluation-metric").count() == 3
            assert page.locator("#lesson-delivery .lesson-asset-item").count() == 4
            assert page.locator("#lesson-setup .nb-cell").count() == 7
            cell_indices = page.locator(".nb-cell").evaluate_all("(els) => els.map(el => Number(el.dataset.cell))")
            assert sorted(cell_indices) == list(range(55)), f"Notebook cells must appear exactly once and in full: {cell_indices}"
            study_bounds = page.locator("#mode-study .study-page").evaluate("(el) => { const r=el.getBoundingClientRect(); return {width:r.width,left:r.left,right:r.right}; }")
            assert study_bounds["width"] <= 780, f"E06 Notebook should use a centered E05-style narrow column: {study_bounds}"
            assert abs(study_bounds["left"] - (1440-study_bounds["width"])/2) <= 3, f"E06 Notebook column should be centered: {study_bounds}"
            assert page.locator("#notebook-toc").count() == 0, "E05-style lesson cards should not retain the long sticky TOC column"
            for card in page.locator(".lesson-card").all():
                assert card.locator(".code-cell").count() >= 1, "Each lesson card must expose its relevant Python source"
                assert card.locator(".lesson-task").count() == 1, "Each lesson card must include its exploration task"
                assert card.locator(".lesson-links a").count() >= 1, "Each lesson card must link to the related browser experiment"
            assert page.locator("#lesson-training .lesson-training-chart img").count() == 1
            assert page.locator("#lesson-evaluation .lesson-evaluation-chart img").count() == 1
            assert page.locator("#lesson-replay .lesson-poster-grid img").count() == 4
            for selector in ("#lesson-training .lesson-training-chart img", "#lesson-evaluation .lesson-evaluation-chart img", "#lesson-replay .lesson-poster-grid img"):
                images = page.locator(selector).all()
                assert images, f"expected teaching images for {selector}"
                for image in images:
                    image.scroll_into_view_if_needed()
                    image.evaluate("(img) => img.decode()")
                    assert image.evaluate("(img) => img.complete && img.naturalWidth > 0"), f"teaching image failed to decode: {selector}"
            desktop_overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            assert desktop_overflow <= 2, f"desktop Notebook layout has horizontal overflow: {desktop_overflow}px"
            assert page.locator('a[download][href*="E06_MetaDrive_Notebook_V2.0.ipynb"]').count() == 3, "Online, local, and Kaggle entry points must download the same V2.0 Notebook"
            page.locator("#toggle-codes").click()
            assert page.locator(".nb-code-cell details.code-cell[open]").count() == 26
            page.locator("#toggle-codes").click()
            assert page.locator(".lesson-notebook-details:not([open])").count() == 6
            assert page.locator(".nb-code-cell details:not([open])").count() == 26

            page.locator('.mode-tab[data-mode="run"]').click()
            assert page.locator("#mode-run .run-modes .run-mode").count() == 2
            layout = page.locator("#mode-run .run-modes").evaluate("(el) => getComputedStyle(el).gridTemplateColumns.split(' ').length")
            assert layout == 2, f"E05-style local/Kaggle layout should be two columns on desktop, got {layout}"
            bounds = page.locator("#mode-run .run-modes").evaluate("""el => {
                const a = el.querySelectorAll('.run-mode');
                const x = a[0].getBoundingClientRect(), y = a[1].getBoundingClientRect(), p = el.getBoundingClientRect();
                return {left:x.left,right:y.right,parentRight:p.right,leftWidth:x.width,rightWidth:y.width,ordered:y.left>x.left};
            }""")
            assert bounds["ordered"] and bounds["right"] <= bounds["parentRight"] + 2, f"local/Kaggle columns overlap or overflow: {bounds}"
            assert abs(bounds["leftWidth"] - bounds["rightWidth"]) <= 2, f"local/Kaggle columns should have equal width: {bounds}"
            assert page.locator("#mode-run pre.command").count() == 2
            assert page.locator("#mode-run .run-mode-download").count() == 2
            run_downloads = page.locator("#mode-run .run-mode-download").evaluate_all("(els) => els.map(el => el.getAttribute('href'))")
            assert len(set(run_downloads)) == 1, f"local and Kaggle must use the same Notebook: {run_downloads}"
            assert page.locator("#mode-run .run-step").count() == 0
            assert page.locator("#mode-run .run-profile-panel").count() == 0
            assert page.locator("#mode-run .run-bottom-note").is_visible()
            assert "GENERATE_REPLAY = False" in page.locator("#mode-run").inner_text()

            page.locator('.mode-tab[data-mode="interactive"]').click()
            assert page.locator(".experiment-nav-item").count() == 5
            assert "MetaDrive 真实仿真回放" in page.locator("#experimentPreviewTitle").inner_text()
            page.locator('.experiment-nav-item[data-experiment="state"]').click()
            assert "84×84×5 状态空间" in page.locator("#experimentPreviewTitle").inner_text()
            assert page.locator("#experimentPreviewOpen").get_attribute("href") == "labs/state.html"
            assert page.locator("#experimentPreviewVisual .preview-state-cell").count() == 5
            page.locator('.experiment-nav-item[data-experiment="risk"]').click()
            assert "风险监测" in page.locator("#experimentPreviewTitle").inner_text()
            assert page.locator("#experimentPreviewVisual .preview-risk-track span").count() == 4
            page.locator('.experiment-nav-item[data-experiment="training"]').click()
            assert page.locator("#experimentPreviewVisual img").get_attribute("src") == "evaluation/E06_training_return_v20.png"
            page.locator('.experiment-nav-item[data-experiment="replay"]').click()

            replay = base + "/resources/course-labs/intelligent-perception/e06-app/labs/replay.html"
            page.goto(replay, wait_until="domcontentloaded")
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
            page.locator("#episode-select").select_option("3105")
            page.wait_for_function("() => document.querySelector('#replay-load-status')?.textContent.includes('Seed 3105')", timeout=15000)

            state = base + "/resources/course-labs/intelligent-perception/e06-app/labs/state.html"
            page.goto(state, wait_until="domcontentloaded")
            page.wait_for_function("() => document.querySelector('#state-load-status')?.textContent.includes('已加载')", timeout=60000)
            assert page.locator("#state-channel-grid canvas").count() == 5
            set_range(page, "#state-step", 10)
            assert "Frame 10" in page.locator("#state-frame-label").inner_text()
            page.locator(".state-tile").nth(2).click()
            assert "当前交通流" in page.locator("#state-channel-title").inner_text()

            action = base + "/resources/course-labs/intelligent-perception/e06-app/labs/action.html"
            page.goto(action, wait_until="domcontentloaded")
            page.wait_for_function("() => document.querySelector('#action-load-status')?.textContent.includes('已加载')", timeout=60000)
            assert page.locator("#steering-chart path").count() == 1
            assert page.locator("#throttle-chart path").count() == 1
            assert page.locator("#speed-chart path").count() == 1
            set_range(page, "#action-step", 20)
            assert "Step 21" in page.locator("#action-frame-label").inner_text()
            assert "seed=3000" in page.locator("#action-open-replay").get_attribute("href")

            risk = base + "/resources/course-labs/intelligent-perception/e06-app/labs/risk.html"
            page.goto(risk, wait_until="domcontentloaded")
            page.wait_for_function("() => document.querySelector('#risk-load-status')?.textContent.includes('已加载')", timeout=60000)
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
            page.goto(base + APP, wait_until="domcontentloaded")
            page.locator('.mode-tab[data-mode="run"]').click()
            page.wait_for_timeout(250)
            mobile_columns = page.locator("#mode-run .run-modes").evaluate("(el) => getComputedStyle(el).gridTemplateColumns.split(' ').length")
            assert mobile_columns == 1, f"local/Kaggle columns should stack on narrow screens, got {mobile_columns}"
            study_mobile_width = page.locator("#mode-study .study-page").evaluate("(el) => el.getBoundingClientRect().width")
            assert study_mobile_width <= 390, f"Notebook column should fit the mobile viewport, got {study_mobile_width}px"
            mobile_overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            assert mobile_overflow <= 2, f"mobile horizontal overflow in local/Kaggle section: {mobile_overflow}px"
            for path in (
                APP,
                "/resources/course-labs/intelligent-perception/e06-app/labs/replay.html",
                "/resources/course-labs/intelligent-perception/e06-app/labs/state.html",
                "/resources/course-labs/intelligent-perception/e06-app/labs/action.html",
                "/resources/course-labs/intelligent-perception/e06-app/labs/risk.html",
                "/resources/course-labs/intelligent-perception/e06-app/labs/training.html",
            ):
                page.goto(base + path, wait_until="domcontentloaded")
                page.wait_for_timeout(250)
                overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                assert overflow <= 2, f"mobile horizontal overflow on {path}: {overflow}px"

            assert not errors, "JavaScript page errors: " + "; ".join(errors)
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    print("E06 Chromium smoke tests passed: centered compact Notebook cards, visible Markdown/results, collapsed Python and long logs, concise Local/Kaggle two-column cards, 5 independent labs, synchronized replay, state tensors, charts, mobile layout.")


if __name__ == "__main__":
    main()
