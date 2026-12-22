# Suno API Reference (sunoapi.org)

> Complete REST API reference for [sunoapi.org](https://sunoapi.org/), a third-party
> API wrapper for [Suno](https://suno.com/) — the leading AI music generation platform.
> Source documentation: [docs.sunoapi.org](https://docs.sunoapi.org/)

**Last updated: 2026-03-13** (generate parameters re-checked 2026-10-20, see below)

## 2026-12 changes (from the live docs, 2026-12-16)

- New current models `V6_1` and `V6_1_WILD` (duration works on them too).
- `defaultParamFlag` is gone from extend and upload-extend: both always run in custom mode, with every text field optional.
- `/api/v1/generate` documents no clip-continuation field: extending a Suno clip is `/api/v1/generate/extend` (`audioId` and `model` required; `continueAt`, `taskId`, text and controls optional). arioso routes `continue_from` there (`Adapter.extend`), and refuses to send any field an endpoint does not document (`api.fields` in the config), since the API ignores unknown fields without an error.

## 2026-10 changes to `/api/v1/generate` (from the live docs)

- Models: `V6` (default), `V6_WILD`, `V6_MINI` are current; `V5_5`, `V5`, `V4_5PLUS`, `V4_5ALL`, `V4_5`, `V4` are deprecated.
- New custom-mode fields: `duration` (10-360 s; V5_5 and the V6 family), `styleWeight` (0-1), `weirdnessConstraint` (0-1), `audioWeight` (0-1, vocals only), `variety` (integer 0-4, default 1), `vocalGender` (`m`/`f`), `lyrics` (up to 5,000 chars on V6, takes priority over `prompt`), `personaId`/`personaModel`.
- Non-custom mode accepts `imageUrls` (up to 5), `videoUrls` (1) and `audioUrls` as inputs.
- Limits on V6: style and negativeTags up to 1,000 chars, title up to 80.
- arioso maps them as `duration=`, `style_weight=`, `weirdness=`, `variety=`, `vocal_gender=` (adapter-level parameters; validated before the call).

---

## Prompt Engineering

[Suno](https://suno.com/) (accessed here via [sunoapi.org](https://sunoapi.org/),
which provides a REST API to Suno's generation capabilities) has two input modes
that handle prompts differently:

### Simple Mode vs Custom Mode

- **Simple mode** (`customMode: false`): The `prompt` field is a free-text description of the desired music. Suno interprets the text holistically to determine genre, mood, lyrics, and style.
- **Custom mode** (`customMode: true`): Triggered when `lyrics`, `genre`/`style`, or `title` are provided. In this mode, `prompt` becomes the **lyrics** field and `style` is a separate tag-based genre descriptor.

### Style/Genre Tags (the `style` field in Custom Mode)

The `style` field accepts comma-separated genre and style descriptors. This is the primary way to control the musical output in custom mode.

**Effective tag format:** Comma-separated list of descriptors, ordered from most to least important.

**Examples:**
- `"indie folk, acoustic, warm, nostalgic"`
- `"trap, dark, 808 bass, aggressive, Atlanta"`
- `"90s alternative rock, grunge, distorted guitars, melancholic"`
- `"jazz fusion, complex harmonies, upbeat, brass section"`

**Tag categories that work well:**
- **Genre/subgenre:** pop, rock, jazz, hip-hop, electronic, R&B, folk, country, metal, ambient, classical, lo-fi, reggae, blues, funk, soul, punk, grunge, disco, house, techno, trap, drill
- **Era/decade:** 60s, 70s, 80s, 90s, 2000s, retro, modern, vintage
- **Mood/emotion:** upbeat, melancholic, aggressive, calm, dark, bright, euphoric, haunting, romantic, bittersweet, triumphant, anxious, dreamy
- **Instrumentation:** acoustic guitar, electric guitar, piano, synth, 808 bass, strings, brass, woodwinds, drums, percussion, organ, harp, violin, cello
- **Vocal descriptors:** male vocals, female vocals, choir, falsetto, raspy, smooth, breathy, powerful, whispered, spoken word, harmonies
- **Production:** lo-fi, hi-fi, polished, raw, reverb-heavy, dry, compressed, spacious, analog, crisp, distorted, clean

### Structure Metatags (in Lyrics/Prompt)

Suno supports structure metatags within lyrics to control song form:

- `[Verse]`, `[Verse 1]`, `[Verse 2]` -- verse sections
- `[Chorus]` -- chorus sections
- `[Pre-Chorus]` -- pre-chorus transition
- `[Bridge]` -- bridge section
- `[Outro]` -- ending section
- `[Intro]` -- instrumental intro
- `[Instrumental]`, `[Interlude]` -- non-vocal sections
- `[Break]` -- a musical break
- `[Hook]` -- hook section
- `[Rap]`, `[Spoken Word]` -- spoken/rap sections

**Example lyrics with metatags:**
```
[Verse 1]
Walking through the city rain
Neon lights reflect the pain

[Pre-Chorus]
But something's changing in the air

[Chorus]
We rise above the noise tonight
Stars are burning ever bright

[Verse 2]
Morning comes with golden haze
Lost in wonder, lost in praise

[Chorus]
We rise above the noise tonight
Stars are burning ever bright

[Outro]
(Fade out with humming)
```

### Vocal Tags (in Lyrics)

Suno recognizes vocal style and delivery tags within lyrics:

**Delivery:** `[Whisper]`, `[Spoken Word]`, `[Rap]`, `[Belting]`, `[Falsetto]`, `[Crooning]`, `[Operatic]`, `[Scat]`, `[Growl]`

**Voice character:** `[Male Vocal]`, `[Female Vocal]`, `[Duet]`, `[Choir]`, `[Boy]`, `[Girl]`, `[Harmonies]`

**Vocal effects:** `[Reverb]`, `[Delay]`, `[AutoTune]`, `[No AutoTune]`, `[Distorted Vocals]`, `[Vocoder]`, `[Telephone Effect]`

**Inline delivery cues** (parenthetical, within lyrics text):
- `(whispered)`, `(shouted)`, `(spoken)` -- delivery modifiers
- `(fade out)`, `(building)` -- dynamic cues
- `(guitar solo)`, `(drum fill)` -- instrumental cues

### Sound Effect Tags (in Lyrics)

Placed inline for ambient or transitional effects:
- `[Birds Chirping]`, `[Rain]`, `[Thunder]`, `[Ocean Waves]`
- `[Applause]`, `[Cheering]`, `[Clapping]`
- `[Silence]`, `[Wind Blowing]`

### Tips for Better Results

1. **Structure tags are [10x more powerful](https://musicsmith.ai/blog/ai-music-generation-prompts-best-practices) than style tags.** Always include `[Verse]`, `[Chorus]`, etc. in lyrics.
2. **Front-load important tags.** The first 20-30 words of the style field have the most impact.
3. **Be specific with genre:** "90s Seattle grunge" beats "rock". Combine genre + era for precision.
4. **Limit instruments to 2-4.** More than 4 confuses the model and produces inconsistent results.
5. **Limit genres to 1-2.** Two-genre fusion works (e.g., "Lo-fi Hip Hop, Jazz"); three+ typically fails.
6. **Use comma-separated tags, not prose.** Suno parses `"80s Synth Pop, Female Vocal, Breathy, Romantic"` better than a full sentence describing the same thing.
7. **Use negative tags:** The `negativeTags` parameter excludes unwanted styles (e.g., "autotune, EDM").
8. **Match lyrics to style:** Lyrics should fit the rhythm and syllable patterns of the chosen genre.
9. **Duration awareness:** V4 supports up to 4 min, V4_5+ supports up to 8 min. Longer songs need more structural metatags.
10. **Avoid artist names:** Content policy blocks them. Use [name-free style descriptors](https://www.arxiv.org/pdf/2509.00654) (genre + mood + instrumentation + production style) instead.
11. **Instrumental tracks:** Set `instrumental: true` AND omit lyrics for best results.
12. **Style Boost endpoint:** Use `POST /api/v1/style/generate` to expand brief style descriptions into richer ones.
13. **Regenerate before rewriting.** Generate 3-5 times with the same prompt before changing it -- results vary significantly between runs.

### Character Limits

| Parameter | V4 | V4_5 / V4_5PLUS / V5 | V4_5ALL |
|-----------|----|-----------------------|---------|
| `prompt` (lyrics) | 3,000 chars | 5,000 chars | 5,000 chars |
| `style` | 200 chars | 1,000 chars | 1,000 chars |
| `title` | 80 chars | 100 chars | 80 chars |

### Links

- [Suno Tags Complete Reference](https://musci.io/blog/suno-tags) (musci.io) — exhaustive taxonomy of structure, voice, instrument, mood, genre, and style tags
- [HookGenius Suno Style Tags Guide](https://hookgenius.app/learn/suno-style-tags-guide/) — 300+ searchable, copy-ready tags
- [SunoMetaTagCreator](https://sunometatagcreator.com/metatags-guide) — interactive tag builder with 1000+ tags and drag-and-drop interface
- [Suno Help Center](https://help.suno.com/) — official Suno documentation
- [Suno/Udio Scraped Prompts Analysis](https://arxiv.org/abs/2509.11824) ([GitHub](https://github.com/mister-magpie/aims_prompts)) — empirical study of 100K+ real prompts from Suno and Udio (May–Oct 2024)
- [Data-Driven Analysis of Text-Conditioned AI-Generated Music](https://arxiv.org/abs/2509.11824) (KTH, 2024) — statistical analysis of prompt distributions and genre/tag co-occurrence patterns across 101,953 songs
- [SunoCaps Dataset](https://www.sciencedirect.com/science/article/pii/S2352340924007078) — 256 prompt-output pairs with expert annotations for prompt alignment evaluation
- [OpenMusicPrompt](https://openmusicprompt.com/) — prompt expansion tool supporting Suno, Udio, and Stable Audio
- [MusicSmith Best Practices](https://musicsmith.ai/blog/ai-music-generation-prompts-best-practices) — cross-platform prompt engineering guide with 20+ examples

---

## Table of Contents

- [Overview](#overview)
- [Authentication](#authentication)
- [Base URL](#base-url)
- [AI Model Versions](#ai-model-versions)
- [Common Patterns](#common-patterns)
  - [Task Lifecycle](#task-lifecycle)
  - [Callback (Webhook) System](#callback-webhook-system)
  - [Error Codes](#error-codes)
  - [Data Retention](#data-retention)
- [Endpoints](#endpoints)
  - [Generate Music](#generate-music)
  - [Extend Music](#extend-music)
  - [Upload and Extend Audio](#upload-and-extend-audio)
  - [Upload and Cover Audio](#upload-and-cover-audio)
  - [Generate Mashup](#generate-mashup)
  - [Add Vocals](#add-vocals)
  - [Add Instrumental](#add-instrumental)
  - [Generate Lyrics](#generate-lyrics)
  - [Get Timestamped Lyrics](#get-timestamped-lyrics)
  - [Separate Vocals from Music](#separate-vocals-from-music)
  - [Convert to WAV Format](#convert-to-wav-format)
  - [Boost Music Style](#boost-music-style)
  - [Create Music Video](#create-music-video)
  - [Get Music Generation Details](#get-music-generation-details)
  - [Get Remaining Credits](#get-remaining-credits)

---

## Overview

Suno API provides AI music generation, audio processing, lyrics creation, and video production capabilities via a REST API.

Key features:
- 99.9% uptime guarantee
- 20-second streaming output
- Watermark-free commercial output
- High-concurrency scalable architecture
- Webhook callbacks for async task completion

---

## Authentication

All requests require a Bearer token in the `Authorization` header:

```
Authorization: Bearer YOUR_API_KEY
```

API keys are obtained from the [API Key Management Page](https://sunoapi.org/api-key).

---

## Base URL

```
https://api.sunoapi.org
```

---

## AI Model Versions

| Model | Key Features | Max Duration |
|-------|-------------|--------------|
| `V4` | Enhanced vocals | Up to 4 minutes |
| `V4_5` | Smart prompts | Up to 8 minutes |
| `V4_5PLUS` | Richer tones | Up to 8 minutes |
| `V4_5ALL` | Better song structure | Up to 8 minutes |
| `V5` | Latest cutting-edge model | Up to 8 minutes |

---

## Common Patterns

### Task Lifecycle

Most endpoints are asynchronous. The flow is:

1. **Submit request** -- receive a `taskId` in the response.
2. **Wait for completion** -- either:
   - **Poll** via `GET /api/v1/generate/record-info?taskId=YOUR_TASK_ID` (recommended interval: every 30 seconds).
   - **Receive a webhook callback** at your `callBackUrl`.

### Task Status Values

| Status | Description |
|--------|-------------|
| `PENDING` | Queued for processing |
| `TEXT_SUCCESS` | Lyrics/text generation complete |
| `FIRST_SUCCESS` | First track generated |
| `GENERATING` | Currently being processed |
| `SUCCESS` | Task completed successfully |
| `FAILED` | Task failed |
| `CREATE_TASK_FAILED` | Task creation failed |
| `GENERATE_AUDIO_FAILED` | Audio generation failed |
| `CALLBACK_EXCEPTION` | Callback delivery failed |
| `SENSITIVE_WORD_ERROR` | Content moderation triggered |

### Callback (Webhook) System

When a `callBackUrl` is provided, the API sends POST requests to that URL at up to three stages:

| Callback Type | Description |
|---------------|-------------|
| `text` | Text/lyrics generation complete |
| `first` | First track complete |
| `complete` | All tracks complete |

Standard callback payload structure:

```json
{
  "code": 200,
  "msg": "All generated successfully.",
  "data": {
    "callbackType": "complete",
    "task_id": "2fac****9f72",
    "data": [
      {
        "id": "8551****662c",
        "audio_url": "https://example.cn/****.mp3",
        "source_audio_url": "https://example.cn/****.mp3",
        "stream_audio_url": "https://example.cn/****",
        "source_stream_audio_url": "https://example.cn/****",
        "image_url": "https://example.cn/****.jpeg",
        "source_image_url": "https://example.cn/****.jpeg",
        "prompt": "[Verse] Night city lights shining bright",
        "model_name": "chirp-v3-5",
        "title": "Iron Man",
        "tags": "electrifying, rock",
        "createTime": "2025-01-01 00:00:00",
        "duration": 198.44
      }
    ]
  }
}
```

### Error Codes

| Code | Meaning |
|------|---------|
| 200 | Success |
| 400 | Invalid parameters |
| 401 | Unauthorized access |
| 404 | Invalid request method/path |
| 405 | Rate limit exceeded |
| 409 | Record already exists (WAV/MP4) |
| 413 | Theme or prompt too long |
| 429 | Insufficient credits |
| 430 | Call frequency too high -- retry later |
| 455 | System maintenance |
| 500 | Server error |

Error response format:

```json
{
  "code": 429,
  "msg": "Insufficient credits"
}
```

### Data Retention

- Generated audio files are retained for **15 days** before automatic deletion.
- Generated video files are retained for **15 days**.
- Uploaded files via Base64 upload auto-delete after **3 days**.
- Vocal separation URLs are valid for **14 days**.

## Endpoints

---

### Generate Music

Create AI-generated music tracks.

**`POST /api/v1/generate`**

#### Request Parameters

| Parameter | Type | Required | Description | Constraints |
|-----------|------|----------|-------------|-------------|
| `prompt` | string | Yes | Text description or lyrics for the music | Max 3,000 chars (V4); 5,000 chars (V4_5+) |
| `model` | string | Yes | AI model version | `V4`, `V4_5`, `V4_5PLUS`, `V4_5ALL`, `V5` |
| `customMode` | boolean | No | Enable custom style/title mode | Default: `false` |
| `instrumental` | boolean | No | Generate instrumental only (no vocals) | Default: `false` |
| `style` | string | Required if `customMode: true` | Music style/genre | Max 200 chars (V4); 1,000 chars (V4_5+) |
| `title` | string | Required if `customMode: true` | Track title | Max 80 chars (V4/V4_5ALL); 100 chars (V4_5/V4_5PLUS/V5) |
| `callBackUrl` | string | No | Webhook URL for completion notification | Valid URL |

#### Example Request (Simple Mode)

```json
{
  "prompt": "A peaceful acoustic guitar melody with soft vocals, folk style",
  "customMode": false,
  "instrumental": false,
  "model": "V4_5ALL",
  "callBackUrl": "https://your-server.com/callback"
}
```

#### Example Request (Custom Mode)

```json
{
  "prompt": "An upbeat electronic dance track with synth leads",
  "customMode": true,
  "style": "Electronic Dance",
  "title": "Digital Dreams",
  "instrumental": false,
  "model": "V4_5"
}
```

#### Success Response

```json
{
  "code": 200,
  "msg": "success",
  "data": {
    "taskId": "suno_task_abc123"
  }
}
```

#### Callback Payload

See [Callback System](#callback-webhook-system) for the standard payload format.

---

### Extend Music

Extend or modify an existing music track from a previous generation. **Superseded (2026-12):** `defaultParamFlag` is no longer documented; required are `audioId`, `model`, `callBackUrl`; optional `taskId`, `continueAt`, `prompt`/`lyrics`, `style`, `title`, `instrumental`, `negativeTags`, `vocalGender`, `styleWeight`, `weirdnessConstraint`, `audioWeight`, `variety`, `personaId`, `personaModel`, `maxMode`. The table below is the older version.

**`POST /api/v1/generate/extend`**

#### Request Parameters

| Parameter | Type | Required | Description | Constraints |
|-----------|------|----------|-------------|-------------|
| `audioId` | string | Yes | Source track ID to extend | UUID from a previous generation |
| `defaultParamFlag` | boolean | Yes | If `true`, use custom params below; if `false`, use source track params | |
| `model` | string | Yes | Must match source audio's model version | `V4`, `V4_5`, `V4_5PLUS`, `V4_5ALL`, `V5` |
| `callBackUrl` | string | Yes | Webhook URL | Valid URL |
| `prompt` | string | When `defaultParamFlag: true` | Lyrics/description for extension | Max 3,000 (V4); 5,000 (V4_5+) |
| `style` | string | When `defaultParamFlag: true` | Music style | Max 200 (V4); 1,000 (V4_5+) |
| `title` | string | When `defaultParamFlag: true` | Track title | Max 80 (V4/V4_5ALL); 100 (V4_5/V4_5PLUS/V5) |
| `continueAt` | number | No | Time point in seconds to begin extension | Must be >0 and < total duration |
| `personaId` | string | No | Persona ID for style | |
| `personaModel` | string | No | Persona type | `style_persona` (default), `voice_persona` |
| `negativeTags` | string | No | Styles to exclude | |
| `vocalGender` | string | No | Vocal gender preference | `m`, `f` |
| `styleWeight` | number | No | Style guidance intensity | 0.00--1.00 |
| `weirdnessConstraint` | number | No | Creative deviation limit | 0.00--1.00 |
| `audioWeight` | number | No | Input audio influence weight | 0.00--1.00 |

#### Example Request

```json
{
  "defaultParamFlag": true,
  "audioId": "e231****-****-****-****-****8cadc7dc",
  "callBackUrl": "https://api.example.com/callback",
  "model": "V4_5ALL",
  "prompt": "Extend the music with more relaxing notes",
  "style": "Classical",
  "title": "Peaceful Piano Extended",
  "continueAt": 60
}
```

#### Success Response

```json
{
  "code": 200,
  "msg": "success",
  "data": {
    "taskId": "5c79****be8e"
  }
}
```

#### Callback Payload

See [Callback System](#callback-webhook-system).

---

### Upload and Extend Audio

Upload an external audio file and extend it with AI generation. **Superseded (2026-12):** `defaultParamFlag` is no longer documented (the endpoint always runs in custom mode); see the config's `api.fields` for the current field list.

**`POST /api/v1/generate/upload-extend`**

#### Request Parameters

| Parameter | Type | Required | Description | Constraints |
|-----------|------|----------|-------------|-------------|
| `uploadUrl` | string | Yes | URL of the audio file to extend | Max 8 min audio; V4_5ALL max 1 min |
| `defaultParamFlag` | boolean | Yes | If `true`, use custom params below | |
| `model` | string | Yes | AI model version | `V4`, `V4_5`, `V4_5PLUS`, `V4_5ALL`, `V5` |
| `callBackUrl` | string | Yes | Webhook URL | Valid URL |
| `instrumental` | boolean | No | Instrumental only | |
| `prompt` | string | When `defaultParamFlag: true` and `instrumental: false` | Lyrics/description | Max 3,000 (V4); 5,000 (V4_5+) |
| `style` | string | When `defaultParamFlag: true` | Music style | Max 200 (V4); 1,000 (V4_5+) |
| `title` | string | When `defaultParamFlag: true` | Track title | Max 80 (V4/V4_5ALL); 100 (V4_5/V4_5PLUS/V5) |
| `continueAt` | number | No | Time in seconds to begin extension | Must be >0 and < uploaded audio duration |
| `personaId` | string | No | Persona ID | |
| `personaModel` | string | No | Persona type | `style_persona`, `voice_persona` |
| `negativeTags` | string | No | Styles to exclude | |
| `vocalGender` | string | No | Vocal gender | `m`, `f` |
| `styleWeight` | number | No | Style guidance intensity | 0.00--1.00 |
| `weirdnessConstraint` | number | No | Creative deviation limit | 0.00--1.00 |
| `audioWeight` | number | No | Input audio influence | 0.00--1.00 |

#### Example Request

```json
{
  "uploadUrl": "https://storage.example.com/my-audio.mp3",
  "defaultParamFlag": true,
  "instrumental": false,
  "prompt": "Continue with an upbeat chorus",
  "style": "Pop Rock",
  "title": "Extended Track",
  "model": "V4_5ALL",
  "callBackUrl": "https://api.example.com/callback",
  "continueAt": 30
}
```

#### Success Response

```json
{
  "code": 200,
  "msg": "success",
  "data": {
    "taskId": "5c79****be8e"
  }
}
```

#### Callback Payload

See [Callback System](#callback-webhook-system).

---

### Upload and Cover Audio

Transform an uploaded audio file into a new style while retaining the melody.

**`POST /api/v1/generate/upload-cover`**

#### Request Parameters

| Parameter | Type | Required | Description | Constraints |
|-----------|------|----------|-------------|-------------|
| `uploadUrl` | string | Yes | URL of audio file to cover | Max 8 min audio; V4_5ALL max 1 min |
| `customMode` | boolean | Yes | Enable custom style/title | |
| `instrumental` | boolean | Yes | Instrumental only | |
| `model` | string | Yes | AI model version | `V4`, `V4_5`, `V4_5PLUS`, `V4_5ALL`, `V5` |
| `callBackUrl` | string | Yes | Webhook URL | Valid URL |
| `style` | string | Required if `customMode: true` | Music style | Max 200 (V4); 1,000 (V4_5+) |
| `title` | string | Required if `customMode: true` | Track title | Max 80 (V4/V4_5ALL); 100 (V4_5/V4_5PLUS/V5) |
| `prompt` | string | Required if `customMode: true` and `instrumental: false`; or if `customMode: false` | Lyrics/description | Max 3,000 (V4); 5,000 (V4_5+) when custom; Max 500 when not custom |
| `personaId` | string | No | Persona ID (custom mode only) | |
| `personaModel` | string | No | Persona type | `style_persona` (default), `voice_persona` |
| `negativeTags` | string | No | Styles to exclude | |
| `vocalGender` | string | No | Vocal gender | `m`, `f` |
| `styleWeight` | number | No | Style guidance intensity | 0.00--1.00 |
| `weirdnessConstraint` | number | No | Creative deviation limit | 0.00--1.00 |
| `audioWeight` | number | No | Input audio influence | 0.00--1.00 |

#### Example Request (Custom Mode)

```json
{
  "uploadUrl": "https://storage.example.com/upload",
  "customMode": true,
  "instrumental": false,
  "prompt": "A calm and relaxing piano track with soft melodies",
  "style": "Classical",
  "title": "Peaceful Piano Meditation",
  "model": "V4_5ALL",
  "callBackUrl": "https://api.example.com/callback"
}
```

#### Success Response

```json
{
  "code": 200,
  "msg": "success",
  "data": {
    "taskId": "5c79****be8e"
  }
}
```

#### Callback Payload

See [Callback System](#callback-webhook-system).

---

### Generate Mashup

Blend two audio files to create a new track.

**`POST /api/v1/generate/mashup`** (in arioso: `arioso.services.sunoapi.mashup([a, b], prompt=...)`)

#### Request Parameters

| Parameter | Type | Required | Description | Constraints |
|-----------|------|----------|-------------|-------------|
| `uploadUrlList` | array | Yes | Exactly 2 audio file URLs | Both must be valid URLs |
| `customMode` | boolean | Yes | Enable custom style/title | |
| `model` | string | Yes | AI model version | `V4`, `V4_5`, `V4_5PLUS`, `V4_5ALL`, `V5` |
| `callBackUrl` | string | Yes | Webhook URL | Valid URL |
| `instrumental` | boolean | No | Instrumental only (removes lyrics) | |
| `prompt` | string | When `customMode: true` and `instrumental: false`; or `customMode: false` | Lyrics/description | |
| `style` | string | Required if `customMode: true` | Music style | |
| `title` | string | Required if `customMode: true` | Track title | |
| `vocalGender` | string | No | Vocal gender | `m`, `f` |
| `styleWeight` | number | No | Style guidance intensity | 0.00--1.00 |
| `weirdnessConstraint` | number | No | Creative deviation limit | 0.00--1.00 |
| `audioWeight` | number | No | Input audio influence | 0.00--1.00 |

#### Example Request

```json
{
  "uploadUrlList": [
    "https://storage.example.com/audio1.mp3",
    "https://storage.example.com/audio2.mp3"
  ],
  "customMode": true,
  "instrumental": false,
  "prompt": "[Verse] Blending two worlds together, creating something new",
  "style": "Electronic Pop",
  "title": "Fusion Mashup",
  "model": "V5",
  "vocalGender": "f",
  "styleWeight": 0.7,
  "callBackUrl": "https://api.example.com/callback"
}
```

#### Success Response

```json
{
  "code": 200,
  "msg": "success",
  "data": {
    "taskId": "5c79****be8e"
  }
}
```

#### Callback Payload

See [Callback System](#callback-webhook-system).

---

### Replace Section (inpaint)

**`POST /api/v1/generate/replace-section`** (in arioso: `arioso.inpaint(song, start=, end=, platform="sunoapi", lyrics=, full_lyrics=)`). Required: `prompt`, `tags`, `title`, `fullLyrics`, `infillStartS`, `infillEndS`, and either `taskId` + `audioId` or `uploadUrl` + `model`. The segment is at least 10 s and at most half of the song. From the docs of 2026-12; not tried live.

---

### Cover Art and Music Video

**`POST /api/v1/suno/cover/generate`** (`cover_art(song)`; once per generation task, asking again returns the first cover task) and **`POST /api/v1/mp4/generate`** (`music_video(song)`), each read at its `record-info`. From the docs of 2026-12; not tried live.

---

### Persona, Sounds, Link Recovery

**`POST /api/v1/generate/generate-persona`** (`persona(song, name=, description=)`, answered at once), **`POST /api/v1/generate/sounds`** (`sounds(prompt, loop=, tempo=, key=)`) and **`POST /api/v1/suno/recovery`** (`recover_links(song)`, read with `task_id` at its `record-info`: code 201 running, 200 done, 500 failed or a server error). `sounds` is read at `generate/record-info`, which no docs page confirms for this endpoint. From the docs of 2026-12; not tried live.

---

### Speech and MIDI

**`POST /api/v1/generate/speech`** (`speech(prompt)` or `speech(script=, tone=, ...)`, read like a generation) and **`POST /api/v1/midi/generate`** (`midi(stems, audio_id=)`, read at its `record-info`; `successFlag` 0 pending, 1 done, 2 and 3 failed). From the docs of 2026-12; not tried live.

---

### Suno Voice (custom voice)

`voice_phrase(recording, start=, end=)` (`/api/v1/voice/validate`, read at `validate-info`) gives a phrase; the same person sings it, and `voice(task_id, take)` (`/api/v1/voice/generate`, read at `record-info`) returns a `voiceId`. `voice_available(task_id)` reads `check-voice`; `regenerate` (a new phrase) is not wrapped. From the docs of 2026-12; not tried live.

---

### Add Vocals

Layer AI-generated vocals onto an existing instrumental track.

**`POST /api/v1/generate/add-vocals`**

#### Request Parameters

| Parameter | Type | Required | Description | Constraints |
|-----------|------|----------|-------------|-------------|
| `uploadUrl` | string | Yes | URL of the instrumental audio file | MP3, WAV, or supported formats |
| `prompt` | string | No | Lyrics (not a description: it is sung) | used when `lyrics` is absent |
| `lyrics` | string | No | Lyrics | Max 5,000 chars (V6); wins over `prompt` |
| `variety` | integer | No | Variation between takes | 0-4, default 1 |
| `maxMode` | boolean | No | More compute, 2x credits | V6 family |
| `title` | string | Yes | Track title | Max 100 chars |
| `style` | string | Yes | Genre and vocal approach | e.g., "Jazz", "Classical", "Pop" |
| `negativeTags` | string | Yes | Styles/traits to exclude | Comma-separated, e.g., "Heavy Metal, Aggressive Vocals" |
| `callBackUrl` | string | Yes | Webhook URL | Valid URL |
| `vocalGender` | string | No | Vocal gender | `m`, `f` |
| `styleWeight` | number | No | Style adherence intensity | 0.00--1.00 |
| `weirdnessConstraint` | number | No | Creativity/novelty control | 0.00--1.00 |
| `audioWeight` | number | No | Audio consistency emphasis | 0.00--1.00 |
| `model` | string | No | Model version | `V6` (default), `V6_WILD`, `V6_MINI`, `V6_1`, `V6_1_WILD`; older deprecated |

#### Example Request

```json
{
  "uploadUrl": "https://example.com/instrumental.mp3",
  "lyrics": "[Verse] Night city lights shining bright",
  "title": "Relaxing Piano with Vocals",
  "style": "Jazz",
  "negativeTags": "Heavy Metal, Aggressive Vocals",
  "callBackUrl": "https://api.example.com/callback",
  "vocalGender": "m",
  "styleWeight": 0.61,
  "weirdnessConstraint": 0.72,
  "audioWeight": 0.65,
  "model": "V6"
}
```

#### Success Response

```json
{
  "code": 200,
  "msg": "success",
  "data": {
    "taskId": "5c79****be8e"
  }
}
```

#### Callback Payload

See [Callback System](#callback-webhook-system).

---

### Add Instrumental

Generate musical accompaniment for vocal stems or melodies.

**`POST /api/v1/generate/add-instrumental`**

#### Request Parameters

| Parameter | Type | Required | Description | Constraints |
|-----------|------|----------|-------------|-------------|
| `uploadUrl` | string | Yes | URL of the audio file | MP3, WAV, etc. |
| `title` | string | Yes | Track title | Max 100 chars |
| `tags` | string | Yes | Desired style/mood/instruments | e.g., "Relaxing Piano, Ambient" |
| `negativeTags` | string | Yes | Styles/instruments to exclude | e.g., "Heavy Metal, Aggressive Drums" |
| `callBackUrl` | string | Yes | Webhook URL | Valid URL |
| `vocalGender` | string | No | Vocal gender | `m`, `f` |
| `styleWeight` | number | No | Style guidance intensity | 0.00--1.00 |
| `audioWeight` | number | No | Audio consistency | 0.00--1.00 |
| `weirdnessConstraint` | number | No | Creative deviation limit | 0.00--1.00 |
| `lyrics` | string | No | Lyrics | Max 5,000 chars (V6) |
| `variety` | integer | No | Variation between takes | 0-4, default 1 |
| `maxMode` | boolean | No | More compute, 2x credits | V6 family |
| `model` | string | No | Model version | `V6` (default), `V6_WILD`, `V6_MINI`, `V6_1`, `V6_1_WILD`; older deprecated |

> **Note:** This endpoint uses `tags` instead of `style` for genre specification.

#### Example Request

```json
{
  "uploadUrl": "https://example.com/music.mp3",
  "title": "Relaxing Piano",
  "tags": "Relaxing Piano, Ambient, Peaceful",
  "negativeTags": "Heavy Metal, Aggressive Drums",
  "callBackUrl": "https://api.example.com/callback",
  "vocalGender": "m",
  "styleWeight": 0.61,
  "audioWeight": 0.65,
  "weirdnessConstraint": 0.72,
  "model": "V6"
}
```

#### Success Response

```json
{
  "code": 200,
  "msg": "success",
  "data": {
    "taskId": "5c79****be8e"
  }
}
```

#### Callback Payload

See [Callback System](#callback-webhook-system).

---

### Generate Lyrics

Create lyrics using AI without generating audio.

**`POST /api/v1/lyrics`**

#### Request Parameters

| Parameter | Type | Required | Description | Constraints |
|-----------|------|----------|-------------|-------------|
| `prompt` | string | Yes | Theme, mood, style, structure description | Max 200 chars |
| `callBackUrl` | string | Yes | Webhook URL | Valid URL |

#### Example Request

```json
{
  "prompt": "A song about peaceful night in the city",
  "callBackUrl": "https://api.example.com/callback"
}
```

#### Success Response

```json
{
  "code": 200,
  "msg": "success",
  "data": {
    "taskId": "5c79****be8e"
  }
}
```

#### Callback Payload

```json
{
  "code": 200,
  "msg": "All generated successfully.",
  "data": {
    "callbackType": "complete",
    "taskId": "11dc****8b0f",
    "data": [
      {
        "text": "[Verse]\nLyrics content here...\n[Chorus]\nMore lyrics...",
        "title": "City Nights",
        "status": "complete",
        "errorMessage": ""
      }
    ]
  }
}
```

**Notes:**
- Multiple lyric variations may be returned.
- Generated lyrics can be used as input for the music generation endpoint.
- Results retained for 15 days.

---

### Get Timestamped Lyrics

Retrieve time-synchronized lyrics for a generated track.

**`POST /api/v1/generate/get-timestamped-lyrics`**

#### Request Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `taskId` | string | Yes | The music generation task ID |
| `audioId` | string | Yes | The specific audio track ID |

#### Example Request

```json
{
  "taskId": "5c79****be8e",
  "audioId": "e231****-****-****-****-****8cadc7dc"
}
```

#### Success Response

```json
{
  "code": 200,
  "msg": "success",
  "data": {
    "alignedWords": [
      {
        "word": "[Verse]\nWaggin'",
        "success": true,
        "startS": 1.36,
        "endS": 1.79,
        "palign": 0
      }
    ],
    "waveformData": [0, 1, 0.5, 0.75],
    "hootCer": 0.3803191489361702,
    "isStreamed": false
  }
}
```

#### Response Fields

| Field | Type | Description |
|-------|------|-------------|
| `alignedWords` | array | Timestamped lyrics entries |
| `alignedWords[].word` | string | The word or phrase (may include structure markers) |
| `alignedWords[].success` | boolean | Whether alignment was successful |
| `alignedWords[].startS` | number | Start time in seconds |
| `alignedWords[].endS` | number | End time in seconds |
| `alignedWords[].palign` | number | Alignment precision score |
| `waveformData` | array | Audio visualization data points |
| `hootCer` | number | Alignment accuracy score |
| `isStreamed` | boolean | Whether the audio was streamed |

---

### Separate Vocals from Music

Split a track into vocal and instrumental stems. In arioso: `arioso.separate(audio, platform="sunoapi", stems=...)` (the adapter's `separate` / `get_separation`); checked against the live docs 2026-12-16.

**`POST /api/v1/vocal-removal/generate`**

#### Request Parameters

| Parameter | Type | Required | Description | Valid Values |
|-----------|------|----------|-------------|--------------|
| `taskId` | string | with `audioId` | Music generation task ID | |
| `audioId` | string | with `taskId` | Specific audio track ID | UUID format |
| `audioUrl` | string | instead of the two above | Any uploaded audio, at most 20 MB | URL |
| `type` | string | No (default `separate_vocal`) | Separation mode | `separate_vocal`, `split_stem`, `split_stem_advanced` |
| `stemName` | string | with `split_stem_advanced` | One instrument (98 names: Lead Vocal, Drum Kit, Kick, Piano, ...) | see the config's `separate.stem_names` |
| `callBackUrl` | string | Yes | Webhook URL | Valid URL |

Each call is billed, and separating the same track again is billed again (no server-side cache). Result URLs live 14 days. Status: `GET /api/v1/vocal-removal/record-info?taskId=` (`successFlag`: PENDING, SUCCESS, CREATE_TASK_FAILED, GENERATE_AUDIO_FAILED, CALLBACK_EXCEPTION); stems come as named fields (`vocalUrl`, `instrumentalUrl`, `drumsUrl`, ...) and as `originData` items whose `id` feeds the WAV and MIDI endpoints.

#### Separation Modes

| Mode | Description | Credits |
|------|-------------|---------|
| `separate_vocal` | Splits into vocals + instrumental | 10 credits |
| `split_stem` | Splits into up to 12 individual stems | 50 credits |
| `split_stem_advanced` | One named instrument (`stemName`) | 20 credits |

**`split_stem` returns:** vocals, backing vocals, drums, bass, guitar, keyboard, strings, brass, woodwinds, percussion, synth, FX.

#### Example Request

```json
{
  "taskId": "5c79****be8e",
  "audioId": "e231****-****-****-****-****8cadc7dc",
  "type": "separate_vocal",
  "callBackUrl": "https://api.example.com/callback"
}
```

#### Success Response

```json
{
  "code": 200,
  "msg": "success",
  "data": {
    "taskId": "5c79****be8e"
  }
}
```

#### Callback Payload (`separate_vocal`)

```json
{
  "code": 200,
  "msg": "vocal Removal generated successfully.",
  "data": {
    "task_id": "3e63b4cc88d52611159371f6af5571e7",
    "vocal_removal_info": {
      "vocal_url": "https://file.aiquickdraw.com/s/..._Vocals.mp3",
      "instrumental_url": "https://file.aiquickdraw.com/s/..._Instrumental.mp3",
      "origin_url": ""
    }
  }
}
```

**Note:** Separation result URLs are valid for 14 days.

---

### Convert to WAV Format

Convert a generated music track to high-quality WAV format.

**`POST /api/v1/wav/generate`**

#### Request Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `taskId` | string | Yes | Music generation task ID |
| `audioId` | string | Yes | Specific track ID to convert |
| `callBackUrl` | string | Yes | Webhook URL for download link |

#### Example Request

```json
{
  "taskId": "5c79****be8e",
  "audioId": "e231****-****-****-****-****8cadc7dc",
  "callBackUrl": "https://api.example.com/callback"
}
```

#### Success Response

```json
{
  "code": 200,
  "msg": "success",
  "data": {
    "taskId": "5c79****be8e"
  }
}
```

#### Callback Payload

```json
{
  "code": 200,
  "msg": "success",
  "data": {
    "audioWavUrl": "https://example.com/s/04e6****e727.wav",
    "task_id": "988e****c8d3"
  }
}
```

**Note:** Error code 409 is returned if a WAV conversion record already exists for the same audio.

---

### Boost Music Style

Enhance and refine a music style description for better generation results.

**`POST /api/v1/style/generate`** (in arioso: `arioso.services.sunoapi.boost_style("Pop, Mysterious")`)

This is a **synchronous** endpoint -- the response contains the result directly (no task/callback pattern).

#### Request Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `content` | string | Yes | Music style description to enhance |

#### Example Request

```json
{
  "content": "Pop, Mysterious"
}
```

#### Success Response

```json
{
  "code": 200,
  "msg": "success",
  "data": {
    "taskId": "string",
    "param": "string",
    "result": "string",
    "creditsConsumed": 0.00,
    "creditsRemaining": 0.00,
    "successFlag": "1",
    "errorCode": 0,
    "errorMessage": "string",
    "createTime": "string"
  }
}
```

#### Response Fields

| Field | Type | Description |
|-------|------|-------------|
| `result` | string | The enhanced/boosted style description |
| `creditsConsumed` | number | Credits used for this request |
| `creditsRemaining` | number | Remaining account credits |
| `successFlag` | string | `"1"` for success |
| `errorCode` | number | `0` if no error |
| `errorMessage` | string | Error details if any |

---

### Create Music Video

Generate an MP4 video with visualizations for a generated track.

**`POST /api/v1/mp4/generate`**

#### Request Parameters

| Parameter | Type | Required | Description | Constraints |
|-----------|------|----------|-------------|-------------|
| `taskId` | string | Yes | Music generation task ID | |
| `audioId` | string | Yes | Specific audio track ID | |
| `callBackUrl` | string | Yes | Webhook URL | Valid URL |
| `author` | string | No | Author name displayed in video | Max 50 chars |
| `domainName` | string | No | Domain name displayed in video | Max 50 chars |

#### Example Request

```json
{
  "taskId": "taskId_774b9aa0422f",
  "audioId": "e231****-****-****-****-****8cadc7dc",
  "callBackUrl": "https://api.example.com/callback",
  "author": "Suno Artist",
  "domainName": "music.example.com"
}
```

#### Success Response

```json
{
  "code": 200,
  "msg": "success",
  "data": {
    "taskId": "taskId_774b9aa0422f"
  }
}
```

#### Callback Payload

```json
{
  "code": 200,
  "msg": "MP4 generated successfully.",
  "data": {
    "task_id": "taskId_774b9aa0422f",
    "video_url": "https://example.com/videos/video_847715e66259.mp4"
  }
}
```

**Notes:**
- Error code 409 is returned if an MP4 record already exists for the same audio.
- Generated videos are retained for 15 days.

---

### Get Music Generation Details

Retrieve task status, parameters, and results for any generation task.

**`GET /api/v1/generate/record-info`**

#### Request Parameters (Query String)

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `taskId` | string | Yes | The task ID to query |

#### Example Request

```
GET https://api.sunoapi.org/api/v1/generate/record-info?taskId=5c79****be8e
```

#### Success Response

```json
{
  "code": 200,
  "msg": "success",
  "data": {
    "taskId": "5c79****be8e",
    "parentMusicId": "",
    "param": "{\"prompt\":\"A calm piano track\",\"style\":\"Classical\",\"title\":\"Peaceful Piano\",\"customMode\":true,\"instrumental\":true,\"model\":\"V4_5ALL\"}",
    "response": {
      "taskId": "5c79****be8e",
      "sunoData": [
        {
          "id": "8551****662c",
          "audioUrl": "https://example.cn/****.mp3",
          "streamAudioUrl": "https://example.cn/****",
          "imageUrl": "https://example.cn/****.jpeg",
          "prompt": "[Verse] lyrics content",
          "modelName": "chirp-v3-5",
          "title": "Track Title",
          "tags": "electrifying, rock",
          "createTime": "2025-01-01 00:00:00",
          "duration": 198.44
        }
      ]
    },
    "status": "SUCCESS",
    "type": "chirp-v3-5",
    "operationType": "generate",
    "errorCode": null,
    "errorMessage": null
  }
}
```

#### Response Fields

| Field | Type | Description |
|-------|------|-------------|
| `taskId` | string | Task identifier |
| `parentMusicId` | string | Parent track ID (for extensions/covers) |
| `param` | string | JSON-encoded original request parameters |
| `response.sunoData` | array | Array of generated track objects |
| `response.sunoData[].id` | string | Audio track ID |
| `response.sunoData[].audioUrl` | string | Download URL for the audio |
| `response.sunoData[].streamAudioUrl` | string | Streaming URL |
| `response.sunoData[].imageUrl` | string | Cover art URL |
| `response.sunoData[].prompt` | string | Lyrics/prompt used |
| `response.sunoData[].modelName` | string | Model used |
| `response.sunoData[].title` | string | Track title |
| `response.sunoData[].tags` | string | Genre/style tags |
| `response.sunoData[].createTime` | string | Creation timestamp |
| `response.sunoData[].duration` | number | Duration in seconds |
| `status` | string | Task status (see [Task Status Values](#task-status-values)) |
| `type` | string | Model type identifier |
| `operationType` | string | Operation type (e.g., `generate`) |
| `errorCode` | string/null | Error code if failed |
| `errorMessage` | string/null | Error message if failed |

---

### Get Remaining Credits

Check the available credit balance for your account.

**`GET /api/v1/generate/credit`**

#### Request Parameters

None.

#### Example Request

```
GET https://api.sunoapi.org/api/v1/generate/credit
```

#### Success Response

```json
{
  "code": 200,
  "msg": "success",
  "data": 100
}
```

The `data` field contains the integer credit balance.

---

## Additional Endpoints (from llms.txt)

The following endpoints are referenced in the documentation index but were not all individually documented above. They follow the same authentication and response patterns:

| Endpoint | Description |
|----------|-------------|
| `POST /api/v1/generate/replace-section` | Replace a specific time segment within a track |
| `POST /api/v1/generate/persona` | Create a personalized music identity from generated tracks |
| `POST /api/v1/generate/midi` | Convert separated audio tracks into MIDI format |
| `POST /api/v1/generate/music-cover` | Generate personalized cover art images |
| Base64 file upload | Upload temporary files via Base64 encoding (auto-delete after 3 days) |
| File stream upload | Direct stream-based file uploading |
| URL file upload | Upload files from remote URLs |

### Status/Detail Retrieval Endpoints

These follow the same pattern as [Get Music Generation Details](#get-music-generation-details):

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/generate/record-info` | GET | Music generation details |
| `/api/v1/lyrics/record-info` | GET | Lyrics generation details |
| `/api/v1/wav/record-info` | GET | WAV conversion details |
| `/api/v1/vocal-removal/record-info` | GET | Vocal separation details |
| `/api/v1/mp4/record-info` | GET | Music video details |
| `/api/v1/midi/record-info` | GET | MIDI generation details |

All accept `taskId` as a query parameter.

---

## Quick Reference: All Endpoints

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/v1/generate` | [Generate Music](#generate-music) |
| POST | `/api/v1/generate/extend` | [Extend Music](#extend-music) |
| POST | `/api/v1/generate/upload-extend` | [Upload and Extend Audio](#upload-and-extend-audio) |
| POST | `/api/v1/generate/upload-cover` | [Upload and Cover Audio](#upload-and-cover-audio) |
| POST | `/api/v1/generate/mashup` | [Generate Mashup](#generate-mashup) |
| POST | `/api/v1/generate/add-vocals` | [Add Vocals](#add-vocals) |
| POST | `/api/v1/generate/add-instrumental` | [Add Instrumental](#add-instrumental) |
| POST | `/api/v1/lyrics` | [Generate Lyrics](#generate-lyrics) |
| POST | `/api/v1/generate/get-timestamped-lyrics` | [Get Timestamped Lyrics](#get-timestamped-lyrics) |
| POST | `/api/v1/vocal-removal/generate` | [Separate Vocals from Music](#separate-vocals-from-music) |
| POST | `/api/v1/wav/generate` | [Convert to WAV Format](#convert-to-wav-format) |
| POST | `/api/v1/style/generate` | [Boost Music Style](#boost-music-style) |
| POST | `/api/v1/mp4/generate` | [Create Music Video](#create-music-video) |
| GET | `/api/v1/generate/record-info` | [Get Music Generation Details](#get-music-generation-details) |
| GET | `/api/v1/generate/credit` | [Get Remaining Credits](#get-remaining-credits) |

## Copyrighted uploads

`upload_cover` and `upload_extend` refuse audio that matches a copyrighted work, at poll time, with `[413] This audio matches an existing recording in our catalog.`. The match is at the composition level: synthesized MIDI renders of a copyrighted score are refused too. Suno screens uploads with Audible Magic (since 2024-10). Details, sources and what to expect: [music-gen upload copyright detection](https://github.com/thorwhalen/arioso/blob/main/misc/docs/research/general/music-gen-upload-copyright-detection.md).

## Listing and downloading your songs

There is no history endpoint, so the list is built from the recorded tasks: `arioso suno-songs` lists them, `arioso suno-songs --download` saves each song's audio (Python: `arioso.platforms.sunoapi.library.list_songs` / `download_songs`). Querying uses no credits. The addresses of a song expire (a stream address may still answer 200 with an empty body), so every address is tried and only a real body counts. Download soon after generating. The provider's recovery endpoint (`/api/v1/suno/recovery`) is not called.
