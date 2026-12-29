# Independent runtime setup (Soundproduction v1.0.0 Stable)

Soundproduction is portable as a complete skill directory, not SKILL.md alone. The core uses Python + NumPy; FFmpeg is required for measured mastering/video mux. Local Piper TTS and FluidSynth sampled instruments are optional subordinate providers. They do not require a ChatGPT account, API key, Blender, UI, or a hosted audio generator after setup. Commands are ordinary local CLI calls; any agent with shell permissions can invoke them. Agent-specific native discovery and Windows/macOS support must be tested in that agent/environment, not inferred from files.

## Skill discovery and runtime placement

Keep this complete directory independent of the selected agent and production project. For Copilot CLI 1.0.129, skills are discovered project-locally from `.github/skills/`, `.agents/skills/` or `.claude/skills/`, and personally from `~/.copilot/skills/` or `~/.agents/skills/`. `copilot skill add <directory>` registers a skill directory in the user's settings. A project-local install should expose the complete skill folder at one of the supported project paths so its `scripts/` and `references/` remain available. The `--project` file form installs only `SKILL.md`; it is not a full-folder deployment for this skill.

Other agents may use different discovery paths. Keep the skill folder intact and pass `scripts/setup_runtime.py` an external `--root`; runtime and model locations do not depend on the global or project-local discovery choice.

## Install
Keep an external writable runtime directory with models and virtual environment. On Windows PowerShell use the installed python/py command and the path of the actual skill directory; on WSL/Linux use Python 3.12. For example relative to the complete skill directory:

```sh
python scripts/setup_runtime.py --root ../audio-runtime install --profile all
python scripts/setup_runtime.py --root ../audio-runtime install-voice en_US-lessac-medium --research-only
```

Profiles core, voice, music, all install versioned Python requirements in a dedicated venv. Core does not download models. install-voice explicitly downloads pinned ONNX/config files, validates length/SHA-256 and reuses matching cached bytes. Never download during normal rendering; no automatic cloud fallback. Requires network at setup, not during English/Indonesian inference. Keep weights/venv outside tracked skill source and version-control payload. Linux/WSL host packages: FFmpeg, libfluidsynth3, optional timgm6mb-soundfont (apt package names depend on distribution). Windows: install compatible FFmpeg and official FluidSynth native library, make DLL and dependencies visible to the Python process, choose an authorized local SF2. Python wrapper installation does not install the OS library; use doctor. Do not claim untested Windows capabilities. Source: https://github.com/FluidSynth/fluidsynth/releases . Never auto-install system packages with elevated privileges.

When Linux/WSL native packages are extracted into `<runtime>/native` instead of installed system-wide, expose their libraries to each rendering process:

```sh
RUNTIME="$HOME/.local/share/soundproduction/runtime"
export LD_LIBRARY_PATH="$RUNTIME/native/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export LIBRARY_PATH="$RUNTIME/native/usr/lib/x86_64-linux-gnu${LIBRARY_PATH:+:$LIBRARY_PATH}"
```

Then invoke the runtime venv as usual. The library paths are process environment, not persistent system configuration.

Invoke the venv interpreter (Linux: ../audio-runtime/venv/bin/python; Windows: ..\audio-runtime\venv\Scripts\python.exe). Below let PY be that interpreter. Use an absolute path to scripts if working elsewhere.

```sh
PY scripts/audio_local.py doctor --models ../audio-runtime/models
PY scripts/audio_local.py voices --models ../audio-runtime/models
PY scripts/audio_local.py speak --models ../audio-runtime/models --voice en_US-lessac-medium --speaker 0 --text-file line.txt --out line.wav --research-only
PY scripts/audio_local.py score score.json --soundfont /path/to/authorized.sf2 --authorized-soundfont --out score-sampled
```

## Authority and licensing
Catalog in scripts/voicepacks.json offers four pinned research models: Lessac, Ryan, LibriTTS-R (904 selectable IDs), Indonesian news_tts. Those four require research-only explicit selection; speaker counts are metadata, not proof each voice is tested. Lessac dataset is research-only; several packs are fine-tuned from it. The Indonesian pinned source MODEL_CARD is mislabeled, current upstream card lists NC-SA dataset. Also available: LJSpeech, pinned card states public-domain dataset and trained from scratch. This is a lower-restriction candidate, not automatic commercial certification; use --authorized-model only after confirming intended use rights. For a private listening test use --research-only. Do not treat the four research packs as commercially cleared. No model files are redistributed here. Piper engine GPL-3.0-or-later; model/dataset rights separate. FluidSynth and chosen bank also have their own licenses. User must confirm compatible rights before production. No voice cloning. Custom authorized English/Indonesian Piper models can be rendered with explicit local model/config, exact hashes, and permission:

```sh
PY scripts/audio_local.py speak-custom --model owned.onnx --config owned.onnx.json --model-sha256 HASH --config-sha256 HASH --authorized-model --text-file line.txt --out line.wav
```

Known research-only model hashes cannot be relabeled by the custom route. This parameter records caller authorization; it does not independently certify legal rights. Do not use unauthorized speaker identities. No speaker cloning, automatic emotion synthesis or phoneme alignment claims.

## Handoff
speak emits PCM16 mono WAV and JSON receipt; use receipt voice_ref to bind dialogue character identity, WAV SHA and measured duration in existing audio_dialogue plan. No timing fabrication; caller owns timeline. The voice provider does not edit or time-stretch a line to fit. Facial cues stay amplitude-only unless measured phonemes supplied.
Sampled score reuses the same SP04 score notes/tempo/contracts and emits PCM16 stereo WAV + original MIDI + receipt. It uses FluidSynth and user-authorized GM SoundFont, not generative music AI. The original synth route remains available. Exact duration controlled by score; "space" field intentionally not applied in sampled provider, reverb may be added in native mix. No claim of orchestral or SP01 aesthetic equivalence. Sound plugin remains default for generic music in environments where available; explicit local workflow selects native/sampled score. Never reconstruct copyrighted music.

## Proof
Run original tests plus test_local.py. For actual local proof use verified voice model and supplied licensed soundfont; do not substitute synthetic test tones or canned WAV for requested humanoid speech. Check decoded duration, non-silence, measured voices and hashes, then let user listen. Distinguish runtime, artistic acceptance, rights, platform and independent-agent discovery. Fail closed when capabilities are unavailable.
