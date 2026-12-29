# Object-driven audio — SP-05

Input is an immutable project-local snapshot from any caller (film, animation, simulation, game, or standalone tool). The caller owns time, position, physics and contact decisions. Soundproduction owns synthesis, mapping, spatial mix and export. No geometry or gameplay logic. No global playback clock. No external runtime required.

## Object scene (schema 1)

```json
{
  "schema": 1, "duration": 6, "seed": 42,
  "objects": [
    {
      "id": "vehicle-A", "start": 1, "end": 5,
      "state": {
        "rpm": [[1, 900], [2, 900], [3, 3600], [5, 900]],
        "load": [[1, 0.3], [3, 0.85], [5, 0.3]],
        "pan": [[1, -0.8], [5, 0.8]],
        "distance": [[1, 3], [3, 1], [5, 3]]
      },
      "bindings": [{
        "id": "motor", "type": "engine",
        "controls": {"rpm": "rpm", "load": "load", "pan": "pan", "distance": "distance"},
        "config": {"cylinders": 4}, "gain_db": -6
      }],
      "contacts": [{"id": "brake", "time": 4.5, "action": "impact",
        "material": "metal", "strength": 0.7, "tail": 0.4}]
    }
  ]
}
```

- IDs unique per scope, stable, ASCII letters/digits/underscore/hyphen (1–64 characters). State names are caller-defined; bindings map semantic targets to state fields explicitly.
- Times in seconds on caller timeline, rounded to 48 kHz sample grid. Object and binding intervals are half-open; first state key at activation, remaining keys strictly increasing, linear interpolation and hold-last. Bindings can narrow the lifetime using start/end; all controls are rebased to local cue time. Distinct instances have independent state.
- Engine: rpm 60–15000, load 0–1, cylinders 1–16. Friction: speed_mps 0–40, pressure/roughness 0–1, material from environment reference. Wind/rain/water/fire: intensity, density, turbulence 0–1; water also flow 0–1. Static model parameters use config; dynamic parameters use controls. Optional spatial targets pan -1..1, distance 1..1000 (relative attenuation, not geometric acoustics). Contacts sample object pan/distance at event onset if present. Contact action step/impact plus material, strength, mass_kg, velocity_mps, resonance_scale, decay_scale, roughness, tail .01–3s. Tail clipped at release. Explicit contacts, not inferred collisions.
- Maximum project 180 s, each binding 60 s, 128 objects, 32 bindings and 256 contacts per object. No arbitrary code or asset loader in scene input. Original mixer remains authoritative for audio.
- Stable cue IDs and hashes identify changed/added/removed and unchanged cues. Seed change invalidates common cue hashes for reuse purposes. Final mix can change globally due to peak normalization; diff is an invalidation plan, not a persistent synthesized-stem cache.
- Seek evaluates state statelessly, not audio playback. Audition copies decoded PCM samples from a previously rendered mix exactly, without synthesis. No causal/streaming playback or engine-specific adapter yet.

## Usage

```sh
python <skill>/scripts/audio_objects.py compile scene.json --out compiled
python <skill>/scripts/audio_objects.py seek scene.json 2.5
python <skill>/scripts/audio_objects.py diff scene-old.json scene-new.json
python <skill>/scripts/audio_objects.py render scene.json --out result
python <skill>/scripts/audio_objects.py audition result/audio/mix.wav --start 2 --duration 1 --out excerpt.wav
python <skill>/scripts/test_objects.py
```

Compile writes a normal audio plan and binding receipt. Render also invokes the existing mixer and writes stems. Use a new output directory/file. Audit event/instance identity, exact timing, deterministic state, expected spectrum and audible playback separately. The synthetic SFX model is not calibrated physical audio, and these tests do not certify real-time game integration.
