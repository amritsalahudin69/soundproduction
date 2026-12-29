# SP-07 — Dialogue, voice identities and facial timing

Keep voice casting/generation separate from the independent local audio processor. Use an authorized existing recording or an available speech provider. With Sound, read its current voice casting/consent and generation guide, use a selected voice ID for every take, keep original audio and continuation; do not save a new voice without permission. Explicitly direct emotion, pace, pronunciation, language and pauses at generation or recording. The local core is not a TTS, speech recognizer, voice cloner, or automatic forced aligner. Voice identity metadata locks references, not biometric identity. No license to impersonate a real person.

## Dialogue plan (schema 1)

```json
{
  "schema":1,"duration":8,
  "voices":[{"character_id":"pilot","provider":"authorized-recording","voice_ref":"pilot-approved-v1","language":"id"}],
  "lines":[{"id":"greeting","character_id":"pilot","voice_ref":"pilot-approved-v1",
    "text":"Selamat datang.","path":"pilot.wav","sha256":"<actual SHA256>",
    "start":1,"offset":0,"length":2.5,
    "processing":{"highpass_hz":80,"lowpass_hz":12000,"compress_threshold_db":-22,
                  "compress_ratio":2.5,"target_active_rms_db":-20}}]
}
```

Input PCM16 mono/stereo WAV 8–192kHz, resampled/downmixed to mono 48kHz. Preserve original. Use asset hashes and real provider references, not invented identity IDs. Caller seconds and actual audio length determine half-open intervals; optional offset and length trim the dry source, do not time-stretch it. Reject unknown character, mismatched voice ref, stale hash, same-character overlapping lines, silent audio and out-of-bounds timing. Different character overlaps are allowed. Text is supplied metadata, not automatically checked against the recording. Cue/subtitle text spans the *selected line interval*, not word timing. Keep separately approved lines if exact subtitle timing is needed. Processor applies offline FIR high/low-pass, smoothed block RMS compression, active RMS gain (bounded), peak cap and short fades; no pitch/formant shifting, no loudness certification or denoising claim. For radio effects choose e.g. 300–3000 Hz. Keep speech dry for editing; optional spatial processing use dry independent stems, then assemble approved mix.

## Facial handoff

Default exports `amplitude_jaw_only`: 20ms RMS-guided jaw openness (0..1), not phonemes, words, or true lip-sync. Absolute 48kHz sample indices; caller evaluates at its own time. End and outside-line state REST. For accurate phonetic motion, import *actual* phoneme timing measured by an external aligner, provider timestamps or manually verified timing, relative to the selected audio segment. Set `phoneme_origin` to `external_aligner`, `provider_timing` or `manual_verified`. Example optional line fields:

```json
{"phoneme_origin":"manual_verified","phonemes":[{"start":0.15,"end":0.25,"phoneme":"m"},{"start":0.25,"end":0.55,"phoneme":"a"}]}
```

Only use those timing values as schema illustrations, never pretend they match other speech. Supported explicit IPA segments are listed in `scripts/audio_dialogue.py` PHONEME; split diphthongs according to actual alignment. Semantic names A/I/U/E/E_PEPET/O, MBP/FV/TH/TD/KG/SZ/SH/R/REST are neutral interchange IDs, NOT confirmed EXVID profile IDs. Caller maps these to approved character capabilities; unsupported shapes must be handled explicitly or blocked. Imported timing is structurally validated, not authenticated as perceptually correct. Never infer phonemes from RMS or transcript spacing. Do not claim EXVID interoperability or facial animation validation until actually demonstrated. Facial output is independent of render engine.

```sh
python <skill>/scripts/audio_dialogue.py dialogue.json --out dialogue
python <skill>/scripts/test_dialogue.py
```

Produces processed line WAVs, standard audio_plan.json (dialogue stem), audio/mix.wav and dialogue.wav, dialogue.srt, facial_cues.json, receipt. Mix other audio through the standard core (resolve base plan assets, preserve timeline). Source stays immutable. One voice per character per plan; maximum 32 characters, 256 lines, 180 s. Aggregate selected speech <=360s to bound retained line memory; use independent batches for larger projects. Only render to empty directory. Use selected actual take, check end, intelligibility, identity, and sync; waveform tests alone are not perceptual proof.

For independent local speech, see [portability](portability.md). Use the actual rendered WAV, voice_ref and receipt SHA with this existing contract; keep research-only samples out of unauthorized production.
