(function () {
  'use strict';
  var $ = function (s, root) { return (root || document).querySelector(s); };
  var $$ = function (s, root) { return Array.from((root || document).querySelectorAll(s)); };
  var ROOT = '../assets/metadrive-replay/';
  var EVAL = '../evaluation/';
  var manifestPromise = null;
  var episodeCache = new Map();

  function esc(v) { return String(v == null ? '' : v).replace(/[&<>"']/g, function (c) { return ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]); }); }
  function finite(v) { return v !== null && v !== undefined && Number.isFinite(Number(v)); }
  function num(v, digits) { return finite(v) ? Number(v).toFixed(digits == null ? 2 : digits) : '—'; }
  function pct(v, digits) { return finite(v) ? (Number(v) * 100).toFixed(digits == null ? 1 : digits) + '%' : '—'; }
  function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }
  function outcomeLabel(v) { return v === 'arrived' ? '成功到达' : v === 'collision' ? '车辆碰撞' : v || '未知'; }
  function riskLabel(v) {
    var map = {NO_TARGET:'无前向目标',SAFE:'安全',WARNING:'预警',DANGER:'危险',CRITICAL:'严重危险'};
    return map[v] || v || '—';
  }
  function riskClass(v) {
    if (v === 'WARNING' || v === 'DANGER' || v === 'CRITICAL' || v === 'SAFE') return v;
    return '';
  }
  function showError(el, message) { if (el) el.textContent = message; }
  async function loadManifest() {
    if (!manifestPromise) {
      manifestPromise = fetch(ROOT + 'manifest.json', {cache:'no-store'}).then(function (r) {
        if (!r.ok) throw new Error('Manifest 请求失败：HTTP ' + r.status);
        return r.json();
      });
    }
    return manifestPromise;
  }
  async function decompressResponse(response) {
    if (!response.ok) throw new Error('资源请求失败：HTTP ' + response.status);
    var buf = await response.arrayBuffer();
    if (typeof DecompressionStream === 'undefined') throw new Error('当前浏览器不支持 gzip 解压，请使用新版 Chrome / Edge。');
    var stream = new Blob([buf]).stream().pipeThrough(new DecompressionStream('gzip'));
    return await new Response(stream).arrayBuffer();
  }
  async function loadGzipJson(path) {
    var response = await fetch(ROOT + path, {cache:'no-store'});
    var bytes = await decompressResponse(response);
    return JSON.parse(new TextDecoder('utf-8').decode(bytes));
  }
  async function loadGzipBytes(path) {
    var response = await fetch(ROOT + path, {cache:'no-store'});
    return new Uint8Array(await decompressResponse(response));
  }
  async function loadEpisode(ep, withState) {
    var key = ep.id + (withState ? ':state' : ':telemetry');
    if (episodeCache.has(key)) return episodeCache.get(key);
    var p = Promise.all([
      loadGzipJson(ep.telemetry),
      withState ? loadGzipBytes(ep.state_observations_binary) : Promise.resolve(null)
    ]).then(function (v) {
      var telemetry = v[0], state = v[1];
      if (!Array.isArray(telemetry.frames) || telemetry.frames.length !== ep.frames) throw new Error('Telemetry 帧数与 Manifest 不一致：' + ep.id);
      if (state && state.length !== ep.frames * 84 * 84 * 5) throw new Error('五通道状态张量长度不匹配：' + ep.id);
      return {telemetry:telemetry,state:state};
    });
    episodeCache.set(key,p);
    try { return await p; } catch (e) { episodeCache.delete(key); throw e; }
  }
  function fillEpisodeSelect(select, episodes) {
    select.innerHTML = episodes.map(function (ep) {
      var label = 'Seed ' + ep.seed + ' · ' + outcomeLabel(ep.outcome);
      if (ep.teaching_role === 'safe_arrival_case') label += ' · 低风险成功';
      if (ep.teaching_role === 'risky_arrival_case') label += ' · 有风险的成功';
      if (ep.outcome === 'collision') label += ' · 碰撞案例';
      return '<option value="' + ep.seed + '">' + esc(label) + '</option>';
    }).join('');
  }
  function getEpisode(episodes, seed) {
    return episodes.find(function (ep) { return Number(ep.seed) === Number(seed); }) || episodes[0];
  }
  function getFrame(data, index) {
    if (!data || !data.frames || !data.frames.length) return null;
    return data.frames[clamp(Math.floor(index),0,data.frames.length-1)];
  }
  function gapLabel(v) { return finite(v) ? num(v,2) + ' m' : '无有效前向目标'; }
  function ttcLabel(v) { return finite(v) ? num(v,2) + ' s' : '无有效 TTC'; }

  function initReplay() {
    var video=$('#replay-video'), select=$('#episode-select'), slider=$('#replay-step');
    var status=$('#replay-load-status'), eventsRoot=$('#replay-events');
    if (!video || !select) return;
    loadManifest().then(function (manifest) {
      var episodes=manifest.episodes || [];
      fillEpisodeSelect(select,episodes);
      var q=new URLSearchParams(location.search);
      var selected=getEpisode(episodes,q.get('seed') || 3000);
      select.value=String(selected.seed);
      var telemetry=null, active=selected, pendingFrame=q.has('frame')?Number(q.get('frame')):null, requestId=0;
      function updateFrame() {
        if (!telemetry || !active) return;
        var frameIndex=clamp(Math.floor((video.currentTime || 0)*Number(active.fps || 10)),0,active.frames-1);
        var f=getFrame(telemetry,frameIndex);
        slider.value=String(frameIndex);
        $('#replay-step-label').textContent='Step ' + f.step + ' · Frame ' + frameIndex + ' / ' + (active.frames-1);
        $('#replay-speed').textContent=num(f.speed_mps,2);
        $('#replay-steering').textContent=num(f.steering,3);
        $('#replay-throttle').textContent=num(f.throttle_brake,3);
        $('#replay-route').textContent=pct(f.route_completion);
        $('#replay-gap').textContent=gapLabel(f.net_gap_m);
        $('#replay-ttc').textContent=ttcLabel(f.ttc_s);
        $('#replay-thw').textContent=finite(f.thw_s)?num(f.thw_s,2)+' s':'—';
        $('#replay-risk').innerHTML='<span class="risk-pill '+riskClass(f.risk_level)+'">'+esc(riskLabel(f.risk_level))+'</span>';
        $('#replay-context').textContent='Step '+f.step+' · 前向目标 '+(f.risk_target_count || 0)+' 个 · 风险分数 '+num(f.risk_score,2)+' · 净间距与 TTC 仅在有有效前向目标时显示。';
      }
      function renderEvents() {
        eventsRoot.innerHTML=(active.events || []).map(function (ev) {
          var cls=String(ev.type || '').toUpperCase();
          if (ev.type === 'collision') cls='collision';
          return '<button class="event-button '+esc(cls)+'" data-frame="'+Number(ev.frame_index)+'">Step '+Number(ev.step)+' · '+esc(ev.label || ev.type)+' · '+num(ev.time_s,1)+'s</button>';
        }).join('') || '<span class="sub">该 episode 没有记录到离散风险事件。</span>';
        $$('.event-button',eventsRoot).forEach(function (button) {
          button.addEventListener('click',function () {
            var frame=Number(button.dataset.frame);
            video.currentTime=(frame+0.001)/Number(active.fps || 10);
          });
        });
      }
      async function chooseEpisode(seed) {
        var requested=getEpisode(episodes,seed), request=++requestId;
        showError(status,'正在加载 Seed '+requested.seed+' 的视频与遥测…');
        try {
          var loaded=await loadEpisode(requested,false);
          if(request!==requestId)return;
          active=requested;
          telemetry=loaded.telemetry;
          var view=active.views.chase;
          video.pause();
          video.src=ROOT+view.video;
          video.poster=ROOT+view.poster;
          video.playbackRate=Number($('#speed-select').value || 1);
          slider.min='0'; slider.max=String(active.frames-1); slider.value='0';
          renderEvents();
          showError(status,'已加载 Seed '+active.seed+' · '+active.frames+' 帧 · '+active.fps+' FPS · '+outcomeLabel(active.outcome));
          video.onloadedmetadata=function () {
            if(request!==requestId)return;
            var target=pendingFrame != null ? pendingFrame : 0;
            pendingFrame=null;
            video.currentTime=(clamp(target,0,active.frames-1)+0.001)/Number(active.fps || 10);
            updateFrame();
          };
          video.load();
          updateFrame();
        } catch (e) { if(request===requestId)showError(status,'加载失败：'+(e.message || e)); }
      }
      select.addEventListener('change',function(){pendingFrame=null;chooseEpisode(select.value);});
      video.addEventListener('timeupdate',updateFrame);
      video.addEventListener('seeked',updateFrame);
      slider.addEventListener('input',function(){video.currentTime=(Number(slider.value)+0.001)/Number(active.fps || 10);});
      $('#speed-select').addEventListener('change',function(){video.playbackRate=Number($('#speed-select').value);});
      $('#replay-play').addEventListener('click',function(){if(video.paused)video.play().catch(function(){});else video.pause();});
      chooseEpisode(selected.seed);
    }).catch(function(e){showError(status,'Manifest 加载失败：'+(e.message||e));});
  }

  var CHANNEL_INFO=[
    {title:'道路网络',name:'0 · road_network',desc:'道路与车道结构的空间编码，帮助策略网络识别可行驶区域、道路边界和道路走向。'},
    {title:'自车历史位置',name:'1 · past_pos',desc:'记录自车最近经过的位置，提供短时历史轨迹信息。'},
    {title:'当前交通流',name:'2 · traffic_t',desc:'当前时刻周围交通参与者的空间分布。'},
    {title:'前一帧交通流',name:'3 · traffic_t-1',desc:'前一个仿真时刻的交通流位置，用于与当前帧形成时间对照。'},
    {title:'前两帧交通流',name:'4 · traffic_t-2',desc:'更早一个时刻的交通流位置，帮助网络感知短时运动变化。'}
  ];
  function paintChannel(canvas,bytes,frameIndex,channel) {
    var ctx=canvas.getContext('2d'), image=ctx.createImageData(84,84);
    var base=frameIndex*84*84*5;
    for(var y=0;y<84;y++) for(var x=0;x<84;x++) {
      var value=bytes[base+(y*84+x)*5+channel], p=(y*84+x)*4;
      image.data[p]=value;image.data[p+1]=value;image.data[p+2]=value;image.data[p+3]=255;
    }
    ctx.putImageData(image,0,0);
  }
  function initState() {
    var select=$('#state-episode'), slider=$('#state-step'), status=$('#state-load-status'), grid=$('#state-channel-grid');
    if(!select||!grid)return;
    loadManifest().then(function(manifest){
      var episodes=manifest.episodes||[];fillEpisodeSelect(select,episodes);
      var active=getEpisode(episodes,select.value || 3000),telemetry=null,bytes=null,selectedChannel=0,requestId=0; select.value=String(active.seed);
      var tiles=$$('.state-tile',grid),large=$('#state-large-canvas');
      function update() {
        if(!bytes||!telemetry)return;
        var index=Number(slider.value), f=getFrame(telemetry,index);
        tiles.forEach(function(tile,i){paintChannel($('canvas',tile),bytes,index,i);tile.classList.toggle('active',i===selectedChannel);tile.setAttribute('aria-pressed',String(i===selectedChannel));});
        paintChannel(large,bytes,index,selectedChannel);
        $('#state-frame-label').textContent='Frame '+index+' · Step '+f.step;
        $('#state-channel-name').textContent=CHANNEL_INFO[selectedChannel].name;
        $('#state-channel-title').textContent=CHANNEL_INFO[selectedChannel].title;
        $('#state-channel-description').textContent=CHANNEL_INFO[selectedChannel].desc;
        $('#state-speed').textContent=num(f.speed_mps,2);
        $('#state-gap').textContent=finite(f.net_gap_m)?num(f.net_gap_m,2):'—';
        $('#state-risk').textContent=riskLabel(f.risk_level);
        $('#state-route').textContent=pct(f.route_completion);
      }
      async function choose(seed){
        var requested=getEpisode(episodes,seed),request=++requestId;
        showError(status,'正在读取 Seed '+requested.seed+' 的状态张量…');
        try{
          var loaded=await loadEpisode(requested,true);
          if(request!==requestId)return;
          active=requested;telemetry=loaded.telemetry;bytes=loaded.state;
          slider.min='0';slider.max=String(active.frames-1);slider.value='0';
          selectedChannel=0;
          showError(status,'已加载 Seed '+active.seed+' · '+active.frames+' 帧 · 84×84×5 · uint8');
          update();
        }catch(e){if(request===requestId)showError(status,'加载失败：'+(e.message||e));}
      }
      tiles.forEach(function(tile,i){tile.addEventListener('click',function(){selectedChannel=i;update();});});
      select.addEventListener('change',function(){choose(select.value);});
      slider.addEventListener('input',update);
      choose(active.seed);
    }).catch(function(e){showError(status,'Manifest 加载失败：'+(e.message||e));});
  }

  function chartPath(values, x, y, w, h, min, max) {
    var path='', drawing=false, n=values.length;
    values.forEach(function(v,i){
      if(!finite(v)){drawing=false;return;}
      var px=x+(n<=1?0:i/(n-1))*w;
      var py=y+h-((Number(v)-min)/(max-min || 1))*h;
      path+=(drawing?' L':' M')+px.toFixed(2)+' '+py.toFixed(2);
      drawing=true;
    });
    return path.trim();
  }
  function renderLineChart(svg,values,color,currentIndex,rangeMin,rangeMax) {
    if(!svg)return;
    var W=800,H=190,L=48,R=18,T=16,B=28,PW=W-L-R,PH=H-T-B;
    var finiteValues=values.filter(finite).map(Number);
    var min=rangeMin!=null?rangeMin:(finiteValues.length?Math.min.apply(null,finiteValues):0);
    var max=rangeMax!=null?rangeMax:(finiteValues.length?Math.max.apply(null,finiteValues):1);
    if(max-min<1e-6){max+=1;min-=1;}
    var grid='',labels='';
    for(var i=0;i<=4;i++){
      var yy=T+PH*i/4, val=max-(max-min)*i/4;
      grid+='<line x1="'+L+'" y1="'+yy+'" x2="'+(W-R)+'" y2="'+yy+'" stroke="#e8edf1" stroke-width="1"/>';
      labels+='<text x="'+(L-8)+'" y="'+(yy+4)+'" text-anchor="end" font-size="10" fill="#718396">'+val.toFixed(1)+'</text>';
    }
    var path=chartPath(values,L,T,PW,PH,min,max);
    var cursorX=L+(values.length<=1?0:clamp(currentIndex,0,values.length-1)/(values.length-1))*PW;
    svg.innerHTML=grid+labels+
      '<path d="'+path+'" fill="none" stroke="'+color+'" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/>'+
      '<line x1="'+cursorX+'" y1="'+T+'" x2="'+cursorX+'" y2="'+(T+PH)+'" stroke="#d97706" stroke-width="1.6" stroke-dasharray="4 4"/>'+
      '<text x="'+L+'" y="'+(H-6)+'" font-size="10" fill="#718396">Step 1</text>'+
      '<text x="'+(W-R)+'" y="'+(H-6)+'" text-anchor="end" font-size="10" fill="#718396">Step '+values.length+'</text>';
  }
  function initAction() {
    var select=$('#action-episode'),slider=$('#action-step'),status=$('#action-load-status');
    if(!select)return;
    loadManifest().then(function(manifest){
      var episodes=manifest.episodes||[];fillEpisodeSelect(select,episodes);
      var active=getEpisode(episodes,select.value || 3000),telemetry=null,requestId=0; select.value=String(active.seed);
      function update(){
        if(!telemetry)return;
        var idx=Number(slider.value),f=getFrame(telemetry,idx),frames=telemetry.frames;
        $('#action-frame-label').textContent='Step '+f.step+' · Frame '+idx;
        $('#action-steering').textContent=num(f.steering,3);
        $('#action-throttle').textContent=num(f.throttle_brake,3);
        $('#action-speed').textContent=num(f.speed_mps,2);
        $('#action-outcome').textContent=outcomeLabel(active.outcome);
        renderLineChart($('#steering-chart'),frames.map(x=>x.steering),'#1767ac',idx,-1,1);
        renderLineChart($('#throttle-chart'),frames.map(x=>x.throttle_brake),'#0f8b73',idx,-1,1);
        renderLineChart($('#speed-chart'),frames.map(x=>x.speed_mps),'#6941c6',idx,0,null);
        $('#action-open-replay').href='replay.html?seed='+active.seed+'&frame='+idx;
      }
      async function choose(seed){
        var requested=getEpisode(episodes,seed),request=++requestId;
        showError(status,'正在加载 Seed '+requested.seed+'…');
        try{
          var loaded=await loadEpisode(requested,false);
          if(request!==requestId)return;
          active=requested;telemetry=loaded.telemetry;
          slider.min='0';slider.max=String(active.frames-1);slider.value='0';
          showError(status,'已加载 Seed '+active.seed+' · '+active.frames+' 帧');
          update();
        }catch(e){if(request===requestId)showError(status,'加载失败：'+(e.message||e));}
      }
      slider.addEventListener('input',update);select.addEventListener('change',function(){choose(select.value);});
      choose(active.seed);
    }).catch(function(e){showError(status,'Manifest 加载失败：'+(e.message||e));});
  }

  function riskColor(level){
    if(level==='WARNING')return '#e6b64c';
    if(level==='DANGER')return '#ed9855';
    if(level==='CRITICAL')return '#d45a5a';
    if(level==='SAFE')return '#83b89b';
    return '#cbd5df';
  }
  function initRisk(){
    var select=$('#risk-episode'),status=$('#risk-load-status'),eventsRoot=$('#risk-events');
    if(!select)return;
    loadManifest().then(function(manifest){
      var episodes=manifest.episodes||[];fillEpisodeSelect(select,episodes);
      var active=getEpisode(episodes,select.value || 3000),telemetry=null,requestId=0; select.value=String(active.seed);
      function update(){
        if(!telemetry)return;
        var frames=telemetry.frames;
        var gaps=frames.map(f=>f.net_gap_m),ttcs=frames.map(f=>f.ttc_s),thws=frames.map(f=>f.thw_s);
        renderLineChart($('#gap-chart'),gaps,'#1767ac',frames.length-1,0,null);
        renderLineChart($('#ttc-chart'),ttcs,'#b42318',frames.length-1,0,null);
        renderLineChart($('#thw-chart'),thws,'#0f8b73',frames.length-1,0,null);
        var m=active.metrics||{};
        $('#risk-min-gap').textContent=finite(m.min_gap_m)?num(m.min_gap_m,2)+' m':'—';
        $('#risk-min-ttc').textContent=finite(m.min_ttc_s)?num(m.min_ttc_s,2)+' s':'—';
        $('#risk-exposure').textContent=pct(m.risk_exposure_ratio);
        $('#risk-warning-steps').textContent=String(m.warning_steps == null ? '—' : m.warning_steps);
        var strip=$('#risk-strip');
        var runs=[];
        frames.forEach(function(f){
          var level=f.risk_level||'NO_TARGET',last=runs[runs.length-1];
          if(last&&last.level===level)last.count++;
          else runs.push({level:level,count:1});
        });
        strip.innerHTML=runs.map(function(r){return '<span title="'+esc(r.level)+' · '+r.count+' steps" style="width:'+(r.count/frames.length*100)+'%;background:'+riskColor(r.level)+'"></span>';}).join('');
        eventsRoot.innerHTML=(active.events||[]).map(function(ev){
          return '<button class="event-button '+esc(String(ev.type||'').toUpperCase())+'" data-frame="'+ev.frame_index+'">Step '+ev.step+' · '+esc(ev.label||ev.type)+' · '+num(ev.time_s,1)+'s</button>';
        }).join('')||'<span class="sub">没有记录到离散事件。</span>';
        $$('.event-button',eventsRoot).forEach(function(btn){
          btn.addEventListener('click',function(){location.href='replay.html?seed='+active.seed+'&frame='+Number(btn.dataset.frame);});
        });
      }
      async function choose(seed){
        var requested=getEpisode(episodes,seed),request=++requestId;
        showError(status,'正在加载 Seed '+requested.seed+'…');
        try{
          var loaded=await loadEpisode(requested,false);
          if(request!==requestId)return;
          active=requested;telemetry=loaded.telemetry;
          showError(status,'已加载 Seed '+active.seed+' · '+active.frames+' 帧');update();
        }catch(e){if(request===requestId)showError(status,'加载失败：'+(e.message||e));}
      }
      select.addEventListener('change',function(){choose(select.value);});choose(active.seed);
    }).catch(function(e){showError(status,'Manifest 加载失败：'+(e.message||e));});
  }

  function kpi(label,value){return '<div class="kpi"><strong>'+esc(value)+'</strong><span>'+esc(label)+'</span></div>';}
  function boolLabel(v){return v===true||String(v).toLowerCase()==='true'?'是':'否';}
  function initTraining(){
    var root=$('#training-kpis');if(!root)return;
    fetch(EVAL+'teaching_summary.json',{cache:'no-store'}).then(function(r){if(!r.ok)throw new Error('教学摘要加载失败：HTTP '+r.status);return r.json();}).then(function(s){
      var t=s.training||{},h=s.holdout_summary||{},x=s.extended_test_summary||{};
      root.innerHTML=[
        kpi('PPO updates',num(t.requested_updates,0)),
        kpi('训练环境步数',Number(t.actual_model_timesteps||0).toLocaleString('en-US')),
        kpi('训练耗时',num(Number(t.training_wall_time_seconds||0)/60,1)+' 分钟'),
        kpi('训练场景数',num(t.training_num_scenarios,0)),
        kpi('奖励配置',t.reward_profile||'—'),
        kpi('学习率',t.learning_rate||'—'),
        kpi('Batch size',num(t.batch_size,0)),
        kpi('每次 update 优化轮数',num(t.n_epochs,0))
      ].join('');
      $('#holdout-summary').innerHTML=[
        kpi('成功率',pct(h.success_rate)),
        kpi('碰撞率',pct(h.collision_rate)),
        kpi('平均路线完成度',pct(h.mean_route_completion)),
        kpi('平均风险暴露',pct(h.mean_risk_exposure_ratio))
      ].join('');
      $('#extended-summary').innerHTML=[
        kpi('测试场景数',num(x.episodes,0)),
        kpi('成功率',pct(x.success_rate)),
        kpi('碰撞率',pct(x.collision_rate)),
        kpi('平均路线完成度',pct(x.mean_route_completion))
      ].join('');
      fetch(EVAL+'E06_v20_holdout_evaluation.csv',{cache:'no-store'}).then(r=>r.text()).then(function(csv){
        var rows=parseCsv(csv),body=$('#holdout-table tbody');
        body.innerHTML=rows.map(function(row){return '<tr><td>'+esc(row.seed)+'</td><td>'+esc(outcomeLabel(row.outcome))+'</td><td>'+pct(row.route_completion)+'</td><td>'+pct(row.risk_exposure_ratio)+'</td><td>'+gapLabel(row.min_gap_m)+'</td><td>'+ttcLabel(row.min_ttc_s)+'</td></tr>';}).join('');
      });
      var density=s.density_test_summary||[];
      $('#density-table tbody').innerHTML=density.map(function(row){return '<tr><td>'+num(row.config_traffic_density,1)+'</td><td>'+num(row.episodes,0)+'</td><td>'+pct(row.success_rate)+'</td><td>'+pct(row.collision_rate)+'</td><td>'+pct(row.mean_route_completion)+'</td><td>'+pct(row.mean_risk_exposure_ratio)+'</td></tr>';}).join('');
      var validation=s.validation_history||[];
      $('#validation-table tbody').innerHTML=validation.map(function(row){return '<tr><td>'+esc(row.checkpoint_update)+'</td><td>'+pct(row.success_rate)+'</td><td>'+pct(row.collision_rate)+'</td><td>'+pct(row.mean_route_completion)+'</td><td>'+pct(row.mean_risk_exposure_ratio)+'</td><td>'+boolLabel(row.became_best_so_far)+'</td></tr>';}).join('');
    }).catch(function(e){root.innerHTML='<div class="notice warning">'+esc(e.message||e)+'</div>';});
  }
  function parseCsv(csv){
    var lines=String(csv||'').trim().split(/\r?\n/);if(lines.length<2)return [];
    var headers=lines.shift().replace(/^\uFEFF/,'').split(',');
    return lines.map(function(line){
      var vals=line.split(','),row={};headers.forEach(function(h,i){row[h]=vals[i]||'';});
      ['seed','route_completion','risk_exposure_ratio','min_gap_m','min_ttc_s','config_traffic_density','episodes','success_rate','collision_rate','mean_route_completion','mean_risk_exposure_ratio'].forEach(function(k){if(row[k]!==undefined&&row[k]!=='')row[k]=Number(row[k]);});
      return row;
    });
  }
  function init(){
    var lab=document.body.dataset.lab;
    if(lab==='replay')initReplay();
    if(lab==='state')initState();
    if(lab==='action')initAction();
    if(lab==='risk')initRisk();
    if(lab==='training')initTraining();
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init,{once:true});else init();
})();