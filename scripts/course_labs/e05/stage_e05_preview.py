"""Stage and validate the approved E05 V1.3 teaching app for the production website."""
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
    preview_items = [
        {
            "id": "exp1", "number": "01", "title": "01 · 图像、Patch 与 Token",
            "nav_title": "图像、Patch 与 Token", "nav_hint": "真实道路图像切块与 Token 编号",
            "description": "从真实道路图像出发，观察图像如何被切分为 Patch，并转换成 ViT 可以处理的 Token 序列。",
            "focus": "调整 Patch Size 和 Token 编号，观察图像块数量、序列长度及真实 ViT 特征。",
            "image": "assets/vit_grid.jpg", "alt": "ViT 图像切块与 Token 网格", "page": "01-token.html",
        },
        {
            "id": "exp2", "number": "02", "title": "02 · Attention 信息交互",
            "nav_title": "Attention 信息交互", "nav_hint": "Query、Head 与 Softmax 温度",
            "description": "观察 Query 如何与 Key 计算相关性，并通过 Softmax 得到注意力权重。",
            "focus": "切换 Query、Attention Head 和温度，观察权重分布如何变化。",
            "image": "assets/vit_attention.jpg", "alt": "ViT Attention 注意力权重可视化", "page": "02-attention.html",
        },
        {
            "id": "exp3", "number": "03", "title": "03 · DETR 与 Object Query",
            "nav_title": "DETR 与 Object Query", "nav_hint": "预测槽位、类别分数与 Cross-Attention",
            "description": "理解 DETR 如何通过一组 Object Query 产生目标预测，而不是先生成大量候选框再筛选。",
            "focus": "选择不同 Query 和 Decoder 层，观察预测槽位与图像区域之间的关联。",
            "image": "assets/detr_result.jpg", "alt": "DETR 目标检测结果", "page": "03-object-query.html",
        },
        {
            "id": "exp4", "number": "04", "title": "04 · 遮挡车辆检测优化",
            "nav_title": "遮挡车辆检测优化", "nav_hint": "整图、裁剪区域与后车候选",
            "description": "围绕道路中被遮挡的车辆，比较整图检测与局部裁剪输入的差异。",
            "focus": "调整裁剪区域和输入条件，观察前后车辆候选变化，并区分历史结果与本轮推理。",
            "image": "assets/two_queries.jpg", "alt": "遮挡车辆检测与两个 Query 的结果", "page": "04-occlusion.html",
        },
        {
            "id": "exp5", "number": "05", "title": "05 · YOLO 与 DETR 对比",
            "nav_title": "YOLO 与 DETR 对比", "nav_hint": "相同图像和区域下的模型输出",
            "description": "在相同道路图像和区域中比较 YOLO 与 DETR 的目标检测结果。",
            "focus": "比较检测框、类别和置信度，注意不同模型的分数不能直接等同于准确率。",
            "image": "assets/comparison.jpg", "alt": "YOLO 与 DETR 模型检测结果对比", "page": "05-model-compare.html",
        },
        {
            "id": "exp6", "number": "06", "title": "06 · 完整道路视频四模型对比",
            "nav_title": "完整道路视频四模型对比", "nav_hint": "三种道路场景与四模型逐帧结果",
            "description": "切换三种道路场景，查看四种预训练检测模型对完整视频逐帧推理后生成的结果。",
            "focus": "在同一场景中切换四模型回放，比较检测表现与处理速度。",
            "image": "assets/video-comparison/poster_B.jpg", "alt": "完整道路视频四模型比较预览", "page": "06-video-compare.html",
        },
    ]
    nav_parts = [
        '<div class="experiment-layout" aria-label="六个独立浏览器交互实验">',
        '<div class="experiment-sidebar" role="tablist" aria-label="选择实验">',
    ]
    for i, item in enumerate(preview_items):
        selected = "true" if i == 0 else "false"
        active = " active" if i == 0 else ""
        nav_parts.append(
            f'<button type="button" class="experiment-nav-item{active}" role="tab" '
            f'data-experiment="{item["id"]}" aria-selected="{selected}" aria-controls="experimentPreview">'
            f'<span>{item["number"]}</span><strong>{item["nav_title"]}</strong>'
            f'<small>{item["nav_hint"]}</small></button>'
        )
    nav_parts.append("</div>")
    first = preview_items[0]
    nav_parts.append(
        '<section id="experimentPreview" class="experiment-preview" role="tabpanel" aria-live="polite">'
        '<div class="experiment-preview-copy">'
        f'<p class="eyebrow">当前实验 · <span id="experimentPreviewNumber">{first["number"]}</span></p>'
        f'<h3 id="experimentPreviewTitle">{first["title"]}</h3>'
        f'<p id="experimentPreviewDescription" class="experiment-preview-description">{first["description"]}</p>'
        f'<p class="experiment-preview-focus"><strong>本实验重点：</strong><span id="experimentPreviewFocus">{first["focus"]}</span></p>'
        f'<a class="btn" id="experimentPreviewOpen" href="interactive/{first["page"]}">进入本实验</a>'
        '</div>'
        '<figure class="experiment-preview-media">'
        f'<img id="experimentPreviewImage" src="{first["image"]}" alt="{first["alt"]}" loading="eager">'
        '<figcaption>实验内容预览 · 点击左侧实验标签切换</figcaption>'
        '</figure></section></div>'
    )
    new_nav = "".join(nav_parts)
    if old_nav not in html:
        raise SystemExit("E05 page structure patch failed: experiment directory links not found")
    html = html.replace(old_nav, new_nav, 1)

    # Keep the teacher guide in the project download assets, but do not expose
    # it as a student-facing Learning Center link. Match E04's two-column run layout.
    local_start = '<section id="local" class="tab" hidden>'
    if html.count(local_start) != 1:
        raise SystemExit("E05 local/Kaggle section marker missing or duplicated")
    start = html.index(local_start)
    end = html.index("</section>", start) + len("</section>")
    local_section = (
        '<section id="local" class="tab" hidden><article>'
        '<h2>03 · 本地 / Kaggle 运行</h2>'
        '<div class="run-modes">'
        '<div class="run-mode">'
        '<h3>方式 A · 本地 Jupyter / VS Code</h3>'
        '<p>下载完整实验包并解压到 <code>~/projects/metadrive/notebooks/e05</code>，选择已配置的 metadrive Kernel。先检查依赖，不随意升级 PyTorch。</p>'
        '<a class="btn" href="downloads/E05_Notebook_Package.zip" download>下载完整 Notebook + 素材</a>'
        '<pre>conda activate metadrive\ncd ~/projects/metadrive/notebooks/e05\njupyter lab</pre>'
        '</div>'
        '<div class="run-mode">'
        '<h3>方式 B · Kaggle</h3>'
        '<p>将 Notebook 资源 ZIP 上传到 Dataset，开启 Internet / GPU，解压至 <code>/kaggle/working/e05</code>，切换当前目录后打开 Notebook。</p>'
        '<a class="btn" href="downloads/E05_Visual_Transformer_Exploration.ipynb" download>下载标准 Notebook</a>'
        '<p>运行输出分为 Transformer_Teaching_Results.zip 与 Occluded_Car_Results.zip。</p>'
        '</div></div>'
        '<p class="note local-run-note">合并 Notebook 尚未重新完成端到端本地 / Kaggle 执行；前两份原始采集代码此前分别实际成功运行。请按说明检查环境和数据路径。</p>'
        '</article></section>'
    )
    html = html[:start] + local_section + html[end:]
    if 'href="downloads/E05_teacher_guide.pdf"' in html or "教师课堂讲解与探索手册" in html:
        raise SystemExit("E05 student-facing page still exposes the teacher guide.")
    # Replace both source-preview labels before cloning the six experiment pages.
    for old_label, new_label in (
        ("DEV · 内部验收", "正式教学版"),
        ("E05 DEV V1.1 · 本地独立预览，未公开发布", "E05 V1.3 · 正式教学版"),
    ):
        if html.count(old_label) != 1:
            raise SystemExit(f"E05 release label missing or duplicated: {old_label}")
        html = html.replace(old_label, new_label, 1)
    if "DEV · 内部验收" in html or "未公开发布" in html or "E05 DEV V1." in html:
        raise SystemExit("E05 production page retains a DEV/unpublished label")

    for module_id, filename, title, description in MODULES:
        opening = f'<article id="{module_id}">'
        if opening not in html:
            raise SystemExit(f"E05 page structure patch failed: {opening} not found")
        hidden_opening = f'<article id="{module_id}" hidden>'
        back = '<a class="module-back" href="../e05-lab.html">← 返回 E05 实验目录</a>'
        html = html.replace(opening, hidden_opening + back, 1)

    if 'rel="icon"' not in html:
        html = html.replace("</head>", '<link rel="icon" href="data:,">\n</head>', 1)
    index.write_text(html, encoding="utf-8")

    css = root / "style.css"
    style = css.read_text(encoding="utf-8")
    style += r"""
/* E05 V1.3: left experiment navigation, right preview, and E04-style run columns */
img{max-width:100%;height:auto}
#cropHistory,#cropFocusHistory{display:block;width:100%;max-width:100%;height:auto;object-fit:contain}
.experiment-layout{display:grid;grid-template-columns:minmax(235px,280px) minmax(0,1fr);gap:16px;align-items:stretch;margin:16px 0}
.experiment-sidebar{display:flex;flex-direction:column;gap:8px;min-width:0}
.experiment-nav-item{display:grid;grid-template-columns:40px minmax(0,1fr);grid-template-rows:auto auto;column-gap:10px;align-items:center;width:100%;min-height:72px;padding:12px 14px;text-align:left;border:1px solid var(--line);border-radius:9px;background:#fff;color:#23445a;cursor:pointer}
.experiment-nav-item span{grid-row:1 / span 2;display:grid;place-items:center;width:36px;height:36px;border-radius:8px;background:#eaf3fa;color:var(--blue);font-weight:800}
.experiment-nav-item strong{font-size:15px;line-height:1.35}
.experiment-nav-item small{font-size:12px;line-height:1.4;color:#60798a}
.experiment-nav-item:hover{border-color:#9bbbd2}
.experiment-nav-item.active{border-color:var(--blue);background:#f1f7fb;box-shadow:inset 3px 0 0 var(--blue)}
.experiment-preview{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(260px,.9fr);align-items:center;gap:24px;min-width:0;min-height:100%;padding:24px;border:1px solid var(--line);border-radius:12px;background:#fff}
.experiment-preview-copy{min-width:0}
.experiment-preview-copy h3{font-size:23px;line-height:1.35;margin:10px 0 14px}
.experiment-preview-description{font-size:15px;color:#425f73;line-height:1.75}
.experiment-preview-focus{margin:18px 0;padding:12px 14px;background:#edf4fa;border-left:3px solid #83a8c9;font-size:14px;color:#36556c}
.experiment-preview-media{min-width:0}
.experiment-preview-media img{width:100%;max-height:320px;object-fit:contain;background:#f3f7f9;border:1px solid var(--line);border-radius:8px}
.experiment-preview-media figcaption{font-size:12px;color:#6b8090}
.run-modes{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:40px;align-items:start;margin-top:14px}
.run-mode{min-width:0}
.run-mode h3{font-size:19px;margin:0 0 10px}
.run-mode .btn{margin:4px 0 10px}
.local-run-note{margin-top:18px}
.module-back{display:inline-block;margin:0 0 14px;color:var(--blue);font-size:14px;font-weight:650;text-decoration:none}
.module-back:hover{text-decoration:underline}
@media(max-width:850px){.experiment-layout{grid-template-columns:1fr}.experiment-sidebar{display:grid;grid-template-columns:repeat(2,minmax(0,1fr))}.experiment-preview{grid-template-columns:1fr}.experiment-preview-media{max-width:560px}.run-modes{grid-template-columns:1fr;gap:20px}}
@media(max-width:560px){.experiment-sidebar{grid-template-columns:1fr}.experiment-preview{padding:16px}}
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
const experimentPreviewData={
exp1:{number:'01',title:'01 · 图像、Patch 与 Token',description:'从真实道路图像出发，观察图像如何被切分为 Patch，并转换成 ViT 可以处理的 Token 序列。',focus:'调整 Patch Size 和 Token 编号，观察图像块数量、序列长度及真实 ViT 特征。',image:'assets/vit_grid.jpg',alt:'ViT 图像切块与 Token 网格',page:'01-token.html'},
exp2:{number:'02',title:'02 · Attention 信息交互',description:'观察 Query 如何与 Key 计算相关性，并通过 Softmax 得到注意力权重。',focus:'切换 Query、Attention Head 和温度，观察权重分布如何变化。',image:'assets/vit_attention.jpg',alt:'ViT Attention 注意力权重可视化',page:'02-attention.html'},
exp3:{number:'03',title:'03 · DETR 与 Object Query',description:'理解 DETR 如何通过一组 Object Query 产生目标预测，而不是先生成大量候选框再筛选。',focus:'选择不同 Query 和 Decoder 层，观察预测槽位与图像区域之间的关联。',image:'assets/detr_result.jpg',alt:'DETR 目标检测结果',page:'03-object-query.html'},
exp4:{number:'04',title:'04 · 遮挡车辆检测优化',description:'围绕道路中被遮挡的车辆，比较整图检测与局部裁剪输入的差异。',focus:'调整裁剪区域和输入条件，观察前后车辆候选变化，并区分历史结果与本轮推理。',image:'assets/two_queries.jpg',alt:'遮挡车辆检测与两个 Query 的结果',page:'04-occlusion.html'},
exp5:{number:'05',title:'05 · YOLO 与 DETR 对比',description:'在相同道路图像和区域中比较 YOLO 与 DETR 的目标检测结果。',focus:'比较检测框、类别和置信度，注意不同模型的分数不能直接等同于准确率。',image:'assets/comparison.jpg',alt:'YOLO 与 DETR 模型检测结果对比',page:'05-model-compare.html'},
exp6:{number:'06',title:'06 · 完整道路视频四模型对比',description:'切换三种道路场景，查看四种预训练检测模型对完整视频逐帧推理后生成的结果。',focus:'在同一场景中切换四模型回放，比较检测表现与处理速度。',image:'assets/video-comparison/poster_B.jpg',alt:'完整道路视频四模型比较预览',page:'06-video-compare.html'}
};
const experimentNavButtons=[...document.querySelectorAll('.experiment-nav-item')];
function selectExperimentPreview(id){
const item=experimentPreviewData[id];if(!item)return;
for(const button of experimentNavButtons){const active=button.dataset.experiment===id;button.classList.toggle('active',active);button.setAttribute('aria-selected',String(active));}
$('experimentPreviewNumber').textContent=item.number;
$('experimentPreviewTitle').textContent=item.title;
$('experimentPreviewDescription').textContent=item.description;
$('experimentPreviewFocus').textContent=item.focus;
$('experimentPreviewImage').src=item.image;
$('experimentPreviewImage').alt=item.alt;
$('experimentPreviewOpen').href='interactive/'+item.page;
}
for(const button of experimentNavButtons)button.addEventListener('click',()=>selectExperimentPreview(button.dataset.experiment));
if(experimentNavButtons.length)selectExperimentPreview('exp1');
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
        if "DEV · 内部验收" in page or "未公开发布" in page or "E05 DEV V1." in page:
            raise SystemExit(f"E05 standalone page retains a DEV/unpublished label: {filename}")
        if "E05 V1.3 · 正式教学版" not in page:
            raise SystemExit(f"E05 standalone page lacks the release footer: {filename}")
        if f'data-module="{module_id}"' not in page or f'<article id="{module_id}">' not in page:
            raise SystemExit(f"E05 standalone page generation failed: {filename}")
        if f'<article id="{module_id}" hidden>' in page:
            raise SystemExit(f"E05 standalone page is still hidden: {filename}")
    print("E05 V1.3: left experiment navigation, right preview, six standalone pages, and E04-style local/Kaggle columns generated.")



def finalize_two_mode_pages(root: Path) -> None:
    """Hide obsolete three-way chrome on standalone modules and retire the duplicate legacy app index."""
    css = root / "style.css"
    style = css.read_text(encoding="utf-8")
    marker = "/* E05 two-mode standalone module pages */"
    if marker not in style:
        style += """
