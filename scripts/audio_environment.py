"""Offline procedural environment and contact sound, driven by caller time and parameters."""
import math
import hashlib
import numpy as np
from audio_synthesis import RATE, finite, curve, phase, band_noise

MODELS=("wind","rain","water","fire","contacts","friction")
# Stylized coefficients: (resonance Hz, amplitude, decay T60 seconds), noise band, roughness.
# These are not measured impulse responses.
MATERIALS={
    "wood": ([(180,.65,.24),(410,.42,.15),(970,.18,.09)],(100,1900),.45),
    "metal": ([(430,.65,.85),(1117,.46,.62),(2443,.22,.24)],(300,7000),.30),
    "glass": ([(780,.55,.65),(1910,.44,.44),(3620,.23,.24)],(800,10000),.25),
    "stone": ([(240,.52,.13),(810,.32,.08),(1850,.16,.04)],(180,5000),.65),
    "soil": ([(72,.62,.12),(160,.25,.07)],(80,1000),.70),
    "gravel": ([(170,.35,.08),(620,.26,.05),(2040,.15,.035)],(300,6500),.90),
    "snow": ([(95,.22,.08),(260,.12,.045)],(250,4200),.80),
    "water": ([(120,.30,.14),(340,.24,.09),(640,.12,.05)],(250,3500),.55),
}


def smooth_random(t,hz,rng):
    end=float(t[-1])
    x=np.arange(math.ceil(end*hz)+2)/hz
    return np.interp(t,x,rng.uniform(0,1,len(x))).astype(np.float32)


