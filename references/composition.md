# Native score authoring (SP-04)

Use the optional local score provider when the user explicitly chooses independent/programmatic music, existing project workflow uses symbolic composition, or the default Sound plugin is unavailable. For generic new original music, use Sound by default. This core performs authored original or user-provided notes; it does not invent orchestral arrangements autonomously or reproduce protected material. Never reconstruct recognized melodies, hooks or instrumental passages. Do not use third-party music models unless explicitly requested as applicable.

## Score data and execution

```json
{
  "schema":1,"duration_beats":8,"tempo":[[0,100],[4,120]],"seed":42,"space":0.25,
  "sections":[{"beat":0,"label":"opening"},{"beat":4,"label":"turn"}],
  "tracks":[
    {"id":"harmony","instrument":"pad","pan":-0.15,"gain_db":-10,
     "notes":[[0,3.8,[50,57,64],66],[4,3.8,[48,55,62],72]]},
    {"id":"original-motif","instrument":"keys","pan":0.1,"gain_db":-8,
     "notes":[[0.5,0.75,69,82],[2,1,65,77],[4,1.5,67,83],[6,1,62,68]]}
  ]
}
```

Each note is [beat,duration_beats,MIDI pitch or chord array,velocity 1..127]. Beat grid 1/480, chord up to 12 pitches, range MIDI 24–96. Half-open notes cannot exceed end, and overlapping identical pitches within one track are rejected (including repeated chords). Tempo 20–400 BPM, keys start at beat zero then increase; conversion uses the same integer microseconds/beat as MIDI. Score length .05–180 sec, max 12 tracks, one percussion track, max 30 sec/note and 1200 aggregate voice-seconds. Gain dB, static pan -1..1, optional short stereo reflections `space` 0..1. Section markers are ordered and are not automatic musical content.

Native instruments: strings, brass, keys, pluck, bass, pad, percussion (MIDI 36 kick/low drum, 38 snare, 41/45 toms, 49 crash, 51 ride). Synthetic approximation, not live orchestral samples. Export MIDI type 1 with tempo events, section markers, tracks, approximate GM programs and pan, plus waveform. Native voice timbre, gain, envelopes and reflections are not guaranteed by MIDI playback; render in a DAW with available original/authorized instruments for different fidelity. Optional local FluidSynth sampler adapter is available using an authorized separately installed SoundFont; see [portability](portability.md). No SoundFont is bundled.

```sh
python <skill>/scripts/audio_score.py inspect
python <skill>/scripts/audio_score.py render score.json --out NEW_SCORE_FOLDER
python <skill>/scripts/test_score.py -v
```

Outputs: score.wav (stereo PCM16 48 kHz, exact time within sample rounding), score.mid, receipt.json. Use score.wav as a music asset cue in the existing mixer; do not add an independent timing system to the production. Agent can author notes directly and use `transform_motif` for transposition, augmentation and dynamic variations of original/authorized motifs. Build arrangement according to actual dramatic arc, not a fixed library. Capture exact tempo map and section boundaries, leave space for SFX/dialogue. Musical quality must be judged by listening/user acceptance.
