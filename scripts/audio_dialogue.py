"""Provider-independent speech ingest, voice identity binding, DSP and facial handoff."""
import argparse, hashlib, json, math, re, wave
from pathlib import Path
import numpy as np
from audio_core import RATE, render, sha, number

ID = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")
# Semantic mouth shapes, not a renderer-specific rig or claim of phonetic recognition.
PHONEME = {
    "a":"A","ɑ":"A","æ":"A","ʌ":"A","ɐ":"A",
    "i":"I","ɪ":"I","j":"I","u":"U","ʊ":"U","w":"U",
    "e":"E","ɛ":"E","ə":"E_PEPET","ɜ":"E_PEPET",
    "o":"O","ɔ":"O","ɒ":"O",
    "m":"MBP","b":"MBP","p":"MBP","f":"FV","v":"FV",
    "θ":"TH","ð":"TH","t":"TD","d":"TD","n":"TD","l":"TD",
    "k":"KG","g":"KG","ɡ":"KG","ŋ":"KG",
    "s":"SZ","z":"SZ","ʃ":"SH","ʒ":"SH","tʃ":"SH","dʒ":"SH",
    "r":"R","ɹ":"R","h":"REST","sil":"REST","sp":"REST"
}


def ident(v):
    if not isinstance(v,str) or not ID.fullmatch(v):raise ValueError("invalid stable ID")
    return v


def amount(v,label,lo,hi):return number(v,label,lo,hi)


def sample(v,label,duration):return round(amount(v,label,0,duration)*RATE)


def read_voice(path):
    with wave.open(str(path),"rb") as w:
        sr,ch,n=w.getframerate(),w.getnchannels(),w.getnframes()
        if w.getsampwidth()!=2 or ch not in (1,2) or not 8000<=sr<=192000 or not 1<=n<=180*sr:
            raise ValueError("voice asset must be mono/stereo PCM16 WAV, 8–192kHz, <=180s")
        raw=w.readframes(n)
        if len(raw)!=n*ch*2:raise ValueError("truncated WAV")
        x=np.frombuffer(raw,dtype="<i2").reshape(-1,ch).astype(np.float64).mean(axis=1)/32768
    if sr!=RATE:
        # Anti-alias before linear interpolation when downsampling.
        if sr>RATE:x=band_filter(x,sr,0,RATE*.44)
        x=np.interp(np.arange(round(n*RATE/sr))*sr/RATE,np.arange(n),x)
    return x