def gate(n,attack=.007,release=.012):
    env=np.ones(n,dtype=np.float32)
    a=min(n//2,round(attack*RATE));b=min(n//2,round(release*RATE))
    if a: env[:a]=np.linspace(0,1,a)
    if b: env[-b:]=np.linspace(1,0,b)
    return env


def transient_events(n,rate,strength,rng,kind):
    """Nonhomogeneous Poisson process using bounded thinning at sample resolution."""
    rate=np.broadcast_to(rate,(n,))
    strength=np.broadcast_to(strength,(n,))
    max_rate=float(np.max(rate))
    out=np.zeros(n,dtype=np.float32)
    if max_rate<=0: return out,0
    # Draw a Poisson count and uniform candidates; thinning implements varying density.
    count=rng.poisson(max_rate*n/RATE)
    if count>30000: raise ValueError("event density exceeds bounded render capacity")
    if not count: return out,0
    times=rng.integers(0,n,size=count)
    times=np.sort(times[rng.random(count)<rate[times]/max_rate])
    if kind=="rain": f=(1700,2800,3800); tau=(.0025,.004,.006); noise=.5
    elif kind=="fire": f=(900,1800,3700); tau=(.003,.007,.013);noise=.75
    else: f=(200,470,890);tau=(.008,.013,.023);noise=.24
    # Multiple reusable stochastic kernels, unequal event strength; no sample library.
    kernels=[]
    for j in range(9):
        k=j%3
        size=max(8,round(tau[k]*6*RATE));tt=np.arange(size)/RATE
        hz=f[k]*rng.uniform(.85,1.15)
        wave=(np.sin(2*np.pi*hz*tt)*(1-noise)+rng.uniform(-1,1,size)*noise)*np.exp(-tt/tau[k])
        wave[:min(12,size)]*=np.linspace(0,1,min(12,size))
        kernels.append(wave.astype(np.float32))
    for a in times:
        wave=kernels[int(rng.integers(0,len(kernels)))]
        length=min(n-a,len(wave))
        amp=float(strength[a])*float(rng.uniform(.3,1))
        out[a:a+length]+=amp*wave[:length]
    return out,len(times)


def weather(model,t,rng):
    n=len(t);kind=model["type"]
    intensity=curve(model.get("intensity",.5),t,0,1,"intensity")
    density=curve(model.get("density",.5),t,0,1,"density")
    turbulence=curve(model.get("turbulence",.35),t,0,1,"turbulence")
    gust=(1-turbulence)+turbulence*(.35+1.3*smooth_random(t,.7,rng))
    if kind=="wind":
        base=.70*band_noise(n,35,490,rng)+.25*band_noise(n,420,2300,rng)
        high=band_noise(n,1200,4600,rng)
        y=(base+.18*density*high)*gust*intensity
        count=0
    elif kind=="rain":
        base=(.25*band_noise(n,300,1800,rng)+.46*band_noise(n,1800,9300,rng))*intensity*(.3+.7*density)
        drops,count=transient_events(n,220*density*intensity,.17*intensity,rng,"rain")
        y=(base+drops)*gust
    elif kind=="water":
        flow=curve(model.get("flow",.5),t,0,1,"flow")
        low=.68*band_noise(n,30,450,rng)
        hiss=.45*band_noise(n,400,5500,rng)*(.2+.8*flow)
        # Advected, irregular wave envelope follows evolving flow, not a fixed loop.
        p=phase(.18+.75*flow,n)
        wave=.6+.25*np.sin(p)+.15*smooth_random(t,1.7,rng)
        bubbles,count=transient_events(n,55*density*flow*intensity,.18*intensity,rng,"water")
        y=((low+hiss)*wave*intensity+bubbles)*gust
    elif kind=="fire":
        base=(.35*band_noise(n,65,600,rng)+.22*band_noise(n,600,3000,rng))*intensity
        pops,count=transient_events(n,35*density*intensity,.32*intensity,rng,"fire")
        y=(base+pops)*gust
    else: raise ValueError("unknown environment model")
    return np.asarray(y,dtype=np.float32)*gate(n),{"generated_transients":int(count)}


def material(name):
    if name not in MATERIALS: raise ValueError("unsupported material: "+str(name))
    return MATERIALS[name]


def contact_events(model,t,rng):
    n=len(t);out=np.zeros(n,dtype=np.float32);events=model.get("events")
    if not isinstance(events,list) or not 1<=len(events)<=256: raise ValueError("contacts require 1–256 explicit events")
    evidence=[];seen=set()
    event_seed=int(rng.integers(0,2**32,dtype=np.uint64))
    for e in events:
        if not isinstance(e,dict): raise ValueError("contact event must be object")
        eid=e.get("id")
        if not isinstance(eid,str) or not eid.strip() or eid in seen: raise ValueError("unique contact id required")
        seen.add(eid)
        event_rng=np.random.default_rng(int.from_bytes(hashlib.sha256(f"{event_seed}:{eid}".encode()).digest()[:4],"little"))
        object_id=e.get("object_id")
        if object_id is not None and (not isinstance(object_id,str) or not object_id.strip()):
            raise ValueError("object_id must be nonempty string")
        time=finite(e.get("time"),"contact time",0,n/RATE)
        a=round(time*RATE)
        if a>=n: raise ValueError("contact onset outside cue")
        action=e.get("action","impact")
        if action not in ("impact","step"): raise ValueError("contact action must be impact or step")
        name=e.get("material")
        modes,band,default_rough=material(name)
        strength=finite(e.get("strength",.6),"strength",0,1)
        mass=finite(e.get("mass_kg",1),"mass_kg",.001,10000)
        velocity=finite(e.get("velocity_mps",1),"velocity_mps",0,100)
        scale=finite(e.get("resonance_scale",1),"resonance_scale",.25,4)
        damping=finite(e.get("decay_scale",1),"decay_scale",.25,4)
        roughness=finite(e.get("roughness",default_rough),"roughness",0,1)
        if max(f for f,_,_ in modes)*scale>=RATE*.45: raise ValueError("material mode exceeds safe band")
        # Bounded perceptual energy mapping, not calibrated SPL or collision solver.
        energy=.5*mass*velocity*velocity
        gain=strength*min(1.,math.log1p(energy)/math.log1p(8.))
        length=min(n-a,round(RATE*max(.15,min(3.,max(t60 for _,_,t60 in modes)*damping))))
        tt=np.arange(length,dtype=np.float32)/RATE
        y=np.zeros(length,dtype=np.float32)
        for freq,amp,t60 in modes:
            y+=amp*np.sin(2*np.pi*freq*scale*tt)*np.exp(-math.log(1000)*tt/(t60*damping))
        noise_tau=(.035 if action=="step" else .009)*damping
        texture=band_noise(length,*band,event_rng)*np.exp(-tt/noise_tau)
        if action=="step":
            # heel/toe secondary scuff, anchored to this event; no automatic footstep scheduling.
            texture+=.45*band_noise(length,*band,event_rng)*np.exp(-((tt-.075)/.025)**2)
        y=((1-.45*roughness)*y+.75*roughness*texture)*gain
        y*=gate(length,attack=.001,release=.008)
        out[a:a+length]+=y
        evidence.append({"id":eid,"action":action,"material":name,"sample_start":a,"sample_end":a+length,
                         "energy_proxy":energy,"gain":gain,"object_id":object_id})
    return out,{"events":evidence}


def friction(model,t,rng):
    n=len(t);name=model.get("material");_,band,rough=material(name)
    speed=curve(model.get("speed_mps",.5),t,0,40,"speed_mps")
    pressure=curve(model.get("pressure",.5),t,0,1,"pressure")
    roughness=curve(model.get("roughness",rough),t,0,1,"roughness")
    speed_norm=np.minimum(1,np.sqrt(np.asarray(speed)/4))
    # Repeated surface asperities modulate texture; speed zero produces silence.
    p=phase(3+20*np.asarray(speed),n)
    textured=band_noise(n,*band,rng)
    y=textured*(.35+.65*roughness)*speed_norm*np.asarray(pressure)*(.75+.25*np.sin(p))
    return np.asarray(y,dtype=np.float32)*gate(n),{"material":name}


def render_procedural(model,n,seed):
    if not isinstance(n,int) or isinstance(n,bool) or not 1<=n<=RATE*60:
        raise ValueError("procedural cue length must be 1 sample to 60 seconds")
    if not isinstance(model,dict) or model.get("schema")!=1: raise ValueError("unsupported procedural model schema")
    kind=model.get("type")
    if kind not in MODELS: raise ValueError("unknown procedural model: "+str(kind))
    t=np.arange(n,dtype=np.float32)/RATE
    rng=np.random.default_rng(seed)
    if kind=="contacts": y,details=contact_events(model,t,rng)
    elif kind=="friction": y,details=friction(model,t,rng)
    else: y,details=weather(model,t,rng)
    if not np.isfinite(y).all(): raise ValueError("nonfinite procedural output")
    return y.astype(np.float32),{"model":kind,**details}
