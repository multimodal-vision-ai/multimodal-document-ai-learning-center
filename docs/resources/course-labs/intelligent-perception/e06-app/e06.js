(function () {
  'use strict';
  var NOTEBOOK_URL = 'downloads/E06_MetaDrive_Notebook_V2.0.ipynb';
  var $ = function (s, root) { return (root || document).querySelector(s); };
  var $$ = function (s, root) { return Array.from((root || document).querySelectorAll(s)); };
  var esc = function (v) { return String(v == null ? '' : v).replace(/[&<>"']/g, function (c) { return ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]); }); };
  var text = function (v) { return Array.isArray(v) ? v.join('') : String(v == null ? '' : v); };

  function inline(s) {
    var x = esc(s);
    x = x.replace(/`([^`]+)`/g, '<code>$1</code>');
    x = x.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+|mailto:[^\s)]+|#[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
    x = x.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    x = x.replace(/~~([^~]+)~~/g, '<del>$1</del>');
    x = x.replace(/(?<!\*)\*([^*]+)\*(?!\*)/g, '<em>$1</em>');
    x = x.replace(/\\\((.+?)\\\)/g, '<span class="math-inline">$1</span>');
    return x;
  }
  function rowCells(line) { return line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map(function (v) { return v.trim(); }); }
  function tableRule(line) { return /^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(line); }
  function markdown(source, cellIndex) {
    var lines = text(source).replace(/\r\n/g, '\n').split('\n'), out = [], headings = [], i = 0, hn = 0;
    function blockStart(line, next) {
      return /^\s*```/.test(line) || /^\s*\\\[/.test(line) || /^#{1,6}\s/.test(line) || /^\s*>/.test(line) || /^\s*[-*+]\s+/.test(line) || /^\s*\d+[.)]\s+/.test(line) || (line.indexOf('|') >= 0 && next !== undefined && tableRule(next));
    }
    while (i < lines.length) {
      var line = lines[i];
      if (!line.trim()) { i++; continue; }
      var fence = line.match(/^\s*```\s*([\w.+-]*)\s*$/);
      if (fence) {
        var lang = fence[1] || 'text', code = []; i++;
        while (i < lines.length && !/^\s*```\s*$/.test(lines[i])) code.push(lines[i++]);
        if (i < lines.length) i++;
        out.push('<pre class="markdown-code"><code class="language-' + esc(lang) + '">' + esc(code.join('\n')) + '</code></pre>');
        continue;
      }
      if (/^\s*\\\[\s*$/.test(line)) {
        var math = []; i++;
        while (i < lines.length && !/^\s*\\\]\s*$/.test(lines[i])) math.push(lines[i++]);
        if (i < lines.length) i++;
        out.push('<div class="math">' + esc(math.join('\n')) + '</div>');
        continue;
      }
      var h = line.match(/^(#{1,6})\s+(.+?)\s*#*\s*$/);
      if (h) {
        var level = h[1].length, label = h[2].replace(/\s*\{#[^}]+\}\s*$/, ''), id = 'nb-' + cellIndex + '-' + (hn++);
        headings.push({level:level, label:label, id:id});
        out.push('<h' + level + ' id="' + id + '">' + inline(label) + '</h' + level + '>'); i++; continue;
      }
      if (line.indexOf('|') >= 0 && i + 1 < lines.length && tableRule(lines[i + 1])) {
        var heads = rowCells(line), rows = []; i += 2;
        while (i < lines.length && lines[i].trim() && lines[i].indexOf('|') >= 0) rows.push(rowCells(lines[i++]));
        out.push('<div class="table-scroll"><table><thead><tr>' + heads.map(function (v) { return '<th>' + inline(v) + '</th>'; }).join('') + '</tr></thead><tbody>' + rows.map(function (r) { return '<tr>' + heads.map(function (_, n) { return '<td>' + inline(r[n] || '') + '</td>'; }).join('') + '</tr>'; }).join('') + '</tbody></table></div>');
        continue;
      }
      if (/^\s*>/.test(line)) {
        var quote = []; while (i < lines.length && /^\s*>/.test(lines[i])) quote.push(lines[i++].replace(/^\s*>\s?/, ''));
        out.push('<blockquote>' + quote.map(function (v) { return '<p>' + inline(v) + '</p>'; }).join('') + '</blockquote>'); continue;
      }
      var ul = /^\s*[-*+]\s+/.test(line), ol = /^\s*\d+[.)]\s+/.test(line);
      if (ul || ol) {
        var items = [], pattern = ul ? /^\s*[-*+]\s+(.+)$/ : /^\s*\d+[.)]\s+(.+)$/;
        while (i < lines.length && pattern.test(lines[i])) items.push(lines[i++].match(pattern)[1]);
        var tag = ol ? 'ol' : 'ul'; out.push('<' + tag + '>' + items.map(function (v) { return '<li>' + inline(v) + '</li>'; }).join('') + '</' + tag + '>'); continue;
      }
      var para = [line]; i++;
      while (i < lines.length && lines[i].trim() && !blockStart(lines[i], lines[i + 1])) para.push(lines[i++]);
      out.push('<p>' + para.map(inline).join('<br>') + '</p>');
    }
    return {html:out.join('\n'), headings:headings};
  }
  function stripAnsi(v) { return text(v).replace(/\u001b\[[0-?]*[ -/]*[@-~]/g, '').replace(/\u0000/g, ''); }
  function safeNotebookHtml(raw) {
    var doc = new DOMParser().parseFromString(text(raw), 'text/html');
    var allow = new Set(['TABLE','THEAD','TBODY','TFOOT','TR','TH','TD','DIV','SPAN','P','PRE','CODE','B','STRONG','I','EM','BR','UL','OL','LI','SMALL','SUP','SUB']);
    var block = new Set(['SCRIPT','STYLE','IFRAME','OBJECT','EMBED','LINK','META','SVG','MATH']);
    function walk(node) {
      Array.from(node.children || []).forEach(function (child) {
        if (block.has(child.tagName)) { child.remove(); return; }
        walk(child);
        if (!allow.has(child.tagName)) { child.replaceWith.apply(child, Array.from(child.childNodes)); return; }
        Array.from(child.attributes).forEach(function (a) { child.removeAttribute(a.name); });
      });
    }
    walk(doc.body); return doc.body.innerHTML;
  }
  function renderOutput(o) {
    if (!o) return '';
    if (o.output_type === 'stream') {
      var stream = stripAnsi(o.text);
      if (!stream.trim()) return '';
      var streamLines = stream.trim().split(/\r?\n/);
      if (streamLines.length > 12 || stream.length > 1600) {
        var tail = streamLines.slice(-2).join(' · ').slice(0, 150);
        return '<details class="output-details"><summary>运行日志 · ' + streamLines.length.toLocaleString('en-US') + ' 行 · ' + esc(tail) + '（展开）</summary><div class="output"><pre>' + esc(stream) + '</pre></div></details>';
      }
      return '<div class="output"><pre>' + esc(stream) + '</pre></div>';
    }
    if (o.output_type === 'error') {
      var trace = Array.isArray(o.traceback) ? o.traceback.map(stripAnsi).join('\n') : (o.ename || 'Error') + ': ' + (o.evalue || '');
      return '<div class="output"><pre class="status-error">' + esc(trace) + '</pre></div>';
    }
    var d = o.data || {}, key, mime;
    if (d['image/png']) { key = 'image/png'; mime = 'image/png'; }
    else if (d['image/jpeg']) { key = 'image/jpeg'; mime = 'image/jpeg'; }
    else if (d['image/gif']) { key = 'image/gif'; mime = 'image/gif'; }
    if (key) return '<div class="output"><img loading="lazy" decoding="async" alt="Notebook 已保存的运行图像输出" src="data:' + mime + ';base64,' + text(d[key]).replace(/\s/g, '') + '"></div>';
    if (d['text/html']) return '<div class="output notebook-html-output">' + safeNotebookHtml(d['text/html']) + '</div>';
    if (d['text/markdown']) return '<div class="output"><div class="nb-md">' + markdown(d['text/markdown'], 'output').html + '</div></div>';
    if (d['text/latex']) return '<div class="output"><div class="math">' + esc(d['text/latex']) + '</div></div>';
    if (d['text/plain']) return '<div class="output"><pre>' + esc(text(d['text/plain'])) + '</pre></div>';
    return '';
  }
  var LESSON_GROUPS = [
    {id:'setup',navTitle:'实验目标与准备',navHint:'环境检查 · 实验参数',title:'01 · 实验目标与运行准备',start:0,end:6,summary:'先明确本实验的学习目标、技术边界和运行环境，再统一设置训练规模与实验参数。',task:'先核对 Python、PyTorch、CUDA 与 MetaDrive 版本，再决定 RUN_PROFILE；不要在未核对版本时自动升级依赖。',links:[{label:'查看 PPO 训练与评价实验',href:'labs/training.html'}]},
    {id:'state-action',navTitle:'环境、状态与动作',navHint:'84×84×5 · 连续控制',title:'02 · MetaDrive 环境、状态与动作',start:7,end:14,summary:'从程序化道路环境出发，理解 PPO 实际接收的五通道状态观测，以及 steering、throttle/brake 两维连续动作。',task:'逐个观察五个状态通道，并区分 PPO 的连续控制输出与普通图像分类结果。',links:[{label:'查看 84×84×5 状态空间',href:'labs/state.html'},{label:'查看连续动作与车辆控制',href:'labs/action.html'}]},
    {id:'training',navTitle:'PPO 训练与模型选择',navHint:'策略训练 · 参数配置',title:'03 · PPO 训练与模型选择',start:15,end:24,summary:'理解多指标评估、训练场景难度递进、训练回调、PPO update，以及训练结束后的独立验证和模型选择。',task:'比较训练回报与多指标验证；思考为什么不能只根据 return 选择自动驾驶策略。',links:[{label:'查看 PPO 奖励与训练过程',href:'labs/training.html'}]},
    {id:'evaluation',navTitle:'训练结果与独立测试',navHint:'Holdout · 扩展测试',title:'04 · 训练结果与独立测试',start:25,end:34,summary:'分别查看训练曲线、五组独立 holdout、不同交通密度测试和 20 个扩展测试场景，避免把不同测试集合并解释。',task:'分别记录 holdout、交通密度和扩展测试结果；思考为什么小样本成功率不能直接代表真实道路安全能力。',links:[{label:'打开训练与测试结果',href:'labs/training.html'}]},
    {id:'replay',navTitle:'仿真回放与逐帧数据',navHint:'真实视频 · 遥测分析',title:'05 · 真实仿真回放与逐帧数据',start:35,end:47,summary:'使用真实 MetaDrive episode 生成 3D 跟车视频、逐帧遥测和 84×84×5 状态观测，分析动作、速度与风险如何随时间变化。',task:'切换不同 episode，观察视频、逐帧遥测和状态张量是否对应同一仿真 Step。',links:[{label:'真实仿真回放',href:'labs/replay.html'},{label:'五通道状态观测',href:'labs/state.html'},{label:'动作与车辆控制',href:'labs/action.html'},{label:'TTC 与风险监测',href:'labs/risk.html'}]},
    {id:'delivery',navTitle:'结果整理与资源交付',navHint:'视频 · CSV · 状态张量',title:'06 · 结果整理与教学资源交付',start:48,end:54,summary:'汇总训练参数、独立测试指标和回放素材，检查网页教学资源与本地完整结果包，并明确模型权重的保存边界。',task:'复核实验摘要、测试 CSV、视频与状态文件；PPO checkpoint 只保留在本地运行目录，不上传学生公开网页。',links:[{label:'查看真实案例与风险分析',href:'labs/replay.html'},{label:'查看训练与评价汇总',href:'labs/training.html'}]}
  ];

  function lessonVisualHtml(id) {
    if (id === 'setup') {
      return '<div class="lesson-visual lesson-flow-visual" aria-label="自动驾驶决策与控制教学流程">'
        + '<div class="lesson-flow-node"><small>01 · OBSERVATION</small><strong>84×84×5</strong><span>MetaDrive 五通道状态观测</span></div>'
        + '<div class="lesson-flow-arrow" aria-hidden="true">→</div>'
        + '<div class="lesson-flow-node"><small>02 · POLICY</small><strong>PPO</strong><span>CNN + Actor-Critic 策略网络</span></div>'
        + '<div class="lesson-flow-arrow" aria-hidden="true">→</div>'
        + '<div class="lesson-flow-node"><small>03 · ACTION</small><strong>2 维连续动作</strong><span>Steering · Throttle/Brake</span></div>'
        + '<div class="lesson-flow-arrow" aria-hidden="true">→</div>'
        + '<div class="lesson-flow-node"><small>04 · ENVIRONMENT</small><strong>MetaDrive</strong><span>驾驶行为、奖励与风险反馈</span></div>'
        + '</div><p class="lesson-visual-caption">本课程的核心闭环：状态观测 → 策略决策 → 连续控制 → 仿真环境反馈。</p>';
    }
    if (id === 'state-action') {
      return '<div class="lesson-visual">'
        + '<div class="lesson-channel-grid">'
        + '<div class="lesson-channel-cell"><b>CHANNEL 0</b><strong>道路网络</strong><small>road_network</small></div>'
        + '<div class="lesson-channel-cell"><b>CHANNEL 1</b><strong>自车历史位置</strong><small>past_pos</small></div>'
        + '<div class="lesson-channel-cell"><b>CHANNEL 2</b><strong>当前交通流</strong><small>traffic_t</small></div>'
        + '<div class="lesson-channel-cell"><b>CHANNEL 3</b><strong>前一帧交通流</strong><small>traffic_t-1</small></div>'
        + '<div class="lesson-channel-cell"><b>CHANNEL 4</b><strong>前两帧交通流</strong><small>traffic_t-2</small></div>'
        + '</div><div class="lesson-action-strip"><span>策略输出</span><strong>Steering</strong><span>转向</span><span>＋</span><strong>Throttle / Brake</strong><span>加速 / 制动</span></div>'
        + '<p class="lesson-visual-caption">五通道结构示意，不是 RGB 摄像头截图；实际逐帧观测可在浏览器实验 02 中查看。</p></div>';
    }
    if (id === 'training') {
      return '<div class="lesson-visual lesson-training-visual"><figure class="lesson-chart-figure lesson-training-chart">'
        + '<img src="evaluation/E06_training_return_v20.png" alt="E06 V2.0 PPO 真实训练回报曲线" loading="lazy" decoding="async">'
        + '<figcaption>V2.0 已完成训练的真实回报记录。回报上升不等于驾驶安全性已经改善。</figcaption>'
        + '</figure></div>';
    }
    if (id === 'evaluation') {
      return '<div class="lesson-visual lesson-evaluation-visual">'
        + '<div class="lesson-evaluation-metrics">'
        + '<div class="lesson-evaluation-metric"><strong>0 / 5</strong><span>独立 holdout：5 个场景均发生碰撞</span></div>'
        + '<div class="lesson-evaluation-metric"><strong>40%</strong><span>20 个扩展测试场景的成功率</span></div>'
        + '<div class="lesson-evaluation-metric"><strong>60%</strong><span>20 个扩展测试场景的碰撞率</span></div>'
        + '</div><figure class="lesson-chart-figure lesson-evaluation-chart">'
        + '<img src="evaluation/E06_training_outcomes_v20.png" alt="E06 V2.0 训练 episode 结果统计图" loading="lazy" decoding="async">'
        + '<figcaption>训练 episode 结果图，只描述训练过程；不能代替独立 holdout 或扩展测试结果。</figcaption>'
        + '</figure><p class="lesson-visual-caption">五组 holdout 与 20 组扩展测试是不同测试集，必须分开解释。</p></div>';
    }
    if (id === 'replay') {
      return '<div class="lesson-visual lesson-replay-visual"><div class="lesson-poster-grid">'
        + '<figure><img src="assets/metadrive-replay/posters/seed-3000-poster.jpg" alt="Seed 3000 MetaDrive 碰撞案例" loading="lazy" decoding="async"><figcaption>Seed 3000 · 风险升级与碰撞</figcaption></figure>'
        + '<figure><img src="assets/metadrive-replay/posters/seed-3001-poster.jpg" alt="Seed 3001 MetaDrive 碰撞案例" loading="lazy" decoding="async"><figcaption>Seed 3001 · 另一组碰撞案例</figcaption></figure>'
        + '<figure><img src="assets/metadrive-replay/posters/seed-3105-poster.jpg" alt="Seed 3105 MetaDrive 成功到达案例" loading="lazy" decoding="async"><figcaption>Seed 3105 · 成功到达、低风险</figcaption></figure>'
        + '<figure><img src="assets/metadrive-replay/posters/seed-3114-poster.jpg" alt="Seed 3114 MetaDrive 有风险的成功到达案例" loading="lazy" decoding="async"><figcaption>Seed 3114 · 成功到达，但过程存在风险</figcaption></figure>'
        + '</div><p class="lesson-visual-caption">四张封面均来自真实 MetaDrive 3D 跟车视频。完整视频与逐帧数据在浏览器实验 01 中同步播放。</p></div>';
    }
    if (id === 'delivery') {
      return '<div class="lesson-visual lesson-delivery-visual"><div class="lesson-asset-grid">'
        + '<div class="lesson-asset-item"><strong>MP4</strong><span>真实仿真视频</span><small>四组 episode 的 3D 跟车回放</small></div>'
        + '<div class="lesson-asset-item"><strong>JSON.GZ</strong><span>逐帧遥测</span><small>动作、速度、间距、TTC 与风险事件</small></div>'
        + '<div class="lesson-asset-item"><strong>84×84×5</strong><span>状态观测张量</span><small>与真实 episode 对齐的 PPO 输入</small></div>'
        + '<div class="lesson-asset-item"><strong>CSV / PNG</strong><span>训练与评价记录</span><small>训练曲线、holdout 和扩展测试摘要</small></div>'
        + '</div><p class="lesson-visual-caption">学生公开资源只包含教学所需视频、遥测、状态观测和评价资料，不包含 PPO checkpoint。</p></div>';
    }
    return '';
  }

  function lessonHtml(lesson, lessonIndex, cells) {
    var body = [], unitCells = cells.slice(lesson.start, lesson.end + 1);
    var unitMarkdown = unitCells.filter(function (c) { return c.cell_type === 'markdown'; }).length;
    var unitCode = unitCells.filter(function (c) { return c.cell_type === 'code'; }).length;
    var codeIndex = 0;
    LESSON_GROUPS.slice(0, lessonIndex).forEach(function (previous) {
      codeIndex += cells.slice(previous.start, previous.end + 1).filter(function (c) { return c.cell_type === 'code'; }).length;
    });
    unitCells.forEach(function (cell, offset) {
      var index = lesson.start + offset, source = text(cell.source);
      if (cell.cell_type === 'markdown') {
        if (index === 0) source = source.replace(/^# E06[^\n]*\n+/, '');
        var rendered = markdown(source, index);
        body.push('<div class="nb-cell nb-markdown-cell" data-cell="' + index + '"><div class="nb-md">' + rendered.html + '</div></div>');
      } else if (cell.cell_type === 'code') {
        codeIndex++;
        var outputs = (cell.outputs || []).map(renderOutput).filter(Boolean).join('');
        var execution = cell.execution_count == null ? ((cell.outputs || []).length ? '含保存输出' : '未执行') : '执行序号 ' + cell.execution_count;
        body.push('<div class="nb-cell nb-code-cell" data-cell="' + index + '"><details class="code-cell"><summary>Python · Cell ' + String(codeIndex).padStart(2, '0') + ' · ' + execution + ' · 展开查看源码</summary><pre><code>' + esc(source) + '</code></pre></details>' + outputs + '</div>');
      }
    });
    var links = (lesson.links || []).map(function (link) {
      return '<a class="btn" href="' + esc(link.href) + '">' + esc(link.label) + '</a>';
    }).join('');
    return '<article class="lesson-card" id="lesson-' + esc(lesson.id) + '">'
      + '<header class="lesson-card-header"><div class="lesson-card-meta"><p class="lesson-kicker">学习单元 ' + String(lessonIndex + 1).padStart(2, '0') + '</p>'
      + '<span class="lesson-cell-count">' + unitCells.length + ' 个 Notebook 单元格 · ' + unitMarkdown + ' 段讲解 · ' + unitCode + ' 个 Python 单元格</span></div>'
      + '<h2>' + esc(lesson.title) + '</h2><p class="lesson-summary">' + esc(lesson.summary) + '</p></header>'
      + lessonVisualHtml(lesson.id)
      + '<div class="lesson-teaching-grid"><section class="lesson-teaching-panel lesson-teaching-focus"><h3>本单元要点</h3><p>' + esc(lesson.summary) + '</p></section>'
      + '<section class="lesson-teaching-panel lesson-task"><h3>课堂探索</h3><p>' + esc(lesson.task) + '</p></section></div>'
      + '<div class="lesson-links">' + links + '</div>'
      + '<details class="lesson-notebook-details"><summary>展开完整 Notebook 内容 · ' + unitCells.length + ' 个单元格（含讲解、代码和保存输出）</summary>'
      + '<div class="lesson-content"><div class="lesson-notebook-cells">' + body.join('') + '</div></div></details></article>';
  }

  function renderNotebookLessons(nb) {
    var root = $('#notebook-lessons'), status = $('#notebook-status');
    if (!root || !status) return;
    var cells = Array.isArray(nb.cells) ? nb.cells : [];
    var mdCount = cells.filter(function (c) { return c.cell_type === 'markdown'; }).length;
    var codeCells = cells.filter(function (c) { return c.cell_type === 'code'; });
    var executed = codeCells.filter(function (c) { return (c.outputs || []).length; }).length;
    var navHtml = LESSON_GROUPS.map(function (lesson, index) {
      var unitCells = cells.slice(lesson.start, lesson.end + 1);
      var markdownCount = unitCells.filter(function (c) { return c.cell_type === 'markdown'; }).length;
      var codeCount = unitCells.filter(function (c) { return c.cell_type === 'code'; }).length;
      return '<button type="button" class="lesson-nav-item' + (index === 0 ? ' active' : '') + '" role="tab"'
        + ' data-lesson-id="' + esc(lesson.id) + '" data-cell-count="' + unitCells.length + '"'
        + ' data-markdown-count="' + markdownCount + '" data-code-count="' + codeCount + '"'
        + ' aria-selected="' + (index === 0 ? 'true' : 'false') + '" aria-controls="notebookLessonPreview">'
        + '<span class="lesson-nav-number">' + String(index + 1).padStart(2, '0') + '</span>'
        + '<strong>' + esc(lesson.navTitle) + '</strong><small>' + esc(lesson.navHint) + '</small>'
        + '<span class="lesson-nav-count">' + unitCells.length + ' 个单元格</span></button>';
    }).join('');
    root.innerHTML = '<div id="notebookLessonLayout" class="notebook-lesson-layout">'
      + '<nav id="notebookLessonNav" class="notebook-lesson-nav" role="tablist" aria-label="Notebook 教学单元">' + navHtml + '</nav>'
      + '<section id="notebookLessonPreview" class="notebook-lesson-preview" role="tabpanel" aria-live="polite"></section></div>';
    var preview = $('#notebookLessonPreview', root);
    var nav = $$('#notebookLessonNav .lesson-nav-item', root);
    var toggle = $('#toggle-codes');
    function updateToggleLabel() {
      if (!toggle) return;
      var section = $('details.lesson-notebook-details', preview);
      var codeDetails = $$('details.code-cell', preview);
      var allOpen = !!(section && section.open && codeDetails.length && codeDetails.every(function (d) { return d.open; }));
      toggle.textContent = allOpen ? '折叠当前单元完整内容与代码' : '展开当前单元完整内容与代码';
      toggle.setAttribute('aria-expanded', String(allOpen));
    }
    function selectLesson(id) {
      var index = LESSON_GROUPS.findIndex(function (lesson) { return lesson.id === id; });
      if (index < 0) index = 0;
      var lesson = LESSON_GROUPS[index];
      preview.innerHTML = lessonHtml(lesson, index, cells);
      nav.forEach(function (button) {
        var active = button.dataset.lessonId === lesson.id;
        button.classList.toggle('active', active);
        button.setAttribute('aria-selected', String(active));
      });
      var section = $('details.lesson-notebook-details', preview);
      if (section) section.addEventListener('toggle', updateToggleLabel);
      $$('details.code-cell', preview).forEach(function (detail) {
        detail.addEventListener('toggle', updateToggleLabel);
      });
      updateToggleLabel();
    }
    nav.forEach(function (button) {
      button.addEventListener('click', function () { selectLesson(button.dataset.lessonId); });
    });
    if (toggle && !toggle.dataset.bound) {
      toggle.dataset.bound = 'true';
      toggle.addEventListener('click', function () {
        var section = $('details.lesson-notebook-details', preview);
        if (!section) return;
        var codeDetails = $$('details.code-cell', preview);
        var allOpen = section.open && codeDetails.length && codeDetails.every(function (d) { return d.open; });
        if (allOpen) {
          codeDetails.forEach(function (d) { d.open = false; });
          section.open = false;
        } else {
          section.open = true;
          codeDetails.forEach(function (d) { d.open = true; });
        }
        updateToggleLabel();
      });
    }
    selectLesson(LESSON_GROUPS[0].id);
    status.textContent = cells.length + ' 个单元格 · ' + LESSON_GROUPS.length + ' 个教学单元 · ' + mdCount
      + ' 个 Markdown · ' + codeCells.length + ' 个 Python · ' + executed + ' 个代码单元格含保存输出';
  }

  function loadNotebook() {
    var status = $('#notebook-status'), error = $('#notebook-error');
    if (status) status.textContent = '正在读取 V2.0 教学版 Notebook…';
    fetch(NOTEBOOK_URL, {cache:'no-store'}).then(function (r) {
      if (!r.ok) throw new Error('Notebook 请求失败：HTTP ' + r.status);
      return r.json();
    }).then(function (nb) {
      if (nb.nbformat !== 4 || !Array.isArray(nb.cells)) throw new Error('Notebook 格式校验失败');
      renderNotebookLessons(nb); if (error) error.innerHTML = '';
    }).catch(function (e) {
      if (status) status.textContent = 'Notebook 加载失败';
      if (error) error.innerHTML = '<div class="status-error">' + esc(e.message || e) + '。可直接下载标准 Notebook 后在本地或 Kaggle 环境运行。</div>';
    });
  }
  function setMode(name) {
    var selected = ['interactive','run'].indexOf(name) >= 0 ? name : 'interactive';
    $$('.mode-tab').forEach(function (b) {
      var on = b.dataset.mode === selected;
      b.classList.toggle('active', on); b.setAttribute('aria-selected', String(on));
    });
    $$('.mode').forEach(function (p) { p.classList.toggle('active', p.id === 'mode-' + selected); });
  }

  var LAB_PREVIEWS = {
    replay: {
      number:'01', title:'01 · MetaDrive 真实仿真回放',
      description:'选择碰撞、低风险成功或有风险但成功到达的真实案例，播放 3D 跟车视频，并逐帧查看同一 episode 的车辆动作、速度、路线进度和风险变化。',
      focus:'从 Seed 3000 的风险升级与碰撞过程开始，再切换 Seed 3105 和 3114，理解最终结果相同为“到达”时，驾驶过程也可能不同。',
      href:'labs/replay.html',
      visual:'<img src="assets/metadrive-replay/posters/seed-3000-poster.jpg" alt="MetaDrive Seed 3000 真实 3D 仿真画面"><figcaption>真实 MetaDrive 预录画面 · 10 FPS · 不是浏览器实时仿真</figcaption>'
    },
    state: {
      number:'02', title:'02 · 84×84×5 状态空间',
      description:'逐帧查看 PPO 实际接收的五通道状态张量，理解道路网络、自车历史位置，以及当前和前两帧交通流如何共同构成策略输入。',
      focus:'切换四组 episode 和任意 Step，分别放大单个通道或并排观察五个通道。这里展示的是仿真状态编码，不是 RGB 摄像头图像。',
      href:'labs/state.html',
      visual:'<div class="preview-state-grid"><div class="preview-state-cell">0 · Road</div><div class="preview-state-cell">1 · Ego</div><div class="preview-state-cell">2 · t</div><div class="preview-state-cell">3 · t−1</div><div class="preview-state-cell">4 · t−2</div></div><p class="preview-visual-caption">五通道结构示意 · 实验页读取真实 84×84×5 逐帧观测</p>'
    },
    action: {
      number:'03', title:'03 · 连续动作与车辆控制',
      description:'观察 PPO 在真实 MetaDrive episode 中输出的 Steering 与 Throttle/Brake 两维连续动作，以及车辆速度如何随 Step 变化。',
      focus:'选择案例并拖动 Step，读取该帧真实动作值；三条曲线来自同一份逐帧遥测，不是概念滑块或浏览器重新推理。',
      href:'labs/action.html',
      visual:'<svg class="preview-chart" viewBox="0 0 600 230" role="img" aria-label="连续动作曲线示意"><g stroke="#e5ebf0" stroke-width="1"><path d="M35 30H580M35 85H580M35 140H580M35 195H580"/></g><path d="M35 112 C80 40 120 165 170 90 S260 55 300 120 S390 185 430 85 S520 50 580 105" fill="none" stroke="#1767ac" stroke-width="3"/><path d="M35 155 C90 150 120 65 180 85 S280 175 330 145 S420 60 470 90 S540 165 580 145" fill="none" stroke="#0f8b73" stroke-width="3"/><text x="38" y="20" fill="#526a7d" font-size="12">Steering / Throttle · 概念预览</text><text x="580" y="220" text-anchor="end" fill="#617487" font-size="11">真实曲线在实验页按 episode 绘制</text></svg>'
    },
    risk: {
      number:'04', title:'04 · TTC、净间距与风险监测',
      description:'观察保险杠净间距、TTC、THW 和风险等级如何随时间变化，并将 WARNING、DANGER、CRITICAL 等事件定位到真实视频对应帧。',
      focus:'区分 TTC 与 THW：TTC 是纵向恒定相对速度假设下的接近时间估计，不是碰撞概率；无有效前向目标时不填造数值。',
      href:'labs/risk.html',
      visual:'<div class="preview-risk"><strong>风险等级时间轴 · 示意</strong><div class="preview-risk-track"><span></span><span></span><span></span><span></span></div><div class="preview-risk-labels"><span><i style="background:#83b89b"></i>SAFE</span><span><i style="background:#e6b64c"></i>WARNING</span><span><i style="background:#ed9855"></i>DANGER</span><span><i style="background:#d45a5a"></i>CRITICAL</span></div><p class="preview-visual-caption">示意图仅说明等级顺序 · 真实事件时间来自逐帧遥测</p></div>'
    },
    training: {
      number:'05', title:'05 · PPO 奖励与训练过程',
      description:'查看 V2.0 PPO 训练回报、训练 episode 结果、验证历史、五组独立 holdout、不同交通密度实验和 20 个扩展测试场景。',
      focus:'区分训练过程、holdout 与扩展测试。Seed 3105 和 3114 是扩展测试中的补充教学案例，不属于原始五组 holdout。',
      href:'labs/training.html',
      visual:'<img src="evaluation/E06_training_return_v20.png" alt="V2.0 PPO 训练回报曲线"><figcaption>V2.0 实际训练回报曲线 · 来源于已完成的训练记录</figcaption>'
    }
  };
  function selectLabPreview(name) {
    var item = LAB_PREVIEWS[name] || LAB_PREVIEWS.replay;
    var fields = {
      experimentPreviewNumber:item.number,
      experimentPreviewTitle:item.title,
      experimentPreviewDescription:item.description,
      experimentPreviewFocus:item.focus
    };
    Object.keys(fields).forEach(function(id) {
      var node = document.getElementById(id);
      if (node) node.textContent = fields[id];
    });
    var open = $('#experimentPreviewOpen');
    if (open) open.href = item.href;
    var visual = $('#experimentPreviewVisual');
    if (visual) visual.innerHTML = item.visual;
    $$('.experiment-nav-item').forEach(function(button) {
      var active = button.dataset.experiment === name;
      button.classList.toggle('active', active);
      button.setAttribute('aria-selected', String(active));
    });
  }
  function initLabDirectory() {
    var buttons = $$('.experiment-nav-item');
    if (!buttons.length) return;
    buttons.forEach(function(button) {
      button.addEventListener('click', function() {
        selectLabPreview(button.dataset.experiment);
      });
    });
    var q = new URLSearchParams(location.search);
    if (q.has('lab')) selectLabPreview(q.get('lab'));
    else selectLabPreview('replay');
  }

  function init() {
    $$('.mode-tab').forEach(function (b) { b.addEventListener('click', function () { setMode(b.dataset.mode); }); });
    var q = new URLSearchParams(location.search);
    if (q.has('mode')) setMode(q.get('mode'));
    initLabDirectory();
    // Notebook is downloadable; the online Notebook reader is no longer initialized.
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init, {once:true}); else init();
})();
// E06 V2.0.3: trigger isolated DEV preview verification for the E05-style layout update.