def band_filter(x,rate,highpass,lowpass):
    # Symmetric offline windowed-sinc FIR, length preserves source timeline.
    taps=513
    t=np.arange(taps)-taps//2
    def low(f):
        if f>=rate/2:return np.eye(1,taps,taps//2).ravel()
        if f<=0:return np.zeros(taps)
        h=(2*f/rate)*np.sinc(2*f/rate*t)*np.hanning(taps)
        return h/h.sum()
    h=low(lowpass)-low(highpass)
    return np.convolve(np.pad(x,(taps//2,taps//2)),h,mode="valid")


def blocks(x,ms=20):
    step=round(ms*RATE/1000)
    a=np.arange(0,len(x),step)
    power=np.add.reduceat(x*x,a)/np.minimum(step,len(x)-a)
    return a,np.sqrt(power)


def process_voice(x,spec):
    # Source duration unchanged; no pitch shifting or formant/tempo manipulation.
    lo=amount(spec.get("highpass_hz",80),"highpass",0,5000)
    hi=amount(spec.get("lowpass_hz",12000),"lowpass",500,23999)
    if lo>=hi:raise ValueError("invalid vocal passband")
    threshold=amount(spec.get("compress_threshold_db",-22),"compression threshold",-60,0)
    ratio=amount(spec.get("compress_ratio",2.5),"compression ratio",1,12)
    target=amount(spec.get("target_active_rms_db",-20),"target active RMS",-36,-8)
    y=band_filter(x,RATE,lo,hi)
    a,r=blocks(y)
    db=20*np.log10(np.maximum(r,1e-9))
    reduction=np.maximum(db-threshold,0)*(1-1/ratio)
    # Envelope follower across 20ms blocks, slower release than attack.
    cur=0.
    for i,rdb in enumerate(reduction):
        coeff=math.exp(-.02/(.012 if rdb>cur else .12))
        cur=coeff*cur+(1-coeff)*rdb;reduction[i]=cur
    y*=10**(-np.interp(np.arange(len(y)),a,reduction)/20)
    _,r=blocks(y)
    active=r>max(10**(-55/20),float(np.max(r))*.05)
    if not np.any(active):raise ValueError("voice asset silent or below usable level")
    rms=float(np.sqrt(np.mean(r[active]**2)))
    gain=np.clip(10**(target/20)/rms,10**(-18/20),10**(18/20))
    y*=gain
    peak=float(np.max(np.abs(y)))
    y*=min(1,.90/max(peak,1e-12))
    fade=min(round(.004*RATE),len(y)//2)
    if fade:
        ramp=np.linspace(0,1,fade);y[:fade]*=ramp;y[-fade:]*=ramp[::-1]
    return y,{"peak":float(np.max(np.abs(y))),"rms":float(np.sqrt(np.mean(y*y))),
              "compression_max_db":float(np.max(reduction)),"active_block_count":int(active.sum())}


def mouth_activity(x):
    """Amplitude-driven jaw guide only. Does NOT infer phonemes or speech text."""
    a,r=blocks(x,20)
    floor=max(10**(-50/20),float(r.max())*.04)
    ceiling=max(floor*1.8,float(np.percentile(r[r>floor],90)) if np.any(r>floor) else floor*1.8)
    weights=np.clip((r-floor)/(ceiling-floor),0,1)
    for i in range(1,len(weights)):
        # Quick attack, slightly softer release. Snap true silence to zero.
        if r[i]<=floor:weights[i]=0
        else:weights[i]=.65*weights[i]+.35*weights[i-1]
    return [(int(t),round(float(w),5)) for t,w in zip(a,weights)]+[(len(x),0.)]


def import_phonemes(items,offset,count,origin):
    if origin not in ("manual_verified","external_aligner","provider_timing"):
        raise ValueError("phoneme provenance required; do not invent timing")
    result=[];last=0
    for row in items:
        a=sample(row["start"],"phoneme onset",count/RATE)
        b=sample(row["end"],"phoneme end",count/RATE)
        phone=row["phoneme"]
        if a<last or b<=a:raise ValueError("phoneme overlap/empty interval")
        if phone not in PHONEME:raise ValueError("unknown phoneme: supply explicit supported IPA segments")
        if a>last:result.append(dict(start_sample=offset+last,end_sample=offset+a,viseme="REST"))
        result.append(dict(start_sample=offset+a,end_sample=offset+b,phoneme=phone,viseme=PHONEME[phone]))
        last=b
    if last<count:result.append(dict(start_sample=offset+last,end_sample=offset+count,viseme="REST"))
    return result


def write_mono(p,x):
    with wave.open(str(p),"wb") as w:
        w.setparams((1,2,RATE,0,"NONE","not compressed"))
        w.writeframes(np.round(np.clip(x,-1,1)*32767).astype("<i2").tobytes())


def stamp(samples):
    ms=round(samples*1000/RATE)
    h,ms=divmod(ms,3600000);m,ms=divmod(ms,60000);s,ms=divmod(ms,1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def produce(plan_path,out):
    p=Path(plan_path).resolve();plan=json.loads(p.read_text(encoding="utf-8"))
    if plan.get("schema")!=1:raise ValueError("unsupported dialogue schema")
    duration=round(amount(plan["duration"],"duration",.01,180)*RATE)/RATE
    voices={}
    for v in plan["voices"]:
        cid=ident(v["character_id"])
        if cid in voices:raise ValueError("duplicate character voice")
        for key in ("provider","voice_ref","language"):
            if not isinstance(v.get(key),str) or not v[key].strip():raise ValueError("voice identity missing "+key)
        voices[cid]=v
    if not 1<=len(voices)<=32 or not 1<=len(plan["lines"])<=256:raise ValueError("dialogue size outside limits")
    out=Path(out).resolve()
    if out.exists() and (not out.is_dir() or any(out.iterdir())):raise ValueError("output must be new or empty")
    prepared=[];existing=set();intervals={};total_samples=0
    # Validate before writing anything.
    for line in plan["lines"]:
        lid,cid=ident(line["id"]),ident(line["character_id"])
        if lid in existing or cid not in voices:raise ValueError("duplicate line or unknown character")
        existing.add(lid)
        if line.get("voice_ref")!=voices[cid]["voice_ref"]:raise ValueError("line voice does not match character lock")
        text=line["text"]
        if not isinstance(text,str) or not text.strip():raise ValueError("line text required")
        path=(p.parent/line["path"]).resolve()
        digest=sha(path)
        if line.get("sha256")!=digest:raise ValueError("missing or mismatched source hash")
        audio=read_voice(path)
        offset=sample(line.get("offset",0),"source offset",len(audio)/RATE)
        count=sample(line.get("length", (len(audio)-offset)/RATE),"source length",len(audio)/RATE)
        start=sample(line["start"],"line begin",duration)
        if count<round(.02*RATE) or offset+count>len(audio) or start+count>round(duration*RATE):raise ValueError("line outside source/timeline")
        total_samples+=count
        if total_samples>360*RATE:raise ValueError("aggregate selected audio exceeds 360 seconds")
        if any(start<b and start+count>a for a,b in intervals.get(cid,[])):raise ValueError("same-character overlap")
        intervals.setdefault(cid,[]).append((start,start+count))
        x,stats=process_voice(audio[offset:offset+count],line.get("processing",{}))
        marks=line.get("phonemes")
        if marks==[]:raise ValueError("empty phoneme alignment must be omitted")
        if marks is not None:
            mode="phoneme_mapping";cues=import_phonemes(marks,start,count,line.get("phoneme_origin"))
        else:
            mode="amplitude_jaw_only";cues=[dict(sample=start+t,jaw_open=w) for t,w in mouth_activity(x)]
        prepared.append((line,lid,cid,start,count,x,stats,mode,cues,digest))
    out.mkdir(parents=True,exist_ok=True)
    mixer=[];facial=[];subs=[];evidence=[]
    for line,lid,cid,start,count,x,stats,mode,cues,digest in sorted(prepared,key=lambda q:q[3]):
        name=f"line-{lid}.wav";write_mono(out/name,x)
        mixer.append(dict(id=lid,kind="asset",path=name,sha256=sha(out/name),stem="dialogue",
                          start=start/RATE,end=(start+count)/RATE,gain_db=0,fade_in=0,fade_out=0))
        facial.append(dict(line_id=lid,character_id=cid,start_sample=start,end_sample=start+count,
                           mode=mode,origin=line.get("phoneme_origin") if mode=="phoneme_mapping" else "audio_rms",
                           cues=cues))
        subs.append(f"{len(subs)+1}\n{stamp(start)} --> {stamp(start+count)}\n{line['text']}\n")
        evidence.append(dict(id=lid,character_id=cid,source_sha256=digest,**stats))
    mp=out/"audio_plan.json";mp.write_text(json.dumps(dict(schema=1,duration=duration,cues=mixer),indent=2),encoding="utf-8")
    (out/"facial_cues.json").write_text(json.dumps(dict(schema=1,sample_rate=RATE,duration_samples=round(duration*RATE),outside_line="REST",lines=facial),indent=2),encoding="utf-8")
    (out/"dialogue.srt").write_text("\n".join(subs),encoding="utf-8")
    receipt=dict(plan_sha256=sha(p),lines=evidence,mix=render(mp,out/"audio",True))
    (out/"dialogue_receipt.json").write_text(json.dumps(receipt,indent=2),encoding="utf-8")
    return receipt


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("plan");ap.add_argument("--out",required=True)
    args=ap.parse_args()
    print(json.dumps(produce(args.plan,args.out),indent=2))
