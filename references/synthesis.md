# Modular native synthesis (SP-02)

Use mathematical sound design without a recorded template. Implemented as NumPy, the same 48 kHz timeline and mixer. Synth patches do not generate music scores or speech; they produce custom original sound effects and environmental layers. For musical composition follow provider routing and the user's established workflow.

## Patch cue

```json
{
  "id":"vehicle-01", "stem":"sfx", "kind":"patch", "start":0, "end":8,
  "gain_db":-9, "pan":[[0,-0.6],[8,0.6]],
  "distance":[[0,3],[4,1],[8,3]],
  "patch":{"schema":1,"layers":[
    {"type":"engine","cylinders":4,"rpm":[[0,900],[2,900],[5,3600],[8,1400]],"load":[[0,0.1],[4,0.9],[8,0.25]],"envelope":{"attack":0.1,"release":0.2}},
    {"type":"band_noise","low_hz":90,"high_hz":1300,"gain_db":-16}
  ]}
}
```

Layer types:
- `additive`: frequency (10–10000 Hz) and harmonics array (1–32 amplitudes, -1..1); phase accumulated across frequency keys. Reject harmonic exceeding 0.45 sample rate.
- `fm`: frequency 10–8000 Hz, ratio 0.1–10, index 0–8; phase modulation with conservative estimated-bandwidth guard, not mathematically guaranteed alias-free.
- `band_noise`: low_hz/high_hz ordered, below 21600 Hz, seeded random source with FFT band shaping. Offline and noncausal; not a realtime filter.
- `modal`: modes array (1–32 of frequency 10–21600 Hz, amplitude -1..1, t60 .01–60 s). Damped sinusoidal modes idealize material resonance; not material-specific measurements.
- `engine`: cylinders 1–16 integer, rpm 60–15000, load 0–1. Idealized four-stroke ignition frequency RPM × cylinders / 120. Harmonics and noise respond to load. Not a physical motor simulator or realistic engine recording.

Per-layer gain_db (-90..6), envelope attack/decay/release seconds and sustain 0..1. Frequency, FM index, RPM, load and layer gain support scalar or strictly increasing cue-relative [seconds,value] key arrays. Hold endpoint values. Attack+decay+release cannot exceed cue duration. Patch length 60 s maximum; 16 layers maximum. All layers sum within cue; the existing mixer applies spatial attenuation and master peak limit. No full scene dependency or mandatory asset library.

## Analysis

`python scripts/audio_core.py analyze mix.wav --start 2 --duration 1` measures a chosen PCM16 window (.01–30 s). Returns sample peak, RMS, clipped-sample count, dominant FFT bin and power-weighted spectral centroid per channel, plus actual frequency resolution. FFT bin is not fundamental-pitch identification or tempo. For silent windows frequency metrics null; for full-track loudness use appropriate mastering analysis, not this command.

## Research basis and validation

- Julius O. Smith, *Physical Audio Signal Processing*, Modal Expansion: https://dsprelated.com/freebooks/pasp/Modal_Expansion.html — motivates response as a sum of resonant modes. Here, only simplified damped impulse response is implemented.
- W3C Audio EQ Cookbook: https://www.w3.org/TR/audio-eq-cookbook/ — reference for future causal biquad equalization; not implemented in this milestone.

Run `python scripts/test_synthesis.py -v` for deterministic spectra, automation, FM sidebands, noise-band confinement, modal decay, envelopes, RPM/load response, guard rejection, and mixer integration. Numerical proof cannot establish realism or user acceptance.
