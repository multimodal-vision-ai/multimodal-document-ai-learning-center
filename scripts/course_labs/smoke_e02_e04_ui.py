#!/usr/bin/env python3
"""Chromium checks for the compact E02–E04 course landing-page presentation."""
from __future__ import annotations

import argparse
import functools
import http.server
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("site_dir", type=Path)
    args = parser.parse_args()
    site = args.site_dir.expanduser().resolve()
    course = "/resources/course-labs/intelligent-perception"
    assert (site / course.lstrip("/") / "e02-notebook.html").is_file()
    assert (site / course.lstrip("/") / "e03-notebook.html").is_file()
    assert (site / course.lstrip("/") / "e04-app/index.html").is_file()

    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0),
        functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(site)),
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}{course}"
    errors: list[str] = []

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
            page = browser.new_page(viewport={"width": 1440, "height": 1000})
            page.on("pageerror", lambda error: errors.append(str(error)))

            # E02: Notebook is reduced to one selected unit; browser tasks use a
            # left catalogue and a right preview card, while the original app stays intact.
            page.goto(base + "/e02-notebook.html", wait_until="domcontentloaded")
            page.wait_for_function("document.querySelector('#status')?.textContent.includes('真实执行后的 Notebook 教学内容')", timeout=60000)
            assert page.locator("h1#title").inner_text() == "E02 · 传统车道线检测"
            page.wait_for_function("() => { const i=document.querySelector('#hero-img'); return i && i.complete && i.naturalWidth>100; }", timeout=15000)
            assert page.locator("#toc [data-chapter-id]").count() == 6
            nav_labels = page.locator("#toc [data-chapter-id] strong").all_text_contents()
            assert "Canny" in nav_labels[0] and "连续视频" in nav_labels[-1], nav_labels
            assert not any(any(term in label for term in ("E02", "环境与素材", "总结")) for label in nav_labels), nav_labels
            assert page.locator("#cells > .chapter").count() == 6
            assert page.locator("#cells > .chapter.active").count() == 1
            assert "Canny" in page.locator("#cells > .chapter.active h2").inner_text()
            assert page.locator("#cells > p.mvai-status").count() == 0, "Notebook loading placeholder should be removed after render"
            assert page.locator("#notebook-preparation").is_visible()
            assert page.locator("#notebook-preparation > details.mvai-context-details").evaluate("(d) => d.open") is False
            page.locator("#notebook-preparation > details.mvai-context-details > summary").click()
            assert "Hough 候选线段不是人工 Ground Truth" in page.locator("#notebook-preparation-content").inner_text()
            assert page.locator("#notebook-summary").is_visible()
            assert "选择一个失败案例" in page.locator("#notebook-summary-content").inner_text()
            page.locator("#toc [data-chapter-id]").last.click()
            assert "06 · 连续视频" in page.locator("#cells > .chapter.active h2").inner_text()
            assert page.locator("#cells > .chapter.active #video-processed").count() == 1
            # Choose a unit that contains executable code before testing the compact toggle.
            nav_count = page.locator("#toc [data-chapter-id]").count()
            chosen = False
            for index in range(nav_count):
                page.locator("#toc [data-chapter-id]").nth(index).click()
                if page.locator("#cells > .chapter.active details.code-cell").count():
                    chosen = True
                    break
            assert chosen, "E02 active Notebook unit has no expandable Python code"
            active_code_count = page.locator("#cells > .chapter.active details.code-cell").count()
            page.locator("#toggle-codes").click()
            assert page.locator("#cells > .chapter.active details.code-cell[open]").count() == active_code_count
            page.locator("#toggle-codes").click()
            assert page.locator("#cells > .chapter.active details.code-cell[open]").count() == 0

            page.locator("#interactTab").click()
            assert page.locator("#mode-interactive").is_visible()
            assert page.locator("[data-mvai-preview-item]").count() == 5
            preview_cases = [
                ("canny", "01", "e02-canny-edges.jpg", "Canny 边缘"),
                ("roi", "02", "e02-roi-region.jpg", "ROI 感兴趣区域"),
                ("hough", "03", "e02-hough-candidates.jpg", "Hough 候选线"),
                ("fit", "04", "e02-left-right-fit.jpg", "左右边界几何拟合"),
                ("generalization", "05", "e02-generalization-scenes.jpg", "九图泛化与连续视频"),
            ]
            for preview_id, number, image_name, title in preview_cases:
                page.locator(f'[data-preview-id="{preview_id}"]').click()
                assert title in page.locator("[data-mvai-preview-panel] h3[data-preview-title]").inner_text()
                assert f"当前实验 · {number}" == page.locator("[data-preview-current]").inner_text()
                image = page.locator("[data-mvai-preview-panel] img[data-preview-image]")
                assert image.get_attribute("src").endswith(image_name)
                page.wait_for_function("""name => {
                    const i=document.querySelector('[data-mvai-preview-panel] img[data-preview-image]');
                    return i && i.complete && i.naturalWidth>100 && i.src.endsWith(name);
                }""", arg=image_name, timeout=15000)
            assert "exp=generalization" in page.locator("[data-preview-link]").get_attribute("href")

            # E03: five core Notebook experiments plus the retained video and limits units.
            page.goto(base + "/e03-notebook.html", wait_until="domcontentloaded")
            page.wait_for_function("document.querySelector('#notebook-status')?.textContent.startsWith('E03 标准 Notebook')", timeout=60000)
            assert page.locator("[data-mvai-lesson-target]").count() == 7
            page.locator('[data-mvai-lesson-target="e034"]').click()
            assert page.locator("#notebookPreview > .chapter.active").get_attribute("id") == "e034"
            page.locator('.learning-tabs a[data-mode="interactive"]').click()
            assert page.locator("#mode-interactive").is_visible()
            assert page.locator("[data-mvai-preview-item]").count() == 5
            page.locator('[data-preview-id="video"]').click()
            assert "tab=video" in page.locator("[data-preview-link]").get_attribute("href")
            page.wait_for_function("() => { const i=document.querySelector('[data-mvai-preview-panel] img[data-preview-image]'); return i && i.complete && i.naturalWidth>100; }", timeout=15000)

            e03 = browser.new_page(viewport={"width": 1280, "height": 900})
            e03.on("pageerror", lambda error: errors.append(str(error)))
            e03.goto(base + "/interactive/e03.html?embed=1&tab=perspective", wait_until="domcontentloaded")
            e03.wait_for_function("document.querySelector('#loadStats')?.textContent.includes('8 个图像区域已完成渲染')", timeout=45000)
            assert e03.locator('[data-tab="perspective"].active').count() == 1
            assert e03.locator("#bird").get_attribute("data-ready") == "true"

            # E04: the staged standalone application uses the same layout and
            # deep-links to the selected tab without changing inference behavior.
            e04page = browser.new_page(viewport={"width": 1440, "height": 1000})
            e04page.on("pageerror", lambda error: errors.append(str(error)))
            e04page.goto(base + "/e04-app/index.html", wait_until="domcontentloaded")
            e04page.wait_for_function("document.querySelector('#nbStatus')?.textContent.includes('已加载同一份标准 Notebook')", timeout=60000)
            assert e04page.locator("h1").inner_text() == "E04 · YOLO 道路目标检测"
            e04page.wait_for_function("() => { const i=document.querySelector('.hero img'); return i && i.complete && i.naturalWidth>100; }", timeout=15000)
            assert e04page.locator("[data-mvai-lesson-target]").count() == 5
            e04page.locator('[data-mvai-lesson-target="e044"]').click()
            assert e04page.locator("#notebookPreview > .chapter.active").get_attribute("id") == "e044"
            e04page.locator("#toggle").click()
            assert e04page.locator("#notebookDetails").evaluate("(d)=>d.open") is True
            e04page.locator("#toggle").click()
            assert e04page.locator("#notebookDetails").evaluate("(d)=>d.open") is False

            e04page.locator('[data-mode="interactive"]').click()
            assert e04page.locator("#mode-interactive").is_visible()
            assert e04page.locator("[data-mvai-preview-item]").count() == 5
            e04page.locator('[data-preview-id="nms"]').click()
            assert "tab=3" in e04page.locator("[data-preview-link]").get_attribute("href")
            e04page.wait_for_function("() => { const i=document.querySelector('[data-mvai-preview-panel] img[data-preview-image]'); return i && i.complete && i.naturalWidth>100; }", timeout=15000)

            e04lab = browser.new_page(viewport={"width": 1280, "height": 900})
            e04lab.on("pageerror", lambda error: errors.append(str(error)))
            e04lab.goto(base + "/interactive/e04.html?tab=3", wait_until="domcontentloaded")
            e04lab.wait_for_function("document.querySelector('#topic')?.textContent.includes('IoU 与 NMS')", timeout=30000)
            assert e04lab.locator('[data-tab="3"].active').count() == 1
            e04lab.locator("#leftFig[data-ready='1']").wait_for(timeout=20000)
            root_assets = e04lab.evaluate("""async () => {
                const [model, runtime] = await Promise.all([
                    fetch('../e04-app/e04-models/yolo26n-320-raw.onnx', {method:'HEAD'}),
                    fetch('../e04-app/e04-runtime/ort.webgpu.min.mjs', {method:'HEAD'})
                ]);
                return [model.status, runtime.status];
            }""")
            assert root_assets == [200, 200], f"E04 root interactive asset paths failed: {root_assets}"

            # The E04 landing page also ships a nested copy of the interactive
            # app. Check that its shared module resolves media/runtime/model
            # resources from e04-app/ rather than the course root.
            e04nested = browser.new_page(viewport={"width": 1280, "height": 900})
            e04nested.on("pageerror", lambda error: errors.append(str(error)))
            e04nested.goto(base + "/e04-app/interactive/e04.html?tab=3", wait_until="domcontentloaded")
            e04nested.wait_for_function("document.querySelector('#leftFig')?.dataset.ready === '1'", timeout=20000)
            nested_assets = e04nested.evaluate("""async () => {
                const [model, runtime, media] = await Promise.all([
                    fetch('../e04-models/yolo26n-320-raw.onnx', {method:'HEAD'}),
                    fetch('../e04-runtime/ort.webgpu.min.mjs', {method:'HEAD'}),
                    fetch('../e04-media/frames/B1.jpg', {method:'HEAD'})
                ]);
                return [model.status, runtime.status, media.status];
            }""")
            assert nested_assets == [200, 200, 200], f"E04 nested interactive asset paths failed: {nested_assets}"

            # Desktop uses the same two-column hero; narrow screens collapse
            # navigation and previews to one column without horizontal overflow.
            for target in (page, e04page):
                target.set_viewport_size({"width": 390, "height": 844})
                overflow = target.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                assert overflow <= 2, f"mobile horizontal overflow: {overflow}px"
            assert not errors, "JavaScript page errors: " + "; ".join(errors)
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    print("E02–E04 compact DEV layout QA PASS: Notebook units, selected previews, hero covers, deep links, original E03/E04 browser apps, and mobile layout.")


if __name__ == "__main__":
    main()
