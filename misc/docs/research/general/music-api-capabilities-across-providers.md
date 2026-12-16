# Music-AI capabilities across providers: which deserve an arioso facade verb (2026-12-16)


Scope: every capability below was checked against the provider's live documentation or pricing page on 2026-12-16 (the "seen" date for every price). No paid API was called. A claim I could not confirm on a page I actually read is marked **unverified**. Native parameter names are quoted verbatim in `code`. "Own id" means the input must be a track the provider generated; "upload" means arbitrary audio (URL or file).

Facade rule applied: a capability earns a root verb when at least two providers share it; a free or local default is strongly preferred. arioso already has `generate()` and `enhance(audio, prompt)`; `enhance` routes audio into a platform's audio-conditioning affordance, so audio-to-audio restyling ("cover") is already a facade verb and is treated as a backend of `enhance` below, not a new verb.

## Summary table

Legend: **Y** = documented in the API, **UI** = app only, **N** = not found in the API docs read, **?** = unverified. "own/up" = accepts own generated id / arbitrary upload.

| Capability | sunoapi.org (Suno) | ElevenLabs Music | fal.ai | Mureka | MusicGPT | Specialists (LALAL, AudioShake, Music.ai, Gaudio, Klangio) | Udio | Lyria (Vertex) | Beatoven / Loudly / JEN / Mubert | Local open models |
|---|---|---|---|---|---|---|---|---|---|---|
| Stem separation, 2-stem | Y `separate_vocal`, own/up [1] | Y `two_stems_v1`? (value unverified), upload [20][22] | Y demucs, Seed Audio 1.5, Mureka stem, SAM-Audio [28][29][30][31] | Y `/v1/song/stem` [47] | Y `stem_preset=2_stems` [49b] | Y all five (Klangio ?) [41][43][44][46] | UI only [72] | N [67] | Beatoven: stems of its own tracks only [69]; Loudly: "Instrument Stems" [71] | demucs `--two-stems`, audio-separator RoFormer, Spleeter, SAM-Audio [50][53][55][57] |
| 4-stem (vocals/drums/bass/other) | Y inside `split_stem` (12) [1] | UI says 4; API variation list unverified [22] | Y demucs `htdemucs` [28] | Y up to 5 (AIMLAPI page) [48] | via `stems` list [49b] | Y LALAL multistem, AudioShake, Music.ai, Gaudio [41][43][44][46] | UI | N | N / ? | demucs htdemucs(_ft), Open-Unmix, Spleeter 4stems [50][56][55] |
| 6+ stems | Y `split_stem` up to 12 [1] | Y `six_stems_v1` default (stem names unverified) [20][22] | Y `htdemucs_6s` (+guitar, piano) [28] | Y (model-dependent, names not documented) [30] | Y `6_stems`, 23 named stems [49b] | Y Music.ai 8 musical stems, AudioShake 16+ models, LALAL 6 [44][43][41] | UI | N | N | demucs `htdemucs_6s` [50] |
| Single named instrument | Y `split_stem_advanced` + `stemName` [1] | N | Y SAM-Audio (text prompt, open vocabulary); demucs `stems` filter [31][28] | ? | Y `stems=[...]` [49b] | Y LALAL `stem_separator` (10 stems), AudioShake per-model [41][43] | N | N | N | SAM-Audio (text), ACE-Step 1.5 `extract` + `track_name`, audio-separator `output_single_stem` [57][63][53] |
| Audio to MIDI | Y `/api/v1/midi/generate`, chained on a separation task [3] | N [21] | N found (Replicate has basic-pitch, ?) | Y `midi_zip_url` from stem; `/v1/song/transcribe` (sheet music) [30][47] | Y `audio_to_midi` (upload) [49c] | Klangio Y (MIDI, MusicXML, GP5, PDF) [66]; Music.ai: no MIDI module priced [44]; AudioShake: none [43] | N | N | N | basic-pitch (Apache-2.0), MuScriptor (weights CC-BY-NC) [64][65] |
| Extend / continue | Y `extend` (own), `upload-extend` (upload) [4][6] | Y via inpainting chunks on stored or uploaded song [24][25] | Y ACE-Step `audio-outpaint`, Stable Audio 3 `audio-outpainting` [33][38] | Y `/v1/song/extend` [47] | Y Extend [49a] | N | wrapper `extend` (reverse-engineered) [72][73] | N | JEN "extensions" [70] | MusicGen audio-prompted continuation (CC-BY-NC), Stable Audio 3 inpainting for continuation [75][76] |
| Cover / restyle (audio-to-audio) | Y `upload-cover` (own/up) [5] | Partial: audio reference conditioning, not a cover [26] | Y ACE-Step `audio-to-audio`, Stable Audio 2.5 `audio-to-audio` [34][36] | Y `/v1/song/remix` [47] | Y Cover, Remix [49a] | N | wrapper `audio_conditioning_path` [72] | N | N | ACE-Step 1.5 `cover`, Stable Audio Open/3 a2a (arioso `enhance`) [63] |
| Replace section / inpaint | Y `replace-section` (own/up, 10 s min) [9] | Y inpainting (`source_from` / `AudioRefChunk`) [24][25] | Y ACE-Step `audio-inpaint`, Stable Audio 2.5 `inpaint`, Stable Audio 3 `audio-inpainting` [32][35][37] | Y `/v1/song/region-edit` [47] | Y Inpaint [49a] | N | UI inpaint [72] | N | N | ACE-Step 1.5 `repaint`, Stable Audio 3 inpainting [63][76] |
| Add vocals to instrumental | Y `add-vocals` (upload) [8] | N | N found | ? `/v1/track/generate` (track types undocumented) [47][77] | Y `sing_over_instrumental` [49d] | N | N | N | N | ACE-Step 1.5 `lego` / `complete` (base model) [63] |
| Add accompaniment to vocals | Y `add-instrumental` (upload) [7] | N | N found | ? `/v1/track/generate` [47][77] | N found | N | N | N | N | ACE-Step 1.5 `lego`/`complete`; "vocal-to-BGM" named on the model card [62][63] |
| Lyrics text generation | Y `/api/v1/lyrics` (variants) [10] | N (no endpoint in the 13-endpoint list) [21] | Y Mureka lyrics extend on fal (?) | Y `/v1/lyrics/generate`, `/v1/lyrics/extend` [47] | Y `prompt_to_lyrics` [49e] | N | N | N | N | any LLM (not a music API) |
| WAV / lossless | Y `/api/v1/wav/generate` (separate call) [15] | Y `output_format` pcm/wav (tier-gated) [20][26] | Y per-model `output_format` wav [28][37] | Y stems zip of WAV (AIMLAPI) [48] | ? | Y LALAL `encoder_format` wav/flac; AudioShake `wav` [41][42] | N | Y WAV only [67] | Beatoven `format=wav` default [69]; Loudly lossless WAV [71] | native |
| Music video | Y `/api/v1/mp4/generate` [16] | N (video-to-music only, the reverse) [21] | N | Y `/v1/video/generate`, `/v1/lyrics-video/generate` [47] | N | N | N | N | N | N |
| Cover art (image) | Y `/api/v1/suno/cover/generate` [11] | N | N | N | `generate_album_cover` flag on sing-over [49d] | N | N | N | N | N |
| Persona / custom voice | Y persona + Suno Voice clone [12][18] | Finetunes (style, not voice) [21][26] | N | Y `/v1/song/vocal-clone` [47] | Voice Changer [49a] | LALAL `change_voice` voice packs [41] | N | N | N | N |
| Mashup | Y `/api/v1/generate/mashup` (2 uploads) [13] | N | N | N | N | N | N | N | N | N |
| Sound effects / loops | Y `/api/v1/generate/sounds` (`soundLoop`, `soundTempo`, `soundKey`) [14] | Y `/v1/sound-generation` (`loop`, max 30 s) [27] | Y Stable Audio 3 SFX variants [37] | N | Sound Generator [49a] | N | N | N | Beatoven `looping` flag [69] | Stable Audio 3 Small SFX (open weights) [76] |
| Speech | Y `/api/v1/generate/speech` [17] | Y (core product; not re-checked) | many TTS models | Y `/v1/tts/generate`, `/v1/tts/podcast` [47] | Text To Speech [49a] | N | N | N | N | many |

