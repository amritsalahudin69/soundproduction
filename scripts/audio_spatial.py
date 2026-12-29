"""Offline moving-point-source acoustics. Caller owns time and world geometry."""
import argparse, json, math, wave
from pathlib import Path
import numpy as np
from audio_core import RATE, render, write_wav, sha
from audio_synthesis import finite

C = 343.0
MAX_SPEED = 100.0  # subsonic, ensures unique retarded solution
AXIS = {"x": 0, "y": 1, "z": 2}


def vec(v, label):
    if not isinstance(v, list) or len(v) != 3:
        raise ValueError(label + " must be [x,y,z]")
    return np.array([finite(q, label, -1000, 1000) for q in v], dtype=np.float64)


def trajectory(keys, duration):
    if not isinstance(keys, list) or not 1 <= len(keys) <= 10000:
        raise ValueError("trajectory requires 1–10000 keys")
    times, points = [], []
    for key in keys:
        if not isinstance(key, list) or len(key) != 2:
            raise ValueError("trajectory key must be [seconds,[x,y,z]]")
        t = finite(key[0], "trajectory time", 0, duration)
        p = vec(key[1], "position")
        if times and (t <= times[-1] or np.linalg.norm(p-points[-1])/(t-times[-1]) > MAX_SPEED):
            raise ValueError("trajectory order or speed exceeds 100 m/s")
        times.append(t); points.append(p)
    if times[0] != 0:
        raise ValueError("first trajectory key must be at zero")
    return np.array(times), np.array(points)


def position(track, t):
    times, pts = track
    return np.column_stack([np.interp(t, times, pts[:, i]) for i in range(3)])


def retard(source, listener_points, t, c=C, plane=None):
    """Solve t_emit = t_recv - |S(t_emit)-L(t_recv)|/c; image sources optional."""
    def at(u):
        p = position(source, u)
        if plane is not None:
            axis, loc = plane
            p[:, axis] = 2*loc-p[:, axis]
        return p
    u = t.copy()
    for _ in range(20):
        p = at(u)
        dist = np.linalg.norm(p-listener_points, axis=1)
        new = t-dist/c
        if np.max(np.abs(new-u)) < .01/RATE:
            u = new
            break
        u = new
    p = at(u)
    return u, p, np.linalg.norm(p-listener_points, axis=1)


def intersects(a, b, lo, hi):
    """Vectorized segment/AABB slab test, including boundary contacts."""
    direction = b-a
    parallel = np.abs(direction) < 1e-12
    safe = np.where(parallel, 1, direction)
    p, q = (lo-a)/safe, (hi-a)/safe
    near = np.where(parallel, -np.inf, np.minimum(p, q))
    far = np.where(parallel, np.inf, np.maximum(p, q))
    outside = np.any(parallel & ((a < lo) | (a > hi)), axis=1)
    return ~outside & (np.maximum(0, np.max(near,axis=1)) <= np.minimum(1,np.min(far,axis=1)))


def smooth(x, n):
    # Causal short moving average, no pre-echo on an initially clear route.
    z=np.concatenate(([0.],np.cumsum(np.pad(x, (n-1,0), mode="edge"),dtype=np.float64)))
    return (z[n:]-z[:-n])/n


def lowpass(x, cutoff=1000):
    # Causal windowed-sinc FIR (small 2.67 ms group delay).
    k = np.arange(257)-128
    h = 2*cutoff/RATE*np.sinc(2*cutoff/RATE*k)*np.hanning(len(k))
    h /= h.sum()
    return np.convolve(x,h,mode="full")[:len(x)]


def pan_signal(x, delta, distance, yaw):
    # y up, listener yaw=0 looks +z, right +x; simple stereo, not HRTF.
    right = np.array([math.cos(yaw),0,-math.sin(yaw)])
    pan = np.clip((delta@right)/np.maximum(distance,1e-9),-1,1)
    return np.column_stack((x*np.cos((pan+1)*np.pi/4),x*np.sin((pan+1)*np.pi/4)))


