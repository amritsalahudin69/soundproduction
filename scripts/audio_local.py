"""Optional local voice and sampled-instrument renderers; no network at render time."""
import argparse, hashlib, importlib.metadata, json, sys, tempfile, time, wave
from pathlib import Path

MANIFEST = Path(__file__).with_name('voicepacks.json')

def sha(p):
    with Path(p).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def packs():
    return json.loads(MANIFEST.read_text(encoding='utf-8'))['voices']

def version(name):
    try: return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError: return None

def check_model(voice, cache):
    entry = packs()[voice]; cache = Path(cache).expanduser().resolve()
    paths = [cache / x['name'] for x in entry['files']]
    for path, info in zip(paths, entry['files']):
        if not path.is_file() or path.stat().st_size != info['size'] or sha(path) != info['sha256']:
            raise ValueError(f'Voice pack missing or corrupt: {path.name}; run setup install-voice explicitly')
    return paths, entry

def list_voices(cache):
    result=[]
    for name, entry in packs().items():
        try: check_model(name,cache); status='VERIFIED_FILES'
        except ValueError: status='MISSING_OR_CORRUPT'
        result.append(dict(id=name,language=entry['language'],speakers=entry['speakers'],status=status,license_note=entry['license_note']))
    return result

def speak(voice, cache, text, speaker, out, research_only=False, custom=None, authorized=False):
    from piper_tts import PiperVoice
    if custom is None:
        paths, entry = check_model(voice,cache)
    else:
        model, config, model_hash, config_hash, authorized = custom
        if not authorized:raise ValueError('Confirm authorization for the supplied model/config and intended use')
        paths=[Path(model).resolve(),Path(config).resolve()]
        if sha(paths[0])!=model_hash or sha(paths[1])!=config_hash:raise ValueError('Custom model/config hash mismatch')
        if any(e['research_only'] and e['files'][0]['sha256']==model_hash for e in packs().values()):
            raise ValueError('Known research-only model must use the catalog research route')
        meta=json.loads(paths[1].read_text(encoding='utf-8'))
        language=meta.get('language',{}).get('code')
        if not isinstance(language,str) or language.split('_')[0] not in ('en','id'):
            raise ValueError('Only English and Indonesian custom models are in this local adapter scope')
        speakers=meta.get('num_speakers')
        if isinstance(speakers,bool) or not isinstance(speakers,int) or speakers<1:raise ValueError('Invalid speaker count')
        entry=dict(language=language,speakers=speakers,research_only=False,license_note='Caller-authorized external model; rights not independently certified',files=[{'sha256':model_hash},{'sha256':config_hash}])
        voice='custom'

    if custom is None and not research_only and not authorized:
        raise ValueError('Explicitly authorize the selected model for intended use, or select research-only mode')
    if entry['research_only'] and not research_only:
        raise ValueError('This pack has unresolved or noncommercial rights; explicit research-only use required')
    if not isinstance(text,str) or not text.strip() or len(text)>3000: raise ValueError('Text must be 1..3000 characters')
    if not 0<=speaker<entry['speakers']: raise ValueError('Speaker ID outside model range')
    from piper_tts.config import SynthesisConfig
    out=Path(out).resolve()
    if out.exists() or out.with_suffix('.json').exists(): raise ValueError('Output and receipt must be new')
    out.parent.mkdir(parents=True,exist_ok=True)
    t=time.monotonic(); v=PiperVoice.load(paths[0],config_path=paths[1],use_cuda=False,download_dir=Path(cache))
    with tempfile.TemporaryDirectory(dir=out.parent) as td:
        wav=Path(td)/'voice.wav'
        with wave.open(str(wav),'wb') as w: v.synthesize_wav(text,w,syn_config=SynthesisConfig(speaker_id=speaker))
        with wave.open(str(wav),'rb') as w:
            sr,n,ch,width=w.getframerate(),w.getnframes(),w.getnchannels(),w.getsampwidth()
            raw=w.readframes(n)
            if not n or ch!=1 or width!=2 or len(raw)!=n*2 or not any(raw): raise ValueError('Voice renderer returned invalid or silent PCM')
        if n/sr>180: raise ValueError('Voice line exceeds 180 seconds')
        wav.replace(out)
    receipt=dict(provider='piper-local-cpu',provider_version=version('piper-tts'),voice_ref=f'piper:{voice}:{speaker}:{entry["files"][0]["sha256"]}',voice=voice,speaker=speaker,language=entry['language'],model_sha256=entry['files'][0]['sha256'],config_sha256=entry['files'][1]['sha256'],text_sha256=hashlib.sha256(text.encode('utf-8')).hexdigest(),duration=n/sr,sample_rate=sr,frames=n,channels=ch,output_sha256=sha(out),research_only=bool(research_only or entry['research_only']),license_note=entry['license_note'],elapsed_seconds=round(time.monotonic()-t,3),cloning=False,phoneme_alignment='NOT_PRODUCED')
    out.with_suffix('.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8'); return receipt