## 1. Stem separation (top priority)

### Cloud APIs

**sunoapi.org (Suno).** `POST /api/v1/vocal-removal/generate` [1]. Input: `taskId` + `audioId` (own Suno track) or `audioUrl` (any upload, max 20 MB). `type`: `separate_vocal` (default; vocals + instrumental, 10 credits), `split_stem` (up to 12 stems: vocals, backing vocals, drums, bass, guitar, keyboard, strings, brass, woodwinds, percussion, synth, FX/other; 50 credits), `split_stem_advanced` (the instruments named in `stemName`, e.g. Lead Vocal, Drum Kit, Piano, Bass, Synth, Electric Guitar; 20 credits). Output: MP3 URLs by callback (`vocal_url`, `instrumental_url`, per-instrument URLs), alive 14 days; WAV needs a second call to `/api/v1/wav/generate` [1][15]. Every call is billed again; no server-side cache [1]. Price: credit packages are $5 per 1,000 credits up to $1,250 per 275,000 [19], so roughly $0.05 / $0.25 / $0.10 per call for the three types (my arithmetic, seen 2026-12-16).

**ElevenLabs.** `POST /v1/music/stem-separation`, multipart [20]. Body: `file` (required, upload), `stem_variation_id` (optional), `sign_with_c2pa`; query `output_format` (mp3/pcm/ulaw/alaw/opus variants; mp3 192 kbps needs Creator tier, pcm 44.1 kHz needs Pro tier), `enable_logging`. Response: a ZIP with one audio file per stem [20]. The page does not list the allowed `stem_variation_id` values: `two_stems_v1` / `six_stems_v1` (default) come only from a third-party connector page (**unverified**). The Dec 22 2025 blog names "2 stems: vocals and instrumental", "4 stems: vocals, drums, bass, and others" and "6 stems for more detailed control", priced at "0.5× generation cost for 2 stems and 1× generation cost for 4 stems" (6-stem price not given) [22].

**fal.ai.** Four separation endpoints, all on uploaded audio:
- `fal-ai/demucs` [28]: `audio_url`, `model` (`htdemucs`, `htdemucs_ft`, `htdemucs_6s` default, `hdemucs_mmi`, `mdx`, `mdx_extra`, `mdx_q`, `mdx_extra_q`), `stems` (subset of `vocals`, `drums`, `bass`, `other`, `guitar`, `piano`), `segment_length`, `shifts` (1-10), `overlap` (0-1), `output_format` (`wav`, `mp3`). Outputs one File per stem. $0.0007 per second of audio (about $0.042 per minute).
- `bytedance/seed-audio-1.5/stem-separation` [29]: `audio_url` (WAV/MP3, 2-360 s, 90 MB), free-text `prompt` (default asks for vocals, sound effects, background music), `output_format`, `sample_rate`. Output `stems[]` with `type` and `description`. $0.05 per minute per stem returned. Licence not stated.
- `mureka/api/song/stem` [30]: `audio_url` (MP3/M4A, 10 MB), `model` (`audio-separation-1` $0.06, `audio-separation-2` $0.70, `audio-separation-3` default $0.20, per song). Output `zip_url` and optional `midi_zip_url`. Stem names not documented.
- `fal-ai/sam-audio/separate` [31]: `audio_url`, `prompt` (text of the sound to isolate, required), `predict_spans`, `reranking_candidates` (1-7), `acceleration` (`fast`/`balanced`/`quality`), `output_format`. Output `target` + `residual`. $0.05 per 30 s, +$0.025 per 30 s per extra candidate. Siblings: `visual-separate`, `span-separate`.