def room_tail(x, rt60, wet, seed):
    """Decorrelated synthetic diffuse tail, not a geometry-derived impulse response."""
    if not wet or not rt60:
        return x
    n = round(rt60*RATE)
    rng = np.random.default_rng(seed)
    out = x.copy()
    size = 1 << (len(x)+n-1).bit_length()
    for ch in range(2):
        h = rng.standard_normal(n)*10**(-3*np.arange(n)/max(1,n-1))
        h[:min(n,round(.025*RATE))] = 0
        h /= max(np.linalg.norm(h),1e-12)
        # Offline convolution; render interval clips tail at caller boundary.
        tail = np.fft.irfft(np.fft.rfft(x[:,ch],size)*np.fft.rfft(h,size),size)[:len(x)]
        out[:,ch] += wet*tail
    return out


def process(dry, duration, start, source, listener, yaw=0, c=C, obstacles=(), planes=(),
            rt60=0, wet=0, seed=0):
    count = round(duration*RATE)
    direct = np.zeros((count,2),dtype=np.float32)
    reflection = np.zeros_like(direct)
    blocked = np.zeros(count,dtype=np.float32)
    emission = np.arange(-1,len(dry)+1,dtype=np.float64)/RATE
    dry = np.pad(dry,(1,1))
    min_dist, max_dist = float("inf"), 0.
    for a in range(0,count,RATE):
        b = min(count,a+RATE)
        t = np.arange(a,b,dtype=np.float64)/RATE
        l = position(listener,t)
        u,p,d = retard(source,l,t,c)
        signal = np.interp(u-start, emission,dry,left=0,right=0)/np.maximum(1,d)
        direct[a:b] = pan_signal(signal,p-l,d,yaw)
        min_dist=min(min_dist,float(d.min()));max_dist=max(max_dist,float(d.max()))
        for lo,hi,transmission in obstacles:
            hit=intersects(l,p,lo,hi)
            blocked[a:b] = np.maximum(blocked[a:b], hit*(1-transmission))
        for axis,loc,coefficient in planes:
            v,image,dist = retard(source,l,t,c,(axis,loc))
            original = 2*loc-image[:,axis]
            same_side=(original-loc)*(l[:,axis]-loc)>0
            s=np.interp(v-start,emission,dry,left=0,right=0)*coefficient*same_side/np.maximum(1,dist)
            reflection[a:b] += pan_signal(s,image-l,dist,yaw)
    if np.any(blocked):
        blend=smooth(blocked,round(.01*RATE))
        # Fully blocked routes retain a small muffled component; transmission is an
        # artistic scalar, not a measured frequency-dependent wall material.
        for ch in range(2):
            direct[:,ch] = direct[:,ch]*(1-blend)+.15*blend*lowpass(direct[:,ch])
    x=direct+reflection
    return room_tail(x,rt60,wet,seed), {"min_distance_m":min_dist,"max_distance_m":max_dist,
           "occluded_samples":int(np.count_nonzero(blocked)), "reflection_paths":len(planes)}


def load_mono(path):
    with wave.open(str(path),"rb") as w:
        if (w.getnchannels(),w.getsampwidth(),w.getframerate()) != (1,2,RATE):
            raise ValueError("dry source must be mono 48 kHz PCM16 WAV")
        if not 1<=w.getnframes()<=180*RATE:
            raise ValueError("dry source duration exceeds bounds")
        x=np.frombuffer(w.readframes(w.getnframes()),dtype="<i2").astype(np.float32)/32768
    return x


