# E05 V1.3 — Visual Transformer teaching module

本目录保存已完成教师人工验收、用于正式网站发布的 E05《视觉 Transformer 原理与目标检测探索》资源与验证脚本。

- `E05-materials.zip`：完整教学应用、Notebook、真实教学数据与教师参考 PDF。教师 PDF 保留在资源包中，但学生端界面不提供该 PDF 的下载入口。
- `stage_e05_preview.py`：校验 ZIP CRC、文件 SHA256、ViT/DETR 张量尺寸、Notebook 代码语法和 PDF 文件头；应用已验收的 V1.3 页面布局，并生成六个独立交互实验页面。
- `patch_preview.py`：应用已验收的教学解释与可视化修正。
- `video_compare.py`：使用 E04 已审核的三段道路视频，对 DETR-R50、RT-DETR-l、YOLO26n、YOLO26s 四种预训练模型逐帧推理，生成 18 个视频文件及指标清单；不训练、不微调模型。
- `smoke_e05.py`：在 Chromium 中检查 Notebook、六个独立实验页面、参数响应、教师 PDF 不出现在学生界面，以及完整视频资源。

正式构建流程：先运行 `stage_e05_preview.py`，再执行 MkDocs 构建；随后生成或恢复四模型完整视频结果，最后运行 Chromium 验收。E05 页面通过 `e05-notebook.html` 进入，不影响 E01–E04 的既有页面和功能。

来源：已验收的 E05 DEV PR #94（提交 `5a4c9708`），已合并至 dev；本发布分支仅提取 E05 所需文件及正式构建、课程目录更新，不合并其他 dev 分支内容。
