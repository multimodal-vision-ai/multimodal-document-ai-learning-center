"""Run the four approved pretrained detectors on every frame of E04 clips A/B/C."""
from __future__ import annotations
import argparse, csv, hashlib, json, os, shutil, statistics, subprocess, tempfile, time
from collections import Counter
from pathlib import Path
import cv2
import numpy as np

DETR_ID="facebook/detr-resnet-50"
DETR_REV="1d5f47bd3bdd2c4bbfa585418ffe6da5028b4c0b"
CONF=0.25
IMGSZ=640
ROAD_CLASSES={"person","bicycle","car","motorcycle","bus","truck","traffic light","stop sign"}
MODELS=[
 {"id":"detr-r50","label":"DETR-R50","weights":f"{DETR_ID}@{DETR_REV}"},
 {"id":"rtdetr-l","label":"RT-DETR-l","weights":"rtdetr-l.pt"},
 {"id":"yolo26n","label":"YOLO26n","weights":"yolo26n.pt"},
 {"id":"yolo26s","label":"YOLO26s","weights":"yolo26s.pt"},
]
SCENES={
 "A":{"title":"晴天高速公路","description":"晴天高速交通"},
 "B":{"title":"城市复杂交通","description":"城市车辆、行人与遮挡"},
 "C":{"title":"夜间 / 低能见度道路","description":"低照度与低能见度"},
}
COLORS={"person":(0,180,255),"bicycle":(255,190,0),"car":(40,205,80),"motorcycle":(255,120,40),
        "bus":(190,90,220),"truck":(0,210,220),"traffic light":(50,170,255),"stop sign":(0,80,255)}

def sha256(path):
 h=hashlib.sha256()
 with open(path,"rb") as f:
  for block in iter(lambda:f.read(1024*1024),b""): h.update(block)
 return h.hexdigest()

def norm_label(x):
 return str(x).strip().lower().replace("motorbike","motorcycle")

def load_models(device):
 import torch
 from transformers import DetrForObjectDetection, DetrImageProcessor
 from ultralytics import RTDETR, YOLO
 torch.set_num_threads(max(1,int(os.environ.get("OMP_NUM_THREADS","2"))))
 processor=DetrImageProcessor.from_pretrained(DETR_ID,revision=DETR_REV)
 detr,info=DetrForObjectDetection.from_pretrained(
  DETR_ID,revision=DETR_REV,use_safetensors=True,attn_implementation="eager",
  use_pretrained_backbone=False,output_loading_info=True)
 missing=set(info.get("missing_keys",[])) & set(dict(detr.named_parameters()))
 if missing: raise RuntimeError("DETR checkpoint has missing parameters; refusing random weights: "+str(sorted(missing)[:8]))
 detr.eval().to(device)
 rt=RTDETR("rtdetr-l.pt"); yn=YOLO("yolo26n.pt"); ys=YOLO("yolo26s.pt")
 return {
  "detr-r50":("DETR-R50",lambda frame:predict_detr(detr,processor,frame,device)),
  "rtdetr-l":("RT-DETR-l",lambda frame:predict_ultra(rt,frame,device)),
  "yolo26n":("YOLO26n",lambda frame:predict_ultra(yn,frame,device)),
  "yolo26s":("YOLO26s",lambda frame:predict_ultra(ys,frame,device)),
 }

def predict_detr(model,processor,frame,device):
 import torch
 from PIL import Image
 rgb=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB)
 inputs=processor(images=Image.fromarray(rgb),return_tensors="pt").to(device)
 with torch.inference_mode():
  outputs=model(**inputs)
  sizes=torch.tensor([frame.shape[:2]],device=device)
  result=processor.post_process_object_detection(outputs,target_sizes=sizes,threshold=CONF)[0]
 names=model.config.id2label; rows=[]
 for score,label_id,box in zip(result["scores"].detach().cpu().tolist(),result["labels"].detach().cpu().tolist(),result["boxes"].detach().cpu().tolist()):
  label=norm_label(names.get(int(label_id),str(label_id)))
  if label in ROAD_CLASSES: rows.append({"label":label,"score":float(score),"box":[float(v) for v in box]})
 return rows

