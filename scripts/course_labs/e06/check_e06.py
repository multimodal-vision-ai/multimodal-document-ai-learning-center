#!/usr/bin/env python3
"""Static validation for the E06 V1.2 student-facing teaching assets."""
from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / "docs/resources/course-labs/intelligent-perception"
APP = BASE / "e06-app"
NOTEBOOK = APP / "downloads/E06_MetaDrive_Notebook_V1.2.ipynb"
REPLAY_SCRIPT = ROOT / "scripts/course_labs/e06/generate_metadrive_replay.py"

REQUIRED = [
    BASE / "index.md",
    BASE / "e06-notebook.html",
    APP / "index.html",
    APP / "e06.js",
    NOTEBOOK,
    REPLAY_SCRIPT,
]
for path in REQUIRED:
    if not path.is_file() or path.stat().st_size == 0:
        raise SystemExit(f"E06 required student asset missing or empty: {path.relative_to(ROOT)}")

page = (APP / "index.html").read_text(encoding="utf-8")
script = (APP / "e06.js").read_text(encoding="utf-8")
home = (BASE / "index.md").read_text(encoding="utf-8")
redirect = (BASE / "e06-notebook.html").read_text(encoding="utf-8")
replay_source = REPLAY_SCRIPT.read_text(encoding="utf-8")
try:
    ast.parse(replay_source)
except SyntaxError as exc:
    raise SystemExit(f"E06 replay generator has a Python syntax error: {exc}")
if re.search(r"\\.learn\\s*\\(", replay_source):
    raise SystemExit("E06 replay generator must load the selected PPO checkpoint without training")

for token in ('id="mode-study"', 'id="mode-interactive"', 'id="mode-run"', 'id="notebook-cells"', 'id="channel-graphic"'):
    if token not in page:
        raise SystemExit(f"E06 page is missing required interface anchor: {token}")
if '<script src="e06.js"></script>' not in page:
    raise SystemExit("E06 app does not load e06.js")
if not re.search(r'href=["\']downloads/E06_MetaDrive_Notebook_V1\.2\.ipynb["\']', page):
    raise SystemExit("E06 app does not link to the standard Notebook")
if "e06-app/index.html" not in redirect:
    raise SystemExit("E06 redirect page does not lead to e06-app/index.html")
if "e06-notebook.html" not in home or 'id="e06"' not in home:
    raise SystemExit("E06 is not linked from the intelligent-perception course home")

notebook = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
if notebook.get("nbformat") != 4 or not isinstance(notebook.get("cells"), list):
    raise SystemExit("E06 Notebook is not a valid nbformat 4 document")
cells = notebook["cells"]
markdown_cells = [c for c in cells if c.get("cell_type") == "markdown"]
code_cells = [c for c in cells if c.get("cell_type") == "code"]
if (len(cells), len(markdown_cells), len(code_cells)) != (37, 20, 17):
    raise SystemExit(f"Unexpected E06 Notebook structure: cells={len(cells)}, markdown={len(markdown_cells)}, code={len(code_cells)}")
for index, cell in enumerate(code_cells, start=1):
    try:
        ast.parse("".join(cell.get("source", [])))
    except SyntaxError as exc:
        raise SystemExit(f"E06 Notebook Python cell {index} has a syntax error: {exc}")

with_outputs = [c for c in code_cells if c.get("outputs")]
image_outputs = [
    output for cell in code_cells for output in cell.get("outputs", [])
    if any(key in output.get("data", {}) for key in ("image/png", "image/jpeg", "image/gif"))
]
if len(with_outputs) != 16:
    raise SystemExit(f"Expected 16 executed code cells with saved outputs, got {len(with_outputs)}")
if len(image_outputs) != 6:
    raise SystemExit(f"Expected six saved Notebook image outputs, got {len(image_outputs)}")

output_text = "\n".join(
    "".join(output.get("text", []))
    for cell in code_cells for output in cell.get("outputs", [])
    if output.get("output_type") == "stream"
)
for required in ('"success_rate": 0.2', '"collision_rate": 0.8', '"mean_route_completion": 0.824017', "E06_MetaDrive_V1.2_results_for_review.zip"):
    if required not in output_text:
        raise SystemExit(f"Executed Notebook output is missing expected V1.2 evidence: {required}")

for value in ("20%", "80%", "82.40%", "16.09%", "488.70 秒", "Update 025", "Step 234", "1.2 m", "0.1 s", "CRITICAL", "E04 真实道路测距", "PPT 中的 100/500 epoch 教学示例", "risk_score = max(r<sub>gap</sub>, r<sub>TTC</sub>)", "THW = 当前距离 / 自车速度"):
    if value not in page:
        raise SystemExit(f"E06 result panel is missing verified result value: {value}")
for value in ("没有拼接进 PPO 的五通道输入", "不运行完整 MetaDrive 物理仿真", "尚未单独验收", 'id="risk-monitor-frame"'):
    if value not in page:
        raise SystemExit(f"E06 page is missing an important teaching boundary: {value}")

if re.search(r"https?://(?:cdn|unpkg|jsdelivr)", script):
    raise SystemExit("E06 browser interaction must not depend on an external JavaScript CDN")
node = shutil.which("node")
if not node:
    raise SystemExit("Node.js is required for E06 browser script syntax validation")
subprocess.run([node, "--check", str(APP / "e06.js")], check=True)

print("E06 static validation PASS")
print(f"Notebook: {len(cells)} cells ({len(markdown_cells)} Markdown, {len(code_cells)} Python); {len(with_outputs)} executed code cells; {len(image_outputs)} image outputs")
print("Replay generator syntax and no-training guard: PASS")
print("Student page links, verified result values, teaching boundaries, and e06.js syntax: PASS")
