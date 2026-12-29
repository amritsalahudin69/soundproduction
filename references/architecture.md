# Universal audio architecture (SP-01–SP-08; v0.8.1 baseline in v1.0.0 Stable)

Separate authoring/intent, scheduling, sound generators, sound assets, processing, spatialization and output. A generator accepts a bounded sample interval and deterministic parameters; a provider may supply authorized audio assets. The mixer accepts both without knowing visual-engine implementation. Timeline seconds convert to half-open sample intervals; the caller's production timeline is authoritative. Local standalone projects may supply their own duration. No global clock, required Blender, mandatory vendor, or competing scene orchestrator.

| Surface | v0.8.1 status |
|---|---|
| Cue timing, native effects, asset ingest, stem mixing, peak control | Implemented and tested |
| Modular additive/FM/noise/modal synthesis, ADSR, parameter automation | Implemented and numerically tested |
| Object instances, lifecycle, parameter mapping, event binding, seek/diff and PCM audition | Implemented and tested offline |
| Weather dynamics, 8 material contact profiles, friction, explicit event/ID receipt | Implemented and numerically tested |
| Sample peak/RMS, clipping count, dominant spectral bin and power centroid | Implemented windowed numerical analysis |
| Spatial propagation delay, Doppler, stereo pan, distance, AABB occlusion, plane reflections, synthetic RT60 | Offline point-source approximation implemented and numerically tested |
| Native symbolic scoring, tempo maps, synthetic instruments, MIDI + WAV | Implemented and tested; agent-authored score |
| Generative scoring and dialogue | Provider-routed; optional Piper local inference and FluidSynth sampled scoring available; license/quality/platform limits apply |
| Dialogue voice binding, vocal DSP, line timing, SRT, jaw envelope and imported phoneme-to-viseme mapping | Implemented and numerically tested; phonetic alignment external |
| Stem EQ, linked compression, RMS dialogue ducking, FFmpeg LUFS/true-peak measurement and bounded mastering | Implemented and numerically tested offline |
| Full physical acoustics, causal real-time interactive audio, granular sampling, tempo/pitch detection, perceptual mastering certification | Future; do not claim available |

Use existing cue plan and WAV asset interfaces before adding new registries. Do not force every audio plan into a fixed preset. Native patches are layer graphs with no arbitrary executable code in input. Patch maximum per cue length: 60 seconds; mix plan maximum 180 seconds. Asset paths should be authorized and immutable. Patch and source hashes pin receipts. Determinism established on the tested runtime, not cross-platform bit equality. Stateless caller-time seek, cue invalidation and cached-mix audition implemented; persistent synthesized-stem cache and streaming synthesis remain future work.

## Development direction

SP-03: procedural material/terrain contact and environment synthesis implemented with explicit event input (live scene binding not tested). SP-04: native symbolic composition provider implemented for explicit programmatic workflow; Sound default otherwise. No claim of orchestral realism. SP-05: object state/event binding, deterministic lifecycle, seek/diff and sample-exact mix audition implemented offline. SP-06: offline point-source propagation and room approximation implemented; full acoustic simulation/HRTF/live rendering remain future. SP-07: independent recorded/provider speech ingest, vocal DSP, line scheduling, character voice binding and facial handoff implemented; no automatic forced alignment or EXVID runtime integration. SP-08: offline stem DSP, sidechain, bounded sample limiter and measured mastering implemented; no live or perceptual certification. v0.8.1 reconciliation established local providers and installer before SP-09; cross-agent discovery, commercial rights and subjective quality still require separate proof. SP-09: accepted independent production proof. SP-10: v1.0.0 Stable package and repository reconciliation; GitHub publication remains unauthorized. Do not jump to broad integration or certify untested quality.
