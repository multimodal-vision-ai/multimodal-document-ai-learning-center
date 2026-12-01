"""Stage and validate the isolated E05 teaching app for the DEV website."""
from __future__ import annotations
import hashlib
import json
import shutil
import subprocess
import tempfile
import zipfile
import nbformat
from patch_preview import patch_preview
from pathlib import Path, PurePosixPath

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
ARCHIVE = HERE / "E05-materials.zip"
DEST = REPO / "docs/resources/course-labs/intelligent-perception/e05-app"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def validate_tree(root: Path) -> None:
    required = [
        "index.html", "style.css", "js/app.js", "js/runtime.js", "js/test.mjs",
        "asset_manifest.json", "assets/provenance.json", "assets/road.jpg",
        "assets/reference.json", "assets/comparison.json",
        "downloads/E05_Visual_Transformer_Exploration.ipynb",
        "downloads/E05_teacher_guide.pdf",
    ]
    for rel in required:
        p = root / rel
        if not p.is_file() or p.stat().st_size == 0:
            raise SystemExit(f"E05 required file missing or empty: {rel}")
    manifest = json.loads((root / "asset_manifest.json").read_text(encoding="utf-8"))
    if manifest.get("version") != "E05-DEV-1.0":
        raise SystemExit("E05 asset manifest version mismatch")
    for rel, meta in manifest.get("files", {}).items():
        p = root / rel
        if not p.is_file():
            raise SystemExit(f"E05 manifest file missing: {rel}")
        if p.stat().st_size != meta["bytes"] or sha256(p) != meta["sha256"]:
            raise SystemExit(f"E05 asset integrity mismatch: {rel}")
    # Six decoder layers × 8 heads × 100 queries × 1008 image tokens, float16.
    for layer in range(6):
        p = root / "assets" / f"cross{layer}.bin"
        if p.stat().st_size != 8 * 100 * 1008 * 2:
            raise SystemExit(f"E05 Cross-Attention tensor shape mismatch: {p.name}")




MODULES = [
    ("exp1", "01-token.html", "01 · 图像、Patch 与 Token", "从真实道路图像观察图像切块、Token 编号和 ViT 特征"),
    ("exp2", "02-attention.html", "02 · Attention 信息交互", "调整 Query、Head 和 Softmax 温度，观察权重变化"),
    ("exp3", "03-object-query.html", "03 · DETR 与 Object Query", "观察预测槽位、类别分数和 Cross-Attention"),
    ("exp4", "04-occlusion.html", "04 · 遮挡车辆检测优化", "比较整图、裁剪区域、输入分辨率和后车候选"),
    ("exp5", "05-model-compare.html", "05 · YOLO 与 DETR 对比", "在相同图像和区域下比较模型输出"),
    ("exp6", "06-video-compare.html", "06 · 完整道路视频四模型对比", "切换三种道路场景，逐个查看四种模型的真实推理视频"),
]


