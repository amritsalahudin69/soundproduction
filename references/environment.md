# Mathematical environment and contact audio (SP-03)

Do not use fixed weather loops as the only method. Use `kind: "procedural"` with a `model` object, on the same existing cue timeline. The local provider uses evolving band-shaped noise, nonstationary stochastic transients, material resonance and event-local parameters. No microphone recording or visual runtime needed. All models are stylized approximations, not a physical acoustic simulation or guarantee of realism.

## Weather

```json
{"id":"squall","stem":"ambience","kind":"procedural","start":0,"end":12,"gain_db":-10,
 "model":{"schema":1,"type":"rain","intensity":[[0,0.1],[4,0.4],[8,0.9],[12,0.2]],
 "density":0.8,"turbulence":0.5}}
```

Types: wind, rain, water, fire. `intensity`, `density`, `turbulence` are 0–1 scalar or time-value key curves relative to cue start. Water additionally has `flow` 0–1. Zero intensity silences the environment. Density controls detail/high-frequency contribution or expected transient arrival rate depending on model. Wind: air-noise bands and gust envelope; rain: bed and stochastic droplet impacts; water: evolving flow noise, wave envelope and bubbles; fire: low-frequency bed and stochastic crackles. No exact repeated audio loop. Rain/pop/bubble counts in receipt are actual simulated events. A cue must be <=60s; longer projects may use adjacent authored cues with overlap/fades. Determinism is verified on the same runtime, not cross-platform or arbitrary seek/streaming.

## Contacts

A contact cue can hold multiple explicit events. Time is relative to cue start. The scene or caller supplies contact timing, action, material, object identity and parameters; the sound core never changes animation. `object_id` is only provenance metadata, not a live runtime binding. Never assume an unobserved contact occurred. Reuse this same schema for independent Foley production.

```json
{"id":"walking","stem":"sfx","kind":"procedural","start":3,"end":7,"gain_db":-4,
 "model":{"schema":1,"type":"contacts","events":[
 {"id":"foot-L-1","object_id":"walker","time":0.5,"action":"step","material":"gravel","strength":0.7,"mass_kg":6,"velocity_mps":1.0},
 {"id":"foot-R-2","object_id":"walker","time":1.1,"action":"step","material":"wood","strength":0.6,"mass_kg":6,"velocity_mps":1.1}
 ]}}
```

8 material profiles: wood, metal, glass, stone, soil, gravel, snow, water. Profiles are tunable synthetic resonance/noise coefficients, no measured impulse responses. `action`: impact or step (step adds heel/toe scuff). Strength 0–1; mass .001–10000 kg; velocity 0–100 m/s; optional resonance_scale and decay_scale .25–4; roughness 0–1. Bounded perceptual energy proxy (not calibrated physical SPL) modifies level. Unique event ID and onset must be valid and in cue; at most 256 events. Event seeds derived independently from IDs; inserting a later event does not regenerate previous event contribution. Receipt records sample-local onset/end, object ID and energy proxy. Add cue sample_start to event sample_start for absolute timing. Do not treat this as an automatic contact detector.

## Friction

```json
{"id":"drag","stem":"sfx","kind":"procedural","start":0,"end":4,"model":{"schema":1,"type":"friction","material":"stone","speed_mps":[[0,0],[1,2],[3,4],[4,0]],"pressure":0.7,"roughness":0.8}}
```

Speed 0–40 m/s, normalized pressure/roughness 0–1, scalar or keys. Speed zero or pressure zero means silence. Surface texture and repetitive asperity modulation respond to speed and load. This is stylized friction, not detailed mechanical simulation. Use multiple cues when material changes, with deliberate fades and spatial controls from the existing mixer.

Run `python scripts/test_environment.py -v`. Evidence covers parameter response, stochastic event density, determinism, distinct materials, exact onset, event identity, invalid inputs and mixer integration. Listen and request user feedback on actual creative results; numeric validity is not perceptual quality.