def render_sampled(score_path, soundfont, out, authorized=False):
    if not authorized: raise ValueError('Confirm that the supplied SoundFont is authorized for the requested use')
    import numpy as np
    import fluidsynth
    from audio_score import RATE, INSTRUMENTS, compile_score, write_midi, write_wav
    p=Path(score_path).resolve(); sf=Path(soundfont).resolve(); out=Path(out).resolve()
    if not sf.is_file():raise ValueError('Supply a local authorized .sf2 SoundFont')
    if out.exists() and (not out.is_dir() or any(out.iterdir())):raise ValueError('Output folder must be new or empty')
    score=json.loads(p.read_text(encoding='utf-8'));total,tempo,tracks,sections,seed=compile_score(score)
    n=round(tempo.seconds(total)*RATE);mix=np.zeros((n,2),dtype=np.float32); t0=time.monotonic()
    # One renderer per track, no intermediate audio-file round trips; separate mixer gain preserves track intent.
    synth=fluidsynth.Synth(gain=.35,samplerate=float(RATE),channels=16,**{'synth.reverb.active':False,'synth.chorus.active':False})
    try:
        sfid=synth.sfload(str(sf))
        if sfid<0: raise RuntimeError('SoundFont load failed')
        for tr in tracks:
            c=tr['channel']; bank=128 if tr['instrument']=='percussion' else 0
            if synth.program_select(c,sfid,bank,INSTRUMENTS[tr['instrument']])!=0:raise RuntimeError('SoundFont lacks requested instrument')
            synth.cc(c,10,round((tr['pan']+1)*63.5)); ev=[]
            for a,b,pitch,vel in tr['notes']:
                sa,sb=round(tempo.seconds(a)*RATE),round(tempo.seconds(b)*RATE)
                if sb<=sa:raise ValueError('Note shorter than one sample')
                ev.extend([(sa,1,pitch,vel),(sb,0,pitch,0)])
            cursor=0;g=10**(tr['gain_db']/20)
            def segment(end):
                nonlocal cursor
                while cursor<end:
                    count=min(end-cursor,8192)
                    x=np.asarray(synth.get_samples(count)).reshape(count,2).astype(np.float32)/32768
                    mix[cursor:cursor+count]+=x*g;cursor+=count
            for at,on,pitch,vel in sorted(ev):
                segment(at)
                if on:synth.noteon(c,pitch,vel)
                else:synth.noteoff(c,pitch)
            segment(n);synth.cc(c,120,0) # all sound off before next independent track
    finally:synth.delete()
    # Match bounded score duration. Release tails beyond final interval are intentionally not extended.
    fade=min(n//2,round(.025*RATE))
    if fade:mix[-fade:]*=np.linspace(1,0,fade,dtype=np.float32)[:,None]
    peak=float(np.max(np.abs(mix)))
    if not np.isfinite(peak) or peak<=0:raise RuntimeError('Invalid or silent instrument mix')
    gain=min(1,10**(-1.5/20)/peak);mix*=gain
    out.mkdir(parents=True,exist_ok=True);write_wav(out/'score.wav',mix);write_midi(out/'score.mid',total,tempo,tracks,sections)
    receipt=dict(provider='fluidsynth-local',wrapper_version=version('pyfluidsynth'),soundfont_sha256=sha(sf),score_sha256=sha(p),frames=n,sample_rate=RATE,duration=n/RATE,peak=float(np.max(np.abs(mix))),gain=gain,elapsed_seconds=round(time.monotonic()-t0,3),outputs={name:sha(out/name) for name in ('score.wav','score.mid')},scope='agent-authored score; sampled GM instruments; space field not applied by this provider; no automatic composition')
    (out/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8');return receipt

def main():
    ap=argparse.ArgumentParser(description=__doc__);sub=ap.add_subparsers(dest='command',required=True)
    a=sub.add_parser('voices');a.add_argument('--models',required=True,type=Path)
    a=sub.add_parser('speak');a.add_argument('--models',required=True,type=Path);a.add_argument('--voice',choices=list(packs()),required=True);a.add_argument('--speaker',type=int,default=0);a.add_argument('--text-file',required=True,type=Path);a.add_argument('--out',required=True,type=Path);a.add_argument('--research-only',action='store_true');a.add_argument('--authorized-model',action='store_true')
    a=sub.add_parser('speak-custom');a.add_argument('--model',required=True,type=Path);a.add_argument('--config',required=True,type=Path);a.add_argument('--model-sha256',required=True);a.add_argument('--config-sha256',required=True);a.add_argument('--authorized-model',action='store_true');a.add_argument('--speaker',type=int,default=0);a.add_argument('--text-file',required=True,type=Path);a.add_argument('--out',required=True,type=Path)
    a=sub.add_parser('score');a.add_argument('score',type=Path);a.add_argument('--soundfont',required=True,type=Path);a.add_argument('--out',required=True,type=Path);a.add_argument('--authorized-soundfont',action='store_true')
    a=sub.add_parser('doctor');a.add_argument('--models',required=True,type=Path)
    args=ap.parse_args()
    try:
        if args.command=='voices':r=list_voices(args.models)
        elif args.command=='speak':r=speak(args.voice,args.models,args.text_file.read_text(encoding='utf-8'),args.speaker,args.out,args.research_only,authorized=args.authorized_model)
        elif args.command=='speak-custom':r=speak('custom',args.model.parent,args.text_file.read_text(encoding='utf-8'),args.speaker,args.out,custom=(args.model,args.config,args.model_sha256,args.config_sha256,args.authorized_model))
        elif args.command=='score':r=render_sampled(args.score,args.soundfont,args.out,args.authorized_soundfont)
        else:
            import shutil
            try: import fluidsynth; fs=True
            except (ImportError,OSError):fs=False
            r=dict(python=sys.version.split()[0],numpy=version('numpy'),piper=version('piper-tts'),fluidsynth_wrapper=version('pyfluidsynth'),fluidsynth_library=fs,ffmpeg=shutil.which('ffmpeg'),voices=list_voices(args.models),note='Installed dependencies/files only; actual render required for runtime proof')
        print(json.dumps(r,indent=2))
    except (ValueError,RuntimeError,ImportError,OSError,KeyError) as exc:
        ap.exit(2,'BLOCKED: '+str(exc)+'\n')
if __name__=='__main__':main()
