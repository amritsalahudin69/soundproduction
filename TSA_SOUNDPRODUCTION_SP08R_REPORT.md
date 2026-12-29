# TSA Soundproduction SP08R - laporan rekonsiliasi runtime

- Tanggal: 2026-12-29
- Mode TSA: 2 - Feature Patch
- Baseline: `aaa0693`
- Status: runtime dan sample terverifikasi; SP09 tidak dimulai.

## Ringkasan

Runtime Soundproduction v0.8.1 berhasil dipasang di Windows dan WSL tanpa mengganti Python 3.14 yang sudah ada atau mengubah version guard. Seluruh 59 regression test dan core self-test lulus pada kedua platform. Tiga sample utama sudah dirender secara lokal, didekode oleh FFmpeg di Windows dan WSL, serta lulus cek durasi dan non-silence.

Tidak ada source core/provider yang diubah. Audio dibuat dengan Piper lokal, synthesizer simbolik bawaan, FluidSynth, renderer object/spatial, mixer dan mastering yang sudah ada. Tidak digunakan ChatGPT Sound, cloud TTS, atau API generative audio eksternal.

## Runtime dan dependency

| Komponen | Windows | WSL |
|---|---|---|
| Python | 3.12.10; 3.14.4 tetap terpasang | 3.12.3 |
| Runtime eksternal | `%LOCALAPPDATA%\Soundproduction\runtime` | `~/.local/share/soundproduction/runtime` |
| NumPy / Piper / ONNX Runtime | 2.3.5 / 1.9.3 / 1.32.0 | 2.3.5 / 1.9.3 / 1.32.0 |
| pyfluidsynth | 1.3.4 terpasang; library native tidak tersedia | 1.3.4; FluidSynth 2.3.4 berhasil dimuat |
| SoundFont | Tidak tersedia | TimGM6mb.sf2, SHA-256 `c5378b62028c920cb11e4803327983fee2f2cdff5dc89c708e39da417e51c854` |
| FFmpeg | build Windows lokal; decode sample lulus | 6.1.1; decode sample lulus |

`setup_runtime.py install --profile all` berhasil di kedua runtime. Dependency Python: NumPy 2.3.5, piper-tts 1.9.3, onnxruntime 1.32.0, pathvalidate 3.3.1, flatbuffers 26.12.11, protobuf 7.37.1, dan pyfluidsynth 1.3.4.

FluidSynth WSL dan SoundFont diekstrak ke runtime pengguna dari paket Ubuntu; tidak ada instalasi paket sistem dengan hak istimewa. Paket native `libfluidsynth3` 2.3.4-1build3 dan `libinstpatch-1.0-2` 1.1.6-1build2. SoundFont berlisensi GPL-2; pengguna mengizinkan pemakaiannya hanya untuk sample uji lokal. Tidak ada SoundFont atau model yang ditambahkan ke Git.

## Status validasi

| Pemeriksaan | Windows | WSL |
|---|---|---|
| 59 regression test | PASS | PASS |
| `audio_core.py self-test` | PASS | PASS |
| Piper/ONNX; suara Inggris dan Indonesia dirender lokal | PASS | PASS |
| Native scoring, procedural ambience, object/spatial audio, mix/master | PASS melalui sample WSL; TTS juga diuji di Windows | PASS |
| FluidSynth + SoundFont | NOT_TESTED: library native Windows tidak tersedia | PASS: score aktual dirender |
| Decode, durasi dan non-silence ketiga sample | PASS | PASS |
| Copilot CLI native discovery | PASS: `soundproduction` tampil di `copilot skill list` setelah direktori skill didaftarkan | Berlaku untuk discovery CLI yang sama |

Sample utama berada di `samples\SP08R\` dan diabaikan Git:

| File | Durasi | Isi |
|---|---:|---|
| `humanoid-voice-showcase.wav` | 30.000 s | Piper Lessac berbahasa Inggris dan Piper Indonesian; dialogue processing lokal |
| `cinematic-scoring.wav` | 59.999979 s | Komposisi orisinal 7 track dengan instrumen native |
| `integrated-dialogue-music-ambience-sfx.wav` | 30.000 s | Dialog, score, ambience, object SFX, spatial processing dan synthesis; mix serta mastering lokal |

Bukti tambahan scoring FluidSynth: `samples\SP08R\score-fluidsynth\score.wav` (59.999979 s), dengan MIDI, receipt, dan cue plan di direktori sample. Master terintegrasi terukur `-16.0 LUFS` dan `-3.38 dBTP`, di bawah ceiling `-1 dBTP`. Ini validasi numerik/decode, bukan penilaian kualitas dengar.

## Lisensi, discovery, dan hygiene repository

Voice pack Lessac berstatus riset saja. Pack `id_ID-news_tts-medium` juga dipakai hanya dengan `--research-only`; provenance/licensenya belum tuntas dan model card yang dipin bermasalah. Sample suara hanya untuk uji privat, bukan clearance komersial. Receipt menyatakan `cloning: false`; tidak ada voice cloning atau phoneme alignment yang diklaim.

Discovery global Copilot CLI diverifikasi dan direktori repository didaftarkan melalui `copilot skill add`. Untuk project-local, `references/portability.md` mencatat lokasi discovery Copilot yang didukung dan mengharuskan folder skill lengkap agar `scripts/` serta `references/` ikut tersedia. Project-local discovery tidak diuji dari root repository ini karena root tersebut bukan salah satu lokasi skill project native.

Ditambahkan `.gitattributes` untuk teks LF dan batch Windows CRLF, serta `.gitignore` untuk virtual environment, model, SoundFont, cache, audio hasil render dan temporary evidence. Source line ending yang terbaca oleh Git konsisten LF.

## Perubahan, batasan, dan status akhir

File repository yang diubah/ditambahkan: `.gitattributes`, `.gitignore`, `references/portability.md`, dan laporan ini. Core, provider boundaries, `TSAVSkill`, `EXVIDSkill`, `VIDSOFT`, dan `VisualFX` tidak diubah. Sample, receipt, MIDI, dan plan tetap lokal di folder yang diabaikan Git.

Batasan aktual: scoring tersampel FluidSynth belum diuji di Windows; voice pack riset tidak cleared untuk penggunaan komersial; hasil numerik tidak menjamin mutu perseptual. Tidak ada commit, push, atau Stable promotion. Hasil sample menunggu penerimaan pengguna; SP09 belum dimulai.
