# Provider routing and authority

- **Generated music and scoring:** Sound plugin by default for original compositions. Discover actual tools and read its generation instructions. Construct an original prompt from story progression, energy, instrumentation, duration, transitions and mix space. Avoid named-song/recognizable melody requests. Generate coherent score rather than a separate expensive call for every beat. If cue-accurate synchronization is requested, use actual delivered audio duration and edit/mix against cue times; do not presume generation hit exact timecodes.
- **Native sound design:** bundled audio_core.py with NumPy, data-driven time, seeded effects and reusable synthesis patches. See synthesis.md for additive, FM, noise, modal and engine modules; environment.md for evolving weather, contact and friction. No network, Blender, DAW, video renderer or cloud tool is required. Appropriate for ambience, sci-fi movement, impacts and stereo motion, not a replacement for cinematic composition or real speech.
- **Other music workflows:** MIDI, notation, DAW, procedural composition or virtual instruments may be used if the user requests them or establishes that workflow, or the default Sound plugin is unavailable. Choose real available runtime; verify actual audio not just MIDI. Do not recreate protected compositions.
- **Voice/ambience/SFX generation:** use authorized available speech/audio providers only for supported work, respecting voice/consent constraints. User-uploaded recordings can be edited. Do not invent audio outputs or silently change voice.
- **Processing:** core accepts uncompressed PCM 16-bit mono/stereo WAV at 8–192 kHz. Convert authorized other input using FFmpeg when installed: `ffmpeg -i input.ext -ac 2 -ar 48000 -c:a pcm_s16le stem.wav`. User-approved source tracks are immutable. Keep original input and create conversion separately.

## Video handoff

Use actual video metadata to establish duration. Do not make a second clock. Read event timestamps from production. Never claim independent EXVID/VIDSOFT runtime binding unless actually tested. To attach the finished mix (matching video duration), use:

```sh
ffmpeg -i visual.mp4 -i mix.wav -map 0:v:0 -map 1:a:0 -c:v copy -c:a aac -b:a 192k -movflags +faststart final.mp4
ffprobe -v error -show_streams -show_format final.mp4
ffmpeg -v error -i final.mp4 -f null -
```

Confirm existing audio replacement is intended; otherwise mix existing authorized audio into the audio plan. Never overwrite input. Loudness targets vary with distribution: measure actual integrated LUFS/true peak using FFmpeg loudnorm first-pass when requested, then apply deliberate mastering and retest. Core peak control is sample-peak, NOT true-peak or LUFS certification.

- **Native symbolic scoring (optional):** scripts/audio_score.py, original/authorized score events, tempo maps, seven synthetic instruments, MIDI and WAV; see composition.md. Use only when explicit or established composition workflow or default Sound unavailable. Not an automatic composer or sampled orchestra.

- **Explicit local voice and sampled instruments:** optional Piper CPU and FluidSynth providers in scripts/audio_local.py. Follow [portability](portability.md) to install, select licensed models/banks, verify hashes and output real WAV. No silent fallback.
