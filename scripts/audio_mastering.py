"""Offline stem DSP and measured mastering using NumPy and FFmpeg.
No source generation; caller-owned timeline and independent authorized stems.
"""
import argparse,json,math,re,shutil,subprocess,wave
from pathlib import Path
import numpy as np
from audio_core import RATE,sha,number,write_wav


def scalar(x,name,lo,hi):return number(x,name,lo,hi)
def amp(db):return 10**(db/20)


def read_stereo(p):
    with wave.open(str(p),"rb") as w:
        ch,n=w.getnchannels(),w.getnframes()
        if w.getsampwidth()!=2 or w.getframerate()!=RATE or ch not in (1,2) or not 1<=n<=180*RATE:
            raise ValueError("requires mono/stereo 48kHz PCM16 WAV, up to 180s")
        raw=w.readframes(n)
        if len(raw)!=n*ch*2:raise ValueError("truncated PCM")
        x=np.frombuffer(raw,dtype="<i2").reshape(n,ch).astype(np.float32)/32768
    return np.repeat(x,2,axis=1)*np.float32(2**-.5) if ch==1 else x


def ffmpeg(x,filters=None,measure=False):
    if not shutil.which("ffmpeg"):raise RuntimeError("FFmpeg required for SP-08")
    args=["ffmpeg","-hide_banner","-nostdin","-loglevel","info" if measure else "error",
          "-f","f32le","-ar",str(RATE),"-ac","2","-i","pipe:0"]
    if filters:args+=["-af",filters]
    args+=["-f","null","-"] if measure else ["-ar",str(RATE),"-ac","2","-f","f32le","pipe:1"]
    r=subprocess.run(args,input=np.ascontiguousarray(x,dtype="<f4").tobytes(),capture_output=True,timeout=180)
    if r.returncode:raise RuntimeError("FFmpeg DSP failed: "+r.stderr.decode(errors="replace")[-1000:])
    if measure:return r.stderr.decode(errors="replace")
    y=np.frombuffer(r.stdout,dtype="<f4").reshape(-1,2).copy()
    if y.shape!=x.shape or not np.isfinite(y).all():raise RuntimeError("DSP changed duration or produced invalid samples")
    return y


def equalize(x,bands):
    if not isinstance(bands,list) or len(bands)>8:raise ValueError("maximum 8 parametric bands")
    filters=[]
    for b in bands:
        f=scalar(b["frequency_hz"],"EQ frequency",20,20000)
        q=scalar(b["q"],"EQ Q",.1,12)
        g=scalar(b["gain_db"],"EQ gain",-18,18)
        filters.append(f"equalizer=f={f}:t=q:w={q}:g={g}:precision=f32")
    return ffmpeg(x,",".join(filters)) if filters else x.copy()


def block_rms(x,step=480):
    points=np.arange(0,len(x),step)
    power=np.mean(x*x,axis=1)
    rms=np.sqrt(np.add.reduceat(power,points)/np.minimum(step,len(x)-points))
    return points,rms


def smooth_reduction(reduction,attack_ms,release_ms,step=480):
    reduction=np.array(reduction,dtype=np.float64,copy=True)
    a=math.exp(-1000*step/(RATE*attack_ms))
    r=math.exp(-1000*step/(RATE*release_ms))
    state=0.
    for i,v in enumerate(reduction):
        k=a if v>state else r
        state=k*state+(1-k)*v
        reduction[i]=state
    return reduction


def compressor(x,spec):
    threshold=scalar(spec.get("threshold_db",-20),"threshold",-60,0)
    ratio=scalar(spec.get("ratio",3),"ratio",1,20)
    attack=scalar(spec.get("attack_ms",15),"attack",1,500)
    release=scalar(spec.get("release_ms",120),"release",10,3000)
    makeup=scalar(spec.get("makeup_db",0),"makeup",-12,12)
    p,r=block_rms(x)
    levels=20*np.log10(np.maximum(r,1e-10))
    reduction=smooth_reduction(np.maximum(levels-threshold,0)*(1-1/ratio),attack,release)
    y=x*np.asarray(amp(makeup-np.interp(np.arange(len(x)),p,reduction)),dtype=np.float32)[:,None]
    return y,float(reduction.max())


