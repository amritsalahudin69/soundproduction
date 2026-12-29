# TSA Soundproduction SP10 Stable Release Report

- Date: 2026-12-29
- Release: Soundproduction v1.0.0 Stable
- Baseline: `aaa0693`
- Status: Local package and repository reconciliation complete; not published.

## Release artifacts

| Artifact | Path | SHA-256 |
|---|---|---|
| Portable release | `C:\Users\HWI-ADMIN\Downloads\Soundproduction_v1.0.0.zip` | `5505583de2782d9a8c1003788abcac6ad85356dbdf6838863d93e0bf760301a6` |
| Release checksum | `C:\Users\HWI-ADMIN\Downloads\Soundproduction_v1.0.0.zip.sha256` | Contains the release ZIP hash above |
| Pre-cleanup development backup | `C:\Users\HWI-ADMIN\Downloads\Soundproduction_Development_Backup.zip` | `ae9d52dc025071fc2ef5d9b000cc89c79c0b71f702c6715347c7e0f61d9ae299` |

The release ZIP is 9,783,677 bytes and contains 40 SHA-256-manifested files plus `release_manifest.json`. The manifest records the `aaa0693` baseline, excludes itself from its file list, and covers 11,729,451 bytes. ZIP member paths use POSIX separators. The only included audio is `demos/cinematic-scoring.wav`, whose SHA-256 is `914593a9df1716aa06b2be1bf47df14434483a40bf909789b504ec9a1f8a1f92`. Its separate CC BY 4.0 grant applies only to that demo; the repository does not declare a source-code license.

The backup contains the pre-cleanup working tree, `.git`, `.tsa`, all 288 source and artifact files, and an internal per-file SHA-256 manifest. Its 475,752,872 source bytes were checked against the archive; CRC and per-file hashes passed. It includes the original SP09 production report, audio, stems, receipts, plans, and samples.

## Changes and cleanup

- Added the English v1.0.0 README, `VERSION`, release manifest, demo and demo-only license.
- Updated the `SKILL.md` version and the architecture and portability references.
- Added and staged `.gitattributes` and `.gitignore`. Tracked text files use LF; Windows batch files retain their configured CRLF rule. The tracked attribute file itself is LF in both index and working tree; no local `.git/info/attributes` override is used.
- Added this SP10 report. Core/provider source and dependency manifests were not changed.
- After verifying the external backup, removed repository `samples/`, `production/`, and `scripts/__pycache__/`. The licensed demo remains in `demos/`; no model weights, SoundFonts, virtual environments, or Python bytecode remain in the repository. SP09 production evidence remains preserved in the external backup.

## Validation

| Check | Result |
|---|---|
| Manifest SHA-256 and source inventory | PASS: all 40 listed files matched |
| ZIP CRC, member inventory, POSIX paths, prohibited payload scan | PASS; no model, SoundFont, cache, environment, or unlicensed audio included |
| Windows extraction and source hash comparison | PASS |
| WSL extraction and source hash comparison | PASS |
| README relative links | PASS: 14 links in source, Windows extraction, and WSL extraction |
| Portable setup CLI | PASS: extracted installer help runs with Windows Python 3.12 and WSL Python 3.12; external `--root` option accepted |
| Existing regression suite and core self-test | Windows PASS and WSL PASS, per the retained SP08R report (59 tests and self-test on each); not rerun because core/runtime source and dependency manifests were unchanged |
| Backup integrity after repository cleanup | PASS: external archive SHA-256 unchanged |

The existing external runtimes were reused; SP10 did not reinstall dependencies or render audio.
The installed TSA CLI release matrix reports `ok: true` (CLI 1.7.5, Core API 1.0). Its `release integrity` check was also pointed at this repository, but returned missing TSA framework files such as `README_FIRST.md` and the TSA AI contract; that result is not a Soundproduction integrity verdict. Soundproduction integrity is established by the package-specific manifest, ZIP, extraction, and backup checks above.

## Runtime, capabilities, and limitations

The retained SP08R evidence records Windows Python 3.12.10 and WSL Python 3.12.3; NumPy 2.3.5, Piper 1.9.3, ONNX Runtime 1.32.0, and pyFluidSynth 1.3.4. WSL also has FluidSynth 2.3.4 and an externally stored, user-authorized SoundFont. The Windows native FluidSynth library is unavailable. No runtime, model, SoundFont, or dependency binary is packaged.

SP09's original local production evidence records five 48 kHz stereo WAVs at 60 seconds, aligned stems, 19 cue receipts, and a master measured at -16.01 LUFS / -1.92 dBTP. No cloud audio provider or FluidSynth was used for that production. The SP09 report's then-pending acceptance note is superseded by the SP10 request, which explicitly confirms user acceptance; no production was rerendered.

Known limitations remain:

- FluidSynth scoring on Windows: **NOT_TESTED**.
- Voice cloning: **NOT_IMPLEMENTED**.
- Automatic phoneme alignment: **NOT_IMPLEMENTED**.
- Research voice models are not automatically cleared for commercial use or redistribution.
- User acceptance is not objective certification of intelligibility, aesthetic quality, or universal audio quality; SP09 playback intelligibility was not independently assessed.
- Spatial rendering is an offline stereo approximation, not HRTF/binaural or full physical acoustics; native instruments are synthetic.

No commit, tag, push, GitHub Release, or Stable promotion outside this local package was made.
