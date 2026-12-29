"""Soundproduction optional native symbolic score renderer and MIDI exporter."""
import argparse, hashlib, json, math, struct, tempfile, wave
from pathlib import Path
import numpy as np
from audio_synthesis import RATE, finite, phase, band_noise

PPQN=480
INSTRUMENTS={"strings":48,"brass":61,"keys":0,"pluck":46,"bass":38,"pad":89,"percussion":0}
DRUMS={36,38,41,45,49,51}

def integer(v,name,lo,hi):
    if isinstance(v,bool) or not isinstance(v,int) or v<lo or v>hi: raise ValueError(f"{name}: integer {lo}..{hi} required")
    return v

def ticks(v,name,lo=0,hi=14400):
    v=finite(v,name,lo,hi)
    i=round(v*PPQN)
    if abs(i/PPQN-v)>1e-7: raise ValueError(f"{name}: must lie on 1/{PPQN} beat grid")
    return i

def digest(p):
    h=hashlib.sha256()
    with open(p,"rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()

class Tempo:
    def __init__(self,values,total):
        if not isinstance(values,list) or not values or len(values)>1000:
            raise ValueError("tempo requires 1..1000 [beat,bpm] keys")
        self.keys=[]
        elapsed=0.
        for key in values:
            if not isinstance(key,list) or len(key)!=2: raise ValueError("tempo key format")
            tick=ticks(key[0],"tempo beat",0,total/PPQN)
            bpm=finite(key[1],"bpm",20,400)
            us=round(60_000_000/bpm)
            if not self.keys and tick!=0: raise ValueError("tempo must start at beat zero")
            if self.keys:
                prev,old,prev_sec=self.keys[-1]
                if tick<=prev or tick>=total: raise ValueError("tempo keys must increase and precede end")
                elapsed=prev_sec+(tick-prev)*old/(PPQN*1e6)
            self.keys.append((tick,us,elapsed))
    def seconds(self,tick):
        for a,us,sec in reversed(self.keys):
            if tick>=a:return sec+(tick-a)*us/(PPQN*1e6)
        raise ValueError("negative score position")

def compile_score(score):
    if not isinstance(score,dict) or score.get("schema")!=1: raise ValueError("unsupported score schema")
    total=ticks(score.get("duration_beats"),"duration_beats",1/PPQN,14400)
    tempo=Tempo(score.get("tempo",[[0,120]]),total)
    duration=tempo.seconds(total)
    if not .05<=duration<=180: raise ValueError("score duration must be .05..180 seconds")
    seed=integer(score.get("seed",0),"seed",0,2**32-1)
    tracks=score.get("tracks")
    if not isinstance(tracks,list) or not 1<=len(tracks)<=12: raise ValueError("score requires 1..12 tracks")
    used=set(); compiled=[]; drum_count=0; channel_iter=iter([x for x in range(16) if x!=9]); note_count=0; voice_seconds=0
    for tr in tracks:
        if not isinstance(tr,dict): raise ValueError("track must be object")
        name=tr.get("id"); instr=tr.get("instrument")
        if not isinstance(name,str) or not name or len(name)>120 or name in used: raise ValueError("unique track ID required")
        used.add(name)
        if instr not in INSTRUMENTS: raise ValueError("unknown instrument")
        if instr=="percussion":
            drum_count+=1
            if drum_count>1: raise ValueError("one percussion track allowed")
            channel=9
        else:channel=next(channel_iter)
        pan=finite(tr.get("pan",0),"pan",-1,1);gain=finite(tr.get("gain_db",-6),"gain_db",-60,6)
        raw=tr.get("notes")
        if not isinstance(raw,list) or not raw: raise ValueError("track requires notes")
        notes=[]
        for ev in raw:
            if not isinstance(ev,list) or len(ev)!=4: raise ValueError("note must be [beat,duration,pitch,velocity]")
            onset=ticks(ev[0],"onset",0,total/PPQN);length=ticks(ev[1],"duration",1/PPQN,total/PPQN)
            end=onset+length
            if end>total:raise ValueError("note exceeds score duration")
            seconds=tempo.seconds(end)-tempo.seconds(onset)
            if seconds>30:raise ValueError("native note exceeds 30 seconds")
            pitches=ev[2] if isinstance(ev[2],list) else [ev[2]]
            if not 1<=len(pitches)<=12:raise ValueError("chord must contain 1..12 pitches")
            v=integer(ev[3],"velocity",1,127)
            for p in pitches:
                p=integer(p,"pitch",24,96)
                if instr=="percussion" and p not in DRUMS:raise ValueError("unsupported drum MIDI pitch")
                notes.append((onset,end,p,v));note_count+=1;voice_seconds+=seconds
                if note_count>12000 or voice_seconds>1200:raise ValueError("score exceeds native note/voice-second budget")
        notes.sort()
        active={}
        for a,b,p,v in notes:
            if a<active.get(p,-1):raise ValueError(f"same pitch overlaps on track {name}")
            active[p]=b
        compiled.append({"id":name,"instrument":instr,"channel":channel,"pan":pan,"gain_db":gain,"notes":notes})
    sections=[];last=-1
    for mark in score.get("sections",[]):
        if not isinstance(mark,dict) or not isinstance(mark.get("label"),str) or not mark["label"] or len(mark["label"])>200:
            raise ValueError("marker requires label")
        tick=ticks(mark.get("beat"),"marker beat",0,total/PPQN)
        if tick<=last or tick>=total:raise ValueError("markers must increase and precede end")
        last=tick;sections.append((tick,mark["label"]))
    return total,tempo,compiled,sections,seed

def env(n,attack,release,decay):
    t=np.arange(n,dtype=np.float32)/RATE
    a=min(n//2,round(attack*RATE));r=min(n//2,round(release*RATE))
    y=np.exp(-t*decay).astype(np.float32)
    if a:y[:a]*=np.linspace(0,1,a)
    if r:y[-r:]*=np.linspace(1,0,r)
    return y

def tonal(instr,pitch,velocity,n,rng):
    t=np.arange(n,dtype=np.float32)/RATE
    f=440*2**((pitch-69)/12)
    vel=velocity/127
    # Original synthetic instrument palette, not recorded orchestral instruments.
    if instr=="strings":
        a,r,d=.095,.15,.05
        coeff=[1,.52,.31,.2,.14,.10,.06,.05,.035]
        detune=[-.003,.003]
    elif instr=="brass":
        a,r,d=.055,.10,.16
        coeff=[1,.72,.42,.24,.16,.08]
        detune=[0,.002]
    elif instr=="keys":
        a,r,d=.006,.16,1.6
        coeff=[1,.22,.11,.06,.025]
        detune=[0,.001]
    elif instr=="pluck":
        a,r,d=.004,.08,3.2
        coeff=[1,.44,.24,.12,.05]
        detune=[0]
    elif instr=="bass":
        a,r,d=.018,.08,.25
        coeff=[1,.31,.08,.04]
        detune=[0]
    else:
        a,r,d=.18,.23,.035
        coeff=[1,.24,.13,.06]
        detune=[-.004,.004]
    y=np.zeros(n,dtype=np.float32)
    for det in detune:
        # Integrate frequency including gentle vibrato instead of phase-resetting on every frame.
        vibrato=.0015*np.sin(2*np.pi*4.3*t) if instr in ("strings","pad","brass") else 0
        p=phase(f*(1+det+vibrato),n)
        for h,amp in enumerate(coeff,1):
            if f*(1+abs(det)+.002)*h>=RATE*.45:continue
            # Higher partials decay sooner in plucked instruments; brighter high-velocity timbre.
            decay=np.exp(-t*(h-1)*.6) if instr in ("keys","pluck") else 1
            weight=amp*(1 if h==1 else .5+.5*vel)
            y+=weight*np.sin(h*p+(.13*h if det!=0 else 0)).astype(np.float32)*decay
    y/=max(1,len(detune)*sum(coeff))
    return y*env(n,a,r,d)*(.12+.88*vel**1.5)

def drum(pitch,velocity,n,rng):
    t=np.arange(n,dtype=np.float32)/RATE
    vel=velocity/127
    if pitch in (36,41,45):
        f={36:53,41:78,45:108}[pitch]
        ph=2*np.pi*(f*t+f*.13*(1-np.exp(-t*24)))
        y=(.83*np.sin(ph)*np.exp(-t*(9 if pitch==36 else 7))+.17*band_noise(n,140,2600,rng)*np.exp(-t*35))
    elif pitch==38:
        y=.8*band_noise(n,650,8500,rng)*np.exp(-t*16)+.25*np.sin(2*np.pi*180*t)*np.exp(-t*22)
    else:
        y=.8*band_noise(n,3000,14000,rng)*np.exp(-t*(2.4 if pitch==49 else 5.5))
    return np.asarray(y,dtype=np.float32)*env(n,.002,.035,0)*vel

def vlq(x):
    if x<0 or x>0x0fffffff:raise ValueError("MIDI delta out of range")
    b=[x&127];x>>=7
    while x:b.insert(0,(x&127)|128);x>>=7
    return bytes(b)

def meta(kind,data): return bytes([255,kind])+vlq(len(data))+data

def midi_track(events,total):
    data=bytearray();last=0
    for tick,priority,payload in sorted(events,key=lambda e:(e[0],e[1])):
        data+=vlq(tick-last)+payload;last=tick
    data+=vlq(total-last)+b"\xff\x2f\x00"
    return b"MTrk"+struct.pack(">I",len(data))+data

def write_midi(path,total,tempo,tracks,sections):
    e=[(a,0,meta(81,us.to_bytes(3,"big"))) for a,us,_ in tempo.keys]
    e.extend((a,1,meta(6,label.encode("utf-8"))) for a,label in sections)
    alltracks=[midi_track(e,total)]
    for tr in tracks:
        c=tr["channel"];e=[(0,0,meta(3,tr["id"].encode("utf-8"))),
                              (0,1,bytes([0xb0|c,10,round((tr["pan"]+1)*63.5)]))]
        if c!=9:e.append((0,1,bytes([0xc0|c,INSTRUMENTS[tr["instrument"]]])))
        for a,b,p,v in tr["notes"]:
            e.extend([(a,3,bytes([0x90|c,p,v])),(b,2,bytes([0x80|c,p,0]))])
        alltracks.append(midi_track(e,total))
    path.write_bytes(b"MThd"+struct.pack(">IHHH",6,1,len(alltracks),PPQN)+b"".join(alltracks))

def write_wav(path,x):
    with wave.open(str(path),"wb") as w:
        w.setnchannels(2);w.setsampwidth(2);w.setframerate(RATE)
        for i in range(0,len(x),RATE):
            w.writeframes(np.round(np.clip(x[i:i+RATE],-1,1)*32767).astype("<i2").tobytes())

def render_score(score_path,out):
    score_path=Path(score_path).resolve();out=Path(out).resolve()
    score=json.loads(score_path.read_text(encoding="utf-8"))
    total,tempo,tracks,sections,seed=compile_score(score)
    if out.exists() and (not out.is_dir() or any(out.iterdir())):raise ValueError("output must be new or empty")
    n=round(tempo.seconds(total)*RATE)
    mix=np.zeros((n,2),dtype=np.float32);counts={}
    # Bounded offline note rendering; no per-sample Python iteration.
    for tr in tracks:
        pan=tr["pan"];g=10**(tr["gain_db"]/20)
        l=math.cos((pan+1)*math.pi/4)*g;r=math.sin((pan+1)*math.pi/4)*g
        for a,b,p,v in tr["notes"]:
            sa,sb=round(tempo.seconds(a)*RATE),round(tempo.seconds(b)*RATE)
            if sb<=sa:raise ValueError("note shorter than sample interval")
            rng=np.random.default_rng(int.from_bytes(hashlib.sha256(f"{seed}:{tr['id']}:{a}:{p}".encode()).digest()[:4],"little"))
            y=drum(p,v,sb-sa,rng) if tr["instrument"]=="percussion" else tonal(tr["instrument"],p,v,sb-sa,rng)
            mix[sa:sb,0]+=y*l;mix[sa:sb,1]+=y*r
        counts[tr["id"]]=len(tr["notes"])
    # Optional short stereo reflections; bounded, post-note, no claimed physical room acoustics.
    space=finite(score.get("space",0),"space",0,1)
    if space:
        dry=mix.copy()
        for delay,amount,flip in ((.043,.17,True),(.071,.13,False),(.137,.09,True),(.197,.07,False)):
            k=round(delay*RATE)
            if n>k:mix[k:]+=dry[:-k,::-1] * (space*amount) if flip else dry[:-k] * (space*amount)
        fade=min(n//2,round(.12*RATE))
        if fade: mix[-fade:]*=np.linspace(1,0,fade,dtype=np.float32)[:,None]
    peak=float(np.max(np.abs(mix)));master=min(1.,10**(-1.5/20)/max(peak,1e-12))
    mix*=master
    out.mkdir(parents=True,exist_ok=True)
    write_wav(out/"score.wav",mix)
    write_midi(out/"score.mid",total,tempo,tracks,sections)
    receipt={"duration":n/RATE,"frames":n,"sample_rate":RATE,"note_counts":counts,"sections":[{"name":label,"time":tempo.seconds(a)} for a,label in sections],
             "score_sha256":digest(score_path),"peak":float(np.max(np.abs(mix))),"master_gain":master,
             "outputs":{p.name:digest(p) for p in (out/"score.wav",out/"score.mid")}}
    (out/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
    return receipt

def transform_motif(notes,transpose=0,stretch=1,offset=0,velocity_scale=1):
    """Explicit original/user-authorized motif transformation; never supply protected notes."""
    out=[]
    for a,d,p,v in notes:
        pitch=[integer(x+transpose,"transposed pitch",24,96) for x in p] if isinstance(p,list) else integer(p+transpose,"transposed pitch",24,96)
        out.append([a*stretch+offset,d*stretch,pitch,max(1,min(127,round(v*velocity_scale)))])
    return out

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    sub=ap.add_subparsers(dest="cmd",required=True)
    sub.add_parser("inspect")
    r=sub.add_parser("render");r.add_argument("score");r.add_argument("--out",required=True)
    args=ap.parse_args()
    if args.cmd=="inspect":print(json.dumps({"instruments":list(INSTRUMENTS),"drum_notes":sorted(DRUMS),"ppqn":PPQN,"sample_rate":RATE,"composition":"agent-authored symbolic events","provider":"native synthetic instruments"},indent=2))
    else:print(json.dumps(render_score(args.score,args.out),indent=2))

if __name__=="__main__":main()