def duck_envelope(dialogue,spec):
    threshold=scalar(spec.get("threshold_db",-40),"sidechain threshold",-70,-5)
    depth=scalar(spec.get("depth_db",12),"duck depth",0,24)
    attack=scalar(spec.get("attack_ms",35),"duck attack",1,500)
    release=scalar(spec.get("release_ms",250),"duck release",10,3000)
    p,r=block_rms(dialogue)
    levels=20*np.log10(np.maximum(r,1e-10))
    wanted=np.clip((levels-threshold)/12,0,1)*depth
    red=smooth_reduction(wanted,attack,release)
    return np.asarray(amp(-np.interp(np.arange(len(dialogue)),p,red)),dtype=np.float32),float(red.max())


def measure_audio(x):
    if len(x)<RATE:raise ValueError("measurement requires at least 1s")
    log=ffmpeg(x,"loudnorm=I=-16:TP=-1:LRA=11:print_format=json",True)
    matches=re.findall(r'\{\s*"input_i"\s*:.*?\}',log,re.S)
    if not matches:raise RuntimeError("loudness measurement missing")
    d=json.loads(matches[-1])
    def val(name):
        value=float(d[name])
        return value if math.isfinite(value) else None
    return {"integrated_lufs":val("input_i"),"true_peak_dbtp":val("input_tp"),"lra_lu":val("input_lra"),
            "sample_peak_dbfs":20*math.log10(max(float(np.max(np.abs(x))),1e-12)),
            "rms_dbfs":20*math.log10(max(float(np.sqrt(np.mean(x*x))),1e-12))}


def mastering(x,spec):
    target=scalar(spec.get("target_lufs",-16),"target LUFS",-30,-8)
    ceiling=scalar(spec.get("ceiling_dbtp",-1),"true peak ceiling",-6,-.1)
    mode=spec.get("mode","preserve")
    if mode not in ("preserve","limit"):raise ValueError("mode must be preserve or limit")
    before=measure_audio(x)
    if before["integrated_lufs"] is None or before["true_peak_dbtp"] is None:raise ValueError("mix has no measurable integrated loudness")
    requested=target-before["integrated_lufs"]
    gain=min(18,requested)
    if mode=="preserve":gain=min(gain,ceiling-.15-before["true_peak_dbtp"])
    y=x*np.float32(amp(gain))
    limiter_used=False
    if mode=="limit" and before["true_peak_dbtp"]+gain>ceiling-.15:
        # Sample-peak lookahead limiter, no auto-makeup, latency compensation.
        y=ffmpeg(y,f"alimiter=limit={amp(ceiling-.15)}:attack=5:release=80:level=0:latency=1")
        limiter_used=True
    after=measure_audio(y)
    correction=0.
    if after["true_peak_dbtp"] is None:raise RuntimeError("invalid output loudness")
    if after["true_peak_dbtp"]>ceiling-.15:
        correction=ceiling-.15-after["true_peak_dbtp"]
        y*=np.float32(amp(correction))
    # PCM16 quantization is the exported signal; evaluate that exact representation.
    # Match write_wav's rounding convention.
    quant=np.round(np.clip(y,-1,1)*32767).astype("<i2").astype(np.float32)/32768
    after=measure_audio(quant)
    if after["true_peak_dbtp"] is None or after["true_peak_dbtp"]>ceiling:
        raise RuntimeError("true peak ceiling not met; no master exported")
    return y,{"input":before,"output":after,"requested_gain_db":requested,"applied_gain_db":gain,
              "post_ceiling_correction_db":correction,"limiter_used":limiter_used,
              "target_lufs":target,"ceiling_dbtp":ceiling,"mode":mode,
              "target_within_1_lu":abs(after["integrated_lufs"]-target)<=1 if after["integrated_lufs"] is not None else False}


