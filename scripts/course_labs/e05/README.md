# E05 DEV staging

本目录存放 E05《视觉 Transformer 原理与目标检测探索》的 DEV 构建与自动验收脚本。

- `E05-materials.zip`：完整独立教学应用包。请将准备好的 ZIP 上传到本目录，文件名保持不变。
- `stage_e05_preview.py`：校验 ZIP 完整性、SHA256、DETR/ViT 张量形状、Notebook 代码语法，再将应用暂存到 MkDocs 静态站点。
- `smoke_e05.py`：在 GitHub Actions Chromium 中检查页面、下载资源及五个实验的交互变化。

E05 不加入课程首页导航，不影响 E01–E04；仅通过独立 DEV PR 预览链接验收。未经教师批准，不合并到 dev 或 main。
