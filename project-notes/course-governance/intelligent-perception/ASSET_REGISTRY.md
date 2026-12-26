# 课程资源登记表

**版本：** V1.0  
**登记日期：** 2026-12-03  
**说明：** 本文件记录已核实的主要入口和维护位置。具体资源修改前仍须读取当前分支中的实际文件。

## 1. 正式课程入口

| 资源 | 路径 / 地址 | 状态 |
|---|---|---|
| 课程主页 | docs/resources/course-labs/intelligent-perception/index.md | main 正式发布 |
| 课程导航 | mkdocs.yml 中“学习资源 / 推荐课程” | main 正式发布 |
| 课程资源索引 | docs/resources/courses.md | main 正式发布 |
| 理论课件仓库 | https://github.com/multimodal-vision-ai/courses/tree/main/intelligent-perception/slides | 外部课程资源仓库 |

## 2. E01–E05 正式资源入口

| 模块 | 已核实入口或维护位置 | 当前状态 |
|---|---|---|
| E01 | docs/resources/course-labs/intelligent-perception/e01.md；e01-notebook.html | main 已发布；含 5 项探索 |
| E02 | docs/resources/course-labs/intelligent-perception/e02.md；e02-notebook.html | main 已发布；含 5 项探索 |
| E03 | docs/resources/course-labs/intelligent-perception/e03.md；e03-notebook.html | main 已发布；含直道、普通弯道和复杂弯道真实视频 |
| E04 | docs/resources/course-labs/intelligent-perception/e04-notebook.html；scripts/course_labs/e04/README.md | main 已发布；YOLO26 道路目标检测 |
| E05 | docs/resources/course-labs/intelligent-perception/e05-notebook.html；scripts/course_labs/e05/README.md | main 已发布；视觉 Transformer 与目标检测探索 |

公共课程页面还使用以下资源目录：

- docs/resources/course-labs/intelligent-perception/covers/
- docs/resources/course-labs/intelligent-perception/interactive/

修改封面、交互页面或媒体资源前，应先检查目录当前内容和引用关系。

## 3. E06 当前研发资源

**当前独立研发分支：** dev-e06-notebook-v1.2  
**截至本登记日期的分支提交：** c8efe3c5277502cb268c72c7dbe8180ba6aa6c6a  
**当前教学范围文档：** scripts/course_labs/e06/E06_TEACHING_SCOPE_V2.1.md

已核实的 E06 分支文件：

- docs/resources/course-labs/intelligent-perception/e06-notebook.html
- docs/resources/course-labs/intelligent-perception/e06-app/
- docs/resources/course-labs/intelligent-perception/e06-app/downloads/E06_MetaDrive_Notebook_V1.2.ipynb
- scripts/course_labs/e06/README.md
- scripts/course_labs/e06/README_V2.0_TEACHING.md
- scripts/course_labs/e06/build_teaching_assets.py
- scripts/course_labs/e06/check_e06.py
- scripts/course_labs/e06/smoke_e06.py
- scripts/course_labs/e06/stage_e06_teaching_assets.py

E06 尚处于独立 DEV 研发状态，不能把该分支资源视为 main 已正式发布资源。具体 Notebook 版本、教学素材和页面集成状态以该分支最新文件及教师验收结果为准。

## 4. 资源维护规则

- GitHub 正式分支中的实际文件是公开课程资源的主要事实依据；
- 外部课程仓库中的 PPT、Notebook 或压缩包，不能仅凭文件名推断其版本和内容；
- 修改外部仓库资源时，应先核实其独立仓库权限和分支状态；
- 教师手册、参考答案和内部备课文件与学生端资源分开登记；
- 不能确认路径或版本时，先搜索仓库并核实，不得猜测文件位置；
- 每次资源移动、替换、删除或新增，都应同步更新本登记表；
- 删除已验收资源必须取得教师明确批准。

## 5. 后续需要补充的登记信息

以下信息在后续实际维护中逐步补齐，不为完成表格而猜测：

- E01–E05 每个标准 Notebook 的最终文件路径、版本和校验值；
- 各模块教师手册的存放位置和是否允许学生访问；
- 课程视频、图片和数据素材的来源、许可与校验信息；
- 每个模块最后一次完整运行测试的环境和日期；
- 各模块对应的正式 PR 和合并提交。
