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

            page.goto(base + APP, wait_until="networkidle")
            assert page.locator(".hero h1").inner_text() == "E06 · 自动驾驶决策与控制"
            assert page.locator(".hero p").inner_text() == "基于 MetaDrive 与 PPO 强化学习算法，学习车辆自主驾驶决策，探索转向、加速、制动与安全控制。"
            assert page.locator(".hero-cta").get_attribute("href") == "?mode=interactive"
            assert page.locator("#e06HeroCover").is_visible()
            page.wait_for_function(
                "() => { const image = document.querySelector('#e06HeroCover'); return image && image.complete && image.naturalWidth > 0; }",
                timeout=15000,
            )
            hero_columns = page.locator(".hero-inner").evaluate("(el) => getComputedStyle(el).gridTemplateColumns.split(' ').length")
            assert hero_columns == 2, f"desktop E06 hero should use text + cover columns, got {hero_columns}"
            try:
                page.wait_for_function("() => document.querySelector('#notebook-status')?.textContent.includes('6 个教学单元')", timeout=60000)
            except Exception:
                print("E06 Notebook status:", page.locator("#notebook-status").inner_text())
                print("E06 Notebook error:", page.locator("#notebook-error").inner_text())
                print("E06 browser errors:", errors)
                raise

            # Inject hostile nested HTML into a copied Notebook response and verify the
            # production renderer strips event handlers and unsafe descendants.
            sanitizer_page = browser.new_page(viewport={"width": 1440, "height": 1000})

            def inject_hostile_notebook_output(route):
                response = route.fetch()
                notebook = json.loads(response.text())
                code_cell = next(cell for cell in notebook["cells"] if cell["cell_type"] == "code")
                code_cell.setdefault("outputs", []).append({
                    "output_type": "display_data",
                    "data": {
                        "text/html": [
                            '<section><img src="invalid" onerror="window.__e06XssExecuted = true">'
                            '<p onclick="window.__e06XssExecuted = true">nested safe text</p>'
                            '<script>window.__e06XssExecuted = true</script></section>'
                        ]
                    },
                    "metadata": {},
                })
                route.fulfill(response=response, body=json.dumps(notebook, ensure_ascii=False))

            sanitizer_page.route("**/E06_MetaDrive_Notebook_V2.0.ipynb", inject_hostile_notebook_output)
            sanitizer_page.goto(base + APP, wait_until="networkidle")
            sanitizer_page.wait_for_function(
                "() => document.querySelector('#notebook-status')?.textContent.includes('6 个教学单元')",
                timeout=60000,
            )
            sanitizer_output = sanitizer_page.locator(".notebook-html-output").last
            sanitized_html = sanitizer_output.inner_html()
            assert "nested safe text" in sanitized_html
            assert "onerror" not in sanitized_html.lower()
            assert "onclick" not in sanitized_html.lower()
            assert "<img" not in sanitized_html.lower()
            assert "<script" not in sanitized_html.lower()
            assert sanitizer_page.evaluate("() => window.__e06XssExecuted === undefined")
            sanitizer_page.close()

            nav = page.locator("#notebookLessonNav .lesson-nav-item")
            assert nav.count() == 6, "Notebook must present six compact navigation items"
            assert page.locator("#notebookLessonPreview .lesson-card").count() == 1, "Only the selected lesson should be rendered"
            assert page.locator("#lesson-setup .lesson-flow-node").count() == 4
            assert page.locator("#lesson-setup .lesson-teaching-focus").count() == 1
            assert page.locator("#lesson-setup .lesson-task").count() == 1
            assert page.locator("#lesson-setup .lesson-links a").count() >= 1
            assert page.locator("#lesson-setup .lesson-notebook-details:not([open])").count() == 1
            assert page.locator("#lesson-setup .nb-cell").count() == 7, "the active lesson source should be prepared in the DOM"
            assert not page.locator("#lesson-setup .lesson-content").is_visible(), "full Notebook cells should be hidden until expanded"
            assert sum(int(b.get_attribute("data-cell-count")) for b in nav.all()) == 55
            assert sum(int(b.get_attribute("data-markdown-count")) for b in nav.all()) == 29
            assert sum(int(b.get_attribute("data-code-count")) for b in nav.all()) == 26
            assert page.locator("#notebookLessonNav .lesson-nav-item.active").count() == 1

            desktop_lesson_layout = page.locator("#notebookLessonLayout").evaluate("(el) => getComputedStyle(el).gridTemplateColumns.split(' ').length")
            assert desktop_lesson_layout == 2, f"Notebook should use a left navigation and right preview on desktop, got {desktop_lesson_layout}"
            lesson_bounds = page.locator("#notebookLessonLayout").evaluate("""el => {
                const nav = el.querySelector('#notebookLessonNav').getBoundingClientRect();
                const preview = el.querySelector('#notebookLessonPreview').getBoundingClientRect();
                const parent = el.getBoundingClientRect();
                return {navRight:nav.right,previewLeft:preview.left,previewRight:preview.right,parentRight:parent.right,
                        navWidth:nav.width,previewWidth:preview.width};
            }""")
            assert lesson_bounds["navRight"] < lesson_bounds["previewLeft"], f"Notebook navigation and preview overlap: {lesson_bounds}"
            assert lesson_bounds["previewRight"] <= lesson_bounds["parentRight"] + 2, f"Notebook preview overflows: {lesson_bounds}"
            assert lesson_bounds["navWidth"] >= 220 and lesson_bounds["previewWidth"] >= 650, f"Notebook desktop proportions are too narrow: {lesson_bounds}"
            study_width = page.locator("#mode-study .study-page").evaluate("(el) => el.getBoundingClientRect().width")
            assert study_width >= 1000, f"Notebook page should use the available desktop width: {study_width}px"

            observed_indices = []
            log_summaries = []
            for button in nav.all():
                lesson_id = button.get_attribute("data-lesson-id")
                cell_count = int(button.get_attribute("data-cell-count"))
                markdown_count = int(button.get_attribute("data-markdown-count"))
                code_count = int(button.get_attribute("data-code-count"))
                button.click()
                lesson = page.locator("#notebookLessonPreview .lesson-card")
                assert lesson.count() == 1 and lesson.get_attribute("id") == "lesson-" + lesson_id
                assert page.locator("#notebookLessonPreview .lesson-teaching-focus").count() == 1
                assert page.locator("#notebookLessonPreview .lesson-task").count() == 1
                assert page.locator("#notebookLessonPreview details.lesson-notebook-details:not([open])").count() == 1
                page.locator("#notebookLessonPreview details.lesson-notebook-details > summary").click()
                assert page.locator("#notebookLessonPreview .nb-cell").count() == cell_count, f"{lesson_id} cell count mismatch"
                assert page.locator("#notebookLessonPreview .nb-markdown-cell").count() == markdown_count, f"{lesson_id} Markdown count mismatch"
                assert page.locator("#notebookLessonPreview .nb-code-cell").count() == code_count, f"{lesson_id} Python cell count mismatch"
                assert page.locator("#notebookLessonPreview .nb-code-cell details.code-cell:not([open])").count() == code_count, f"{lesson_id} code should remain collapsed"
                observed_indices.extend(page.locator("#notebookLessonPreview .nb-cell").evaluate_all("(els) => els.map(el => Number(el.dataset.cell))"))
                log_summaries.extend(page.locator("#notebookLessonPreview .output-details summary").all_inner_texts())
                if lesson_id == "state-action":
                    assert page.locator("#lesson-state-action .lesson-channel-cell").count() == 5
                if lesson_id == "evaluation":
                    assert page.locator("#lesson-evaluation .lesson-evaluation-metric").count() == 3
                    image = page.locator("#lesson-evaluation .lesson-evaluation-chart img")
                    image.scroll_into_view_if_needed()
                    image.evaluate("(img) => img.decode()")
                    assert image.evaluate("(img) => img.complete && img.naturalWidth > 0")
                if lesson_id == "training":
                    image = page.locator("#lesson-training .lesson-training-chart img")
                    image.scroll_into_view_if_needed()
                    image.evaluate("(img) => img.decode()")
                    assert image.evaluate("(img) => img.complete && img.naturalWidth > 0")
                if lesson_id == "replay":
                    images = page.locator("#lesson-replay .lesson-poster-grid img").all()
                    assert len(images) == 4
                    for image in images:
                        image.scroll_into_view_if_needed()
                        image.evaluate("(img) => img.decode()")
                        assert image.evaluate("(img) => img.complete && img.naturalWidth > 0")
                if lesson_id == "delivery":
                    assert page.locator("#lesson-delivery .lesson-asset-item").count() == 4
                page.locator("#notebookLessonPreview details.lesson-notebook-details > summary").click()
                assert page.locator("#notebookLessonPreview .nb-cell").count() == cell_count
                assert not page.locator("#notebookLessonPreview .lesson-content").is_visible(), "closed lesson source should not be visible"
            assert sorted(observed_indices) == list(range(55)), f"all 55 Notebook cells must appear exactly once across the six units: {observed_indices}"
            assert any("13,221 行" in item for item in log_summaries), f"long saved training log was not preserved: {log_summaries}"

            page.locator("#notebookLessonNav .lesson-nav-item[data-lesson-id='setup']").click()
            page.locator("#toggle-codes").click()
            assert page.locator("#notebookLessonPreview details.lesson-notebook-details[open]").count() == 1
            setup_code_count = int(page.locator("#notebookLessonNav .lesson-nav-item[data-lesson-id='setup']").get_attribute("data-code-count"))
            assert page.locator("#notebookLessonPreview .nb-code-cell details.code-cell[open]").count() == setup_code_count
            page.locator("#toggle-codes").click()
            assert page.locator("#notebookLessonPreview details.lesson-notebook-details:not([open])").count() == 1
            assert not page.locator("#notebookLessonPreview .lesson-content").is_visible()
            desktop_overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            assert desktop_overflow <= 2, f"desktop Notebook layout has horizontal overflow: {desktop_overflow}px"

            page.locator('.mode-tab[data-mode="run"]').click()
            assert page.locator("#mode-run .run-card").count() == 1
            assert page.locator("#mode-run .run-modes .run-mode").count() == 2
            layout = page.locator("#mode-run .run-modes").evaluate("(el) => getComputedStyle(el).gridTemplateColumns.split(' ').length")
            assert layout == 2, f"E05-style local/Kaggle layout should be two columns on desktop, got {layout}"
            bounds = page.locator("#mode-run .run-modes").evaluate("""el => {
                const a = el.querySelectorAll('.run-mode');
                const x = a[0].getBoundingClientRect(), y = a[1].getBoundingClientRect(), p = el.getBoundingClientRect();
                return {left:x.left,right:y.right,parentRight:p.right,leftWidth:x.width,rightWidth:y.width,
                        ordered:y.left>x.left,leftBorder:getComputedStyle(a[0]).borderTopWidth,
                        leftPadding:getComputedStyle(a[0]).paddingTop};
            }""")
            assert bounds["ordered"] and bounds["right"] <= bounds["parentRight"] + 2, f"local/Kaggle columns overlap or overflow: {bounds}"
            assert abs(bounds["leftWidth"] - bounds["rightWidth"]) <= 2, f"local/Kaggle columns should have equal width: {bounds}"
            assert bounds["leftBorder"] == "0px" and bounds["leftPadding"] == "0px", f"run modes should remain lightweight text columns: {bounds}"
            assert page.locator("#mode-run pre.command").count() == 1
            assert page.locator("#mode-run .run-mode-download").count() == 2
            local_download = page.locator("#mode-run .run-mode-local .run-mode-download").get_attribute("href")
            kaggle_download = page.locator("#mode-run .run-mode-kaggle .run-mode-download").get_attribute("href")
            assert local_download.endswith("E06_MetaDrive_Teaching_Assets.zip"), f"local mode must download the full package: {local_download}"
            assert kaggle_download.endswith("E06_MetaDrive_Notebook_V2.0.ipynb"), f"Kaggle mode must download the standard Notebook: {kaggle_download}"
            assert page.locator("#mode-run .run-mode-secondary").count() == 1
            assert page.locator("#mode-run .run-mode-resource-link").count() == 1
            assert page.locator("#mode-run .run-hint").count() == 2
            assert page.locator("#mode-run .run-step").count() == 0
            assert page.locator("#mode-run .run-profile-panel").count() == 0
            assert page.locator("#mode-run .run-bottom-note").is_visible()
            run_text = page.locator("#mode-run").inner_text()
            for phrase in ("quick", "standard", "deep", "GENERATE_REPLAY = False", "CAPTURE_3D", "CAPTURE_TOPDOWN"):
                assert phrase in run_text, f"run guidance is missing: {phrase}"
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
            page.goto(base + APP, wait_until="domcontentloaded")
            assert page.locator("#e06HeroCover").is_visible()
            mobile_hero_columns = page.locator(".hero-inner").evaluate("(el) => getComputedStyle(el).gridTemplateColumns.split(' ').length")
            assert mobile_hero_columns == 1, f"mobile E06 hero should stack text and cover, got {mobile_hero_columns}"
            page.locator('.mode-tab[data-mode="run"]').click()
            page.wait_for_timeout(250)
            mobile_columns = page.locator("#mode-run .run-modes").evaluate("(el) => getComputedStyle(el).gridTemplateColumns.split(' ').length")
            assert mobile_columns == 1, f"local/Kaggle columns should stack on narrow screens, got {mobile_columns}"
            study_mobile_width = page.locator("#mode-study .study-page").evaluate("(el) => el.getBoundingClientRect().width")
            nav_mobile_columns = page.locator("#notebookLessonNav").evaluate("(el) => getComputedStyle(el).gridTemplateColumns.split(' ').length")
            assert nav_mobile_columns == 1, f"Notebook lesson navigation should stack on mobile, got {nav_mobile_columns}"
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
    print("E06 Chromium smoke tests passed: compact six-unit Notebook navigation, single active lesson, expandable complete Notebook source, preserved collapsed long logs and Python cells, E05-style two-column Local/Kaggle guide, five independent labs, synchronized replay, state tensors, charts, and mobile layout.")


if __name__ == "__main__":
    main()
