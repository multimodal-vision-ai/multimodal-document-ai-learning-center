# 2027届本科毕业设计第二阶段：数据与算力可行性初查 V0.1

> 状态：阶段 A 初查版；不是最终数据准入批准，也不是 Kaggle 实测报告。  
> 研发基线：`feature/undergraduate-thesis-2027-stage2` 从第一阶段已验收源分支 HEAD `9171b6949d054d385929dc1468ed620c84252b2b` 创建。  
> 本文只记录可核验事实、候选方案和阻塞项。数据许可未明确前，不镜像、不再分发数据。

## 1. 当前仓库恢复结果

核验时间：2026-12-22（UTC）。

| 项目 | 当前核验结果 |
|---|---|
| 第一阶段 PR | [#103](https://github.com/multimodal-vision-ai/multimodal-document-ai-learning-center/pull/103) 仍为 open、未合并，base 为 `dev` |
| PR head | `feature/undergraduate-thesis-2027-v1.0` |
| PR head SHA | `9171b6949d054d385929dc1468ed620c84252b2b` |
| `dev` SHA | `fbe0d78195017cdd4ee5e3a6c8cea1214cd5a5fa` |
| `main` SHA | `0a591019e98ff3500078f9bc52c769b6d528c7bc` |
| 第二阶段分支 | `feature/undergraduate-thesis-2027-stage2`，已从第一阶段源分支 HEAD 创建 |
| 五份起始 Notebook | 均存在；每份 4 个 cell，其中 3 个代码 cell；均有未实现 TODO，没有端到端 baseline |

第一阶段 DEV 验收快照 `da451b54...` 与 PR 源分支 HEAD 是不同用途的版本标识。第二阶段在独立分支开展，不覆盖该快照。未对 PR #103、`dev` 或 `main` 做任何写入、合并或发布。

## 2. 五份起始 Notebook 代码审查

| 项目 | 当前已具备 | 当前缺口 |
|---|---|---|
| UG2027-01 | 环境检查、随机种子、字段输出 Schema | 数据加载、模型、抽取 baseline、证据核验、指标 |
| UG2027-02 | 环境检查、模糊/缩放退化函数 | 固定数据划分、噪声退化、抽取 baseline、拒答策略、选择性指标 |
| UG2027-03 | 环境检查、均匀帧索引函数 | 视频解码、缓存、特征提取、mean-pooling baseline、时序对照 |
| UG2027-04 | 环境检查、骨骼张量形状示例 | 姿态/骨骼数据读取、规范化、分类 baseline、鲁棒性对照 |
| UG2027-05 | 环境检查、均匀/随机帧索引函数 | 视频特征、固定帧预算实验、自适应策略、性能与采样成本评价 |

结论：当前 Notebook 是起始骨架，不可标注为已复现。项目页已有数据入口和研究路线，但数据许可、数据下载路径、模型版本、样本清单及实验协议尚未冻结。

## 3. 数据候选与许可初查

### 3.1 文档方向：UG2027-01 / UG2027-02

| 候选数据 | 已核验信息 | 对项目的适配 | 当前判断 |
|---|---|---|---|
| CORD v1/v2（NAVER CLOVA） | 官方仓库提供 1,000 条样本，800/100/100 划分；Hugging Face 官方数据页标注 CC BY 4.0；含收据图像、OCR 文本/框及结构化解析标注 | 可用于字段抽取、字段证据定位、原图/合成退化成对实验 | **首选候选**；先固定版本与字段映射，抽查标签覆盖和图像/标注一致性 |
| SROIE | Hugging Face 数据卡标注 CC BY 4.0；987 张英文收据图像，含 company/date/address/total 等字段与文本区域标注 | 可作为跨数据集验证或补充测试 | **备选候选**；需确认所用仓库是完整、可追溯的再发布版本 |
| FUNSD | 官方条款限定非商业研究用途，并有 18 岁以上使用要求；199 张表单，含实体类别、词框及实体关系 | 表单字段与证据框任务适配 | 不作为首期默认数据；需先确认所有使用者符合条款，且不将数据公开再分发 |
| DocVQA | 官方下载需登录 RRC Portal，并要求阅读下载页条款 | 文档问答和证据抽取有价值 | 不作为第一轮默认数据；存在账号下载与条款核验门槛 |

**UG01/02 初步建议：** 先用 CORD 的固定小样本做可执行链路。UG01 先做 OCR/标注文本驱动的结构化抽取与证据区域对齐 baseline，再决定是否增加轻量 VLM 比较；UG02 在同一批原始图像上生成可控模糊、缩放、噪声版本，比较无拒答、固定阈值和证据充分性拒答。不可将合成退化等同真实扫描退化。

### 3.2 视频方向：UG2027-03 / UG2027-04 / UG2027-05

| 候选数据 | 已核验信息 | 对项目的适配 | 当前判断 |
|---|---|---|---|
| Penn Action | 官方项目页说明 2,326 段、15 类动作；逐帧提供 13 个身体关节的 x/y/visibility、动作标签、bbox 和 train 标记；公开下载入口存在。第三方目录估计约 3.01–6.2 GB，但大小并非官方保证 | 同一数据源可支撑 UG03 视频分类、UG04 骨骼序列分类、UG05 关键帧选择；UG04 可直接用人工关键点标注，避免姿态估计器依赖 | **技术适配度最高的共享候选**；但官方页面未见明确数据集许可证，必须先核实使用和教学场景权限，不得仅凭“公开可下载”认定可自由使用 |
| UCF101 | 官方 UCF 页面提供下载与标准划分；13,320 段、101 类；视频来自 YouTube，需按官方 group split 防止同源泄漏；TFDS 文档给出约 6.48 GiB 下载规模 | UG03/05 适配；UG04 需要另行提取人体关键点，增加计算和依赖 | **备选候选**；下载规模较大，且当前初查未确认完整素材再分发许可 |
| HMDB51 | 项目页已有该候选入口；本轮未完成其素材许可、下载稳定性及 Kaggle 实测核验 | 可作为跨数据集泛化测试 | 暂不纳入首轮主数据方案 |

**UG03/04/05 初步建议：** 优先核实 Penn Action 的正式使用条款。若取得适用于教学科研使用的明确许可，则用一个共享数据版本，固定官方 train/test 标记，另从 train 内部划出 validation；UG04 直接使用 13 关节人工标注，统一关节顺序、坐标归一化、可见性与缺失值。若许可不能确认，则暂停 Penn Action 准入，改选有明确授权的数据源，不用第三方镜像的“公开”标签替代许可证明。

## 4. Kaggle 算力核验

Kaggle 官方文档当前描述的资源包括可用 GPU 加速器、GPU 资源排队、会话时长与磁盘限制；文档列出的实例示例包括 P100、T4 x2，且强调可用性会变化。另一官方页面描述每周 GPU 配额通常为 30 小时或随需求变化。以上是平台文档参考值，不是对任一学生账号的承诺。

因此工程设计必须遵循：
- 运行时第一单元自动记录 GPU 型号、显存、CPU、RAM、磁盘、Python/PyTorch/依赖版本；
- 允许无 GPU 的数据检查、CPU 冒烟测试和小样本单元测试；
- 下载数据/权重先检查文件大小、剩余磁盘和网络可用性；
- 将视频帧、OCR 输出、特征和模型缓存到 `/kaggle/working`，支持断点恢复；
- 不以全量数据或长时间训练作为最小链路验收条件；
- 每个学生账号实际运行后，记录真实配额与会话限制，不复制其他账号的资源记录。

## 5. 当前可冻结与不可冻结事项

### 可冻结的工程原则
1. 五项目统一日志、配置、指标、结果目录与资源记录格式。
2. 固定随机种子；train/validation/test 分离；测试集只在最终评估时使用。
3. 小样本端到端先行，数据规模逐步扩展。
4. 所有下载均记录来源、版本/修订号、许可证、校验和及日期。
5. 每个项目至少一个 baseline 和一个只改变单一主要因素的探索性对照。

### 暂不可冻结的内容
1. Penn Action、UCF101 等视频素材的具体许可和可再分发边界。
2. 五个项目最终数据版本、下载镜像与固定样本清单。
3. 任何 VLM/视频编码器/姿态模型的最终型号和量化方案。
4. Kaggle 免费 GPU 实际运行时长、显存峰值和成功率。
5. 尚未在真实 Kaggle 环境执行的“可运行”结论。

## 6. 阶段 A 的下一步检查

| 顺序 | 工作 | 通过证据 |
|---|---|---|
| A1 | CORD v1/v2 版本、字段 Schema、图片/标注样例和下载体积核验 | 固定版本号、样本清单、许可记录、样本检查输出 |
| A2 | Penn Action 使用条款核实；同时核验 UCF101 备选方案 | 数据提供方条款/许可文本；若不明确则列为阻塞 |
| A3 | 五项目依赖最小化与 CPU/GPU 资源预算 | 依赖锁定草案、内存/磁盘/显存估算及失败回退方案 |
| A4 | 生成五份 Kaggle 运行时资源探针 | 在真实 Kaggle 会话运行后保存原始日志 |
| A5 | 冻结一个端到端样板项目 | 数据、baseline、指标、探索对照和结果导出协议 |

**样板选择原则：** 数据许可和下载链路先通过，再比较项目的端到端复杂度。若 CORD 数据准入无障碍，优先评估 UG2027-01 或 UG2027-02；若视频数据许可先确认且样本读取顺利，再评估 UG2027-05。不得仅按项目编号机械选择。

## 7. Kaggle 实测准备件

已新增统一资源探针 Notebook：[`UG2027_Kaggle_Resource_Probe.ipynb`](../../../downloads/undergraduate-thesis/2027/UG2027_Kaggle_Resource_Probe.ipynb)。该探针只采集当前会话资源、GPU/显存、磁盘、软件版本、数据挂载目录和站点连通性，不下载数据、不训练模型。已通过 JSON 结构校验；尚未在真实 Kaggle 会话运行。

## 8. 当前阻塞与需要教师协助的事项

1. **真实 Kaggle 会话：** 当前连接能力可以读取和修改 GitHub 仓库，但不能代表学生登录 Kaggle、开启其个人 GPU 会话或读取其配额。要形成交接文档要求的真实 Kaggle 实测证据，需要教师或学生在自己的 Kaggle 账号导入 Notebook 并运行资源探针；我方提供可直接运行的探针和逐步操作说明，再依据回传日志完成核验。
2. **Penn Action 许可：** 官方项目页面提供数据下载与引用信息，但本轮未找到清晰的开放许可证文本。取得书面许可/条款前不把它列为“已批准数据”。
3. **模型下载与 Kaggle 网络：** 需要在实际 Notebook 检查 Hugging Face / 模型仓库可访问性；不能把本地可下载等同 Kaggle 可下载。

## 9. 参考来源

- Kaggle Notebook 资源与 GPU 文档：https://www.kaggle.com/docs/notebooks
- Kaggle GPU 使用说明：https://www.kaggle.com/docs/efficient-gpu-usage
- CORD 官方仓库与数据版本：https://github.com/clovaai/cord
- CORD v1 官方数据页：https://huggingface.co/datasets/naver-clova-ix/cord-v1
- CORD v2 官方数据页：https://huggingface.co/datasets/naver-clova-ix/cord-v2
- SROIE 数据卡（许可信息待按具体发行版本复核）：https://huggingface.co/datasets/jsdnrs/ICDAR2019-SROIE
- FUNSD 使用条款：https://guillaumejaume.github.io/FUNSD/work/
- DocVQA 数据与下载说明：https://www.docvqa.org/datasets
- Penn Action 官方项目页：https://dreamdragon.github.io/PennAction/
- Penn Action 官方代码/数据说明仓库：https://github.com/dreamdragon/PennAction
- UCF101 官方数据页：https://www.crcv.ucf.edu/data/UCF101.php

---

**阶段 A 初查结论：** 文档方向已找到适合先行验证的 CORD 候选；视频方向发现 Penn Action 可同时支撑三个项目、且有现成逐帧骨骼标注，但许可仍是准入阻塞。当前没有任何项目通过真实 Kaggle 运行验收，也没有将起始 Notebook 标记为 baseline 完成。下一步应先完成数据许可与版本冻结，并准备 Kaggle 资源探针。


---

# 阶段 B 实施进展补充（2026-12-22）

教师已确认：五名学生各自使用个人 Kaggle 账号运行，不需要统一分配算力，也不要求统一资源探针作为前置步骤。因此，阶段 A 中的“教师先运行资源探针”不再作为阶段门槛。资源探针仅保留为可选诊断工具。

## 五份 Notebook 已完成的工程化修改

| 项目 | 固定数据 | 固定模型 | 已实现的实验 |
|---|---|---|---|
| UG2027-01 | CORD v2 | Qwen2.5-VL-3B-Instruct（优先 4-bit） | 普通抽取提示 vs 证据引用提示 |
| UG2027-02 | CORD v2 + 合成退化图 | Qwen2.5-VL-3B-Instruct（优先 4-bit） | 原图/模糊/低分辨率/JPEG；启发式拒答 |
| UG2027-03 | UCF101 官方 Split 1，8 类 | MobileNetV3-Large | Mean Pooling vs GRU |
| UG2027-04 | UCF101 官方 Split 1，同 8 类 | MediaPipe Pose | 时间平均 MLP vs GRU |
| UG2027-05 | UCF101 官方 Split 1，同 8 类 | MobileNetV3-Large | 均匀/随机/自适应采样，等帧预算 |

五份 Notebook 均已写入数据加载、模型加载、最小实验、指标计算及 JSON 结果导出代码。五个项目 README 已同步固定数据和模型配置，避免项目页与 Notebook 不一致。

## 当前验证边界

- 五份 Notebook 均通过 JSON 解析和 nbformat 4 结构检查。
- 五份 Notebook 均无遗留 TODO 占位符。
- 目前尚未完成 Python AST 静态编译检查，也尚未在学生 Kaggle 账号完成真实端到端运行。
- 因此，当前状态是“Notebook 工程化完成，待学生 Kaggle 首轮运行验收”，不是“实验已运行成功”。

## 关键工程提醒

1. CORD v2 数据页标注 CC BY 4.0，数据集约 2.31 GB；模型首次加载还需下载 Qwen 权重。
2. UCF101 通过 TFDS 官方 Split 1 加载，首次下载约 6.48 GiB；原始视频条款仍然适用，不得随意再分发。
3. UG2027-02 的模型自报置信度仅作为启发式拒答信号，不等于校准概率。
4. UG2027-04 的 MediaPipe 关键点是预测结果，不是人工真值。
5. UG2027-05 的特征变化采样只是简单可解释基线，不预设优于均匀采样。

参考：CORD v2 <https://huggingface.co/datasets/naver-clova-ix/cord-v2>；Qwen2.5-VL <https://huggingface.co/Qwen/Qwen2.5-VL-3B-Instruct>；UCF101 https://www.crcv.ucf.edu/data/UCF101.php；TFDS UCF101 <https://www.tensorflow.org/datasets/catalog/ucf101>。


> DEV 审核补充：学生独立使用个人 Kaggle 账号，不要求单独运行资源探针。五份 Notebook 仅完成结构及 Python 语法检查，真实 Kaggle 端到端运行待验证。
