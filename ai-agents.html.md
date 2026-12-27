# For AI agents

`arioso` ships artifacts for coding agents alongside its code. This page lists
them, says where each lives in the repository, and points at the
machine-readable copies of this documentation.

## Skills

Skills are folders holding a `SKILL.md` (the [Agent Skills](https://agentskills.io) format): a description that tells an agent when to use it and a body with the procedure. Install one into your agent with `gh skill` (any host: `--agent claude-code`, `copilot`, `cursor`, `codex`, `gemini`), or use the copy bundled in the wheel.

### `arioso`

Generate music with AI using the `arioso` package — one Python interface over 16 music-generation backends (Suno, ElevenLabs Music, Udio, YuE, ACE-Step, MusicGen, Stable Audio, Stable Audio 2.5, Riffusion, Harmonai, Lyria, Mubert, Beatoven, Loudly, Jen). Use when the user wants to “make a song”, “generate music”, “write a song about X”, “turn this poem/text/script into a song”, “set these lyrics to music”, “text to music”, “make a theme tune”, “I need background music”, or “a royalty-free instrumental track”, “music under the narration”, “a bed for this voice-over”, “split this song into stems”, “isolate the vocals”, “remove the vocals / karaoke version” — or when they name a platform (Suno, ElevenLabs Music, Udio, MusicGen, Stable Audio, Riffusion, Lyria). Covers the one-line call, which five backends can actually SING lyrics you wrote (the other eleven drop them silently), the Suno customMode title/genre requirement, which backends are free versus paid, polling an async job, and writing the audio to disk.

```bash
gh skill install thorwhalen/arioso arioso --agent claude-code
```

Source: [`arioso/data/skills/arioso`](https://github.com/thorwhalen/arioso/tree/HEAD/arioso/data/skills/arioso) (bundled with the pip package).

### `arioso-story-music`

Design, order and place the music of a spoken story: an audio story, radio play, audiobook chapter, bedtime or adventure story, story podcast. Use for “add music to this story”, “a theme and some bridges”, “opening and closing theme for a story podcast”, “music fading in and out between scenes”, “period music for a story set in …”, “short cues instead of a whole song”, “several cues in one ElevenLabs generation”, “where should the music go”. Not for a continuous bed under a narration (arioso.scoring), a whole song (the arioso skill) or sound effects. Covers what each cue is for and where silence is better, adventure writing, blending in the music of a place and time, ordering a matching set of exact-length cues in ONE generation billed by duration (arioso.cues), and laying it into a voiced track.

```bash
gh skill install thorwhalen/arioso arioso-story-music --agent claude-code
```

Source: [`arioso/data/skills/arioso-story-music`](https://github.com/thorwhalen/arioso/tree/HEAD/arioso/data/skills/arioso-story-music) (bundled with the pip package).

The bundled skills are also on disk after `pip install arioso`, under the package’s `data/skills/` directory; link them into an agent without network access with `skill link-skills <that directory>`.

## Instruction files

Files agents read before working in this repository.

- [`CLAUDE.md`](https://github.com/thorwhalen/arioso/tree/HEAD/CLAUDE.md): read by Claude Code

## Machine-readable documentation

This site publishes the same documentation in forms that fit an agent’s context window:

- [`llms.txt`](https://thorwhalen.github.io/arioso/llms.txt): an index of every page with a one-line description ([llms.txt](https://llmstxt.org) format)
- [`arioso.md`](https://thorwhalen.github.io/arioso/arioso.md): the whole documentation as one Markdown file
- `<page>.html.md`: a rendered Markdown twin of every page, advertised from each page’s `<head>` with `<link rel="alternate" type="text/markdown">`
- [`objects.inv`](https://thorwhalen.github.io/arioso/objects.inv): the Sphinx inventory: a symbol-to-URL index (`sphobjinv convert plain objects.inv -`)