def organize_experiment_pages(root: Path) -> None:
    """Separate Notebook, browser experiment directory, and six standalone lab pages."""
    index = root / "index.html"
    html = index.read_text(encoding="utf-8")

    html = html.replace(
        '<section id="interactive" class="tab" hidden><article><h2>实验导航</h2>',
        '<section id="interactive" class="tab" hidden><article id="experimentDirectory"><h2>实验导航</h2>',
        1,
    )
    old_nav = (
        '<div class="links"><a href="#exp1">01 · Token</a><a href="#exp2">02 · Attention</a>'
        '<a href="#exp3">03 · Object Query</a><a href="#exp4">04 · 遮挡优化</a>'
        '<a href="#exp5">05 · 模型对比</a><a href="#exp6">06 · 完整视频对比</a></div>'
    )
    cards = ['<div class="experiment-grid" aria-label="六个独立浏览器交互实验">']
    for module_id, filename, title, description in MODULES:
        cards.append(
            f'<a class="experiment-card" href="interactive/{filename}">'
            f'<span>{module_id[-1].zfill(2)}</span><strong>{title}</strong>'
            f'<small>{description}</small></a>'
        )
    cards.append("</div>")
    new_nav = "".join(cards)
    if old_nav not in html:
        raise SystemExit("E05 page structure patch failed: experiment directory links not found")
    html = html.replace(old_nav, new_nav, 1)

    for module_id, filename, title, description in MODULES:
        opening = f'<article id="{module_id}">'
        if opening not in html:
            raise SystemExit(f"E05 page structure patch failed: {opening} not found")
        hidden_opening = f'<article id="{module_id}" hidden>'
        back = '<a class="module-back" href="index.html#interactive">← 返回实验导航</a>'
        html = html.replace(opening, hidden_opening + back, 1)

    if 'rel="icon"' not in html:
        html = html.replace("</head>", '<link rel="icon" href="data:,">\n</head>', 1)
    index.write_text(html, encoding="utf-8")

    css = root / "style.css"
    style = css.read_text(encoding="utf-8")
    style += r"""

/* E05 V1.2: separate browser-lab pages and prevent historical images overflowing */
img{max-width:100%;height:auto}
#cropHistory,#cropFocusHistory{display:block;width:100%;max-width:100%;height:auto;object-fit:contain}
.experiment-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;margin:16px 0}
.experiment-card{display:block;min-width:0;min-height:124px;padding:18px;border:1px solid var(--line);border-radius:10px;background:#fff;color:inherit;text-decoration:none;transition:border-color .15s,box-shadow .15s}
.experiment-card:hover{border-color:var(--blue);box-shadow:0 4px 16px rgba(26,74,110,.09)}
.experiment-card span{display:inline-grid;place-items:center;width:34px;height:34px;margin-bottom:8px;border-radius:8px;background:#eaf3fa;color:var(--blue);font-weight:800}
.experiment-card strong,.experiment-card small{display:block}
.experiment-card strong{font-size:17px;margin:2px 0 5px}
.experiment-card small{font-size:13px;color:#58748c;line-height:1.6}
.module-back{display:inline-block;margin:0 0 14px;color:var(--blue);font-size:14px;font-weight:650;text-decoration:none}
.module-back:hover{text-decoration:underline}
@media(max-width:760px){.experiment-grid{grid-template-columns:1fr}}
"""
    css.write_text(style, encoding="utf-8")

    # The public proxy may serve the page in an isolated origin. Opt in to
    # anonymous CORS before assigning image URLs so canvas pixel reads are safe.
    runtime = root / "js/runtime.js"
    js_runtime = runtime.read_text(encoding="utf-8")
    old_img = "export const img=url=>new Promise((res,rej)=>{const im=new Image();im.onload=()=>res(im);im.onerror=()=>rej(Error('图像读取失败 '+url));im.src=url});"
    new_img = "export const img=url=>new Promise((res,rej)=>{const im=new Image();im.crossOrigin='anonymous';im.onload=()=>res(im);im.onerror=()=>rej(Error('图像读取失败 '+url));im.src=url});"
    if old_img not in js_runtime:
        raise SystemExit("E05 CORS patch failed: runtime image loader marker not found")
    runtime.write_text(js_runtime.replace(old_img, new_img, 1), encoding="utf-8")

    app = root / "js/app.js"
    js_app = app.read_text(encoding="utf-8")
    tab_marker = "for(let b of document.querySelectorAll('[data-tab]'))b.onclick=()=>tab(b.dataset.tab);"
    module_logic = """
const modulePage=document.body.dataset.module||'';
const moduleIds=['exp1','exp2','exp3','exp4','exp5','exp6'];
for(const id of moduleIds)$(id).hidden=modulePage!==id;
$('experimentDirectory').hidden=!!modulePage;
if(modulePage)tab('interactive');else if(location.hash==='#interactive')tab('interactive');
"""
    if tab_marker not in js_app:
        raise SystemExit("E05 module routing patch failed: tab handler marker not found")
    js_app = js_app.replace(tab_marker, tab_marker + module_logic, 1)

    old_lesson_button = "let b=document.createElement('button');b.textContent='进入该实验';b.onclick=()=>{tab('interactive');$('exp'+(i+1)).scrollIntoView()};a.append(b);"
    new_lesson_button = (
        "let b=document.createElement('a');b.className='btn';b.textContent='打开对应浏览器实验';"
        "b.href='interactive/'+['01-token.html','02-attention.html','03-object-query.html','04-occlusion.html','05-model-compare.html'][i];a.append(b);"
    )
    if old_lesson_button not in js_app:
        raise SystemExit("E05 Notebook link patch failed: lesson button marker not found")
    app.write_text(js_app.replace(old_lesson_button, new_lesson_button, 1), encoding="utf-8")

    module_dir = root / "interactive"
    module_dir.mkdir(parents=True, exist_ok=True)
    for module_id, filename, title, description in MODULES:
        page = html.replace("<head>", '<head><base href="../">', 1)
        page = page.replace("<body>", f'<body data-module="{module_id}">', 1)
        page = page.replace(
            '<section id="learn" class="tab">',
            '<section id="learn" class="tab" hidden>',
            1,
        )
        page = page.replace(
            '<section id="interactive" class="tab" hidden>',
            '<section id="interactive" class="tab">',
            1,
        )
        page = page.replace(
            '<article id="experimentDirectory">',
            '<article id="experimentDirectory" hidden>',
            1,
        )
        page = page.replace(
            f'<article id="{module_id}" hidden>',
            f'<article id="{module_id}">',
            1,
        )
        page = page.replace(
            '<button data-tab="learn" class="active">',
            '<button data-tab="learn">',
            1,
        )
        page = page.replace(
            '<button data-tab="interactive">',
            '<button data-tab="interactive" class="active">',
            1,
        )
        page = page.replace(
            '<title>E05 · 视觉 Transformer 原理与目标检测探索</title>',
            f'<title>{title} · E05 浏览器交互实验</title>',
            1,
        )
        (module_dir / filename).write_text(page, encoding="utf-8")

    for module_id, filename, title, description in MODULES:
        path = module_dir / filename
        page = path.read_text(encoding="utf-8")
        if f'data-module="{module_id}"' not in page or f'<article id="{module_id}">' not in page:
            raise SystemExit(f"E05 standalone page generation failed: {filename}")
        if f'<article id="{module_id}" hidden>' in page:
            raise SystemExit(f"E05 standalone page is still hidden: {filename}")
    print("E05 V1.2: Notebook separated; six standalone browser experiment pages generated.")


