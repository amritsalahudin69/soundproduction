"""Renderer-independent object/event audio binding; one caller-owned timebase."""
import argparse,hashlib,json,re,wave
from pathlib import Path
import numpy as np
from audio_core import render,RATE
from audio_synthesis import finite
from audio_environment import MATERIALS

CONTROL_LIMITS={
 "engine":{"rpm":(60,15000),"load":(0,1)},
 "friction":{"speed_mps":(0,40),"pressure":(0,1),"roughness":(0,1)},
 "wind":{"intensity":(0,1),"density":(0,1),"turbulence":(0,1)},
 "rain":{"intensity":(0,1),"density":(0,1),"turbulence":(0,1)},
 "water":{"intensity":(0,1),"density":(0,1),"turbulence":(0,1),"flow":(0,1)},
 "fire":{"intensity":(0,1),"density":(0,1),"turbulence":(0,1)}
}
SPATIAL={"pan":(-1,1),"distance":(1,1000)}
ID=re.compile(r"[A-Za-z0-9_-]{1,64}\Z")

def ident(v,name):
 if not isinstance(v,str) or not ID.fullmatch(v): raise ValueError(f"{name}: expected 1..64 letters/digits/_/-")
 return v

def canonical(v):return json.dumps(v,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def digest(v):return hashlib.sha256(canonical(v)).hexdigest()
def time(v,name,duration):
 x=finite(v,name,0,duration)
 return round(x*RATE)/RATE

def series(keys,start,end,duration):
 if not isinstance(keys,dict):raise ValueError("state must map control names to key arrays")
 result={}
 for name,values in keys.items():
  ident(name,"state name")
  if not isinstance(values,list) or not values or len(values)>10000:raise ValueError("state keys require 1..10000 [time,value] pairs")
  seq=[]
  for k in values:
   if not isinstance(k,list) or len(k)!=2:raise ValueError("state key must be [absolute_time,value]")
   t=time(k[0],"state key time",duration)
   v=finite(k[1],name,-1e9,1e9)
   if t<start or t>end or (seq and t<=seq[-1][0]):raise ValueError("state time outside lifetime or not increasing")
   seq.append([t,v])
  if seq[0][0]!=start:raise ValueError(f"{name}: first key must be at object activation")
  result[name]=seq
 return result

def evaluate(keys,t):
 return {k:float(np.interp(t,*zip(*v))) for k,v in keys.items()}

def curve_for(keys,field,start,end,bounds):
 if field not in keys:raise ValueError(f"missing control {field}")
 k=keys[field];lo,hi=bounds
 for _,v in k:finite(v,field,lo,hi)
 times=[start]+[t for t,_ in k if start<t<end]+[end]
 return [[round((t-start)*RATE)/RATE,float(np.interp(t,*zip(*k)))] for t in times]

def validate_scene(scene):
 if not isinstance(scene,dict) or scene.get("schema")!=1:raise ValueError("unsupported object audio schema")
 duration=finite(scene.get("duration"),"duration",.01,180)
 duration=round(duration*RATE)/RATE
 seed=scene.get("seed",0)
 if isinstance(seed,bool) or not isinstance(seed,int) or not 0<=seed<2**32:raise ValueError("invalid scene seed")
 objects=scene.get("objects")
 if not isinstance(objects,list) or not 1<=len(objects)<=128:raise ValueError("expected 1..128 objects")
 result={}
 for o in objects:
  if not isinstance(o,dict):raise ValueError("object must be object")
  oid=ident(o.get("id"),"object id")
  if oid in result:raise ValueError("duplicate object id")
  start=time(o.get("start"),"activation",duration);end=time(o.get("end"),"release",duration)
  if end<=start:raise ValueError("invalid object lifetime")
  state=series(o.get("state",{}),start,end,duration)
  result[oid]={"start":start,"end":end,"state":state,"bindings":o.get("bindings",[]),"contacts":o.get("contacts",[])}
 return duration,seed,result

def compile_scene(scene):
 duration,seed,objects=validate_scene(scene)
 cues=[]; bindings=[]
 for oid,o in sorted(objects.items()):
  begin,end,state=o["start"],o["end"],o["state"]
  seen=set()
  if not isinstance(o["bindings"],list) or len(o["bindings"])>32:raise ValueError("invalid bindings")
  for b in o["bindings"]:
   if not isinstance(b,dict):raise ValueError("binding must be object")
   bid=ident(b.get("id"),"binding id")
   if bid in seen:raise ValueError("duplicate binding id")
   seen.add(bid)
   model=b.get("type")
   if model not in CONTROL_LIMITS:raise ValueError(f"unsupported binding model {model}")
   a=time(b.get("start",begin),"binding activation",duration);z=time(b.get("end",end),"binding release",duration)
   if not begin<=a<z<=end or z-a>60:raise ValueError("binding outside lifetime or exceeds 60 seconds")
   controls=b.get("controls",{}); config=b.get("config",{})
   if not isinstance(controls,dict) or not isinstance(config,dict):raise ValueError("controls/config must be objects")
   allowed={**CONTROL_LIMITS[model],**SPATIAL}
   if set(controls)-set(allowed):raise ValueError("unsupported control target")
   if set(config)&(set(controls)|{"type","schema"}):raise ValueError("config conflicts with controlled parameter")
   extras={"cylinders"} if model=="engine" else {"material"} if model=="friction" else set()
   if set(config)-(set(CONTROL_LIMITS[model])|extras):raise ValueError("unsupported constant parameter")
   params=dict(config); spatial={}
   for k,v in params.items():
    if k in CONTROL_LIMITS[model]:finite(v,k,*CONTROL_LIMITS[model][k])
   if model=="friction" and params.get("material") not in MATERIALS:raise ValueError("friction requires known material")
   if model=="engine" and "cylinders" in params and (type(params["cylinders"])!=int or not 1<=params["cylinders"]<=16):raise ValueError("invalid cylinders")
   for k,field in controls.items():
    ident(field,"control source")
    c=curve_for(state,field,a,z,allowed[k])
    (spatial if k in SPATIAL else params)[k]=c
   if model=="engine" and "rpm" not in params:raise ValueError("engine requires rpm control or constant")
   cid=f"{oid}/binding/{bid}"
   cue={"id":cid,"start":a,"end":z,"stem":"sfx" if model in ("engine","friction") else "ambience",
        "gain_db":finite(b.get("gain_db",-8),"gain_db",-90,12),"fade_in":.04,"fade_out":.08,**spatial}
   if model=="engine":cue.update(kind="patch",patch={"schema":1,"layers":[{"type":"engine",**params}]})
   else:cue.update(kind="procedural",model={"schema":1,"type":model,**params})
   cues.append(cue);bindings.append({"cue_id":cid,"object_id":oid,"kind":model,"start":a,"end":z,"hash":digest(cue)})
  if not isinstance(o["contacts"],list) or len(o["contacts"])>256:raise ValueError("invalid contacts")
  seen_contacts=set()
  for ev in o["contacts"]:
   if not isinstance(ev,dict):raise ValueError("contact must be object")
   eid=ident(ev.get("id"),"event id")
   if eid in seen_contacts:raise ValueError("duplicate event id")
   seen_contacts.add(eid)
   a=time(ev.get("time"),"contact onset",duration)
   if not begin<=a<end:raise ValueError("contact outside object lifetime")
   tail=finite(ev.get("tail",.8),"contact tail",.01,3)
   z=min(end,round((a+tail)*RATE)/RATE)
   name=ev.get("material");action=ev.get("action","impact")
   if name not in MATERIALS or action not in ("step","impact"):raise ValueError("invalid contact material/action")
   contact={"id":eid,"object_id":oid,"time":0,"action":action,"material":name}
   ranges={"strength":(0,1),"mass_kg":(.001,10000),"velocity_mps":(0,100),"resonance_scale":(.25,4),"decay_scale":(.25,4),"roughness":(0,1)}
   for k,limits in ranges.items():
    if k in ev:contact[k]=finite(ev[k],k,*limits)
   cid=f"{oid}/contact/{eid}"
   cue={"id":cid,"start":a,"end":z,"kind":"procedural","stem":"sfx","gain_db":finite(ev.get("gain_db",-5),"gain_db",-90,12),
        "fade_in":0,"fade_out":.01,"model":{"schema":1,"type":"contacts","events":[contact]}}
   for k,limits in SPATIAL.items():
    if k in state:cue[k]=finite(evaluate(state,a)[k],k,*limits)
   cues.append(cue);bindings.append({"cue_id":cid,"object_id":oid,"kind":"contact","start":a,"end":z,"hash":digest(cue)})
 if not cues:raise ValueError("scene has no audio bindings/events")
 cues.sort(key=lambda c:(c["start"],c["id"]))
 bindings.sort(key=lambda c:c["cue_id"])
 plan={"schema":1,"duration":duration,"seed":seed,"cues":cues}
 return plan,{"schema":1,"input_hash":digest(scene),"plan_hash":digest(plan),"bindings":bindings}

def inspect_scene(scene,t):
 duration,_,objects=validate_scene(scene)
 t=time(t,"seek",duration)
 return {"time":t,"active_objects":{oid:evaluate(o["state"],t) for oid,o in sorted(objects.items()) if o["start"]<=t<o["end"]}}

def diff_scenes(old,new):
 a,ar=compile_scene(old);b,br=compile_scene(new)
 left={c["cue_id"]:c["hash"] for c in ar["bindings"]};right={c["cue_id"]:c["hash"] for c in br["bindings"]}
 seed_changed=a["seed"]!=b["seed"]
 return {"added":sorted(right.keys()-left.keys()),"removed":sorted(left.keys()-right.keys()),
         "changed":sorted(k for k in left.keys()&right.keys() if seed_changed or left[k]!=right[k]),
         "unchanged":sorted(k for k in left.keys()&right.keys() if not seed_changed and left[k]==right[k]),
         "mix_duration_changed":a["duration"]!=b["duration"],"seed_changed":seed_changed}

def audition_window(source,start,duration,out):
 """Copy a bounded interval of an existing PCM mix without synthesis or resampling."""
 source,out=Path(source),Path(out)
 if out.exists():raise ValueError("audition output already exists")
 with wave.open(str(source),"rb") as w:
  if (w.getframerate(),w.getsampwidth(),w.getnchannels())!=(RATE,2,2):raise ValueError("requires 48 kHz stereo PCM16 mix")
  a=round(finite(start,"audition start",0,w.getnframes()/RATE)*RATE)
  n=round(finite(duration,"audition duration",.01,30)*RATE)
  if a+n>w.getnframes():raise ValueError("audition outside mix")
  w.setpos(a);data=w.readframes(n)
  if len(data)!=n*4:raise ValueError("truncated mix")
 with wave.open(str(out),"wb") as w:
  w.setparams((2,2,RATE,0,"NONE","not compressed"));w.writeframes(data)
 return {"source":str(source),"sample_start":a,"frames":n,"output":str(out)}

def read(p):return json.loads(Path(p).read_text(encoding="utf-8"))
def save_json(p,v):Path(p).write_text(json.dumps(v,indent=2,allow_nan=False)+"\n",encoding="utf-8")

def main():
 ap=argparse.ArgumentParser(description=__doc__);sub=ap.add_subparsers(dest="cmd",required=True)
 c=sub.add_parser("compile");c.add_argument("scene");c.add_argument("--out",required=True)
 s=sub.add_parser("seek");s.add_argument("scene");s.add_argument("seconds",type=float)
 d=sub.add_parser("diff");d.add_argument("old");d.add_argument("new")
 r=sub.add_parser("render");r.add_argument("scene");r.add_argument("--out",required=True)
 a=sub.add_parser("audition");a.add_argument("mix");a.add_argument("--start",type=float,required=True);a.add_argument("--duration",type=float,required=True);a.add_argument("--out",required=True)
 args=ap.parse_args()
 if args.cmd=="seek":print(json.dumps(inspect_scene(read(args.scene),args.seconds),indent=2))
 elif args.cmd=="diff":print(json.dumps(diff_scenes(read(args.old),read(args.new)),indent=2))
 elif args.cmd=="audition":print(json.dumps(audition_window(args.mix,args.start,args.duration,args.out),indent=2))
 else:
  plan,receipt=compile_scene(read(args.scene));out=Path(args.out)
  if out.exists() and (not out.is_dir() or any(out.iterdir())):raise ValueError("output directory must be new or empty")
  out.mkdir(parents=True,exist_ok=True)
  save_json(out/"audio_plan.json",plan);save_json(out/"binding_receipt.json",receipt)
  if args.cmd=="render":render(out/"audio_plan.json",out/"audio",True)
  print(json.dumps(receipt,indent=2))
if __name__=="__main__":main()
