---
hide:
  - toc
---

<style>
.md-main__inner:has(.mv-course-home){max-width:76rem}
.md-main__inner:has(.mv-course-home) .md-sidebar--secondary{display:none!important}
.md-main__inner:has(.mv-course-home) .md-content{min-width:0;flex:1}
.md-typeset .mv-course-home .mv-course-chapters .md-typeset__scrollwrap,
.md-typeset .mv-course-home .mv-course-chapters .md-typeset__table,
.md-typeset .mv-course-home .mv-course-chapters table{width:100%}
.md-typeset .mv-course-home .mv-course-chapters table:not([class]){display:table}
.mv-course-home .mv-course-intro{color:var(--md-default-fg-color--light);margin:.4rem 0 1.1rem}
.mv-course-home .mv-course-breadcrumb{font-size:.72rem;margin:0 0 .4rem}
.mv-course-home .mv-course-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.8rem;margin:.7rem 0 1.4rem}
.mv-course-home .mv-course-card{display:flex;flex-direction:column;min-width:0;border:1px solid var(--md-default-fg-color--lightest);border-radius:.45rem;overflow:hidden;background:var(--md-default-bg-color)}
.mv-course-home .mv-course-card-media{aspect-ratio:16/9;background:var(--md-code-bg-color);display:flex;align-items:center;justify-content:center;overflow:hidden}
.mv-course-home .mv-course-card-media img{width:100%;height:100%;object-fit:contain;display:block}
.mv-course-home .mv-course-card-noimage{font-size:.8rem;color:var(--md-default-fg-color--light);letter-spacing:.03em}
.mv-course-home .mv-course-card-body{display:flex;flex:1;flex-direction:column;gap:.45rem;padding:.8rem}
.md-typeset .mv-course-home .mv-course-card h3{font-size:.84rem;line-height:1.5;font-weight:700;margin:0;color:var(--md-default-fg-color)}
.md-typeset .mv-course-home .mv-course-card p{font-size:.73rem;line-height:1.6;margin:0}
.mv-course-home .mv-course-keywords{color:var(--md-default-fg-color--light);font-size:.65rem}
.mv-course-home .mv-course-card-link{margin-top:auto;align-self:flex-start;font-size:.72rem;font-weight:700;padding-top:.4rem}
.mv-course-home .mv-course-modes{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.55rem;margin:.5rem 0 1rem}
.mv-course-home .mv-course-mode{padding:.65rem;border:1px solid var(--md-default-fg-color--lightest);border-radius:.35rem;font-size:.73rem}
@media(min-width:76em){.mv-course-home .mv-course-grid{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media(max-width:44em){.mv-course-home .mv-course-grid,.mv-course-home .mv-course-modes{grid-template-columns:1fr}}
</style>

<div class="mv-course-home" markdown="1">

<p class="mv-course-breadcrumb" markdown="span">[推荐课程](../../courses.md) / 智能感知与自动驾驶技术</p>

# 智能感知与自动驾驶技术

<p class="mv-course-intro">从道路图像处理、车道线检测与交通目标感知，到智能驾驶决策；结合课程讲义、真实案例和探索式实验学习核心技术。</p>

## 课程章节 { #_2 }

<div class="mv-course-chapters" markdown="1">

| 章节 | 学习内容 | 关联实验 | 课件 |
| --- | --- | --- | --- |
| 第 1 章 | 智能感知与自动驾驶概述 | — | [查看 PDF](https://github.com/multimodal-vision-ai/courses/raw/main/intelligent-perception/slides/%E7%AC%AC1%E7%AB%A0%20-%20%E7%BB%AA%E8%AE%BA.pdf) |
| 第 2 章 | 视觉传感器、数字图像和图像处理 | [E01](e01-notebook.html) | [查看 PDF](https://github.com/multimodal-vision-ai/courses/raw/main/intelligent-perception/slides/%E7%AC%AC2%E7%AB%A0%20-%20%E8%A7%86%E8%A7%89%E4%BC%A0%E6%84%9F%E5%99%A8.pdf) |
| 第 3 章 | 车道线感知与经典视觉算法 | [E02](e02-notebook.html) · [E03](e03-notebook.html) | [查看 PDF](https://github.com/multimodal-vision-ai/courses/raw/main/intelligent-perception/slides/%E7%AC%AC3%E7%AB%A0%20-%20%E8%87%AA%E5%8A%A8%E9%A9%BE%E9%A9%B6%E8%BD%A6%E9%81%93%E7%BA%BF%E6%A3%80%E6%B5%8B.pdf) |
| 第 4 章 | 道路目标检测 | [E04](e04-notebook.html) · [E05](e05-notebook.html) | [查看 PDF](https://github.com/multimodal-vision-ai/courses/raw/main/intelligent-perception/slides/%E7%AC%AC4%E7%AB%A0%20-%20%E8%87%AA%E5%8A%A8%E9%A9%BE%E9%A9%B6%E7%9B%AE%E6%A0%87%E6%A3%80%E6%B5%8B.pdf) |
| 第 5 章 | 智能驾驶决策与控制 | [E06](e06-notebook.html) | [查看 PDF](https://github.com/multimodal-vision-ai/courses/raw/main/intelligent-perception/slides/%E7%AC%AC5%E7%AB%A0%20-%20%E8%87%AA%E5%8A%A8%E9%A9%BE%E9%A9%B6%E5%86%B3%E7%AD%96%E6%8E%A7%E5%88%B6.pdf) |

</div>

## 探索式实验 { #_3 }

选择实验，观察算法效果，探索参数变化。

<div class="mv-course-grid">
<article class="mv-course-card" id="e01">
  <div class="mv-course-card-media"><img src="covers/e01.webp" alt="黑白道路边缘提取图" loading="lazy"></div>
  <div class="mv-course-card-body">
    <h3>E01 · 道路图像处理与视觉基础</h3>
    <p>从真实道路图像学习 HSV、阈值分割、滤波、形态学和透视变换，完成 5 项参数探索。</p>
    <p class="mv-course-keywords">阈值分割 · 边缘检测 · 形态学</p>
    <a class="mv-course-card-link" href="e01-notebook.html">进入 E01 完整实验 →</a>
  </div>
</article>
<article class="mv-course-card" id="e02">
  <div class="mv-course-card-media"><img src="covers/e02.png" alt="E02 Hough 候选线" loading="lazy"></div>
  <div class="mv-course-card-body">
    <h3>E02 · 传统车道线检测</h3>
    <p>通过 Canny、ROI、Hough 与左右车道候选拟合，比较直道、弯道及复杂场景。</p>
    <p class="mv-course-keywords">Canny · ROI · Hough</p>
    <a class="mv-course-card-link" href="e02-notebook.html">进入 E02 完整实验 →</a>
  </div>
</article>
<article class="mv-course-card" id="e03">
  <div class="mv-course-card-media"><img src="covers/e03.jpg" alt="E03 弯道车道区域检测结果" loading="lazy"></div>
  <div class="mv-course-card-body">
    <h3>E03 · 高级车道线检测</h3>
    <p>学习相机标定、阈值、透视变换、滑动窗口与曲线拟合，比较三段真实道路视频。</p>
    <p class="mv-course-keywords">透视变换 · 滑动窗口 · 曲线拟合</p>
    <a class="mv-course-card-link" href="e03-notebook.html">进入 E03 完整实验 →</a>
  </div>
</article>
<article class="mv-course-card" id="e04">
  <div class="mv-course-card-media"><img src="covers/e04.webp" alt="E04 道路场景目标检测结果展示图" loading="lazy"></div>
  <div class="mv-course-card-body">
    <h3>E04 · YOLO 道路目标检测</h3>
    <p>以 YOLO26n/s 为核心，探索置信度、IoU/NMS、分辨率与真实道路视频连续检测。</p>
    <p class="mv-course-keywords">YOLO26 · 置信度 · IoU / NMS</p>
    <a class="mv-course-card-link" href="e04-notebook.html">进入 E04 完整实验 →</a>
  </div>
</article>
<article class="mv-course-card" id="e05">
  <div class="mv-course-card-media"><img src="covers/e05-attention.jpg" alt="E05 DETR Object Query 交叉注意力权重热力图与高权重区域" loading="lazy"></div>
  <div class="mv-course-card-body">
    <h3>E05 · 视觉 Transformer 原理与目标检测探索</h3>
    <p>从 Patch / Token、Attention 到 DETR Object Query，观察遮挡检测及 YOLO / DETR 模型对比。</p>
    <p class="mv-course-keywords">Attention · Object Query · 模型对比</p>
    <a class="mv-course-card-link" href="e05-notebook.html">进入 E05 完整实验 →</a>
  </div>
</article>
<article class="mv-course-card" id="e06">
  <div class="mv-course-card-media"><div class="mv-course-card-noimage">META DRIVE · PPO · SAFETY</div></div>
  <div class="mv-course-card-body">
    <h3>E06 · 自动驾驶决策与控制</h3>
    <p>从 84×84×5 鸟瞰状态理解 PPO，探索连续转向、油门与制动，以及安全奖励塑形；结合 MetaDrive 实际训练和独立测试，分析训练回报与安全表现之间的差异。</p>
    <p class="mv-course-keywords">MetaDrive · PPO · 连续动作 · 安全驾驶</p>
    <a class="mv-course-card-link" href="e06-notebook.html">进入 E06 完整实验 →</a>
  </div>
</article>
</div>

## 三种学习方式 { #notebook }

<div class="mv-course-modes">
<div class="mv-course-mode"><strong>在线阅读 Notebook</strong><br>浏览实验说明、代码与结果。</div>
<div class="mv-course-mode"><strong>浏览器交互实验</strong><br>直接调整参数，无需安装 Python。</div>
<div class="mv-course-mode"><strong>本地 / Kaggle</strong><br>下载 Notebook 与配套素材独立运行。</div>
</div>

<details markdown="1">
<summary>资源与来源及教学说明</summary>

- E02 封面为课程 Notebook 的 Hough 候选线原始输出，道路素材来自 [Udacity CarND-LaneLines-P1](https://github.com/udacity/CarND-LaneLines-P1) 原始视频提取，保留作者署名。E01、E04 封面由教师指定。E05 封面为原有 DETR 实验中两个 Object Query 的真实交叉注意力权重热力图及对应检测区域（网格位置为近似映射）。
- E03 封面为课程真实弯道检测结果，实验资料沿用 [Udacity CarND-Advanced-Lane-Lines](https://github.com/udacity/CarND-Advanced-Lane-Lines)。
- 浏览器版与 Python Notebook 的经典视觉实现不保证逐像素完全一致；候选线不是 Ground Truth，也不应将候选线条数当作准确率。
- 旧版 Notebook 与课件可在 [课程资源仓库](https://github.com/multimodal-vision-ai/courses/tree/main/intelligent-perception) 查看。

</details>

</div>
