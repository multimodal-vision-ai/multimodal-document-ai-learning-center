#!/usr/bin/env python3
"""Headless browser verification for approved student learning layouts.

Runs against the generated MkDocs site, with its real image/video/notebook
assets, not mocked placeholders. A blank canvas is a test failure.
"""
from __future__ import annotations
import os
import sys
import subprocess
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

site=Path(os.environ.get("RUNNER_TEMP","/tmp"))/"dev-site"
if not (site/"resources/course-labs/intelligent-perception/interactive/index.html").exists():
 raise SystemExit("Missing built interactive page")
port=18794
server=subprocess.Popen([sys.executable,"-m","http.server",str(port),"--bind","127.0.0.1","--directory",str(site)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
base=f"http://127.0.0.1:{port}/resources/course-labs/intelligent-perception"
try:
 time.sleep(1)
 with sync_playwright() as p:
  browser=p.chromium.launch(headless=True,args=["--no-sandbox"])
  page=browser.new_page(viewport={"width":1440,"height":1000})
  errors=[]
  page.on("pageerror",lambda exc:errors.append(str(exc)))
  for lab in ("e01","e02"):
   page.goto(f"{base}/interactive/index.html?lab={lab}",wait_until="domcontentloaded",timeout=30000)
   page.wait_for_function('document.getElementById("title1").textContent!=="中间结果 A"',timeout=40000)
   page.wait_for_function(
      """() => {
       const c=document.getElementById("original");
       const a=c.getContext("2d").getImageData(0,0,c.width,c.height).data;
       let n=0;
       for(let i=0;i<a.length;i+=160)if(a[i]!==0||a[i+1]!==0||a[i+2]!==0)n++;
       return n>500;
      }""",
      timeout=40000
   )
   page.screenshot(path=str(Path(os.environ.get("RUNNER_TEMP","/tmp"))/f"student-{lab}.png"))
   for exp in (["color","threshold","filter","morph","perspective"] if lab=="e01" else ["canny","roi","hough","fit","generalization"]):
    page.select_option("#experiment",exp)
    page.wait_for_function('document.getElementById("title1").textContent!=="中间结果 A"',timeout=50000)
    page.wait_for_timeout(450)
    metric=page.locator("#metrics").inner_text()
    if "失败" in metric or "错误" in metric or "加载" in metric:
     raise AssertionError((lab,exp,metric))
   if lab=="e02":
    # Visible pixels and causal parameter responses are mandatory, not optional.
    page.select_option("#experiment","hough")
    page.wait_for_function('document.getElementById("metrics").textContent.includes("Hough 候选")',timeout=45000)
    page.wait_for_timeout(200)
    check=page.evaluate("""() => {
      const pixel=(id)=>document.getElementById(id).getContext('2d').getImageData(0,0,640,360).data;
      const source=pixel('original'),candidates=pixel('stage2'),fitted=pixel('stage3'),edges=pixel('stage1');
      let candidateChanged=0,fitChanged=0,edgeCount=0;
      for(let i=0;i<source.length;i+=4){
       if(Math.abs(source[i]-candidates[i])+Math.abs(source[i+1]-candidates[i+1])+Math.abs(source[i+2]-candidates[i+2])>60)candidateChanged++;
       if(Math.abs(source[i]-fitted[i])+Math.abs(source[i+1]-fitted[i+1])+Math.abs(source[i+2]-fitted[i+2])>60)fitChanged++;
       if(edges[i]>0)edgeCount++;
      }
      return {candidateChanged,fitChanged,edgeCount,metrics:document.getElementById('metrics').textContent};
    }""")
    assert check["edgeCount"]>100,("Canny + ROI blank",check)
    assert check["candidateChanged"]>100,("Hough overlay identical to original",check)
    assert check["fitChanged"]>100,("Fitted lanes missing",check)
    before=check["metrics"]
    page.locator("#params input").first.evaluate('(e)=>{e.value="90";e.dispatchEvent(new Event("input",{bubbles:true}))}')
    page.wait_for_timeout(400)
    after=page.locator("#metrics").inner_text()
    assert "Hough 候选" in after and before!=after,("Hough vote slider has no effect",before,after)
    page.select_option("#experiment","fit")
    page.wait_for_function('document.getElementById("metrics").textContent.includes("拟合")',timeout=45000)
    page.locator("#params input").nth(2).evaluate('(e)=>{e.value="95";e.dispatchEvent(new Event("input",{bubbles:true}))}')
    page.wait_for_timeout(400)
    assert page.locator("#params output").nth(2).inner_text()=="95", "Slope slider value did not update"
    page.select_option("#experiment","generalization")
    page.wait_for_function('document.querySelectorAll("#generalization figure").length===9 && document.getElementById("nine-status").textContent.includes("九图计算完成")',timeout=90000)
    counts=page.locator("#generalization figure").evaluate_all("(fs)=>fs.map(f=>Number(f.dataset.candidates))")
    assert any(c>0 for c in counts),("Nine-scene grid has no Hough candidates",counts)
    page.locator("#params input").first.evaluate('(e)=>{e.value="90";e.dispatchEvent(new Event("input",{bubbles:true}))}')
    page.wait_for_function('document.getElementById("nine-status").textContent.includes("当前参数：投票 90")',timeout=90000)
    page.wait_for_function('document.querySelectorAll("#generalization figure").length===9 && document.getElementById("nine-status").textContent.includes("九图计算完成")',timeout=90000)
    counts_high=page.locator("#generalization figure").evaluate_all("(fs)=>fs.map(f=>Number(f.dataset.candidates))")
    assert counts!=counts_high,("Nine-scene parameters do not affect results",counts,counts_high)
    assert page.locator("#video-processed-interactive").count()==1, "Video comparison must use one synchronized video"
    assert page.locator("#video-original-interactive").count()==0, "Duplicate original video player"
    assert page.locator("#video-scene option").count()==3, "Missing road video scenes"
    video_bytes={}
    for scene,filename in (("straight","E02_lane_video_processed.mp4"),("curve","E02_lane_video_curve.mp4"),("complex","E02_lane_video_complex.mp4")):
     page.select_option("#video-scene",scene)
     assert page.locator("#video-processed-interactive").get_attribute("src")=="../downloads/"+filename
     result=page.locator("#video-processed-interactive").evaluate("""async v=>{
      const r=await fetch(v.src,{cache:'no-store'});
      if(!r.ok)return {ok:false,status:r.status};
      const b=new Uint8Array(await r.arrayBuffer());
      return {ok:true,bytes:b.length,signature:String.fromCharCode(...b.slice(4,8))};
     }""")
     assert result.get("ok") and result.get("bytes",0)>10000 and result.get("signature")=="ftyp",("Processed video asset invalid",scene,result)
     video_bytes[scene]=result["bytes"]
    assert len(set(video_bytes.values()))==3, ("Road video comparisons unexpectedly identical",video_bytes)
    print("E02 causal visual regression passed:",check,"nine images",counts,"=>",counts_high,"three scene video bytes",video_bytes)
   if lab=="e02":
    assert page.evaluate("Object.keys(window.MVAI_INLINE_IMAGES || {}).length") == 9,"Generated preview must retain all nine inline image assets"
    # Verify a new scene actually updates pixels; changing a slider before image
    # decode must not leave the four canvases blank.
    page.select_option("#experiment","generalization")
    page.select_option("#scene","2")
    page.wait_for_function('document.getElementById("metrics").textContent.includes("Hough 候选")',timeout=45000)
    assert page.locator("#original").evaluate("(c)=>{const a=c.getContext('2d').getImageData(0,0,c.width,c.height).data;return a.some((v,i)=>i%4!==3&&v>0)}")
   print("Browser exercises passed:",lab)
   if errors:raise AssertionError("JavaScript runtime errors: "+repr(errors))
  for lab in ("e01","e02"):
   page.goto(f"{base}/{lab}-notebook.html",wait_until="domcontentloaded",timeout=30000)
   page.wait_for_function('document.querySelectorAll(".nb-figure img").length>=9',timeout=65000)
   page.wait_for_function(
     'Array.from(document.querySelectorAll(".nb-figure img")).every(i=>i.complete&&i.naturalWidth>100)',
     timeout=65000
   )
   count=page.locator(".nb-figure img").count()
   assert page.locator(".chapter").count()>=6, "Missing exploration chapters"
   task_count=sum(x.count("探索任务") for x in page.locator(".chapter").all_inner_texts())
   assert task_count>=5,(lab,"missing exploratory Cells",task_count)
   collapsed=page.locator("details.code-cell")
   assert collapsed.count()>=10,"Missing exploration Python code Cells"
   assert page.locator("details.code-cell[open]").count()==0,"Python must be collapsed by default"
   assert page.locator(".hero-img").is_visible(),"Course cover image missing"
   if lab=="e02":
    selected_code_unit=False
    for index in range(page.locator("#toc [data-chapter-id]").count()):
     page.locator("#toc [data-chapter-id]").nth(index).click()
     if page.locator("#cells > .chapter.active details.code-cell").count():
      selected_code_unit=True
      break
    assert selected_code_unit,"E02 has no visible Notebook unit with Python source"
    code_summary=page.locator("#cells > .chapter.active details.code-cell summary").first
   else:
    code_summary=page.locator("details.code-cell summary").first
   code_summary.click()
   assert page.locator("details.code-cell[open]").count()==1,"Source expand failed"
   code_summary.click()
   assert page.locator("details.code-cell[open]").count()==0,"Source collapse failed"
   active_code_count=page.locator("#cells > .chapter.active details.code-cell").count()
   page.locator("#toggle-codes").click()
   assert page.locator("#cells > .chapter.active details.code-cell[open]").count()==active_code_count,"Expand current Notebook unit failed"
   page.locator("#toggle-codes").click()
   assert page.locator("#cells > .chapter.active details.code-cell[open]").count()==0,"Collapse current Notebook unit failed"
   assert page.locator("#meta-toggle").is_visible(),"Notebook information icon missing"
   assert not page.locator("#meta-pop").is_visible(),"Run statistics are exposed by default"
   assert page.locator(".intro").count()==0,"Technical explanation still displayed"
   page.locator("#meta-toggle").hover()
   assert page.locator("#meta-pop").is_visible(),"Information popover does not open on hover"
   assert page.locator("#status").is_visible(),"Run counts are missing from information popover"
   page.locator("#meta-toggle").click()
   page.mouse.move(800,350)
   assert page.locator("#meta-pop").is_visible(),"Information popover pin/click failed"
   page.locator("#meta-toggle").click()
   assert not page.locator("#meta-pop").is_visible(),"Information popover does not close"
   if lab=="e02":
    page.locator("#toc [data-chapter-id]").filter(has_text="连续视频").first.click()
    assert page.locator("#video-processed").count()==1,"E02 chapter 06 lacks processed video"
    assert page.locator("#video-processed").is_visible(),"E02 video player is hidden"
    assert page.locator(".video-result").count()==1,"E02 video output section is missing"
    assert page.locator("#video-processed").get_attribute("src")=="downloads/E02_lane_video_processed.mp4"
    video_file=page.locator("#video-processed").evaluate("""async (v) => {
      const response=await fetch(v.src,{cache:"no-store"});
      if(!response.ok)return {ok:false,status:response.status};
      const bytes=new Uint8Array(await response.arrayBuffer());
      const signature=String.fromCharCode(...bytes.slice(4,8));
      return {ok:true,size:bytes.length,signature};
    }""")
    assert video_file.get("ok") and video_file.get("size",0)>10000 and video_file.get("signature")=="ftyp",("Video URL or MP4 content invalid",video_file)
    # Chromium Headless Shell may lack the proprietary H264 decoder.
    # FFmpeg already decodes every frame during the asset-build stage.
    print("E02 browser MP4 source verified:",video_file.get("size"),"bytes")
   else:
    assert page.locator("#video-processed").count()==0,"E01 incorrectly includes E02 video"
   print("Metadata info hidden and E02 video verified:",lab)
   assert page.locator("#mode-study").is_visible(),"Notebook mode must be default"
   page.locator("#downloadTab").click()
   assert page.locator("#mode-practice").is_visible(),"03 local/Kaggle mode missing"
   assert page.get_by_text("方式 A · 本地 Python / VS Code").is_visible()
   assert page.get_by_text("方式 B · 在 Kaggle 运行").is_visible()
   assert page.locator(f'#mode-practice a[href="downloads/MVAI_{lab.upper()}_Lab.zip"]').count()==2
   assert page.locator(f'#mode-practice a[href="downloads/{"E01_Image_Processing_V2.0.ipynb" if lab=="e01" else "E02_Lane_Detection_V2.0.ipynb"}"]').count()==1
   page.locator("#interactTab").click()
   assert page.locator("#mode-interactive").is_visible(),"Browser interactive mode missing"
   if lab=="e01":
    assert page.locator("#lab-frame").get_attribute("data-lab")==lab,"Mixed E01/E02 resources"
    frame=page.frame_locator("#lab-frame")
   else:
    assert page.locator("#lab-frame").count()==0,"E02 should use the compact lesson-preview entry, not a full-page iframe"
    page.locator('[data-preview-id="roi"]').click()
    assert "exp=roi" in page.locator("[data-preview-link]").get_attribute("href"),"E02 ROI preview did not update its entry link"
    page.locator('[data-preview-id="canny"]').click()
    assert "exp=canny" in page.locator("[data-preview-link]").get_attribute("href"),"E02 Canny preview did not update its entry link"
    frame=browser.new_page(viewport={"width":1280,"height":900})
    frame.on("pageerror",lambda e:errors.append(str(e)))
    frame.goto(base + "/interactive/index.html?lab=e02&single=1&exp=canny",wait_until="domcontentloaded",timeout=30000)
   frame.locator("#original").wait_for(state="visible",timeout=40000)
   frame.locator("#sceneThumb").wait_for(state="visible",timeout=40000)
   assert not frame.locator("#tab-e01").is_visible() and not frame.locator("#tab-e02").is_visible(), "Cross-lesson navigation still visible in single-lesson mode"
   if lab=="e01":
    assert not frame.locator("header").is_visible(), "Repeated site header inside embedded E01 course page"
    assert not frame.locator(".hero").is_visible(), "Repeated course hero inside embedded E01 course page"
   assert not frame.locator(".experiment-select-duplicate").is_visible(), "Duplicate experiment selector still visible"
   assert frame.locator("#lessonButtons .lesson").count()==5, "Wrong lesson catalog inside interactive app"
   assert frame.locator(".lesson.active").count()==1, "No active experiment"
   selected=frame.locator("#experiment").input_value()
   expected=("color" if lab=="e01" else "canny")
   assert selected==expected,(lab,"Wrong experiment loaded",selected)
   assert frame.locator("#sceneThumb").evaluate("(im)=>im.complete && im.naturalWidth>100"), "Road image missing"
   assert frame.locator("#original").evaluate(
      "(c)=>{const a=c.getContext('2d').getImageData(0,0,c.width,c.height).data;let n=0;for(let i=0;i<a.length;i+=160)if(a[i]||a[i+1]||a[i+2])n++;return n>500}"
   ), "Interactive road image canvas is empty"
   other=("E02 · 车道线检测" if lab=="e01" else "E01 · 图像处理")
   assert other not in frame.locator("body").inner_text(), "Other Notebook's experiment appeared inside this app"
   assert page.locator('#mode-interactive a[href*="single=1"]').count()==1, "Standalone single-lesson link missing"
   print("Single-lesson embedded lab passed:",lab,"no mixed E01/E02 controls")

   page.screenshot(path=str(Path(os.environ.get("RUNNER_TEMP","/tmp"))/f"{lab}-three-modes.png"))
   print("Independent approved notebook:",lab,"real plots",count,"exploratory Cells",task_count,"03 local/Kaggle OK")
  # E03 V2.0: verify the real teaching page, all image/video assets and downloads.
  page.goto(f"{base}/e03-notebook.html",wait_until="domcontentloaded",timeout=30000)
  page.locator("#video-lab").wait_for(state="attached",timeout=30000)
  page.locator('[data-mvai-lesson-target="video-lab"]').click()
  imgs=page.locator(".figure img")
  assert imgs.count()>=8,("E03 teaching images missing",imgs.count())
  page.wait_for_function('Array.from(document.querySelectorAll(".figure img")).every(i=>i.complete&&i.naturalWidth>100)',timeout=60000)
  assert page.locator(".chapter").count()>=7,"E03 needs five experiments, video lab and limits"
  assert "课后思考" in page.locator("#limits").inner_text(),"Complex-road after-class reflection missing"
  for scene in ("straight","curve","complex"):
   btn=page.locator(f'.scene-btn[data-scene="{scene}"]')
   btn.click()
   expected=f"e03-media/videos/{scene}-compare.mp4"
   assert page.locator("#compare").get_attribute("src")==expected,(scene,"wrong comparison video")
   assert page.locator("#processed").get_attribute("src")==f"e03-media/videos/{scene}-processed.mp4"
   video=page.locator("#compare").evaluate("""async (v)=>{
    const r=await fetch(v.src,{cache:"no-store"});if(!r.ok)return {ok:false,status:r.status};
    const b=new Uint8Array(await r.arrayBuffer());return {ok:true,size:b.length,signature:String.fromCharCode(...b.slice(4,8))};
   }""")
   assert video.get("ok") and video.get("size",0)>10000 and video.get("signature")=="ftyp",(scene,"invalid MP4",video)
  for href in ("downloads/E03_Advanced_Lane_Finding_V2.0.ipynb","downloads/MVAI_E03_Advanced_Lane_Finding_V2.0.zip"):
   result=page.evaluate("""async (url)=>{const r=await fetch(url);if(!r.ok)return {ok:false,status:r.status};const b=await r.arrayBuffer();return {ok:true,size:b.byteLength};}""",href)
   assert result.get("ok") and result.get("size",0)>10000,(href,result)
  # E03 follows the same three-mode learning structure as E01/E02.
  assert page.locator(".learning-tabs a").count()==3,"E03 must use the shared three-mode tabs"
  assert page.locator("#mode-study").is_visible(),"E03 Notebook mode should be default"
  assert page.locator("#notebook-status").inner_text().startswith("E03 标准 Notebook"),"E03 Notebook metadata missing"
  page.locator('.learning-tabs a[data-mode="interactive"]').click()
  assert page.locator("#mode-interactive").is_visible(),"E03 browser interaction mode missing"
  page.locator('[data-preview-id="perspective"]').click()
  assert "tab=perspective" in page.locator("[data-preview-link]").get_attribute("href"),"E03 browser preview did not link to the selected experiment"
  frame=browser.new_page(viewport={"width":1440,"height":1000})
  frame.on("pageerror",lambda e:errors.append(str(e)))
  frame.goto(base + "/interactive/e03.html?embed=1&tab=calibration&v=20261124c",wait_until="domcontentloaded",timeout=30000)
  frame.locator("#scene").wait_for(state="visible",timeout=30000)
  frame.locator("#loadStats").wait_for(state="visible",timeout=30000)
  frame.wait_for_function("""() => {
   const s=document.querySelector("#loadStats"),cs=Array.from(document.querySelectorAll("canvas"));
   return !!s&&s.textContent.includes("8 个图像区域已完成渲染")&&cs.length===8&&cs.every(c=>c.dataset.ready==="true");
  }""",timeout=45000)
  initial_canvases=frame.locator("canvas").evaluate_all("""cs=>cs.map(c=>{
   const a=c.getContext("2d").getImageData(0,0,c.width,c.height).data;let visible=0;
   for(let i=3;i<a.length;i+=4)if(a[i]>0)visible++;
   return {id:c.id,visible};
  })""")
  assert all(x["visible"]>1000 for x in initial_canvases),("One or more E03 image canvases are blank",initial_canvases)
  frame.wait_for_function("""() => { const c=document.querySelector("#source"); if(!c)return false; const a=c.getContext("2d").getImageData(0,0,c.width,c.height).data; let n=0; for(let i=0;i<a.length;i+=160)if(a[i]||a[i+1]||a[i+2])n++; return n>500; }""",timeout=40000)
  assert not frame.locator("header").is_visible(),"Repeated E03 interactive header in embedded direct preview"
  # Verify the causal chain, not just whether a canvas was repainted.
  window=frame.locator("#windowCanvas")
  assert window.get_attribute("data-input")=="warped-binary","E03 search must use the perspective-warped binary"
  initial_hash=window.get_attribute("data-mask-hash")
  assert initial_hash and int(window.get_attribute("data-foreground"))>100,"E03 bird-eye candidate mask is empty"
  assert window.get_attribute("data-geometry") in ("valid","unreliable"),"Missing geometric validity status"
  frame.locator('[data-tab="threshold"]').click()
  frame.locator("#light").wait_for(state="visible")
  before=frame.locator("#binary").evaluate("(c)=>c.toDataURL()")
  frame.locator("#light").evaluate("(el)=>{el.value=\"220\";el.dispatchEvent(new Event(\"input\",{bubbles:true}))}")
  after=frame.locator("#binary").evaluate("(c)=>c.toDataURL()")
  assert before!=after,"E03 threshold slider did not change browser output"
  threshold_hash=window.get_attribute("data-mask-hash")
  assert threshold_hash!=initial_hash,"Threshold slider failed to update the downstream bird-eye mask"
  frame.locator('[data-tab="perspective"]').click()
  before=frame.locator("#quad").evaluate("(c)=>c.toDataURL()")
  frame.locator("#top").evaluate("(el)=>{el.value=\"68\";el.dispatchEvent(new Event(\"input\",{bubbles:true}))}")
  after=frame.locator("#quad").evaluate("(c)=>c.toDataURL()")
  assert before!=after,"E03 perspective source-region control did not change overlay"
  warped_before=frame.locator("#bird").evaluate("(c)=>c.toDataURL()")
  frame.locator("#topwidth").evaluate("(el)=>{el.value=\"34\";el.dispatchEvent(new Event(\"input\",{bubbles:true}))}")
  warped_after=frame.locator("#bird").evaluate("(c)=>c.toDataURL()")
  assert warped_before!=warped_after,"E03 homography output did not respond to perspective controls"
  perspective_hash=window.get_attribute("data-mask-hash")
  assert perspective_hash!=threshold_hash,"Perspective parameters did not reach sliding-window input"
  print("E03 warped-mask chain verified:",initial_hash,threshold_hash,perspective_hash)
  frame.locator('[data-tab="windows"]').click()
  before=frame.locator("#windowCanvas").evaluate("(c)=>c.toDataURL()")
  frame.locator("#nwin").evaluate("(el)=>{el.value=\"14\";el.dispatchEvent(new Event(\"input\",{bubbles:true}))}")
  after=frame.locator("#windowCanvas").evaluate("(c)=>c.toDataURL()")
  assert before!=after,"E03 sliding-window control did not change visualization"
  assert window.get_attribute("data-mask-hash")==perspective_hash,"Window count must not alter upstream binary mask"
  assert "鸟瞰二值图" in frame.locator("#windowStats").inner_text(),"Missing bird-eye mask provenance"
  frame.locator("#scene").select_option("complex")
  frame.locator('#loadStats[data-state="ready"][data-scene="complex"]').wait_for(timeout=45000)
  frame.locator('[data-tab="video"]').click()
  assert frame.locator("#compare").get_attribute("src").split("?")[0].endswith("complex-original.mp4")
  dims=frame.locator(".video-grid video").evaluate_all("vs=>vs.map(v=>({w:v.getBoundingClientRect().width,h:v.getBoundingClientRect().height}))")
  assert len(dims)==2 and abs(dims[0]["h"]-dims[1]["h"])<2 and abs(dims[0]["w"]-dims[1]["w"])<2,("E03 video panes must be aligned",dims)
  # Stronger E03 visual checks: reject blank canvases and static-looking outputs.
  frame.locator('[data-tab="calibration"]').click()
  c0=frame.locator("#calibOut").evaluate("(c)=>c.toDataURL()")
  frame.locator("#k1").evaluate('(e)=>{e.value="29";e.dispatchEvent(new Event("input",{bubbles:true}))}')
  c1=frame.locator("#calibOut").evaluate("(c)=>c.toDataURL()")
  assert c0!=c1,"Calibration distortion slider did not alter the image"
  frame.locator('[data-tab="threshold"]').click()
  stats0=frame.locator("#binary").evaluate("""c=>{const a=c.getContext("2d").getImageData(0,0,c.width,c.height).data;let n=0;for(let i=0;i<a.length;i+=4)if(a[i]>240)n++;return n}""")
  assert stats0>100,"Threshold output canvas is blank"
  frame.locator("#light").evaluate('(e)=>{e.value="235";e.dispatchEvent(new Event("input",{bubbles:true}))}')
  stats1=frame.locator("#binary").evaluate("""c=>{const a=c.getContext("2d").getImageData(0,0,c.width,c.height).data;let n=0;for(let i=0;i<a.length;i+=4)if(a[i]>240)n++;return n}""")
  assert abs(stats0-stats1)>100,"Threshold slider changed no meaningful candidate pixels"
  frame.locator('[data-tab="perspective"]').click()
  assert frame.locator("#bird").evaluate("""c=>{const a=c.getContext("2d").getImageData(0,0,c.width,c.height).data;let n=0;for(let i=0;i<a.length;i+=4)if(a[i]||a[i+1]||a[i+2])n++;return n>30000}"""),"Perspective output is blank"
  frame.locator('[data-tab="windows"]').click()
  # A valid sparse binary road mask is expected; requiring 30,000 non-black
  # pixels rewarded the old sky/trees bug. Require actual mask/geometry state.
  assert int(window.get_attribute("data-foreground"))>100,"Complex scene bird-eye mask is empty"
  assert frame.locator("#fitCanvas").evaluate("""c=>{const a=c.getContext("2d").getImageData(0,0,c.width,c.height).data;let n=0;for(let i=0;i<a.length;i+=4)if(a[i]||a[i+1]||a[i+2])n++;return n>100}"""),"Pixel search / curve fit output is blank"
  assert window.get_attribute("data-geometry") in ("valid","unreliable"),"Complex scene geometry check missing"
  print("E03 complex scene geometry:",window.get_attribute("data-geometry"),frame.locator("#windowStats").inner_text())
  frame.locator("#margin").evaluate('(e)=>{e.value="115";e.dispatchEvent(new Event("input",{bubbles:true}))}')
  assert "窗口选中像素" in frame.locator("#windowStats").inner_text(),"Pixel-search feedback missing"
  frame.locator('[data-tab="video"]').click()
  frame.locator("#seek").evaluate('(e)=>{e.value="250";e.dispatchEvent(new Event("input",{bubbles:true}))}')
  assert frame.locator("#seek").input_value()=="250","Video seek slider did not update"
  assert "2.5 s" in frame.locator("#seekval").inner_text(),"Video seek time feedback missing"
  frame.locator("#speed").evaluate('(e)=>{e.value="75";e.dispatchEvent(new Event("input",{bubbles:true}))}')
  assert abs(frame.locator("#compare").evaluate("(v)=>v.playbackRate")-.75)<.01,"Video playback-speed control failed"
  page.locator('.learning-tabs a[data-mode="practice"]').click()
  assert page.locator("#mode-practice").is_visible(),"E03 local/Kaggle mode missing"
  assert page.locator('#mode-practice a[href="downloads/E03_Advanced_Lane_Finding_V2.0.ipynb"]').count()==1
  assert page.locator('#mode-practice a[href="downloads/MVAI_E03_Advanced_Lane_Finding_V2.0.zip"]').count()==1
  page.locator('.learning-tabs a[data-mode="study"]').click()
  assert page.locator("#mode-study").is_visible(),"E03 return to Notebook mode failed"
  page.screenshot(path=str(Path(os.environ.get("RUNNER_TEMP","/tmp"))/"e03-v2-three-scenes.png"))
  print("E03 browser QA passed: all 8 canvases rendered, parameter controls respond, three scene MP4s and downloads verified")
  if errors: raise AssertionError("Page errors: "+repr(errors))
  browser.close()
finally:
 server.terminate()
 server.wait(timeout=15)
print("REAL BROWSER STUDENT QA PASS")
