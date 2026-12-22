# 2027 届本科毕业设计

首批开放 **5 个计算机学科毕业设计项目**。每个项目都提供研究任务说明和 Kaggle 起始 Notebook。学生从自己的项目页开始，按步骤完成复现、探索实验和成果提交。

**当前版本：DEV 审核版。** 下载入口及数据、模型配置已确定，Notebook 尚未在真实 Kaggle 会话中完成端到端运行验证。

## 选择你的项目

| 项目 | 数据集 / 模型 | 从这里开始 |
|---|---|---|
| **UG2027-01** 可信文档信息抽取与字段级证据校准 | CORD v2 / Qwen2.5-VL-3B | [下载 Kaggle Notebook](../../../downloads/undergraduate-thesis/2027/UG2027-01_Kaggle_Starter.ipynb){ download="UG2027-01_Kaggle_Starter.ipynb" } · [项目任务与实验说明](UG2027-01/README.md) |
| **UG2027-02** 退化文档信息抽取与自适应拒答 | CORD v2 / Qwen2.5-VL-3B | [下载 Kaggle Notebook](../../../downloads/undergraduate-thesis/2027/UG2027-02_Kaggle_Starter.ipynb){ download="UG2027-02_Kaggle_Starter.ipynb" } · [项目任务与实验说明](UG2027-02/README.md) |
| **UG2027-03** 轻量化时序视频行为识别 | UCF101 / MobileNetV3-Large | [下载 Kaggle Notebook](../../../downloads/undergraduate-thesis/2027/UG2027-03_Kaggle_Starter.ipynb){ download="UG2027-03_Kaggle_Starter.ipynb" } · [项目任务与实验说明](UG2027-03/README.md) |
| **UG2027-04** 人体骨骼序列轻量化行为识别 | UCF101 / MediaPipe Pose | [下载 Kaggle Notebook](../../../downloads/undergraduate-thesis/2027/UG2027-04_Kaggle_Starter.ipynb){ download="UG2027-04_Kaggle_Starter.ipynb" } · [项目任务与实验说明](UG2027-04/README.md) |
| **UG2027-05** 视频事件自适应关键帧选择 | UCF101 / MobileNetV3-Large | [下载 Kaggle Notebook](../../../downloads/undergraduate-thesis/2027/UG2027-05_Kaggle_Starter.ipynb){ download="UG2027-05_Kaggle_Starter.ipynb" } · [项目任务与实验说明](UG2027-05/README.md) |

## 学生如何开始

<ol>
<li><strong>打开项目说明：</strong>先读研究目标、数据要求和最小实验，不要直接修改测试集或评价指标。</li>
<li><strong>下载起始 Notebook：</strong>下载对应项目的 .ipynb 文件，导入自己的 Kaggle Notebook。</li>
<li><strong>配置运行环境：</strong>在 Kaggle 设置中开启 Internet，并按需选择 GPU；各项目 Notebook 会自动下载已指定的数据集与预训练模型。</li>
<li><strong>完成基线复现：</strong>按 Notebook 中的步骤运行数据检查和 baseline，保存日志、配置与结果。</li>
<li><strong>开展探索实验：</strong>在基线稳定后，只改变一个主要因素，完成对照实验和失败案例分析。</li>
<li><strong>提交毕业设计成果：</strong>整理代码、实验记录、论文和演示材料，按指导教师要求提交审核。</li>
</ol>

## Kaggle 运行说明

五个项目均按 Kaggle Notebook 工作流设计，优先采用小规模数据、轻量模型、预训练特征或推理，以及有限训练。**每位学生使用自己的 Kaggle 账号，无需统一分配算力或另行运行资源探针。** 不把大型模型从头训练作为毕业设计的必要条件。

## 统一实验要求

- 先复现 baseline，再提出自己的改进假设。
- 固定数据划分和评价指标，避免测试集参与调参。
- 保存随机种子、依赖版本、GPU 型号、运行时间和实验结果。
- 至少分析一类失败案例，不能只报告最好的一次结果。
- 使用数据前核实许可；不公开上传受限数据、个人信息或密钥。

## 教师与项目管理说明

??? info "全过程检查点与教师验收要求"
    | 阶段 | 学生提交 | 教师检查 |
    |---|---|---|
    | 选题与计划 | 研究问题、范围、进度计划 | 题目和工作量 |
    | 环境与数据 | 数据清单、环境说明 | 数据许可和可运行性 |
    | 基线复现 | 原始结果、运行日志 | 是否可复现 |
    | 实验设计 | 假设、对照变量、指标 | 实验是否能回答问题 |
    | 中期检查 | 初步结果、风险和失败案例 | 是否调整范围 |
    | 最终验收 | 论文、代码、演示、复现说明 | 学生能否独立解释和复现 |
    | 成果公开 | 项目卡和公开材料 | 授权、隐私和许可审核 |

    学生使用独立 GitHub 项目仓库；个人仓库地址由指导教师确认后登记。未经审核的过程材料不直接公开展示。

[本科毕业设计平台说明](../README.md) · [项目卡模板](../templates/PROJECT_CARD.md) · [任务书模板](../templates/THESIS_TASKBOOK.md)