def render_master(plan_path,out):
    p=Path(plan_path).resolve();plan=json.loads(p.read_text(encoding="utf-8"))
    if plan.get("schema")!=1:raise ValueError("unsupported mastering schema")
    count=round(scalar(plan["duration"],"duration",1,180)*RATE)
    tracks=plan["stems"]
    if not 1<=len(tracks)<=8:raise ValueError("requires 1–8 full-length aligned stems")
    output=Path(out).resolve()
    if output.exists() and (not output.is_dir() or any(output.iterdir())):raise ValueError("output must be new or empty")
    names=set();raw=np.zeros((count,2),np.float32);processed={};stats=[]
    for track in tracks:
        name=track["id"];role=track["role"]
        if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",name) or name in names:
            raise ValueError("duplicate/invalid stem identity")
        if role not in ("dialogue","music","sfx","ambience"):raise ValueError("invalid role")
        names.add(name);source=(p.parent/track["path"]).resolve();digest=sha(source)
        if track.get("sha256")!=digest:raise ValueError("source hash missing/mismatch")
        x=read_stereo(source)
        if len(x)!=count:raise ValueError("stem length must equal caller timeline; pad/align explicitly upstream")
        x*=np.float32(amp(scalar(track.get("gain_db",0),"stem gain",-60,12)))
        pan=scalar(track.get("pan",0),"pan",-1,1)
        # Stereo balance, no crossfeed or expanding an already spatialized stereo asset.
        x[:,0]*=min(1.,1-pan);x[:,1]*=min(1.,1+pan)
        raw+=x
        y=equalize(x,track.get("eq",[]))
        reduction=0.
        if "compressor" in track:y,reduction=compressor(y,track["compressor"])
        processed[name]=(role,y)
        stats.append(dict(id=name,role=role,source_sha256=digest,compression_max_db=reduction))
    duck_stats=0.
    if "duck" in plan:
        dialogue=np.zeros_like(raw)
        for role,x in processed.values():
            if role=="dialogue":dialogue+=x
        envelope,duck_stats=duck_envelope(dialogue,plan["duck"])
        roles=plan["duck"].get("roles",["music","ambience"])
        if not isinstance(roles,list) or any(v not in ("music","ambience","sfx") for v in roles):raise ValueError("invalid duck roles")
        for name,(role,x) in processed.items():
            if role in roles:x*=envelope[:,None]
    premix=np.zeros_like(raw)
    for _,x in processed.values():premix+=x
    master,metrics=mastering(premix,plan.get("master",{}))
    # Scaled previews and premaster stems use one shared gain so they still sum correctly.
    raw_scale=min(1.,.98/max(float(np.max(abs(raw))),1e-12))
    pre_scale=min(1.,.98/max([float(np.max(abs(premix))),1e-12]+[float(np.max(abs(x))) for _,x in processed.values()]))
    output.mkdir(parents=True,exist_ok=True)
    write_wav(output/"before.wav",raw*raw_scale)
    write_wav(output/"premaster.wav",premix*pre_scale)
    write_wav(output/"master.wav",master)
    for name,(_,x) in processed.items():write_wav(output/f"stem-{name}.wav",x*pre_scale)
    receipt={"schema":1,"sample_rate":RATE,"frames":count,"input_plan_sha256":sha(p),"stems":stats,
             "duck_max_db":duck_stats,"raw_preview_scale":raw_scale,"premaster_export_scale":pre_scale,
             "before_preview":measure_audio(read_stereo(output/"before.wav")),
             "master":metrics,"master_file":measure_audio(read_stereo(output/"master.wav")),
             "hashes":{f.name:sha(f) for f in sorted(output.glob("*.wav"))}}
    (output/"receipt.json").write_text(json.dumps(receipt,indent=2,allow_nan=False),encoding="utf-8")
    return receipt


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    sub=ap.add_subparsers(dest="cmd",required=True)
    m=sub.add_parser("measure");m.add_argument("wav")
    r=sub.add_parser("render");r.add_argument("plan");r.add_argument("--out",required=True)
    args=ap.parse_args()
    result=measure_audio(read_stereo(args.wav)) if args.cmd=="measure" else render_master(args.plan,args.out)
    print(json.dumps(result,indent=2,allow_nan=False))