def main() -> None:
    if not ARCHIVE.is_file():
        raise SystemExit(f"E05 source archive not found: {ARCHIVE}")
    with tempfile.TemporaryDirectory(prefix="e05-stage-") as td:
        tmp = Path(td)
        with zipfile.ZipFile(ARCHIVE) as z:
            bad = z.testzip()
            if bad:
                raise SystemExit(f"E05 ZIP CRC failure: {bad}")
            for name in z.namelist():
                rel = PurePosixPath(name)
                if rel.is_absolute() or ".." in rel.parts or not rel.parts or rel.parts[0] != "e05-app":
                    raise SystemExit(f"Unsafe or unexpected E05 archive path: {name}")
            z.extractall(tmp)
        source = tmp / "e05-app"
        validate_tree(source)
        if DEST.exists():
            shutil.rmtree(DEST)
        DEST.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(source, DEST)
        patch_preview(DEST)
        organize_experiment_pages(DEST)
    # MkDocs treats Markdown under docs/ as a page. This app already has
    # index.html at the same route, so keep its README in the source ZIP/repo
    # but omit it from the staged public site to avoid a strict-build conflict.
    (DEST / "README.md").unlink(missing_ok=True)
    # This is a self-contained static app; provide an empty data-URI favicon
    # so Chromium does not emit a harmless /favicon.ico 404 during QA.
    index_html = DEST / "index.html"
    html = index_html.read_text(encoding="utf-8")
    if 'rel="icon"' not in html:
        html = html.replace("</head>", '<link rel="icon" href="data:,">\n</head>')
        index_html.write_text(html, encoding="utf-8")
    # Fail the build on JavaScript syntax errors or changed real-data contracts.
    for script in ("js/runtime.js", "js/app.js"):
        subprocess.run(
            ["node", "--input-type=module", "--check"],
            input=(DEST / script).read_text(encoding="utf-8"),
            text=True,
            check=True,
        )
    subprocess.run(["node", "js/test.mjs"], cwd=DEST, check=True)
    notebook = nbformat.read(DEST / "downloads/E05_Visual_Transformer_Exploration.ipynb", as_version=4)
    for index, cell in enumerate(notebook.cells):
        if cell.cell_type == "code":
            compile(cell.source, f"E05 notebook cell {index}", "exec")
    pdf = (DEST / "downloads/E05_teacher_guide.pdf").read_bytes()
    if not pdf.startswith(b"%PDF-"):
        raise SystemExit("E05 teacher guide is not a valid PDF")
    print(f"E05 staged: {DEST}")
    print(f"E05 app files: {sum(1 for p in DEST.rglob('*') if p.is_file())}")
    print("E05 JS syntax, tensor contracts, Notebook code syntax, and PDF header: PASS")


if __name__ == "__main__":
    main()
