# SP-06 — Offline spatial acoustics

Use when physical source/listener motion matters. For static artistic panning, retain the ordinary cue plan. Treat sources as independent dry mono stems; export mono 48 kHz PCM16 before processing (e.g. downmix a centered SP-05 per-object or per-cue dry render; do not spatialize a previously panned/mixed track a second time). Keep the original dry assets. No mandatory visual engine, scene importer or new timeline owner.

```json
{
  "schema":1, "duration":8,
  "listener":{"position":[[0,[0,1.6,0]]],"yaw_deg":0},
  "sources":[{"id":"vehicle","path":"motor-mono.wav","start":0,"gain_db":-3,
    "position":[[0,[-30,1,5]],[8,[30,1,5]]]}],
  "obstacles":[{"min":[-8,0,1],"max":[-4,3,3],"transmission":0.15}],
  "reflections":[{"axis":"y","position":0,"coefficient":0.35}],
  "rt60":0.8, "wet":0.15
}
```

- Coordinates in meters, y up, +z forward, +x right at yaw 0; positive yaw rotates forward toward +x. Listener yaw fixed. Position tracks start at t=0, increase strictly in caller seconds, linearly interpolate, hold after final key. Speed <=100 m/s. Source asset onset is emission time, not arrival time. Source audio must end within project duration; delayed/reflected tails can extend beyond it and are clipped at its boundary. Allow margin in caller duration if tail is desired.
- Solve retarded time at each reception sample: t_emit = t_recv - distance(S(t_emit),L(t_recv))/c. c defaults to 343 m/s; configurable 300–380. Fractional delay via linear interpolation. Radial motion naturally produces Doppler for moving source or listener. Interpolation smears sharp edges within a sample; not bandlimited resampling, no supersonic handling.
- 1/max(1,d) amplitude, equal-power stereo pan from direction projected onto listener right. No HRTF, elevation perception or interaural time difference; no perfect localization claim.
- Explicit AABB obstacles intersect direct acoustic ray; smooth 10ms occlusion change, blend clear signal with attenuated 1kHz low-pass version. Transmission is an artistic control; not measured material physics. Reflectors are explicitly supplied infinite axis-aligned planes, one image-source bounce per plane, only if source/listener on same side. No automatic finite-wall geometry, diffraction, multiple bounce or reflection-path obstruction. Coefficients model amplitude, not energy.
- Optional synthetic decorrelated exponentially decaying diffuse tail based on RT60; not a measured or geometry-solved room impulse response. Set wet=0 and omit reflections for open-field reference. Mix source gain <=0 dB; PCM intermediate headroom is compensated in mixer.
- Sources must use mono 48k PCM16, bounded to 180s, optional SHA256; max 32 sources, 16 obstacles, 6 reflectors; project <=180s. SFX and ambience stems only. Music/dialogue may be added using the normal mixer afterward. Do not use this as a live audio callback. Reuse rendered spatial assets when geometry, time, parameters and dry hash are unchanged.

```sh
python <skill>/scripts/audio_spatial.py scene.json --out spatial
python <skill>/scripts/test_spatial.py
```

Writes per-source processed stereo WAVs, standard mixer plan, mix/stems, checksummed receipt. Render to new or empty directory. Keep pan=0 and distance=1 when importing a spatialized asset to avoid double processing. Validate arrival delay, approaching/receding tone, left/right energy, obstacle attenuation, reflection arrival and decay. Listen separately; numerical checks cannot certify perceptual realism.
