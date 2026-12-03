(function () {
  'use strict';
  var NOTEBOOK_URL = 'downloads/E06_MetaDrive_Notebook_V1.2.ipynb';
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
        if (!allow.has(child.tagName)) { child.replaceWith.apply(child, Array.from(child.childNodes)); return; }
        Array.from(child.attributes).forEach(function (a) { child.removeAttribute(a.name); }); walk(child);
      });
    }
    walk(doc.body); return doc.body.innerHTML;
  }
  function renderOutput(o) {
    if (!o) return '';
    if (o.output_type === 'stream') { var stream = stripAnsi(o.text); return stream.trim() ? '<div class="output"><pre>' + esc(stream) + '</pre></div>' : ''; }
    if (o.output_type === 'error') { var trace = Array.isArray(o.traceback) ? o.traceback.map(stripAnsi).join('\n') : (o.ename || 'Error') + ': ' + (o.evalue || ''); return '<div class="output"><pre class="status-error">' + esc(trace) + '</pre></div>'; }
    var d = o.data || {}, key, mime;
    if (d['image/png']) { key = 'image/png'; mime = 'image/png'; }
    else if (d['image/jpeg']) { key = 'image/jpeg'; mime = 'image/jpeg'; }
    else if (d['image/gif']) { key = 'image/gif'; mime = 'image/gif'; }
    if (key) return '<div class="output"><img loading="lazy" decoding="async" alt="Notebook 真实运行图像输出" src="data:' + mime + ';base64,' + text(d[key]).replace(/\s/g, '') + '"></div>';
    if (d['text/html']) return '<div class="output notebook-html-output">' + safeNotebookHtml(d['text/html']) + '</div>';
    if (d['text/markdown']) return '<div class="output"><div class="nb-md">' + markdown(d['text/markdown'], 'output').html + '</div></div>';
    if (d['text/latex']) return '<div class="output"><div class="math">' + esc(d['text/latex']) + '</div></div>';
    if (d['text/plain']) return '<div class="output"><pre>' + esc(text(d['text/plain'])) + '</pre></div>';
    return '';
  }
  function renderNotebook(nb) {
    var root = $('#notebook-cells'), toc = $('#notebook-toc'), status = $('#notebook-status');
    if (!root || !toc || !status) return;
    var cells = Array.isArray(nb.cells) ? nb.cells : [], mdCount = cells.filter(function (c) { return c.cell_type === 'markdown'; }).length;
    var codeCells = cells.filter(function (c) { return c.cell_type === 'code'; }), executed = codeCells.filter(function (c) { return (c.outputs || []).length; }).length;
    var images = codeCells.reduce(function (sum, c) { return sum + (c.outputs || []).filter(function (o) { var d = o.data || {}; return !!(d['image/png'] || d['image/jpeg'] || d['image/gif']); }).length; }, 0);
    var html = [], heads = [], ci = 0;
    cells.forEach(function (c, index) {
      var src = text(c.source);
      if (c.cell_type === 'markdown') {
        var result = markdown(src, index); result.headings.forEach(function (h) { if (h.level <= 3) heads.push(h); });
        html.push('<article class="nb-cell nb-markdown-cell" data-cell="' + index + '"><div class="nb-md">' + result.html + '</div></article>');
      } else if (c.cell_type === 'code') {
        ci++; var outs = (c.outputs || []).map(renderOutput).filter(Boolean).join('');
        var run = c.execution_count == null ? '未执行' : '执行序号 ' + c.execution_count;
        html.push('<article class="nb-cell nb-code-cell" data-cell="' + index + '"><details class="code-cell"><summary>Python · Cell ' + String(ci).padStart(2, '0') + ' · ' + run + ' · 展开查看源码</summary><pre><code>' + esc(src) + '</code></pre></details>' + (outs || '<div class="output"><p class="sub">此单元格用于定义函数或配置，没有独立展示输出。</p></div>') + '</article>');
      }
    });
    root.innerHTML = html.join('\n');
    toc.innerHTML = '<h3>NOTEBOOK 章节</h3>' + (heads.length ? heads.map(function (h) { return '<a class="toc-level-' + h.level + '" href="#' + h.id + '">' + esc(h.label) + '</a>'; }).join('') : '<p class="sub">当前 Notebook 没有可用的章节标题。</p>');
    status.textContent = cells.length + ' 个单元格 · ' + mdCount + ' 个 Markdown · ' + codeCells.length + ' 个 Python · ' + executed + ' 个代码单元格含输出 · ' + images + ' 组图像';
    var toggle = $('#toggle-codes');
    if (toggle) {
      var details = function () { return $$('details.code-cell', root); };
      var label = function () { var all = details().length && details().every(function (d) { return d.open; }); toggle.textContent = all ? '折叠全部 Python 代码' : '展开全部 Python 代码'; toggle.setAttribute('aria-expanded', String(!!all)); };
      toggle.addEventListener('click', function () { var all = details().length && details().every(function (d) { return d.open; }); details().forEach(function (d) { d.open = !all; }); label(); });
      details().forEach(function (d) { d.addEventListener('toggle', label); }); label();
    }
  }
  function loadNotebook() {
    var status = $('#notebook-status'), error = $('#notebook-error');
    if (status) status.textContent = '正在读取已运行的 V1.2 Notebook…';
    fetch(NOTEBOOK_URL, {cache:'no-store'}).then(function (r) { if (!r.ok) throw new Error('Notebook 请求失败：HTTP ' + r.status); return r.json(); }).then(function (nb) {
      if (nb.nbformat !== 4 || !Array.isArray(nb.cells)) throw new Error('Notebook 格式校验失败');
      renderNotebook(nb); if (error) error.innerHTML = '';
    }).catch(function (e) { if (status) status.textContent = 'Notebook 加载失败'; if (error) error.innerHTML = '<div class="status-error">' + esc(e.message || e) + '。可直接下载标准 Notebook 后在本地或 Kaggle 环境运行。</div>'; });
  }

  var CHANNELS = [
    {title:'道路网络',name:'CHANNEL 0 · road_network',description:'把道路网络和车道结构绘制成灰度图，提供道路走向、边界和可行驶区域的空间信息。',use:'识别道路延伸方向、车道布局以及自车所在道路区域。',limit:'不能单独告诉智能体其他车辆在哪里，也不能直接提供车辆间距或 TTC。'},
    {title:'自车历史位置',name:'CHANNEL 1 · past_pos',description:'记录自车此前经过的位置点，形成一条短时历史轨迹。',use:'辅助理解车辆刚才沿什么方向行驶、是否发生偏移。',limit:'不是车辆速度数值，也不是未来轨迹预测；历史轨迹不等于下一步动作。'},
    {title:'当前交通流',name:'CHANNEL 2 · traffic_flow(t)',description:'显示当前时刻自车周围其他交通参与者在鸟瞰图中的位置。',use:'观察邻近车辆相对自车的位置分布。',limit:'单帧位置本身不能完整表达车辆运动方向和接近速度。'},
    {title:'前一时刻交通流',name:'CHANNEL 3 · traffic_flow(t−1)',description:'保留前一个仿真时刻的交通流画面，与当前帧进行对照。',use:'比较车辆位置变化，辅助理解邻车是否正在接近或远离。',limit:'这是离散历史帧，不是精确的速度向量或 TTC 数值。'},
    {title:'前两时刻交通流',name:'CHANNEL 4 · traffic_flow(t−2)',description:'保留更早一个时刻的交通流画面，让策略网络看到更长一点的时间变化。',use:'结合当前帧和前一帧，观察邻车运动趋势。',limit:'三帧图像不等于完整轨迹预测；TTC 仍由 Notebook 的仿真真值安全监测模块另行估计。'}
  ];
  function channelSvg(i) {
    var road = '<rect x="92" y="8" width="120" height="188" rx="3" fill="#555f69"/><path d="M152 8V196" stroke="#e8edf2" stroke-width="3" stroke-dasharray="13 11"/><path d="M98 8V196M206 8V196" stroke="#aeb8c2" stroke-width="2"/>', trail = '<path d="M152 176 L152 156 L152 137 L152 118 L152 99" stroke="#f5f7fa" stroke-width="3" stroke-dasharray="2 7" stroke-linecap="round" fill="none"/><rect x="143" y="164" width="18" height="28" rx="4" fill="#55b7ed" stroke="#e8f6ff" stroke-width="2"/>',
      car = function (x,y,c) { return '<rect x="' + x + '" y="' + y + '" width="18" height="30" rx="4" fill="' + (c || '#dce5ed') + '" stroke="#1b2732" stroke-width="2"/><rect x="' + (x+4) + '" y="' + (y+5) + '" width="10" height="7" rx="2" fill="#7799b0"/>'; },
      traffic = i >= 2 ? car(i===2?126:i===3?118:110,i===2?66:i===3?58:50) + car(i===2?174:i===3?181:188,i===2?112:i===3?120:128,'#b9c9d6') : '',
      overlay = i === 0 ? '' : i === 1 ? trail : traffic, labels = ['ROAD NETWORK','EGO HISTORY','TRAFFIC · t','TRAFFIC · t−1','TRAFFIC · t−2'];
    return '<svg viewBox="0 0 304 204" role="img" aria-label="' + labels[i] + ' 概念示意图"><rect width="304" height="204" rx="8" fill="#101820"/>' + road + overlay + '<text x="12" y="18" fill="#dbe5ed" font-size="9" letter-spacing="1">' + labels[i] + '</text></svg>';
  }
  function selectChannel(i) {
    var d = CHANNELS[i]; if (!d) return;
    var graphic = $('#channel-graphic'); if (graphic) graphic.innerHTML = channelSvg(i);
    var map = {'channel-index':d.name,'channel-title':d.title,'channel-description':d.description,'channel-use':d.use,'channel-limit':d.limit};
    Object.keys(map).forEach(function (id) { var n = document.getElementById(id); if (n) n.textContent = map[id]; });
    $$('.channel-button').forEach(function (b) { var active = Number(b.dataset.channel) === i; b.classList.toggle('active', active); b.setAttribute('aria-pressed', String(active)); });
  }
  function updateAction() {
    var steering = Number($('#steering') ? $('#steering').value : 0), throttle = Number($('#throttle') ? $('#throttle').value : 0.35);
    if ($('#steering-value')) $('#steering-value').textContent = steering.toFixed(2);
    if ($('#throttle-value')) $('#throttle-value').textContent = throttle.toFixed(2);
    var sl = steering < -0.05 ? '左转' : steering > 0.05 ? '右转' : '回正', tl = throttle > 0.05 ? '加速' : throttle < -0.05 ? '制动' : '松开 / 保持';
    if ($('#steering-label')) $('#steering-label').textContent = sl; if ($('#throttle-label')) $('#throttle-label').textContent = tl;
    var bend = steering * 90, path = $('#action-path'), car = $('#action-car');
    if (path) path.setAttribute('d', 'M250 145 C' + (250+bend*0.06) + ' 112 ' + (250+bend*0.55) + ' 64 ' + (250+bend) + ' 30');
    if (car) car.setAttribute('transform', 'translate(250 125) rotate(' + (steering*24) + ')');
    if ($('#action-explanation')) $('#action-explanation').textContent = '动作向量 a = [' + steering.toFixed(2) + ', ' + throttle.toFixed(2) + ']：方向' + sl + '，纵向' + tl + '。';
  }
  function updateReward() {
    var base = Number($('#base-reward') ? $('#base-reward').value : 0.6), risk = Number($('#risk-score') ? $('#risk-score').value : 0.5), penalty = 0.8 * Math.max(0, Math.min(1, risk)), shaped = base - penalty;
    var vals = {'base-reward-value':base.toFixed(2),'risk-score-value':risk.toFixed(2),'base-result':base.toFixed(2),'penalty-result':penalty.toFixed(2),'shaped-result':shaped.toFixed(2)};
    Object.keys(vals).forEach(function (id) { var n = document.getElementById(id); if (n) n.textContent = vals[id]; });
  }
  function mode(name) {
    var selected = ['study','interactive','run'].indexOf(name) >= 0 ? name : 'study';
    $$('.mode-tab').forEach(function (b) { var on = b.dataset.mode === selected; b.classList.toggle('active', on); b.setAttribute('aria-selected', String(on)); });
    $$('.mode').forEach(function (p) { p.classList.toggle('active', p.id === 'mode-' + selected); });
  }
  function lab(name) {
    var selected = ['state','action','reward'].indexOf(name) >= 0 ? name : 'state';
    $$('.lab-tab').forEach(function (b) { var on = b.dataset.lab === selected; b.classList.toggle('active', on); b.setAttribute('aria-selected', String(on)); });
    $$('.lab-panel').forEach(function (p) { p.classList.toggle('active', p.id === 'lab-' + selected); });
  }
  function init() {
    $$('.mode-tab').forEach(function (b) { b.addEventListener('click', function () { mode(b.dataset.mode); }); });
    $$('.lab-tab').forEach(function (b) { b.addEventListener('click', function () { lab(b.dataset.lab); }); });
    $$('.channel-button').forEach(function (b) { b.addEventListener('click', function () { selectChannel(Number(b.dataset.channel)); }); });
    ['steering','throttle'].forEach(function (id) { var n = document.getElementById(id); if (n) n.addEventListener('input', updateAction); });
    ['base-reward','risk-score'].forEach(function (id) { var n = document.getElementById(id); if (n) n.addEventListener('input', updateReward); });
    var q = new URLSearchParams(location.search); if (q.has('mode')) mode(q.get('mode')); if (q.has('lab')) lab(q.get('lab'));
    selectChannel(0); updateAction(); updateReward(); loadNotebook();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init, {once:true}); else init();
})();