**Replicate.** `ryan5453/demucs` [39]: `audio`, `model` (deployment serves `htdemucs` only), `format`, `isolate_stem` (gives `{stem}` and `no_{stem}`), `shifts`, `split_overlap`, `seed`, `clip_mode`; outputs bass/drums/other/vocals and the `no_*` complements. Cost per run and hardware not stated on the page read. Other Replicate separation models: **unverified** (search found only demucs variants).

**LALAL.AI** (OpenAPI v1 [41]). Upload `POST /api/v1/upload/`, then `POST /api/v1/split/stem_separator/` (one stem; `presets.stem` in `vocals`, `drum`, `piano`, `bass`, `guitar`, `electric_guitar`, `acoustic_guitar`, `synthesizer`, `strings`, `wind`; `splitter` in `andromeda`, `perseus`, `orion`, `phoenix`, `lyra`, `lynx`, `cepheus`, default `auto`; `dereverb_enabled`; `multivocal=lead_back`; `extraction_level` `deep_extraction`/`clear_cut`; `encoder_format` `mp3`/`wav`/`flac`/`aac`/`ogg`), `POST /api/v1/split/multistem/` (`stem_list` 1-6 of vocals, drum, bass, piano, electric_guitar, acoustic_guitar), `/split/demuser/`, `/split/voice_clean/`, batch variants, `/check/`. Billing in minutes, each stem charged separately; per-minute price not in the spec (**unverified**).

**AudioShake** [42][43]. `POST https://api.audioshake.ai/tasks` with `url` and `targets: [{model, formats}]`, header `x-api-key`; async with webhooks; accepts audio and video. Models (credits/min): `vocals`, `vocals_lead`, `vocals_backing`, `instrumental`, `drums`, `drum_kit` (6 drum stems), `bass`, `guitar`, `guitar_electric`, `guitar_acoustic`, `piano`, `keys`, `strings`, `wind`, `other`, `other-x-guitar`, `residual` (1.0 each); `dialogue`, `effects`, `music_fx` (1.5); `transcription`, `alignment` (1.0, lyrics). USD per credit not published on the pages read (**unverified**). Also a local inference SDK [42].

**Music.ai (Moises)** [44][45]. `GET /upload` then `POST /job` with `workflow` slug and `params`. Pay-as-you-go per minute (seen 2026-12-16): Musical stems (Bass, Drums, Guitars, Keys, Piano, Strings, Vocals, Wind) $0.07; Instrumental stem $0.05; Vocals lead/backing $0.10; Drum stems $0.15; Guitar parts or acoustic/electric $0.10; Cinematic DME $0.05. Workflow-specific parameter names are not on the reference page (**unverified**).

**Gaudio Lab** [46]. `gsep_music_hq_v1` $0.065/min per stem (vocals, drums, bass, electric guitar, piano, others); `gsep_music_shq_v1` $0.10/min (vocals + accompaniment).

**Mureka (direct)** [47]. `POST /v1/song/stem` exists; the request schema does not render on the docs page, so parameters are **unverified**. AIMLAPI's page says up to 5 stems (instrumental, vocals, drums, bass, other) as a WAV zip [48].

**MusicGPT** [49b]. `POST https://api.musicgpt.com/api/public/v2/Extraction`, `audio_url` or `audio_file`, `stem_preset` (`2_stems`, `6_stems`) or `stems` from 23 names (vocals, instrumental, male_vocal, female_vocal, lead_vocal, back_vocal, bass, drums, guitar, piano, keys, strings, winds, rhythm_guitar, solo_guitar, acoustic_guitar, electric_guitar, kick_drum, snare_drum, toms, hi_hat, ride, crash), `preprocessing_options` (Denoise, Deecho, Dereverb). Per-stem credit rate not published.

**Udio.** No documented official API. Stems are a paid UI download per secondary sources (**unverified**); the wrapper arioso uses (UdioWrapper, reverse-engineered, MIT) has no stem function [72].

**Stability AI.** No stem-separation endpoint found; the old API-reference URL now redirects to docs.stability.ai, which I did not read (**unverified**).

**Lyria 2 (Vertex).** `lyria-002` takes only `prompt`, `negative_prompt`, `seed`, `sample_count`; no audio input, no stems [67].

**Beatoven / Loudly / JEN / Mubert.** Beatoven returns `meta.stems_url` (`bass`, `chords`, `melody`, `percussion`) for its own composed tracks only, not separation of arbitrary audio [69]. Loudly's API page lists "Instrument Stems" ("extracting stems such as vocals, drums, and bass") without endpoint details [71]. JEN's API page mentions no stems [70]. Mubert: not checked in depth.

### Local open models

