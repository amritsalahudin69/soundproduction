# Executable audio cue contract (v1)

The bundled core accepts JSON; Python 3 + NumPy, local only. Use `inspect` to verify runtime; `render plan.json --out NEW_DIRECTORY --stems` produces mix.wav, optional music/sfx/ambience/dialogue WAVs (common master gain), and receipt.json. Existing output directory with any files is rejected to protect user assets. Max duration 180 seconds per plan; for longer work use aligned segments or a DAW/FFmpeg. Default sample rate fixed at 48000, stereo PCM16. Each cue uses a half-open time interval [start,end), seconds relative to production. Overlap is intentional; IDs must be unique. No hidden looping, stretching or fallback. Additional cue kinds: `patch` in [synthesis](synthesis.md) and `procedural` in [environment](environment.md); legacy cue kinds remain unchanged.

```json
{
  "schema": 1,
  "duration": 15,
  "seed": 42,
  "peak_dbfs": -1.5,
  "duck_music_db": -9,
  "cues": [
    {"id":"bed","stem":"ambience","kind":"native","effect":"wind","start":0,"end":15,"gain_db":-20,"fade_in":0.4,"fade_out":0.7},
    {"id":"fly","stem":"sfx","kind":"native","effect":"flyby","start":2,"end":5,"gain_db":-9,"pan":[[0,-0.8],[3,0.8]],"distance":[[0,3],[1.5,1],[3,3]]},
    {"id":"hit","stem":"sfx","kind":"native","effect":"impact","start":7,"end":9,"gain_db":-7}
  ]
}
```

Add a music or dialogue asset cue as appropriate:
```json
{"id":"score","stem":"music","kind":"asset","path":"assets/score.wav","start":0,"end":15,"offset":0,"gain_db":-6,"fade_in":0.05,"fade_out":0.3}
```
Paths resolve relative to the plan (or absolute authorized file path). Optional `sha256` pins an asset. Source WAV must cover the full cue after offset; trim via end, not silent padding. Input resampling by linear interpolation is suitable for simple stems; for high-quality or large downsampling ratios preconvert via FFmpeg. Optional native `frequency` 20–5000 Hz alters tonal component only. Optional per-cue seed overrides deterministic derived seed. Pan -1..1; distance >=1, simple inverse-distance attenuation. Both can be constants or strictly increasing cue-local [seconds,value] arrays; endpoint values hold outside keys. Gains in dB. Fade defaults 0.01 seconds, may be shortened to fit short cues. Music ducking follows dialogue cue intervals with short attack/release, not speech detection. Max gain only attenuates globally to preserve headroom; no automatic loudness mastering. Stems may differ by one PCM quantization unit when summed.

Receipt includes plan and source hashes, cue sample ranges, provider labels, output duration/peak/RMS and WAV hashes. It proves actual render, not artistic acceptance, lip-sync or spatial realism. Native effects are synthetic original SFX, not musical scoring.
