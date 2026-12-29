"""Data-driven, deterministic sound-design primitives. NumPy only; no external assets."""
import math
import numpy as np

RATE = 48000
MODULES = ("additive", "fm", "band_noise", "modal", "engine")


def finite(value, name, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f"{name} must be in [{low}, {high}]")
    return float(value)


def curve(value, t, low, high, name):
    if not isinstance(value, list):
        return finite(value, name, low, high)
    if not value:
        raise ValueError(f"{name}: no keys")
    keys = []
    duration = len(t) / RATE
    for key in value:
        if not isinstance(key, list) or len(key) != 2:
            raise ValueError(f"{name}: key must be [time,value]")
        keys.append((finite(key[0], name+" time", 0, duration+0.5/RATE), finite(key[1], name, low, high)))
    if any(b[0] <= a[0] for a, b in zip(keys, keys[1:])):
        raise ValueError(f"{name}: times must increase")
    return np.interp(t, *zip(*keys)).astype(np.float32)


def phase(frequency, n):
    f = np.broadcast_to(frequency, (n,))
    # Phase at sample zero is zero; integrate the previous sample's frequency.
    result = np.empty(n, dtype=np.float64)
    result[0] = 0
    np.cumsum(f[:-1], dtype=np.float64, out=result[1:])
    result *= 2*np.pi/RATE
    return result


def adsr(t, spec):
    if not isinstance(spec, dict):
        raise ValueError("envelope must be object")
    duration = len(t)/RATE
    attack = finite(spec.get("attack", min(.01, duration/4)), "attack", 0, duration)
    decay = finite(spec.get("decay", 0), "decay", 0, duration)
    release = finite(spec.get("release", min(.02, duration/4)), "release", 0, duration)
    sustain = finite(spec.get("sustain", 1), "sustain", 0, 1)
    if attack+decay+release > duration+1e-10:
        raise ValueError("ADSR attack+decay+release exceeds cue")
    y = np.full(len(t), sustain, dtype=np.float32)
    if attack:
        mask = t < attack
        y[mask] = t[mask]/attack
    if decay:
        mask = (t >= attack) & (t < attack+decay)
        y[mask] = 1-(1-sustain)*(t[mask]-attack)/decay
    if release:
        mask = t >= duration-release
        y[mask] = sustain*np.maximum(0,(duration-t[mask]-1/RATE)/release)
    return y


def band_noise(n, low, high, rng):
    if not 0 <= low < high < RATE/2:
        raise ValueError("noise band must be ordered and below Nyquist")
    # Offline frequency-domain shaping. Raised-cosine band edge, no claim of causal realtime filtering.
    raw = rng.standard_normal(n).astype(np.float32)
    spectrum = np.fft.rfft(raw)
    frequencies = np.fft.rfftfreq(n, 1/RATE)
    transition = max(1., min(100., (high-low)/4))
    left = np.clip((frequencies-low)/transition,0,1) if low else np.ones_like(frequencies)
    right = np.clip((high-frequencies)/transition,0,1)
    spectrum *= (.5-.5*np.cos(np.pi*left))*(.5-.5*np.cos(np.pi*right))
    signal = np.fft.irfft(spectrum,n=n).astype(np.float32)
    # Reference a fixed RMS before final gain and avoid extreme narrow-band boosts.
    rms = float(np.sqrt(np.mean(signal**2)))
    return signal*min(4., .25/max(rms,1e-9))


def additive(t, frequency, harmonics):
    if not isinstance(harmonics,list) or not 1 <= len(harmonics) <= 32:
        raise ValueError("harmonics must be list of 1–32 amplitudes")
    amps = [finite(x,"harmonic amplitude",-1,1) for x in harmonics]
    if not any(amps):
        raise ValueError("all harmonic amplitudes zero")
    p = phase(frequency,len(t))
    y = np.zeros(len(t),dtype=np.float32)
    highest = float(np.max(frequency))
    for j,a in enumerate(amps,1):
        if not a: continue
        # Whole-layer guard avoids abrupt harmonic switching on an automated sweep.
        if highest*j >= RATE*.45:
            raise ValueError(f"harmonic {j}: exceeds safe frequency bound")
        y += a*np.sin(j*p).astype(np.float32)
    return y/max(1.,sum(abs(a) for a in amps))