| Model / package | Stems | Licence (code / weights) | Status | Source |
|---|---|---|---|---|
| Demucs v4 (`demucs` on PyPI, 4.1.0, 2026-07-11, Python >= 3.10) | `htdemucs`, `htdemucs_ft` (4 stems, 9.0 dB SDR MUSDB18-HQ for "HT Demucs f.t."), `htdemucs_6s` (+guitar, piano; piano "not working great"), `hdemucs_mmi`, `mdx*` | MIT / "The license of the weights is not clear" (MusDB is research-only; 6-source model trained on an internal Meta dataset) | `facebookresearch/demucs` archived 2025-01-01; maintained fork `adefossez/demucs`, author "not actively working on Demucs anymore" | [50][51][52] |
| `audio-separator` (0.49.1, 2026-12-01, Python >= 3.10, != 3.14.1) | MDX-Net, VR, Demucs, MDXC/RoFormer (BS-RoFormer, Mel-Band RoFormer); default a Mel-Band RoFormer checkpoint; `Separator(output_single_stem=..., output_format=...)`, `load_model(model_filename=...)`, `separate()`, `separate_numpy()` | MIT; README asks to credit UVR for UVR-trained models; per-checkpoint licences not stated | active | [53][54] |
| Spleeter (Deezer) | 2 / 4 / 5 stems (5 adds piano) | MIT code; model licence not stated | TensorFlow; no release date shown | [55] |
| Open-Unmix | 4 stems; SDR vocals 7.21 / bass 6.02 / drums 7.15 / other 4.89 for `umxl` | MIT code; `umxl` weights CC BY-NC-SA 4.0 | last news 2024-04-16 | [56] |
| SAM-Audio (Meta, Dec 2025) | any sound by text, visual or span prompt; returns `target` + `residual`; sizes small/base/large (+ `-tv`) | "SAM License" (terms not summarised on the repo page; **unverified**); gated HF weights | Python >= 3.11, CUDA GPU recommended | [57] |
| ACE-Step 1.5 `extract` | "Extract a specific track (e.g., vocals, drums) from audio"; `track_name`; only on base checkpoints | MIT (code; HF card lists MIT) | 2026; XL released 2026-04-02 | [61][62][63] |
| ZFTurbo Music-Source-Separation-Training | training/inference for BS-RoFormer, Mel-Band RoFormer, SCNet, MDX23C, BandIt, SC-Former and more | MIT code; weight licences not stated | active (2026 footer) | [60] |

### State of the art

- BS-RoFormer (ByteDance): 9.80 dB average SDR on MUSDB18-HQ without extra data; ranked first in the SDX23 music separation track [59].
- MVSEP's Multisong leaderboard (a different test set, not MUSDB18-HQ) top entries seen 2026-12-16: MVSep Ensemble (vocals, instrum) 12.48 dB vocals / 18.79 dB instrumental (2026-11-20); BS Roformer 124 bands 12.33 / 18.64 (2026-07-10); MVSep SC-Former 4-stem 11.54 / 17.85 (2026-12-14) [58]. These are MVSEP's hosted models, mostly not downloadable.
- I found no maintained official 2026 MUSDB18-HQ leaderboard; Mel-Band RoFormer's reported gains over BS-RoFormer come from a search snippet only (**unverified**).

## 2. Audio-to-MIDI (transcription)

- **sunoapi.org**: `POST /api/v1/midi/generate` with `taskId` (of a completed vocal-separation task, required), `audioId` (one separated stem, optional), `callBackUrl`. Output: note lists per detected instrument, each note `pitch`, `start`, `end`, `velocity` (0-1); this is JSON note data, not a .mid file. Cost not stated [3]. So Suno MIDI = separation call + MIDI call, and works on uploads because separation accepts `audioUrl`.
- **Mureka**: `midi_zip_url` returned by the stem endpoint "when available" [30]; `POST /v1/song/transcribe` produces "sheet music with the main melody and chords" (schema not rendered) [47].
- **MusicGPT**: `POST /api/public/v1/audio_to_midi`, `audio_url`/`audio_file`, `sonify_midi`, `save_note_events` [49c].
- **Klangio**: REST API with transcription, source separation, beat, chord and strum jobs; outputs MIDI, MusicXML, PDF, GP5; access by request form; pricing not published [66].
- **Replicate**: `rhelsing/basic-pitch` exists (CPU, `audio_file` input) per search results; page not read (**unverified**).
- **fal.ai**: no audio-to-MIDI model found (**unverified**: absence of evidence).
- **ElevenLabs, AudioShake, Music.ai, Lyria**: none found [21][43][44][67]. Music.ai sells beats, chords, sections and lyric transcription, no MIDI module [44].
- **Local, basic-pitch** (Spotify): 0.4.0, released 2024-08-16, Apache-2.0; documented Python 3.7-3.11, classifiers 3.8-3.11, nothing for 3.12+; backends TensorFlow / CoreML / TFLite / ONNX; `predict()` returns `model_output, midi_data, note_events`; `predict_and_save()` [64]. Python 3.12 support is therefore **undocumented** (I found no issue either way).
- **Local, MuScriptor** (2026): multi-instrument transcription with instrument labels, no velocity; small 100M / medium 300M / large 1.3B; code MIT, weights CC-BY-NC-4.0 (non-commercial); `TranscriptionModel.load_model("large")`, `transcribe_to_midi(...)`; install from git [65].
- **Local, MT3 / YourMT3+**: exists (arXiv 2407.04822); weights licence **unverified**.

## 3. Extend, cover, inpaint, add vocals / accompaniment

### Extend / continue

- **Suno**: `POST /api/v1/generate/extend` (own `audioId`, `continueAt`, `model` V6 family, `prompt`/`lyrics`, `style`, `personaId`, ...) [4]; `POST /api/v1/generate/upload-extend` (`uploadUrl`, audio up to 8 min, `continueAt`, "The model version must match the source music") [6].
- **ElevenLabs**: no "extend" endpoint; extension is done by composing a plan whose chunks reuse `AudioRefChunk {song_id, range}` from a stored song and add `GenerationChunk`s; a song is stored by `store_for_inpainting=true` on compose or by `POST /v1/music/upload` (costs the same as a generation, copyright-screened) [23][24][25]. The blog lists "Extend or shorten music" among Inpainting API uses [22]. A search snippet says upload is "only available to enterprise clients with access to the inpainting feature"; the pages I read do not say so (**unverified**).
- **fal.ai**: `fal-ai/ace-step/audio-outpaint` (`extend_before_duration`, `extend_after_duration` 0-107 s, `tags`, `lyrics`; $0.0002 per generated second) [33]; `fal-ai/stable-audio-3/small/music/audio-outpainting` (`extend_seconds_before`, `extend_seconds_after` 0-120, `prompt`; $0.0265 per audio) [38].
- **Mureka**: `POST /v1/song/extend` ("Extend the song based on the input lyrics"; schema not rendered) [47].
- **MusicGPT**: Extend endpoint exists [49a] (parameters not read).
- **JEN**: API page lists "extensions, intros, fade-outs, and trims"; docs require login [70].
- **Udio**: UdioWrapper `extend`, `add_outro`, `create_complete_song` (reverse-engineered) [72]; PiAPI gateway exposes `continue_song_id`, `continue_at` [73].
- **Local**: MusicGen audio-prompted continuation through transformers' `MusicgenProcessor(audio=...)`; total output capped at 30 s including the prompt; weights CC-BY-NC 4.0 [74][75]. Stable Audio 3 Medium model card: inpainting enables "the continuation of short recordings"; Stability AI Community License [76].

