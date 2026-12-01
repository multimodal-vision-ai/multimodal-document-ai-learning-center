"""Browser smoke test for the static E05 DEV app and generated video outputs."""
from __future__ import annotations
import functools
import http.server
import os
import sys
import threading
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(sys.argv[1]).resolve()
assert (root / "index.html").is_file(), root
video_dir = root / "assets/video-comparison"
manifest_path = video_dir / "index.json"
assert manifest_path.is_file(), "E05 real video inference manifest missing"
manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
assert manifest["version"] == "E05-video-compare-1.0"
assert set(manifest["scenes"]) == {"A", "B", "C"}
assert len(manifest["models"]) == 4
for scene, data in manifest["scenes"].items():
    assert data["frames"] == 300 and abs(data["duration_s"] - 12.0) < 0.05
    files = [data["source"], data["composite"], data["poster"], *data["outputs"].values()]
    assert len(files) == 7
    for name in files:
        p = video_dir / name
        assert p.is_file() and p.stat().st_size > 1000, f"missing/empty E05 video asset: {name}"
    assert set(data["outputs"]) == {"detr-r50", "rtdetr-l", "yolo26n", "yolo26s"}

server = http.server.ThreadingHTTPServer(
    ("127.0.0.1", 0), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(root.parent))
)
threading.Thread(target=server.serve_forever, daemon=True).start()
errors: list[str] = []
try:
    with sync_playwright() as p:
        exe = os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE")
        if not exe and Path("/usr/bin/chromium").is_file():
            exe = "/usr/bin/chromium"
        browser = p.chromium.launch(headless=True, executable_path=exe, args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append("console: " + m.text) if m.type == "error" else None)
        base = f"http://127.0.0.1:{server.server_port}/{root.name}"
        response = page.goto(base + "/index.html", wait_until="networkidle", timeout=30000)
        assert response and response.ok, "E05 index did not load"
        page.wait_for_function(
            "document.querySelector('#initStatus')?.textContent.includes('真实教学数据已加载')",
            timeout=30000,
        )
        # Some lesson images intentionally live inside inactive tabs or hidden
        # reference panels. They must be decoded and checked, but scrolling a
        # display:none image into view is invalid and causes Playwright to time out.
        image_results = page.locator("img").evaluate_all(
            """async (images) => {
                await Promise.all(images.map(async (img) => {
                    img.loading = "eager";
                    if (!img.complete) {
                        await new Promise((resolve) => {
                            const done = () => resolve();
                            img.addEventListener("load", done, {once: true});
                            img.addEventListener("error", done, {once: true});
                            if (img.complete) resolve();
                        });
                    }
                    try { await img.decode(); } catch (_) {}
                }));
                return images.map((img) => ({
                    src: img.currentSrc || img.src,
                    loaded: img.complete && img.naturalWidth > 0,
                    naturalWidth: img.naturalWidth,
                    display: getComputedStyle(img).display
                }));
            }"""
        )
        broken_images = [item for item in image_results if not item["loaded"]]
        assert not broken_images, "lesson images failed: " + json.dumps(broken_images, ensure_ascii=False)
        for rel in [
            "downloads/E05_Visual_Transformer_Exploration.ipynb",
            "downloads/E05_Notebook_Package.zip",
            "downloads/E05_teacher_guide.pdf",
        ]:
            r = page.request.get(base + "/" + rel)
            assert r.ok and len(r.body()) > 1000, f"download failed: {rel}"

        page.locator("nav [data-tab='interactive']").click()
        page.locator("#patch").select_option("8")
        assert "784" in page.locator("#patchStats").inner_text(), "Patch Size 8 did not produce 784 tokens"
        assert page.locator("#patchSamples table tbody tr").count() == 9
        page.locator("#patch").select_option("32")
        assert "49" in page.locator("#patchStats").inner_text(), "Patch Size 32 did not produce 49 tokens"
        assert page.locator("#patchId").input_value() == "25", "Patch Size 32 should default to an image-content token, not padding"
        assert "完全位于真实图像内容内" in page.locator("#patchExplain").inner_text()
        assert page.locator("#tokenMap").evaluate("c => new Set(c.getContext('2d').getImageData(0,0,c.width,c.height).data).size > 10")
        assert page.locator("#embeddingNote").is_visible(), "32×32 teaching grid must not claim a trained ViT embedding"
        page.locator("#patchId").fill("45")
        assert "补边区域" in page.locator("#patchExplain").inner_text(), "padding token should be explicitly explained"
        page.locator("#patch").select_option("16")
        assert page.locator("#embeddingPanel").is_visible(), "real ViT-B/16 embedding should appear at Patch Size 16"
        assert "768维" in page.locator("#embInfo").inner_text()

        assert page.locator("#cropHistory").is_visible(), "Experiment 04 should show the Python historical baseline before live inference"
        assert page.locator("#cropFocusHistory").is_visible(), "Experiment 04 should show the real wide-crop reference result"
        assert page.locator("#cropOutput").is_hidden()
        assert "历史基线" in page.locator("#cropOutputCaption").inner_text()
        page.locator("#cropPreset").select_option("wide")
        wide_stats = page.locator("#cropStats").inner_text()
        page.locator("#cropPreset").select_option("close")
        close_stats = page.locator("#cropStats").inner_text()
        assert wide_stats != close_stats, "Crop presets did not change the input geometry"

        # Wait for the default four-model video source, then compare the UI
        # label with the title actually supplied by the generated manifest.
        page.wait_for_function(
            "document.querySelector('#videoComparisonPlayer')?.getAttribute('src')?.endsWith('B_four-models.mp4')",
            timeout=20000,
        )
        video_manifest_response = page.request.get(base + "/assets/video-comparison/index.json")
        assert video_manifest_response.ok, "video comparison manifest did not load"
        video_manifest = video_manifest_response.json()
        expected_scene_title = video_manifest["scenes"]["B"]["title"]
        video_status = page.locator("#videoComparisonStatus").inner_text()
        print("E05 video status:", video_status, flush=True)
        assert expected_scene_title in video_status, (
            f"video scene title mismatch: expected {expected_scene_title!r}, got {video_status!r}"
        )
        assert "300 帧" in video_status, f"video status missing full-frame count: {video_status!r}"
        player = page.locator("#videoComparisonPlayer")
        assert player.get_attribute("src").endswith("B_four-models.mp4"), "default video view should be four-model comparison"
        page.locator("#videoScene").select_option("A")
        assert player.get_attribute("src").endswith("A_four-models.mp4")
        page.locator("#videoMode").select_option("single")
        assert page.locator("#videoModelWrap").is_visible()
        page.locator("#videoModel").select_option("yolo26s")
        assert player.get_attribute("src").endswith("A_yolo26s.mp4")
        page.locator("#videoMode").select_option("source")
        assert player.get_attribute("src").endswith("source_A.mp4")
        assert page.locator("#videoDownloadLinks a").count() == 8
        assert page.locator("#videoSummary tbody tr").count() == 4

        page.wait_for_function("document.querySelector('#vitStats')?.textContent.includes('权重之和')", timeout=20000)
        before = page.locator("#vitStats").inner_text()
        page.locator("#temperature").evaluate(
            "e => {e.value='0.50'; e.dispatchEvent(new Event('input',{bubbles:true}));}"
        )
        page.wait_for_function("(old) => document.querySelector('#vitStats')?.innerText !== old", arg=before, timeout=20000)
        after = page.locator("#vitStats").inner_text()
        assert before != after, "Softmax temperature produced no visible change"
        page.locator("#detrQ").evaluate(
            "e => {e.value='37'; e.dispatchEvent(new Event('input',{bubbles:true}));}"
        )
        assert "Q37" in page.locator("#detrStats").inner_text(), "Object Query selection did not update"
        page.locator("#detrLayer").select_option("0")
        page.wait_for_function("document.querySelector('#crossStats')?.textContent.includes('第1层')", timeout=20000)
        assert "第1层" in page.locator("#crossStats").inner_text(), "Decoder layer selection did not update"
        page.locator("#compareModel").select_option("yolo26s")
        assert "yolo26s" in page.locator("#compareYInfo").inner_text().lower(), "YOLO26s historical comparison missing"
        assert not errors, "browser errors: " + " | ".join(errors)
        print("E05 Chromium V1.1 interactions, historical references, and 18 full-video assets: PASS")
        browser.close()
finally:
    server.shutdown()