def render_layer(layer,t,rng):
    kind=layer.get("type")
    n=len(t)
    if kind=="additive":
        f=curve(layer.get("frequency",110),t,10,10000,"frequency")
        y=additive(t,f,layer.get("harmonics",[1]))
    elif kind=="fm":
        f=curve(layer.get("frequency",220),t,10,8000,"frequency")
        ratio=finite(layer.get("ratio",1),"FM ratio",.1,10)
        index=curve(layer.get("index",1),t,0,8,"FM index")
        # Conservative approximate bandwidth guard; FM has infinite sidebands in theory.
        if float(np.max(f))*(1+ratio*(float(np.max(index))+3)) >= RATE*.45:
            raise ValueError("FM estimated bandwidth too high; reduce carrier, ratio or index")
        p=phase(f,n)
        y=np.sin(p+index*np.sin(p*ratio)).astype(np.float32)
    elif kind=="band_noise":
        low=finite(layer.get("low_hz",40),"low_hz",0,20000)
        high=finite(layer.get("high_hz",700),"high_hz",1,21600)
        y=band_noise(n,low,high,rng)
    elif kind=="modal":
        modes=layer.get("modes")
        if not isinstance(modes,list) or not 1<=len(modes)<=32:
            raise ValueError("modal modes must contain 1–32 entries")
        y=np.zeros(n,dtype=np.float32)
        total=0
        for m in modes:
            if not isinstance(m,dict): raise ValueError("mode must be object")
            f=finite(m.get("frequency"),"modal frequency",10,21600)
            a=finite(m.get("amplitude",.5),"modal amplitude",-1,1)
            t60=finite(m.get("t60",.5),"modal T60",.01,60)
            y+=a*np.sin(2*np.pi*f*t)*np.exp(-math.log(1000)*t/t60)
            total+=abs(a)
        y/=max(1.,total)
    elif kind=="engine":
        rpm=curve(layer.get("rpm",900),t,60,15000,"rpm")
        load=curve(layer.get("load",.3),t,0,1,"load")
        cylinders=layer.get("cylinders",4)
        if isinstance(cylinders,bool) or not isinstance(cylinders,int) or not 1<=cylinders<=16:
            raise ValueError("cylinders must be integer 1–16")
        # Ideal evenly spaced four-stroke ignition events; not a physical engine simulator.
        f=np.asarray(rpm)*cylinders/120.
        p=phase(f,n)
        y=np.zeros(n,dtype=np.float32)
        for j,a in enumerate([.52,.23,.12,.07,.04,.02],1):
            if float(np.max(f))*j >= RATE*.45: raise ValueError("engine harmonic exceeds safe frequency bound")
            weight=(1-load*.25) if j==1 else (.25+.75*load)
            y+=a*weight*np.sin(j*p)
        y=(y+.12*band_noise(n,80,1800,rng))*(.25+.75*load)
    else:
        raise ValueError("unknown synthesis module: "+str(kind))
    gain=curve(layer.get("gain_db",0),t,-90,6,"layer gain")
    y*=np.asarray(10**(gain/20),dtype=np.float32)
    y*=adsr(t,layer.get("envelope",{}))
    return y.astype(np.float32)


def render_patch(patch,n,seed):
    if isinstance(n,bool) or not isinstance(n,int) or not 1<=n<=RATE*60:
        raise ValueError("patch length must be 1 sample to 60 seconds; split longer cues")
    if not isinstance(patch,dict) or patch.get("schema")!=1:
        raise ValueError("unsupported synthesis patch schema")
    layers=patch.get("layers")
    if not isinstance(layers,list) or not 1<=len(layers)<=16:
        raise ValueError("patch requires 1–16 layers")
    t=np.arange(n,dtype=np.float32)/RATE
    y=np.zeros(n,dtype=np.float32)
    for index,layer in enumerate(layers):
        if not isinstance(layer,dict): raise ValueError("layer must be object")
        y+=render_layer(layer,t,np.random.default_rng(np.random.SeedSequence([seed, index])))
    if not np.isfinite(y).all(): raise ValueError("nonfinite patch output")
    return y


def analyze_signal(x,rate=RATE):
    """Per-window numerical features, not pitch recognition, tempo detection or mastering."""
    if x.ndim==1: x=x[:,None]
    if not len(x) or x.ndim!=2 or not np.isfinite(x).all(): raise ValueError("invalid analysis signal")
    result=[]
    for c in x.T:
        c=np.asarray(c,dtype=np.float64)
        rms=float(np.sqrt(np.mean(c*c)))
        peak=float(np.max(np.abs(c)))
        windowed=(c-np.mean(c))*np.hanning(len(c))
        power=np.abs(np.fft.rfft(windowed))**2
        freq=np.fft.rfftfreq(len(c),1/rate)
        total=float(np.sum(power))
        result.append({"sample_peak":peak,"rms":rms,"clipped_samples":int(np.count_nonzero(np.abs(c)>=32767/32768)),
                       "dominant_frequency_hz":float(freq[np.argmax(power)]) if total>1e-14 else None,
                       "spectral_centroid_hz":float(np.dot(freq,power)/total) if total>1e-14 else None})
    return result