def predict_ultra(model,frame,device):
 result=model.predict(source=frame,imgsz=IMGSZ,conf=CONF,device=(0 if device=="cuda" else "cpu"),
                      verbose=False,half=False,max_det=300)[0]
 rows=[]
 if result.boxes is None:return rows
 for box,score,cls in zip(result.boxes.xyxy.detach().cpu().tolist(),
                          result.boxes.conf.detach().cpu().tolist(),
                          result.boxes.cls.detach().cpu().tolist()):
  label=norm_label(result.names[int(cls)])
  if label in ROAD_CLASSES:rows.append({"label":label,"score":float(score),"box":[float(v) for v in box]})
 return rows

def annotate(frame,rows,label,frame_no,ts,latency,fps):
 out=frame.copy()
 for row in rows:
  name=row["label"]; color=COLORS.get(name,(60,210,120))
  x1,y1,x2,y2=[int(round(v)) for v in row["box"]]
  x1=max(0,min(out.shape[1]-1,x1));x2=max(0,min(out.shape[1]-1,x2))
  y1=max(0,min(out.shape[0]-1,y1));y2=max(0,min(out.shape[0]-1,y2))
  if x2<=x1 or y2<=y1:continue
  cv2.rectangle(out,(x1,y1),(x2,y2),color,2,cv2.LINE_AA)
  text=f"{name} {row['score']:.2f}";font=cv2.FONT_HERSHEY_SIMPLEX;scale=.52
  (tw,th),_=cv2.getTextSize(text,font,scale,1);ty=max(th+5,y1-5)
  cv2.rectangle(out,(x1,ty-th-6),(min(out.shape[1]-1,x1+tw+8),ty+3),color,-1)
  cv2.putText(out,text,(x1+4,ty-2),font,scale,(10,20,25),1,cv2.LINE_AA)
 cv2.rectangle(out,(0,0),(out.shape[1],36),(18,35,48),-1)
 cv2.putText(out,f"{label} | frame {frame_no:03d} | {ts:05.2f}s | {latency:6.1f} ms | {fps:5.2f} FPS",
             (12,24),cv2.FONT_HERSHEY_SIMPLEX,.62,(245,249,252),1,cv2.LINE_AA)
 return out

def transcode(ffmpeg,src,dst,crf=24):
 subprocess.run([ffmpeg,"-y","-hide_banner","-loglevel","error","-i",str(src),"-an","-c:v","libx264",
                 "-preset","veryfast","-crf",str(crf),"-pix_fmt","yuv420p","-movflags","+faststart",str(dst)],check=True)

def verify(path,frames,fps):
 cap=cv2.VideoCapture(str(path))
 if not cap.isOpened():raise RuntimeError("Cannot reopen encoded video: "+str(path))
 n=int(cap.get(cv2.CAP_PROP_FRAME_COUNT));rate=float(cap.get(cv2.CAP_PROP_FPS));ok,frame=cap.read();cap.release()
 if not ok or frame is None or n!=frames or abs(rate-fps)>.1:
  raise RuntimeError(f"Video verification failed {path.name}: {n} frames at {rate} fps")