/* E05 two-mode standalone module pages */
body[data-module] > header,
body[data-module] > nav[aria-label="学习方式"] { display: none !important; }
body[data-module] main { max-width: 1380px; margin: 0 auto; padding-top: 22px; }
body[data-module] .module-back { display: inline-block; margin: 0 0 16px; }
"""
        css.write_text(style, encoding="utf-8")
    for module_id, filename, title, description in MODULES:
        path = root / "interactive" / filename
        page = path.read_text(encoding="utf-8")
        if f'data-module="{module_id}"' not in page:
            raise SystemExit(f"E05 standalone module identity missing: {filename}")
        header_start = page.find("<header>")
        header_end = page.find("</header>", header_start)
        tabs_start = page.find('<nav aria-label="学习方式">', header_end)
        tabs_end = page.find("</nav>", tabs_start)
        if min(header_start, header_end, tabs_start, tabs_end) < 0:
            raise SystemExit(f"E05 standalone module legacy header/tabs markers missing: {filename}")
        page = page[:header_start] + page[header_end + len("</header>"):tabs_start] + page[tabs_end + len("</nav>"):]
        if "<header>" in page or '<nav aria-label="学习方式">' in page:
            raise SystemExit(f"E05 standalone module still contains legacy learning-mode chrome: {filename}")
        page = page.replace('href="../e05-lab.html"', 'href="../e05-lab.html?rev=20261206-2"')
        if 'rel="icon"' not in page and "</head>" in page:
            favicon = """<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' rx='12' fill='%232b6cb0'/%3E%3Cpath d='M13 47V17h8l11 14 11-14h8v30h-8V29L32 43 21 29v18z' fill='white'/%3E%3C/svg%3E">"""
            page = page.replace("</head>", favicon + "</head>", 1)
        if 'href="index.html#interactive"' in page:
            page = page.replace('href="index.html#interactive"', 'href="../e05-lab.html"')
        page = page.replace("← 返回实验导航", "← 返回 E05 实验目录")
        if 'href="../e05-lab.html?rev=20261206-2"' not in page:
            raise SystemExit(f"E05 standalone module has no versioned return path: {filename}")
        path.write_text(page, encoding="utf-8")
    redirect = """<!doctype html>
<html lang="zh-CN">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate"><meta http-equiv="refresh" content="0;url=../e05-lab.html?rev=20261206-2"><title>E05 · 实验目录</title></head>
<body><p>E05 已统一为“在线实验探索”和“Notebook 下载与运行”两种学习载体。<a href="../e05-lab.html">进入 E05 实验目录</a>。</p><script>location.replace("../e05-lab.html?rev=20261206-2");</script></body></html>"""
    (root / "index.html").write_text(redirect, encoding="utf-8")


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
        finalize_two_mode_pages(DEST)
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
