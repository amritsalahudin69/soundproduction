"""Explicit portable setup; no global installs, no model downloads during render."""
import argparse, os, subprocess, sys, tempfile, urllib.request, venv
from pathlib import Path
from audio_local import packs, sha

CORE=['numpy==2.3.5']
VOICE=['piper-tts==1.9.3','onnxruntime==1.32.0','pathvalidate==3.3.1','flatbuffers==26.12.11','protobuf==7.37.1']
MUSIC=['pyfluidsynth==1.3.4']

def install(root, profile):
    root=Path(root).expanduser().resolve()
    if sys.version_info[:2] not in ((3,11),(3,12),(3,13)):raise ValueError('Use Python 3.11–3.13; 3.12 is the verified runtime')
    env=root/'venv'
    py=env/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
    if not py.is_file():venv.EnvBuilder(with_pip=True).create(env)
    req=CORE+(VOICE if profile in ('voice','all') else [])+(MUSIC if profile in ('music','all') else [])
    subprocess.run([str(py),'-m','pip','install',*req,'--disable-pip-version-check'],check=True)
    print(f'Runtime: {py}\nModels: {root/"models"}')
    if profile in ('music','all'):print('FluidSynth native library and authorized SF2 file are separate OS dependencies; see portability instructions.')
    return py

def install_voice(root, voice, research_only=False):
    entry=packs()[voice]
    if entry['research_only'] and not research_only:raise ValueError('Research-only pack; read license note: '+entry['license_note'])
    dest=Path(root).expanduser().resolve()/'models';dest.mkdir(parents=True,exist_ok=True)
    for info in entry['files']:
        target=dest/info['name']
        if target.is_file() and target.stat().st_size==info['size'] and sha(target)==info['sha256']: continue
        with tempfile.TemporaryDirectory(dir=dest) as tmp:
            f=Path(tmp)/'download'
            with urllib.request.urlopen(info['url'],timeout=60) as response, f.open('wb') as out:
                remaining=info['size']
                while True:
                    b=response.read(min(1<<20,remaining+1))
                    if not b:break
                    if len(b)>remaining:raise ValueError('Download exceeds expected length')
                    out.write(b);remaining-=len(b)
            if f.stat().st_size!=info['size'] or sha(f)!=info['sha256']:raise ValueError('Voice download failed integrity check: '+info['name'])
            f.replace(target)
    print('Verified voice files:',voice,'at',dest)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,required=True,help='Writable runtime/cache directory outside skill source')
    sub=p.add_subparsers(dest='cmd',required=True);a=sub.add_parser('install');a.add_argument('--profile',choices=('core','voice','music','all'),default='core')
    a=sub.add_parser('install-voice');a.add_argument('voice',choices=list(packs()));a.add_argument('--research-only',action='store_true')
    args=p.parse_args()
    try:
        if args.cmd=='install':install(args.root,args.profile)
        else:install_voice(args.root,args.voice,args.research_only)
    except (ValueError,OSError,subprocess.CalledProcessError) as exc:p.exit(2,'BLOCKED: '+str(exc)+'\n')
if __name__=='__main__':main()
