# sunoapi.org endpoints vs arioso's `sunoapi` adapter (inventory, 2026-12-16)

**arioso wraps 8 of sunoapi.org's 40 endpoints; stems work on any audio; `continue_from` hits an undocumented field.**

Source: the live docs index `https://docs.sunoapi.org/llms.txt` and the 40 endpoint pages it lists (English), fetched 2026-12-16. Every endpoint is asynchronous (returns a `taskId`, result by callback or by polling a `record-info` endpoint) unless noted. `callBackUrl` is documented as required on most POSTs; arioso already sends a no-op placeholder and polls.

## Summary

- 40 documented endpoints (25 POST "do something", 12 GET "details", 3 upload). arioso wraps **8**: generate, upload-cover, upload-extend, record-info, credit, timestamped lyrics, file-stream upload, and (indirectly) the download of a result.
- **Stems are reachable on any audio**, not only Suno's own: `/api/v1/vocal-removal/generate` takes either `taskId`+`audioId` (a Suno song) or `audioUrl` (any upload, max 20 MB). Three modes: `separate_vocal` (2 stems, 10 credits), `split_stem` (up to 12 stems, 50 credits), `split_stem_advanced` (one named instrument from a list of ~95, 20 credits). Each call is billed again, no server-side cache.
- Chained on stems: `/api/v1/midi/generate` (MIDI note data from a separation task, one stem or all) and `/api/v1/wav/generate` (WAV of a song or of a stem).
- Two adapter defects found while inventorying:
  1. `continue_from` / `continue_at` are sent as `continue_clip_id` / `continue_at` to `/api/v1/generate`, which the live docs do not list. Extension of a Suno clip is a separate endpoint, `/api/v1/generate/extend` (`audioId`, `continueAt`, `defaultParamFlag`). The current mapping is probably ignored silently.
  2. The model list lacks the new `V6_1` and `V6_1_WILD`.

## The table

| Group | Endpoint | Purpose | Key native params | arioso today |
|---|---|---|---|---|
| Generate | `POST /api/v1/generate` | text to song (2 takes) | prompt, style, title, customMode, instrumental, model, negativeTags, vocalGender, styleWeight, weirdnessConstraint, audioWeight, personaId, duration, variety | **wrapped** (`generate`) |
| Generate | `POST /api/v1/generate/extend` | continue a Suno song | audioId, continueAt, defaultParamFlag, prompt, style, title, model, personaId, ... | **not wrapped**; `continue_from` maps to an undocumented field (defect 1) |
| Generate | `POST /api/v1/generate/upload-cover` | restyle uploaded audio | uploadUrl, customMode, style, title, prompt, audioWeight, ... | **wrapped** (`upload_cover`, `audio_input`) |
| Generate | `POST /api/v1/generate/upload-extend` | continue uploaded audio | uploadUrl, continueAt, defaultParamFlag, ... | **wrapped** (`upload_extend`) |
| Generate | `POST /api/v1/generate/add-instrumental` | accompaniment for a vocal/melody upload | uploadUrl, title, tags, negativeTags, model, audioWeight, ... | **wrapped** (`add_instrumental` / `add_vocals`) |
| Generate | `POST /api/v1/generate/add-vocals` | sing over an instrumental upload | uploadUrl, prompt/lyrics, style, title, negativeTags, vocalGender, ... | **wrapped** (`add_instrumental` / `add_vocals`) |
| Generate | `POST /api/v1/generate/replace-section` | regenerate a time window (inpaint) | taskId+audioId or uploadUrl+model, infillStartS, infillEndS, prompt, tags, fullLyrics | not wrapped |
| Generate | `POST /api/v1/generate/mashup` | combine two uploads | uploadUrlList (2), model, style, lyrics, ... | not wrapped |
| Generate | `POST /api/v1/generate/generate-persona` | a reusable "persona" from a song's voice | taskId, audioId, name, description, style, vocalStart, vocalEnd | not wrapped (personaId accepted by generate/extend, also not mapped) |
| Generate | `POST /api/v1/style/generate` | "Boost style": expand a short style text | content | not wrapped |
| Generate | `POST /api/v1/suno/cover/generate` + record-info | cover **image** (artwork) for a song | taskId | not wrapped |
| Generate | `POST /api/v1/suno/recovery` + record-info | re-issue expired audio links | sunoTaskId | not wrapped |
| Generate | `GET /api/v1/generate/record-info` | status + songs | taskId | **wrapped** (`get_status`) |
| Generate | `POST /api/v1/generate/get-timestamped-lyrics` | word timings | taskId, audioId | **wrapped** (`get_timestamped_lyrics`) |
| Lyrics | `POST /api/v1/lyrics` + record-info | lyrics text only (several variants) | prompt | not wrapped |
| Sounds | `POST /api/v1/generate/sounds` | sound/loop generation | prompt, model, soundLoop, soundTempo, soundKey, grabLyrics | not wrapped |
| Speech | `POST /api/v1/generate/speech` | expressive speech (+ optional music bed) | customMode, prompt or script, tone, variety, vocalGender, backgroundMusic, model | not wrapped |
| Voice | `POST /api/v1/voice/validate`, `GET validate-info`, `POST regenerate`, `POST generate`, `GET record-info`, `POST check-voice` | custom voice clone from a recording + a sung verification phrase | voiceUrl, vocalStartS, vocalEndS, verifyUrl, voiceName, ... | not wrapped |
| WAV | `POST /api/v1/wav/generate` + record-info | WAV of a song or a stem | taskId, audioId | not wrapped |
| Stems | `POST /api/v1/vocal-removal/generate` + record-info | **stem separation** | taskId+audioId or audioUrl; type (separate_vocal, split_stem, split_stem_advanced); stemName | not wrapped |
| Stems | `POST /api/v1/midi/generate` + record-info | MIDI from separated stems | taskId (a separation task), audioId (one stem, optional) | not wrapped |
| Video | `POST /api/v1/mp4/generate` + record-info | MP4 visualiser for a song | taskId, audioId, author, domainName | not wrapped |
| Account | `GET /api/v1/generate/credit` | remaining credits | - | **wrapped** (`credits`, root `balance`) |
| Upload | `POST /api/file-stream-upload` | upload a local file (temporary, 3 days) | file, uploadPath, fileName | **wrapped** (`upload_file`) |
| Upload | `POST /api/file-base64-upload`, `POST /api/file-url-upload` | other upload forms | base64Data / fileUrl, uploadPath | not wrapped (the stream form suffices) |

## Separation result shape (what a facade must normalise)

`GET /api/v1/vocal-removal/record-info?taskId=` returns `data.successFlag` (PENDING, SUCCESS, CREATE_TASK_FAILED, GENERATE_AUDIO_FAILED, CALLBACK_EXCEPTION), `errorCode`, `errorMessage`, and `data.response` with:

- named URL fields: `originUrl`, `vocalUrl`, `instrumentalUrl` (separate_vocal), `backingVocalsUrl`, `drumsUrl`, `bassUrl`, `guitarUrl`, `keyboardUrl`, `percussionUrl`, `stringsUrl`, `synthUrl`, `fxUrl`, `brassUrl`, `woodwindsUrl` (split_stem);
- `originData`: a list of `{id, audio_url, duration, stem_type_group_name}`; the `id` feeds the MIDI and WAV endpoints.

URLs live 14 days.
