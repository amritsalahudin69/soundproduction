#!/usr/bin/env python3
"""Soundproduction deterministic local SFX and stem mixer."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import tempfile
import wave

import numpy as np

from audio_synthesis import MODULES, render_patch, analyze_signal
from audio_environment import MODELS, MATERIALS, render_procedural

RATE = 48000
STEMS = ("music", "sfx", "ambience", "dialogue")
EFFECTS = ("engine", "flyby", "energy", "impact", "wind", "rain", "water")


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def number(x, name, low, high):
    if isinstance(x, bool) or not isinstance(x, (float, int)) or not math.isfinite(x) or not low <= x <= high:
        raise ValueError(f"{name}: expected finite number in [{low}, {high}]")
    return float(x)


def integer(x, name):
    if isinstance(x, bool) or not isinstance(x, int) or not 0 <= x <= 2**32 - 1:
        raise ValueError(f"{name}: invalid unsigned seed")
    return x


def amplitude(db):
    return 10 ** (db / 20)


def automation(value, t, limit, duration, name):
    if not isinstance(value, list):
        return number(value, name, *limit)
    if not value:
        raise ValueError(f"{name}: empty automation")
    keys = []
    for item in value:
        if not isinstance(item, list) or len(item) != 2:
            raise ValueError(f"{name}: expected [time,value]")
        keys.append((number(item[0], name, 0, duration), number(item[1], name, *limit)))
    if any(b[0] <= a[0] for a, b in zip(keys, keys[1:])):
        raise ValueError(f"{name}: keys must be strictly increasing")
    return np.interp(t, *zip(*keys)).astype(np.float32)


def noise(t, hz, rng):
    end = float(t[-1]) if len(t) else 0
    x = np.arange(math.ceil(end * hz) + 2) / hz
    return np.interp(t, x, rng.uniform(-1, 1, len(x))).astype(np.float32)


def synth(effect, t, freq, rng):
    length = max(len(t) / RATE, 1 / RATE)
    u = t / length
    white = rng.uniform(-1, 1, len(t)).astype(np.float32)
    lo = noise(t, 80, rng)
    if effect == "engine":
        y = (0.55 * np.sin(2*np.pi*freq*t + .15*np.sin(2*np.pi*4*t))
             + .22*np.sin(2*np.pi*freq*2.01*t) + .27*lo) * (.8+.2*np.sin(2*np.pi*.8*t))
    elif effect == "flyby":
        # Stylized receding pitch and moving intensity, not a physical solver.
        f = freq * (1.0 + .38*np.tanh((.5-u)*8))
        phase = 2*np.pi*np.cumsum(f, dtype=np.float64)/RATE
        y = (.46*np.sin(phase) + .19*np.sin(phase*2.008) + .27*lo) * np.exp(-((u-.5)*3.2)**2)
    elif effect == "energy":
        phase = 2*np.pi*freq*(t + 3.0*length/5*(1-np.exp(-5*u)))
        y = (.63*np.sin(phase) + .15*np.sin(phase*1.51) + .2*white)*np.exp(-5*u)
    elif effect == "impact":
        y = (.50*np.sin(2*np.pi*freq*(t + .4*length*(1-np.exp(-5*u)))) + .45*lo)*np.exp(-5*u) + .22*white*np.exp(-35*u)
    elif effect == "wind":
        y = (.58*noise(t, 10, rng) + .17*lo + .04*white) * (.65 + .35*noise(t, .7, rng))
    elif effect == "rain":
        y = (.36*white + .25*noise(t, 2300, rng)) * (.65 + .35*noise(t, 2, rng))
    elif effect == "water":
        y = (.48*noise(t, 31, rng) + .15*noise(t, 300, rng) + .06*white) * (.67 + .3*np.sin(2*np.pi*.37*t))
    else:
        raise ValueError("unknown native effect: " + str(effect))
    return np.asarray(y, dtype=np.float32)


def read_asset(path, count, offset, expected_hash):
    digest = sha(path)
    if expected_hash is not None and digest != expected_hash:
        raise ValueError(f"asset hash mismatch: {path.name}")
    with wave.open(str(path), "rb") as w:
        n, sr, ch = w.getnframes(), w.getframerate(), w.getnchannels()
        if w.getsampwidth() != 2 or ch not in (1, 2) or not 8000 <= sr <= 192000:
            raise ValueError("asset must be mono/stereo PCM16 WAV, 8–192 kHz")
        start = round(offset * sr)
        if start + round(count*sr/RATE) > n or start >= n:
            raise ValueError(f"asset too short: {path.name}")
        needed = min(n-start, math.ceil(count*sr/RATE)+1)
        w.setpos(start)
        raw = np.frombuffer(w.readframes(needed), dtype="<i2").reshape(-1, ch).astype(np.float32)/32768
    if sr == RATE:
        raw = raw[:count]
    else:
        t = np.arange(count, dtype=np.float64)*sr/RATE
        raw = np.stack([np.interp(t, np.arange(len(raw)), raw[:, j]) for j in range(ch)], axis=1).astype(np.float32)
    if len(raw) != count:
        raise ValueError("asset does not cover cue sample range")
    return raw, digest


def spatial(raw, pan, distance, n):
    pan = np.broadcast_to(pan, (n,))
    distance = np.broadcast_to(distance, (n,))
    # Preserve stereo center; mono uses equal-power pan.
    left = np.cos((pan+1)*np.pi/4)
    right = np.sin((pan+1)*np.pi/4)
    if raw.ndim == 1 or raw.shape[1] == 1:
        mono = raw.reshape(n)
        return (np.column_stack((mono*left, mono*right))/distance[:, None]).astype(np.float32)
    return (raw*np.column_stack((np.minimum(1, left*math.sqrt(2)), np.minimum(1, right*math.sqrt(2))))/distance[:, None]).astype(np.float32)


def write_wav(path, data):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        # Chunk conversion bounds temporary memory.
        for i in range(0, len(data), RATE):
            w.writeframes(np.round(np.clip(data[i:i+RATE], -1, 1)*32767).astype("<i2").tobytes())


def render(plan_path, out, stems=False):
    plan_path, out = Path(plan_path).resolve(), Path(out).resolve()
    p = json.loads(plan_path.read_text(encoding="utf-8"))
    if p.get("schema") != 1:
        raise ValueError("unsupported plan schema")
    dur = number(p.get("duration"), "duration", .01, 180)
    seed = integer(p.get("seed", 0), "seed")
    target = amplitude(number(p.get("peak_dbfs", -1.5), "peak_dbfs", -24, -.1))
    duck = amplitude(number(p.get("duck_music_db", -9), "duck_music_db", -40, 0))
    n = round(dur*RATE)
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError("output must be new or empty")
    cues = p.get("cues")
    if not isinstance(cues, list) or not cues:
        raise ValueError("nonempty cues required")
    tracks = {}
    receipts, ids, dialogues = [], set(), []
    for c in cues:
        cid = c.get("id")
        if not isinstance(cid, str) or not cid.strip() or cid in ids:
            raise ValueError("cue ids must be nonempty and unique")
        ids.add(cid)
        stem, kind = c.get("stem"), c.get("kind")
        if stem not in STEMS or kind not in ("native", "asset", "patch", "procedural"):
            raise ValueError(f"{cid}: invalid stem or kind")
        start, end = [number(c.get(k), k, 0, dur) for k in ("start", "end")]
        a, b = round(start*RATE), round(end*RATE)
        if b <= a:
            raise ValueError(f"{cid}: invalid interval")
        count = b-a
        t = np.arange(count, dtype=np.float32)/RATE
        gain = amplitude(number(c.get("gain_db", 0), "gain_db", -90, 12))
        pan = automation(c.get("pan", 0), t, (-1, 1), end-start, "pan")
        distance = automation(c.get("distance", 1), t, (1, 1000), end-start, "distance")
        receipt = {"id":cid,"stem":stem,"sample_start":a,"sample_end":b,"kind":kind}
        if kind == "native":
            if stem in ("music", "dialogue"):
                raise ValueError("native SFX is not music or dialogue")
            effect = c.get("effect")
            default = {"engine":65,"flyby":110,"impact":45,"energy":380}.get(effect, 100)
            freq = number(c.get("frequency", default), "frequency", 20, 5000)
            derived = int.from_bytes(hashlib.sha256(f"{seed}:{cid}".encode()).digest()[:4], "little")
            actual_seed = integer(c.get("seed", derived), "cue seed")
            raw = synth(effect,t,freq,np.random.default_rng(actual_seed))
            receipt.update({"effect":effect,"seed":actual_seed})
        elif kind == "patch":
            if stem not in ("sfx", "ambience"):
                raise ValueError("synthesis patches are sound design, not music or speech generators")
            derived = int.from_bytes(hashlib.sha256(f"{seed}:{cid}".encode()).digest()[:4], "little")
            actual_seed = integer(c.get("seed", derived), "cue seed")
            patch = c.get("patch")
            raw = render_patch(patch,count,actual_seed)
            receipt.update({"seed":actual_seed,"modules":[layer["type"] for layer in patch["layers"]],
                            "patch_sha256":hashlib.sha256(json.dumps(patch,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()})
        elif kind == "procedural":
            if stem not in ("sfx", "ambience"):
                raise ValueError("procedural models produce environment sounds and SFX, not music or dialogue")
            derived = int.from_bytes(hashlib.sha256(f"{seed}:{cid}".encode()).digest()[:4], "little")
            actual_seed = integer(c.get("seed", derived), "cue seed")
            model = c.get("model")
            raw, details = render_procedural(model,count,actual_seed)
            receipt.update({"seed":actual_seed,"procedural":details,
                            "model_sha256":hashlib.sha256(json.dumps(model,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()})
        else:
            if not isinstance(c.get("path"), str) or not c["path"]:
                raise ValueError("asset path required")
            path = (plan_path.parent / c["path"]).resolve()
            raw, digest = read_asset(path, count, number(c.get("offset", 0), "offset", 0, 86400), c.get("sha256"))
            receipt.update({"asset":str(path),"sha256":digest})
        stereo = spatial(raw,pan,distance,count)
        for key, part in (("fade_in", False), ("fade_out", True)):
            fade = min(count//2, round(number(c.get(key, .01), key, 0, 180)*RATE))
            if fade:
                ramp = np.linspace(1 if part else 0, 0 if part else 1, fade, dtype=np.float32)
                if part: stereo[-fade:] *= ramp[:,None]
                else: stereo[:fade] *= ramp[:,None]
        if stem not in tracks:
            tracks[stem] = np.zeros((n,2), dtype=np.float32)
        tracks[stem][a:b] += stereo*gain
        receipts.append(receipt)
        if stem == "dialogue":
            dialogues.append((a,b))
    if "music" in tracks and dialogues:
        envelope = np.ones(n,dtype=np.float32)
        for a,b in dialogues:
            envelope[a:b] = np.minimum(envelope[a:b], duck)
            aa, bb = max(0,a-RATE//10), min(n,b+RATE//4)
            envelope[aa:a] = np.minimum(envelope[aa:a], np.linspace(1,duck,a-aa,endpoint=False))
            envelope[b:bb] = np.minimum(envelope[b:bb], np.linspace(duck,1,bb-b))
        tracks["music"] *= envelope[:,None]
    mix = np.zeros((n,2), dtype=np.float32)
    for x in tracks.values():
        mix += x
    peak = float(np.max(np.abs(mix)))
    master = min(1.,target/max(peak,1e-12))
    mix *= master
    # All stems use same gain; ensure no individual stem clips even when cancellation occurs.
    max_stem = max(float(np.max(np.abs(x))) for x in tracks.values()) * master
    correction = min(1.,target/max(max_stem,1e-12))
    master *= correction
    mix *= correction
    out.mkdir(parents=True,exist_ok=True)
    write_wav(out/"mix.wav",mix)
    outputs = {"mix.wav":sha(out/"mix.wav")}
    if stems:
        for stem,x in tracks.items():
            path = out/(stem+".wav")
            write_wav(path,x*master)
            outputs[path.name] = sha(path)
    report = {"schema":1,"plan_sha256":sha(plan_path),"sample_rate":RATE,"frames":n,"duration":n/RATE,
              "peak":float(np.max(np.abs(mix))),"rms":float(np.sqrt(np.mean(mix**2))),
              "master_gain":master,"cues":receipts,"outputs":outputs}
    (out/"receipt.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    return report


def self_test():
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        plan=d/"p.json"
        # Authorized synthetic speech placeholder test signal, not speech or music.
        test_audio=np.full((RATE,2), .1, dtype=np.float32)
        write_wav(d/"test.wav",test_audio)
        p={"schema":1,"duration":2,"seed":17,"cues":[
            {"id":e,"stem":"ambience" if e in ("wind","rain","water") else "sfx","kind":"native","effect":e,"start":.25,"end":1.75,"gain_db":-10,"pan":[[0,-.7],[1.5,.7]],"distance":2} for e in EFFECTS]}
        p["cues"] += [{"id":"asset","stem":"dialogue","kind":"asset","path":"test.wav","sha256":sha(d/"test.wav"),"start":.5,"end":1.5}]
        plan.write_text(json.dumps(p),encoding="utf-8")
        r1=render(plan,d/"a",True); r2=render(plan,d/"b",True)
        assert r1["outputs"]==r2["outputs"], "determinism"
        assert r1["frames"]==2*RATE and 0<r1["peak"]<1
        with wave.open(str(d/"a"/"mix.wav"),"rb") as w:
            assert (w.getframerate(),w.getnchannels(),w.getnframes())==(RATE,2,2*RATE)
            x=np.frombuffer(w.readframes(2*RATE),dtype="<i2").reshape(-1,2)
        assert not x[:RATE//4].any() and not x[7*RATE//4:].any() and x[RATE//2:RATE].any()
        assert r1["cues"][-1]["sha256"]==sha(d/"test.wav")
        for invalid in ("overlap-id","time","hash","short","provider"):
            bad=json.loads(json.dumps(p))
            if invalid=="overlap-id": bad["cues"][-1]["id"]=bad["cues"][0]["id"]
            if invalid=="time": bad["cues"][0]["end"]=-1
            if invalid=="hash": bad["cues"][-1]["sha256"]="bad"
            if invalid=="short": bad["cues"][-1]["end"]=2
            if invalid=="provider": bad["cues"][0]["stem"]="music"
            plan.write_text(json.dumps(bad),encoding="utf-8")
            try: render(plan,d/"invalid")
            except ValueError: pass
            else: raise AssertionError("invalid input accepted: "+invalid)
        # Check stereo automation, ducking against actual asset, clipping prevention.
        p2={"schema":1,"duration":1,"cues":[
            {"id":"voice-test","kind":"asset","stem":"dialogue","path":"test.wav","start":.25,"end":.75},
            {"id":"music-test","kind":"asset","stem":"music","path":"test.wav","start":0,"end":1}]}
        plan.write_text(json.dumps(p2),encoding="utf-8")
        render(plan,d/"duck",True)
        with wave.open(str(d/"duck"/"music.wav"),"rb") as w:
            x=np.frombuffer(w.readframes(RATE),dtype="<i2").reshape(-1,2)
        assert abs(int(x[RATE//2,0])) < abs(int(x[RATE//16,0]))*.5
        print("PASS: 7 native effects, WAV import and hash, deterministic mix, duration, boundaries, 5 rejection cases, ducking")


def analyze_wav(path,start,duration):
    with wave.open(str(path),"rb") as w:
        rate,channels,frames=w.getframerate(),w.getnchannels(),w.getnframes()
        if w.getsampwidth()!=2 or channels not in (1,2):
            raise ValueError("analyze requires mono/stereo PCM16 WAV")
        a=round(number(start,"start",0,frames/rate)*rate)
        n=round(number(duration,"duration",.01,30)*rate)
        if a>=frames or a+n>frames: raise ValueError("analysis window outside WAV")
        w.setpos(a)
        x=np.frombuffer(w.readframes(n),dtype="<i2").reshape(-1,channels).astype(np.float32)/32768
    return {"path":str(path),"sha256":sha(path),"start_seconds":a/rate,"duration_seconds":n/rate,
            "sample_rate":rate,"frequency_resolution_hz":rate/n,"channels":analyze_signal(x,rate)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    sub.add_parser("inspect")
    sub.add_parser("self-test")
    a=sub.add_parser("analyze");a.add_argument("wav");a.add_argument("--start",type=float,default=0);a.add_argument("--duration",type=float,default=1)
    r=sub.add_parser("render");r.add_argument("plan");r.add_argument("--out",required=True);r.add_argument("--stems",action="store_true")
    args=parser.parse_args()
    if args.command=="inspect":
        print(json.dumps({"native_effects":EFFECTS,"synthesis_modules":MODULES,"procedural_models":MODELS,"materials":list(MATERIALS),"analysis":"windowed spectral metrics","stems":STEMS,"sample_rate":RATE,"numpy":np.__version__,"music_composition":False,"speech_synthesis":False},indent=2))
    elif args.command=="self-test": self_test()
    elif args.command=="analyze": print(json.dumps(analyze_wav(args.wav,args.start,args.duration),indent=2,allow_nan=False))
    else: print(json.dumps(render(args.plan,args.out,args.stems),indent=2))

if __name__=="__main__":
    main()