### Cover / restyle (audio-to-audio) — already arioso's `enhance`

- **Suno** `POST /api/v1/generate/upload-cover`: `uploadUrl` (up to 8 min) or `taskId`+`audioId`; `audioWeight`, `styleWeight`, `style`, `lyrics`, `personaId`, `duration` (10-360 s) [5].
- **fal ACE-Step** `fal-ai/ace-step/audio-to-audio`: `audio_url`, `edit_mode` (`lyrics` / `remix`), `original_tags`, `original_lyrics`, `tags`, `lyrics`; $0.0002/s [34].
- **fal Stable Audio 2.5** `fal-ai/stable-audio-25/audio-to-audio`: `audio_url`, `prompt`, `strength` (0.01-1, default 0.8), `total_seconds` (1-190); $0.20 per audio [36].
- **Mureka** `/v1/song/remix` (input song or uploaded audio) [47]; **MusicGPT** Cover and Remix [49a].
- **ElevenLabs** audio reference (~30 s) "does not copy or remix the uploaded audio" and is "not reliable for genre transformation": conditioning, not a cover [26].
- **Local**: ACE-Step 1.5 `task_type="cover"` with `src_audio`/`reference_audio`, `audio_cover_strength` [63].

### Replace a section / inpaint / repaint

- **Suno** `POST /api/v1/generate/replace-section`: `taskId`+`audioId` or `uploadUrl`+`model`; `infillStartS`, `infillEndS` (window >= 10 s, guidance <= 50% of the track), `prompt`, `tags`, `title`, `fullLyrics`, `lyrics` [9].
- **ElevenLabs**: `SongSection.source_from {song_id, range, negative_ranges}` (music_v1) or `AudioRefChunk` + `GenerationChunk` (music_v2, music_v2_5); `store_for_inpainting` [24][25]. music_v1 is deprecated, removal 2027-01-31 [26].
- **fal**: `fal-ai/ace-step/audio-inpaint` (`start_time`, `end_time` 0-240, `*_relative_to`, `variance`; $0.0002/s) [32]; `fal-ai/stable-audio-25/inpaint` (`mask_start`, `mask_end` 0-190; $0.20) [35]; `fal-ai/stable-audio-3/small/music/audio-inpainting` (`mask_start_seconds`, `mask_end_seconds` 0-120; $0.026) [37].
- **Mureka** `/v1/song/region-edit` ("Edit a song based on the specified time range and input lyrics") [47]; **MusicGPT** Inpaint [49a]; **Udio** inpaint in the app only.
- **Local**: ACE-Step 1.5 `task_type="repaint"`, `repainting_start`, `repainting_end` (MIT) [63]; Stable Audio 3 Small/Medium inpainting (open weights, Community License) [76].

### Add vocals / add accompaniment

- **Suno** `POST /api/v1/generate/add-vocals` (`uploadUrl` instrumental, `style`, `title`, `negativeTags` required; `lyrics`, `vocalGender`, `audioWeight`) [8] and `POST /api/v1/generate/add-instrumental` (`uploadUrl` vocal or melody, `tags`, `title`, `negativeTags` required) [7].
- **MusicGPT** `POST /api/public/v1/sing_over_instrumental` (`prompt`, `lyrics` required, `gender`, `generate_album_cover`) [49d].
- **Mureka** `POST /v1/track/generate` "Generate a specific track type from the input song or audio"; allowed track types not rendered (**unverified** whether vocals or full accompaniment) [47][77].
- **Local ACE-Step 1.5**: `lego` ("Generate a specific track based on audio context", `track_name`) and `complete` ("Complete an input audio with additional tracks", `complete_track_classes`), base checkpoint only; the model card names "vocal-to-BGM conversion" [62][63]. Valid `track_name` values are not listed in the docs read (**unverified**).
- ElevenLabs, fal hosted models, Lyria: none found.

## 4. Lyrics generation

- **Suno** `POST /api/v1/lyrics`: `prompt` (max 200 chars), `callBackUrl`; returns several variants (`text`, `title`) [10].
- **Mureka** `POST /v1/lyrics/generate` and `POST /v1/lyrics/extend` [47] (fields not rendered; title + lyrics per page text).
- **MusicGPT** `GET /api/public/v1/prompt_to_lyrics`: `prompt` (1-1000 chars) returns `title`, `music_style`, `lyrics` [49e].
- **ElevenLabs**: no lyrics endpoint among its 13 music endpoints [21]; lyrics are written inside compose / composition plans [24].
- Any general LLM does this; it is not a music-model capability.

## 5. Other capabilities (existence check)