def process_scene(scene,source,out_dir,predictors,ffmpeg):
 cap=cv2.VideoCapture(str(source))
 if not cap.isOpened():raise RuntimeError("Cannot open "+str(source))
 fps=float(cap.get(cv2.CAP_PROP_FPS)) or 25.0
 frames=int(cap.get(cv2.CAP_PROP_FRAME_COUNT));w=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH));h=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
 if (w,h,frames)!=(1280,720,300) or abs(fps-25)>.1:
  raise RuntimeError(f"Unexpected approved clip geometry: {source.name} {w}x{h}, {frames} frames, {fps} fps")
 tmp=Path(tempfile.mkdtemp(prefix=f"e05-{scene}-"));writers={};temps={}
 for mid in predictors:
  temps[mid]=tmp/f"{scene}_{mid}.mp4"
  writers[mid]=cv2.VideoWriter(str(temps[mid]),cv2.VideoWriter_fourcc(*"mp4v"),fps,(w,h))
  if not writers[mid].isOpened():raise RuntimeError("Cannot create video writer for "+mid)
 grid_tmp=tmp/f"{scene}_four-models.mp4"
 grid_writer=cv2.VideoWriter(str(grid_tmp),cv2.VideoWriter_fourcc(*"mp4v"),fps,(1920,1080))
 if not grid_writer.isOpened():raise RuntimeError("Cannot create four-model writer")
 latency={k:[] for k in predictors};class_counts={k:Counter() for k in predictors};total={k:0 for k in predictors}
 first_grid=None;frame_no=0;started=time.perf_counter()
 try:
  while True:
   ok,frame=cap.read()
   if not ok:break
   tiles=[];ts=frame_no/fps
   for mid,(label,predict) in predictors.items():
    t0=time.perf_counter();rows=predict(frame);ms=(time.perf_counter()-t0)*1000
    latency[mid].append(ms);total[mid]+=len(rows);class_counts[mid].update(r["label"] for r in rows)
    rate=1000/max(1e-6,statistics.mean(latency[mid]))
    view=annotate(frame,rows,label,frame_no+1,ts,ms,rate)
    writers[mid].write(view);tiles.append(view)
   composite=np.zeros((1080,1920,3),dtype=np.uint8)
   for i,view in enumerate(tiles):
    tile=cv2.resize(view,(960,540),interpolation=cv2.INTER_AREA);x=(i%2)*960;y=(i//2)*540
    composite[y:y+540,x:x+960]=tile
   grid_writer.write(composite)
   if first_grid is None:first_grid=composite.copy()
   frame_no+=1
   if frame_no%25==0:print(f"[{scene}] {frame_no}/{frames} frames, {(time.perf_counter()-started)/60:.1f} min",flush=True)
 finally:
  cap.release()
  for writer in writers.values():writer.release()
  grid_writer.release()
 if frame_no!=frames:raise RuntimeError(f"Decoded {frame_no} frames, expected {frames}")
 outputs={};metrics={}
 for mid,(label,_) in predictors.items():
  filename=f"{scene}_{mid}.mp4";target=out_dir/filename
  transcode(ffmpeg,temps[mid],target);verify(target,frames,fps);outputs[mid]=filename
  vals=latency[mid]
  metrics[mid]={"mean_ms":round(statistics.mean(vals),2),"median_ms":round(statistics.median(vals),2),
                "p95_ms":round(float(np.percentile(vals,95)),2),
                "fps":round(1000/max(1e-6,statistics.mean(vals)),2),
                "detections_per_frame_mean":round(total[mid]/frame_no,3),
                "detections_total":int(total[mid]),"class_counts":dict(sorted(class_counts[mid].items()))}
 composite_name=f"{scene}_four-models.mp4";transcode(ffmpeg,grid_tmp,out_dir/composite_name,crf=25)
 verify(out_dir/composite_name,frames,fps)
 poster=f"poster_{scene}.jpg";cv2.imwrite(str(out_dir/poster),first_grid,[cv2.IMWRITE_JPEG_QUALITY,90])
 source_name=f"source_{scene}.mp4";shutil.copy2(source,out_dir/source_name);verify(out_dir/source_name,frames,fps)
 shutil.rmtree(tmp,ignore_errors=True)
 return {"title":SCENES[scene]["title"],"description":SCENES[scene]["description"],
         "source":source_name,"composite":composite_name,"poster":poster,
         "duration_s":round(frames/fps,3),"frames":frame_no,"fps":round(fps,3),"width":w,"height":h,
         "source_sha256":sha256(source),"outputs":outputs,"metrics":metrics}

def main():
 global CONF
 ap=argparse.ArgumentParser()
 ap.add_argument("--media",type=Path,required=True,help="stage_media.py output containing videos/A.mp4, B.mp4, C.mp4")
 ap.add_argument("--output",type=Path,required=True)
 ap.add_argument("--device",choices=["auto","cpu","cuda"],default="auto")
 ap.add_argument("--confidence",type=float,default=CONF)
 args=ap.parse_args()
 if not .05<=args.confidence<=.95:raise SystemExit("confidence must be between 0.05 and 0.95")
 CONF=args.confidence
 import torch
 device="cuda" if (args.device=="auto" and torch.cuda.is_available()) or args.device=="cuda" else "cpu"
 if device=="cuda" and not torch.cuda.is_available():raise SystemExit("CUDA requested but unavailable")
 ffmpeg=__import__("imageio_ffmpeg").get_ffmpeg_exe();args.output.mkdir(parents=True,exist_ok=True)
 print(f"Loading four pretrained detectors on {device}; confidence={CONF}",flush=True)
 predictors=load_models(device)
 cap=cv2.VideoCapture(str(args.media/"videos"/"A.mp4"));ok,warm=cap.read();cap.release()
 if not ok:raise SystemExit("Cannot read first A clip frame for model warm-up")
 for mid,(label,predict) in predictors.items():
  t0=time.perf_counter();rows=predict(warm)
  print(f"Warm-up {label}: {(time.perf_counter()-t0)*1000:.1f} ms; {len(rows)} road objects",flush=True)
 scenes={}
 for scene in ("A","B","C"):
  source=args.media/"videos"/f"{scene}.mp4"
  if not source.is_file():raise SystemExit("Missing approved source clip: "+str(source))
  print(f"Processing {scene}: {source}",flush=True)
  scenes[scene]=process_scene(scene,source,args.output,predictors,ffmpeg)
  print(f"Completed {scene}: 300 frames × 4 models",flush=True)
 manifest={"version":"E05-video-compare-1.0","generated_at_utc":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
           "device":device.upper(),"confidence_threshold":CONF,"class_filter":sorted(ROAD_CLASSES),
           "input_policy":"All 300 frames from each exact approved 12-second E04 A/B/C clip; no frame skipping or detection interpolation.",
           "preprocessing_note":"Each model uses its normal pretrained processor/inference API. DETR-R50 uses the pinned Hugging Face processor; RT-DETR-l and YOLO26n/s use Ultralytics imgsz=640. Original frames and timestamps are identical; internal resizing/letterboxing differs by model.",
           "software_versions":{"torch":torch.__version__,"transformers":__import__("transformers").__version__,
                                "ultralytics":__import__("ultralytics").__version__,"opencv":cv2.__version__},
           "models":MODELS,"scenes":scenes}
 (args.output/"index.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
 with (args.output/"metrics.csv").open("w",newline="",encoding="utf-8-sig") as f:
  writer=csv.writer(f);writer.writerow(["scene","model","frames","mean_ms","median_ms","p95_ms","fps","detections_total"])
  for scene,data in scenes.items():
   for model in MODELS:
    m=data["metrics"][model["id"]]
    writer.writerow([scene,model["label"],data["frames"],m["mean_ms"],m["median_ms"],m["p95_ms"],m["fps"],m["detections_total"]])
 videos=list(args.output.glob("*.mp4"))
 if len(videos)!=18:raise SystemExit(f"Expected 18 MP4 files, found {len(videos)}")
 print("E05 video comparison generated: 18 MP4 files; 900 source frames × 4 models = 3600 real forwards",flush=True)

if __name__=="__main__":main()