def render_scene(scene_path, out):
    path=Path(scene_path).resolve()
    scene=json.loads(path.read_text(encoding="utf-8"))
    if scene.get("schema") != 1: raise ValueError("unsupported spatial schema")
    duration=finite(scene["duration"],"duration",.01,180)
    duration=round(duration*RATE)/RATE
    c=finite(scene.get("speed_of_sound",C),"speed of sound",300,380)
    listener=trajectory(scene["listener"]["position"],duration)
    yaw=math.radians(finite(scene["listener"].get("yaw_deg",0),"yaw",-360,360))
    rt60=finite(scene.get("rt60",0),"RT60",0,4)
    wet=finite(scene.get("wet",0),"wet",0,.8)
    if wet and not rt60: raise ValueError("wet requires positive RT60")
    if 0<rt60<=.03: raise ValueError("RT60 must exceed 30ms")
    obstacles=[]
    for o in scene.get("obstacles",[]):
        lo,hi=vec(o["min"],"box min"),vec(o["max"],"box max")
        if np.any(lo>=hi): raise ValueError("obstacle box must have positive extent")
        obstacles.append((lo,hi,finite(o.get("transmission",.1),"transmission",0,1)))
    planes=[]
    for p in scene.get("reflections",[]):
        if p["axis"] not in AXIS: raise ValueError("invalid reflector axis")
        planes.append((AXIS[p["axis"]],finite(p["position"],"plane",-1000,1000),finite(p["coefficient"],"reflection",0,.9)))
    sources=scene["sources"]
    if not 1<=len(sources)<=32 or len(obstacles)>16 or len(planes)>6:
        raise ValueError("source/obstacle/reflector count outside bounds")
    prepared=[];ids=set()
    for s in sources:
        sid=s["id"]
        if not isinstance(sid,str) or not sid or sid in ids: raise ValueError("source IDs must be unique")
        ids.add(sid)
        asset=(path.parent/s["path"]).resolve()
        dry=load_mono(asset)
        digest=sha(asset)
        if s.get("sha256",digest)!=digest: raise ValueError("dry asset hash mismatch")
        start=finite(s.get("start",0),"source onset",0,duration)
        if start+len(dry)/RATE>duration+1e-9: raise ValueError("dry source exceeds caller duration")
        gain=finite(s.get("gain_db",0),"source gain",-60,0)
        stem=s.get("stem","sfx")
        if stem not in ("sfx","ambience"):raise ValueError("spatial pipeline supports SFX/ambience only")
        prepared.append((sid,asset,dry,digest,start,gain,stem,trajectory(s["position"],duration)))
    out=Path(out).resolve()
    if out.exists() and (not out.is_dir() or any(out.iterdir())):raise ValueError("output must be new or empty")
    out.mkdir(parents=True,exist_ok=True)
    cues=[]; evidence=[]
    for idx,(sid,asset,dry,digest,start,gain,stem,track) in enumerate(prepared):
        x,stats=process(dry,duration,start,track,listener,yaw,c,obstacles,planes,rt60,wet,idx)
        x *= 10**(gain/20)
        # Keep asset PCM headroom, restore its scale in existing mixer when possible.
        scale=min(1,.98/max(float(np.max(np.abs(x))),1e-12))
        if scale<10**(-12/20):raise ValueError("spatial source exceeds safe headroom; reduce gain")
        name=f"source-{idx:02}.wav";write_wav(out/name,x*scale)
        cues.append(dict(id=sid,kind="asset",path=name,sha256=sha(out/name),stem=stem,start=0,end=duration,
                         gain_db=-20*math.log10(scale),pan=0,distance=1,fade_in=0,fade_out=0))
        evidence.append(dict(id=sid,dry_sha256=digest,**stats))
    plan=dict(schema=1,duration=duration,cues=cues)
    plan_path=out/"audio_plan.json";plan_path.write_text(json.dumps(plan,indent=2),encoding="utf-8")
    report=render(plan_path,out/"audio",True)
    receipt={"scene_sha256":sha(path),"speed_of_sound":c,"sources":evidence,"mix":report}
    (out/"spatial_receipt.json").write_text(json.dumps(receipt,indent=2),encoding="utf-8")
    return receipt


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("scene");p.add_argument("--out",required=True)
    args=p.parse_args()
    print(json.dumps(render_scene(args.scene,args.out),indent=2))