- **WAV / lossless**: Suno needs a separate `/api/v1/wav/generate` per track or stem [15]. Elsewhere it is an output option: ElevenLabs `output_format` pcm/wav tier-gated [20][27], fal `output_format` [28][37], LALAL `encoder_format` (wav, flac) [41], Lyria WAV-only [67], Beatoven `format=wav` default [69]. A format argument, not a verb.
- **Music video**: Suno `/api/v1/mp4/generate` (visualiser, `author`, `domainName`) [16]; Mureka `/v1/video/generate`, `/v1/lyrics-video/generate` [47]. ElevenLabs offers the reverse (video to music) [21].
- **Cover art**: Suno `/api/v1/suno/cover/generate` (usually two images) [11]; MusicGPT `generate_album_cover` flag [49d]. Image models do this generically.
- **Persona / custom voice**: Suno persona (from own track, V4+) and Suno Voice (verification-phrase recording) [12][18]; Mureka `/v1/song/vocal-clone` [47]; LALAL voice packs `change_voice` (voice conversion, not generation) [41]; ElevenLabs music finetunes are style finetunes trained on owned tracks [26].
- **Mashup**: Suno only (`uploadUrlList`, exactly 2) [13].
- **Sound effects / loops**: Suno `/api/v1/generate/sounds` (`soundLoop`, `soundTempo` 1-300, `soundKey`, no duration) [14]; ElevenLabs `/v1/sound-generation` (`text`, `duration_seconds` 0.5-30, `loop`, `prompt_influence`, `model_id` `eleven_text_to_sound_v2`/`v3`) [27]; Stable Audio 3 SFX checkpoints on fal and as open weights [37][76]; MusicGPT Sound Generator [49a].
- **Speech**: Suno `/api/v1/generate/speech` (`customMode`, `script`, `tone`, `backgroundMusic`) [17]; Mureka `/v1/tts/generate`, `/v1/tts/podcast` [47]; MusicGPT TTS [49a]; ElevenLabs (its core business). Out of arioso's scope.

## Recommendation

**Facade verb candidates (>= 2 providers, with a free/local default):**

1. **`separate(audio, *, stems=..., platform=...)`** — clearly the strongest. Cloud: Suno, ElevenLabs, fal (demucs, Seed Audio, Mureka, SAM-Audio), Replicate, LALAL, AudioShake, Music.ai, Gaudio, Mureka, MusicGPT. Local default: `denote.separate` (the separation facade of the `denote` package, which arioso.separate now calls), with demucs `htdemucs` for 4 stems and audio-separator Mel-Band RoFormer for vocals/instrumental. Caveat to record in `PLATFORM_CONFIG`: Demucs weights licence is "not clear" [50], so `commercial_use: unclear` for the local default; a commercial user should pick a cloud backend. A normalised stem vocabulary is needed (`vocals`, `instrumental`, `drums`, `bass`, `other`, `guitar`, `piano`, then provider extras such as `backing_vocals`, `keys`, `strings`, `wind`, `synth`, `fx`), since every provider names them differently (`drum` vs `drums`, `instrumental` vs `no_vocals` vs `accompaniment`). Single-named-instrument extraction is the same verb with one stem (Suno `split_stem_advanced`, LALAL `stem_separator`, demucs `--two-stems`/`isolate_stem`, SAM-Audio text prompt). Open-vocabulary text separation (SAM-Audio) fits as `stems=["solo violin"]` on platforms that accept free text.
2. **`transcribe(audio, ...) -> MIDI`** (audio-to-MIDI) — Suno (chained on separation), Mureka, MusicGPT, Klangio; local basic-pitch (Apache-2.0, already in `denote.transcribe`). Caveat: basic-pitch documents Python <= 3.11 only; MuScriptor is better for multi-instrument but non-commercial. Suno returns note JSON, not a .mid, so the facade must render MIDI.
3. **`extend(audio, *, seconds=..., at=..., prompt=...)`** — Suno (own and upload), ElevenLabs (via stored song + plan), fal ACE-Step outpaint and Stable Audio 3 outpainting, Mureka, JEN, MusicGPT, Udio wrapper. Local default: Stable Audio 3 Small/Medium (Community License, "continuation of short recordings") or MusicGen continuation (non-commercial, 30 s cap). arioso's `generate(continue_from=...)` currently maps to an undocumented Suno field (see [sunoapi-endpoint-inventory.md](sunoapi-endpoint-inventory.md); issue #106), which a dedicated verb would fix.
4. **`inpaint(audio, *, start, end, prompt=..., lyrics=...)`** (replace section / repaint) — Suno, ElevenLabs, fal (ACE-Step, Stable Audio 2.5, Stable Audio 3), Mureka, MusicGPT. Local default: ACE-Step 1.5 `repaint` (MIT) or Stable Audio 3 inpainting. Extend and inpaint could share one verb (`edit(audio, region=...)`, with a region past the end meaning extend), as ElevenLabs and Stable Audio 3 do internally; keep them separate if the progressive-disclosure reading of `extend(audio, seconds=30)` matters more.
5. **Cover / restyle** — do not add a verb: fold Suno `upload-cover`, fal ACE-Step `audio-to-audio`, Stable Audio 2.5 a2a, Mureka remix into `enhance` backends.
6. **`accompany(vocals)` / `add_vocals(instrumental)`** — borderline. Cloud: Suno (both directions), MusicGPT (vocals only), Mureka `track/generate` (unverified). Local: ACE-Step 1.5 `lego`/`complete` (base checkpoint only, track names unverified). Two providers exist, but the local default is unproven; propose as one verb `add_track(audio, track="vocals"|"accompaniment"|..., ...)` after a local ACE-Step smoke test.
7. **`generate_lyrics(prompt)`** — Suno, Mureka, MusicGPT have it, but no music model is needed and the free default is any LLM. Recommend a small helper, not a root verb, or leave to the caller.
8. **Sound effects / loops** — Suno sounds, ElevenLabs SFX, Stable Audio 3 SFX (open weights). This is better served as `generate(..., kind="sfx", loop=True)` affordances than a new verb.

**Format / option, not a verb:** WAV/lossless export (an `output_format` affordance; Suno needs an adapter-internal extra call).

**Suno-only or near-Suno-only (keep platform-only):** mashup (Suno only); cover art (Suno; MusicGPT only as a flag); music video (Suno, Mureka: two providers but outside a music facade); persona / custom voice (Suno persona + voice, Mureka vocal-clone: provider-specific identity objects that do not normalise); speech (out of scope).

## REFERENCES

