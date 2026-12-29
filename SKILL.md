---
name: soundproduction
description: Independent audio creation, analysis and processing for films, animation, games, simulations and standalone soundtracks. Use for cinematic scoring, sound design, procedural SFX, ambience, dialogue or voice-over, parameter-driven synthesis, procedural object audio, spectral analysis, spatial audio, cue timing, stem mixing, soundtrack export and synchronization to an existing video or scene-production timeline.
---

# Soundproduction v1.0.0 Stable

Independent audio engine release. Provider adapters are optional; the core does not require an AI vendor, hosted audio generator, or visual-production skill.

Own audio intent, cues, sound assets, stems, mix and deliverables. Do not own visual geometry, camera, character motion or the production clock. Operate independently from TSAVSkill, EXVIDSkill, VIDSOFT, VISUALFX and Blender; accept their approved timeline/events as inputs, never require them.

## Workflow

1. Read the brief and existing audio/video metadata. Determine duration, audience, emotion, music arc, event cues, dialogue and deliverables. For video, inherit duration and timebase; use seconds on an immutable timeline. Do not alter visual edit to fit sound without approval.
2. Design a lightweight cue sheet: music arc (dramatic beats, instrumentation, tension/release, transitions), foreground SFX at meaningful events, environment bed and optional dialogue. Do not turn every frame into a cue. Preserve accepted assets and avoid repeating generation for unchanged content.
3. Select provider **per cue or stem** using actual capability, not a global engine preference. Read [providers](references/providers.md) only for routing and [cue contract](references/cues.md) for executable mixing. For original music use the Sound plugin by default when available; honor an established or explicitly requested alternative composition workflow. Never reconstruct protected music or fetch protected recordings. Use only authorized, user-provided material for edits. A known song may inform non-reproducing analysis, not a melody or soundtrack recreation.
4. Generate or acquire authorized stems, record provenance and verify real duration/format; distinguish planned cues from executed cues. For independent local humanoid speech, use the optional Piper provider and verified voice pack from [portability](references/portability.md); for sampled MIDI scoring use the local FluidSynth provider. Never silently substitute Sound or a synthetic tone for local speech. For speech, use actual voice audio when requested and available, never claim a silent track is a voice-over. For unavailable capabilities, continue independent supported work if useful and report the gap. No mandatory cloud provider for native SFX/mixing.
5. Mix using bundled `scripts/audio_core.py` (Python 3 + NumPy). Native effects: engine, flyby, energy pulse, impact, wind, rain and water. Import actual WAV stems from any authorized provider, apply cue timing, panning, distance attenuation and dialogue ducking, output synchronized 48 kHz stereo WAV plus optional stems and JSON receipts. For arbitrary sound design, use a procedural synthesis patch (additive/FM/band-noise/modal/engine layers with envelopes and parameter curves); read [synthesis](references/synthesis.md). For evolving weather, footsteps, contact and friction SFX use the procedural model cue documented in [environment](references/environment.md); pass actual caller-owned events when available. For reusable object instances, map caller-owned state, lifetimes and contact events through [object audio](references/objects.md); use compile, seek, diff and render, or audition from a rendered mix without resynthesis. This is offline event-driven audio, not a real-time callback engine. For moving spatial sources, use [spatial acoustics](references/spatial.md) on independent dry mono stems: propagation delay, Doppler, distance, stereo direction, explicit obstacle occlusion, first-order reflections and synthetic room decay. This is offline point-source approximation, not full 3D acoustics or real-time audio. For speech production, read [dialogue](references/dialogue.md): reuse authorized voice references and recorded/provider-rendered speech, bind character identity, process vocal stems and export timed subtitles and facial cues. Export amplitude-jaw guides separately from imported measured phonemes; do not claim automatic phonetic alignment. For final DSP and mastering, use [mastering](references/mastering.md) on aligned authorized stems: parametric EQ, linked compression, dialogue-driven ducking, measured LUFS/true peak, gain/optional limiter and final remeasurement. Keep pre-master and post-master distinct; target compliance is measured, not assumed. Use the analysis command for numerical spectral features. The sound-design mixer is separate from the optional native symbolic score renderer in [composition](references/composition.md), which exports agent-authored original notes to MIDI and synthetic WAV. It does not autonomously compose or approximate a real orchestra. The core mixer does not synthesize speech itself; the separate Piper adapter performs real local speech synthesis when installed. Do not claim full 3D acoustics. Musical quality comes from the chosen composition method.
6. Preview representative moments, listen if playback is available, verify dialogue intelligibility, musical development, sound/visual cue timing, peak level, clipping, duration and export decode. For a video, mux without re-rendering the visual stream when possible (reference has command). Do not claim perceptual quality, actual lip-sync, or professional mastering from numeric tests alone.
7. Deliver actual WAV/MP4/required stems, concise capability and validation report. Keep one project-local cue plan and receipt; report file hashes as evidence when useful. No unnecessary renders, repeated generation, or verbose trace dumps. Reuse accepted stems and rerender only changed audio mix when needed.

## Quick start: local SFX and mixing

```sh
python <skill>/scripts/audio_core.py inspect
python <skill>/scripts/audio_core.py render <project>/audio_plan.json --out <project>/audio --stems
python <skill>/scripts/audio_core.py analyze <project>/audio/mix.wav --start 0 --duration 1
python <skill>/scripts/audio_core.py self-test
python <skill>/scripts/test_synthesis.py
python <skill>/scripts/test_environment.py
python <skill>/scripts/audio_score.py render <project>/score.json --out <project>/score_output
python <skill>/scripts/test_score.py
python <skill>/scripts/audio_objects.py render <project>/object_scene.json --out <project>/object_audio
python <skill>/scripts/test_objects.py
python <skill>/scripts/audio_spatial.py render-scene.json --out spatial
python <skill>/scripts/test_spatial.py
python <skill>/scripts/audio_dialogue.py dialogue.json --out dialogue
python <skill>/scripts/test_dialogue.py
python <skill>/scripts/audio_mastering.py render <project>/mastering.json --out <project>/mastered
python <skill>/scripts/test_mastering.py
```

Use [portability](references/portability.md) for explicit dependency setup, model licensing, local voice generation and sampled instrument rendering. For other agents copy the full skill folder and invoke its CLI from a dedicated runtime.

Read [cue contract](references/cues.md) for the JSON shape and supported parameters. Use the example as a schema illustration, never a mandatory artistic template. For scoring strategy, see [cinematic scoring](references/scoring.md). If full native audio is explicitly desired, use an original composition method appropriate to the user's workflow, or build a nonmusical procedural soundscape and accurately label it. Never pass an unavailable provider as working.

## Architecture boundary

Read [architecture](references/architecture.md) when extending capabilities. Keep the timeline/cue interface stable and provider-specific synthesis or external generation subordinate. Reuse the existing core; do not replace its renderer with a mandatory third-party engine.
