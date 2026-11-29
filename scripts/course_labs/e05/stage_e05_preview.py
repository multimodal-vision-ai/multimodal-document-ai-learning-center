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