1. sunoapi.org. [Vocal & Instrument Stem Separation](https://docs.sunoapi.org/suno-api/separate-vocals-from-music). Seen 2026-12-16.
2. sunoapi.org. [Docs index (llms.txt)](https://docs.sunoapi.org/llms.txt). Seen 2026-12-16.
3. sunoapi.org. [Generate MIDI from Audio](https://docs.sunoapi.org/suno-api/generate-midi.md). Seen 2026-12-16.
4. sunoapi.org. [Extend Music](https://docs.sunoapi.org/suno-api/extend-music.md). Seen 2026-12-16.
5. sunoapi.org. [Upload And Cover Audio](https://docs.sunoapi.org/suno-api/upload-and-cover-audio.md). Seen 2026-12-16.
6. sunoapi.org. [Upload And Extend Audio](https://docs.sunoapi.org/suno-api/upload-and-extend-audio.md). Seen 2026-12-16.
7. sunoapi.org. [Add Instrumental](https://docs.sunoapi.org/suno-api/add-instrumental.md). Seen 2026-12-16.
8. sunoapi.org. [Add Vocals](https://docs.sunoapi.org/suno-api/add-vocals.md). Seen 2026-12-16.
9. sunoapi.org. [Replace Music Section](https://docs.sunoapi.org/suno-api/replace-section.md). Seen 2026-12-16.
10. sunoapi.org. [Generate Lyrics](https://docs.sunoapi.org/suno-api/generate-lyrics.md). Seen 2026-12-16.
11. sunoapi.org. [Generate Music Cover (cover image)](https://docs.sunoapi.org/suno-api/cover-suno.md). Seen 2026-12-16.
12. sunoapi.org. [Generate Persona](https://docs.sunoapi.org/suno-api/generate-persona.md). Seen 2026-12-16.
13. sunoapi.org. [Generate Mashup](https://docs.sunoapi.org/suno-api/generate-mashup.md). Seen 2026-12-16.
14. sunoapi.org. [Generate Sounds](https://docs.sunoapi.org/suno-api/generate-sounds.md). Seen 2026-12-16.
15. sunoapi.org. [Convert to WAV Format](https://docs.sunoapi.org/suno-api/convert-to-wav-format.md). Seen 2026-12-16.
16. sunoapi.org. [Create Music Video](https://docs.sunoapi.org/suno-api/create-music-video.md). Seen 2026-12-16.
17. sunoapi.org. [Generate Speech](https://docs.sunoapi.org/suno-api/generate-speech.md). Seen 2026-12-16.
18. sunoapi.org. [Suno Voice Create Custom Voice](https://docs.sunoapi.org/suno-api/suno-voice-generate.md). Seen 2026-12-16.
19. sunoapi.org. [Home page, credit packages](https://sunoapi.org/). Seen 2026-12-16.
20. ElevenLabs. [Stem Separation API reference](https://elevenlabs.io/docs/api-reference/music/separate-stems). Seen 2026-12-16.
21. ElevenLabs. [Music API reference index (llms.txt)](https://elevenlabs.io/docs/api-reference/music/llms.txt). Seen 2026-12-16.
22. ElevenLabs. [Eleven Music: new tools for exploring, editing and producing music with AI](https://elevenlabs.io/blog/eleven-music-new-tools-for-exploring-editing-and-producing-music-with-ai) (blog, 2025-12-22).
23. ElevenLabs. [Upload Music](https://elevenlabs.io/docs/api-reference/music/upload.md). Seen 2026-12-16.
24. ElevenLabs. [Compose music](https://elevenlabs.io/docs/api-reference/music/compose.md). Seen 2026-12-16.
25. ElevenLabs. [Music inpainting guide](https://elevenlabs.io/docs/eleven-api/guides/how-to/music/inpainting). Seen 2026-12-16.
26. ElevenLabs. [Eleven Music capabilities](https://elevenlabs.io/docs/overview/capabilities/music.md). Seen 2026-12-16.
27. ElevenLabs. [Text to sound effects](https://elevenlabs.io/docs/api-reference/text-to-sound-effects/convert.md). Seen 2026-12-16.
28. fal.ai. [Demucs (fal-ai/demucs) llms.txt](https://fal.ai/models/fal-ai/demucs/llms.txt). Seen 2026-12-16.
29. fal.ai. [Seed Audio 1.5 stem separation](https://fal.ai/models/bytedance/seed-audio-1.5/stem-separation/llms.txt). Seen 2026-12-16.
30. fal.ai. [Mureka Stem Separation](https://fal.ai/models/mureka/api/song/stem/llms.txt). Seen 2026-12-16.
31. fal.ai. [SAM Audio separate](https://fal.ai/models/fal-ai/sam-audio/separate/llms.txt). Seen 2026-12-16.
32. fal.ai. [ACE-Step Audio Inpaint](https://fal.ai/models/fal-ai/ace-step/audio-inpaint/llms.txt). Seen 2026-12-16.
33. fal.ai. [ACE-Step Audio Outpaint](https://fal.ai/models/fal-ai/ace-step/audio-outpaint/llms.txt). Seen 2026-12-16.
34. fal.ai. [ACE-Step audio-to-audio](https://fal.ai/models/fal-ai/ace-step/audio-to-audio/llms.txt). Seen 2026-12-16.
35. fal.ai. [Stable Audio 2.5 inpaint](https://fal.ai/models/fal-ai/stable-audio-25/inpaint/llms.txt). Seen 2026-12-16.
36. fal.ai. [Stable Audio 2.5 audio-to-audio](https://fal.ai/models/fal-ai/stable-audio-25/audio-to-audio/llms.txt). Seen 2026-12-16.
37. fal.ai. [Stable Audio 3 Small Music audio inpainting](https://fal.ai/models/fal-ai/stable-audio-3/small/music/audio-inpainting/llms.txt). Seen 2026-12-16.
38. fal.ai. [Stable Audio 3 Small Music audio outpainting](https://fal.ai/models/fal-ai/stable-audio-3/small/music/audio-outpainting/llms.txt). Seen 2026-12-16.
39. Replicate. [ryan5453/demucs](https://replicate.com/ryan5453/demucs/llms.txt). Seen 2026-12-16.
40. Replicate. rhelsing/basic-pitch (search result only, page not read; unverified).
41. LALAL.AI. [Public API v1 OpenAPI spec](https://www.lalal.ai/api/v1/openapi.json). Seen 2026-12-16.
42. AudioShake. [Developer docs](https://developer.audioshake.ai/). Seen 2026-12-16.
43. AudioShake. [Models](https://developer.audioshake.ai/models). Seen 2026-12-16.
44. Music.ai. [Pricing](https://music.ai/pricing/). Seen 2026-12-16.
45. Music.ai. [API reference](https://music.ai/docs/api/reference/) and [FAQ](https://music.ai/docs/faq/). Seen 2026-12-16.
46. Gaudio Lab. [Developers pricing](https://www.gaudiolab.com/developers/resources/pricing). Seen 2026-12-16.
47. Mureka. [API platform docs (operation index)](https://platform.mureka.ai/docs/). Seen 2026-12-16.
48. AIMLAPI. [Mureka stem](https://docs.aimlapi.com/api-references/music-models/mureka/stem.md). Seen 2026-12-16.
49. MusicGPT. 49a. [Docs index (llms.txt)](https://docs.musicgpt.com/llms.txt); 49b. [Extraction](https://docs.musicgpt.com/api-documentation/endpoint/extraction.md); 49c. [Audio To MIDI](https://docs.musicgpt.com/api-documentation/endpoint/audio_to_midi.md); 49d. [Sing Over Instrumental](https://docs.musicgpt.com/api-documentation/endpoint/sing_over_instrumental.md); 49e. [Lyrics Generator](https://docs.musicgpt.com/api-documentation/endpoint/lyrics_generator.md). Seen 2026-12-16.
50. Défossez A. [adefossez/demucs (maintained fork)](https://github.com/adefossez/demucs). Seen 2026-12-16.
51. Meta. [facebookresearch/demucs (archived)](https://github.com/facebookresearch/demucs). Seen 2026-12-16.
52. PyPI. [demucs](https://pypi.org/project/demucs/). Seen 2026-12-16.
53. nomadkaraoke. [python-audio-separator](https://github.com/nomadkaraoke/python-audio-separator). Seen 2026-12-16.
54. PyPI. [audio-separator](https://pypi.org/project/audio-separator/). Seen 2026-12-16.
55. Deezer. [Spleeter](https://github.com/deezer/spleeter). Seen 2026-12-16.
56. sigsep. [open-unmix-pytorch](https://github.com/sigsep/open-unmix-pytorch). Seen 2026-12-16.
57. Meta. [facebookresearch/sam-audio](https://github.com/facebookresearch/sam-audio). Seen 2026-12-16.
58. MVSEP. [Multisong leaderboard, sorted by vocals](https://mvsep.com/quality_checker/multisong_leaderboard?sort=vocals). Seen 2026-12-16.
59. Lu W-T, et al. [Music Source Separation with Band-Split RoPE Transformer (arXiv 2309.02612)](https://arxiv.org/abs/2309.02612v2).
60. ZFTurbo. [Music-Source-Separation-Training](https://github.com/ZFTurbo/Music-Source-Separation-Training). Seen 2026-12-16.
61. ACE-Step. [ACE-Step 1.5 repository](https://github.com/ace-step/ACE-Step-1.5). Seen 2026-12-16.
62. ACE-Step. [Ace-Step1.5 model card](https://huggingface.co/ACE-Step/Ace-Step1.5). Seen 2026-12-16.
63. Hugging Face. [Diffusers AceStepPipeline (v0.39.0)](https://huggingface.co/docs/diffusers/v0.39.0/api/pipelines/ace_step.md). Seen 2026-12-16.
64. PyPI. [basic-pitch](https://pypi.org/project/basic-pitch/). Seen 2026-12-16.
65. MuScriptor. [muscriptor-large model card](https://huggingface.co/MuScriptor/muscriptor-large/blob/main/README.md). Seen 2026-12-16.
66. Klangio. [API docs](https://api-docs.klang.io). Seen 2026-12-16.
67. Google Cloud. [Lyria music generation API reference](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/model-reference/lyria-music-generation). Seen 2026-12-16.
68. Google Cloud. [Lyria 3 and Lyria 3 Pro on Vertex AI (blog, 2026-04-08)](https://cloud.google.com/blog/products/ai-machine-learning/lyria-3-and-lyria-3-pro-on-vertex-ai/).
69. Beatoven. [public-api spec](https://github.com/Beatoven/public-api/blob/main/docs/api-spec.md). Seen 2026-12-16.
70. JEN. [API page](https://www.jenmusic.ai/api). Seen 2026-12-16.
71. Loudly. [Music API](https://www.loudly.com/music-api). Seen 2026-12-16.
72. flowese. [UdioWrapper](https://github.com/flowese/UdioWrapper). Seen 2026-12-16.
73. PiAPI. [Udio song extend](https://piapi.ai/docs/song-api/udio-song-extend). Seen 2026-12-16.
74. Meta. [facebook/musicgen-melody model card](https://huggingface.co/facebook/musicgen-melody). Seen 2026-12-16.
75. Hugging Face. [Transformers MusicGen docs, Audio-Prompted Generation](https://huggingface.co/docs/transformers/model_doc/musicgen). Seen 2026-12-16.
76. Stability AI. [stable-audio-3-medium model card](https://huggingface.co/stabilityai/stable-audio-3-medium). Seen 2026-12-16.
77. each::labs. [Mureka API (blog, 2026-12-11)](https://www.eachlabs.ai/blog/mureka-api).
