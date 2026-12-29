# SP-08 — Offline DSP, mixing and measured mastering

Reuse authorized fully aligned stems from the existing mixer, dialogue, composition, spatial or other production source. Do not resynthesize music or regenerate speech just to master. NumPy + installed FFmpeg (equalizer, alimiter, loudnorm measurement); no DAW, cloud service, visual renderer or second timeline. Keep original stems immutable.

## Input plan

```json
{
  "schema":1, "duration":15,
  "stems":[
    {"id":"voice","role":"dialogue","path":"dialogue.wav","sha256":"<actual SHA256>","gain_db":0,
     "eq":[{"frequency_hz":250,"q":1.4,"gain_db":-3}],
     "compressor":{"threshold_db":-22,"ratio":3,"attack_ms":15,"release_ms":120,"makeup_db":2}},
    {"id":"score","role":"music","path":"music.wav","sha256":"<actual SHA256>","gain_db":-8}
  ],
  "duck":{"roles":["music","ambience"],"threshold_db":-40,"depth_db":10,"attack_ms":35,"release_ms":250},
  "master":{"mode":"preserve","target_lufs":-16,"ceiling_dbtp":-1}
}
```

Use 1–8 full project-length mono/stereo PCM16 WAV stems at 48kHz, 1–180 seconds; pad and align upstream to authoritative sample count. Mono is converted to equal-power center stereo. Stereo balance (pan -1..1) attenuates opposite side; do not pan already spatialized stems unless desired. Input SHA256 mandatory. Gain -60..12dB. Parametric peaking EQ up to eight bands (20–20kHz, Q .1–12, gain +/-18dB). Stereo-linked RMS compressor, 10ms blocks, attack/release smoothing, optional makeup; not a brickwall limiter. Sidechain detector sums processed dialogue, measures actual RMS, and applies smoothed ducking to selected roles only. Silent dialogue produces no attenuation. Fully mixed sources cannot be separated by this processor. No auto-EQ, denoiser or source separation.

## Mastering

- `preserve`: measure integrated LUFS and true peak (FFmpeg loudnorm input statistics); apply constant gain capped by requested peak, headroom and maximum +18dB boost. Preserve dynamics.
- `limit`: allow sample-peak lookahead limiter with latency compensation and auto-level disabled if projected peak exceeds ceiling. Then measure true peak and apply safety attenuation if necessary. This is not a dedicated oversampled true-peak limiter or multiband mastering. It can alter transients.
- Measure exact quantized PCM output; reject a result above requested true-peak ceiling. Report target within 1 LU separately; target may remain unmet with crest factor, limiting, gating or gain constraints. Never claim LUFS certification, perceptual quality or exact target without measured evidence. FFmpeg loudnorm input true peak is an estimated oversampled measurement; encoding may produce different peaks. Recheck encoded delivery if an AAC/MP3 limit matters.
- Targets are user/distributor choices; examples: -16 LUFS/-1 dBTP online dialogue, -14 LUFS/-1 dBTP online music, -23 LUFS as one broadcast-style target depending on specification. Not universal platform requirements. Film/game dynamic range depends on playback context. Choose preserve unless user asks for stronger dynamics control.
- Exports before.wav (input gains/balance, shared headroom only), premaster.wav (DSP and ducking, shared headroom), master.wav (final), stem-*.wav (processed premaster stems with shared scale; **not** independently mastered stems), receipt.json. Headroom scales are logged; sum premaster stems to recover premaster within PCM rounding. Do not expect nonlinear master to equal sum of individually mastered stems. Compare A/B at matched loudness when judging sonic quality.
- Spectral analysis remains in audio_core.py analyze; measure LUFS/true peak with this script. Output to empty directory, do not overwrite input. Nothing is regenerated. No causal realtime runtime or perceptual mastering certification.

```sh
python <skill>/scripts/audio_mastering.py measure mix.wav
python <skill>/scripts/audio_mastering.py render mastering.json --out mastered
python <skill>/scripts/test_mastering.py
```
