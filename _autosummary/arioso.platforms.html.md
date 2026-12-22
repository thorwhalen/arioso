# arioso.platforms

Platform packages for arioso.

Each subdirectory is a platform plugin containing at minimum a
`config.py` with a `PLATFORM_CONFIG` dict. Platforms are
auto-discovered by [`arioso.registry.discover_platforms()`](arioso.registry.html.md#arioso.registry.discover_platforms).

### Modules

| [`ace_step`](arioso.platforms.ace_step.html.md#module-arioso.platforms.ace_step)               | ACE-Step (hosted on fal.ai) platform for arioso.                                     |
|----------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------|
| [`beatoven`](arioso.platforms.beatoven.html.md#module-arioso.platforms.beatoven)               | Beatoven.ai platform for arioso.                                                     |
| [`elevenlabs`](arioso.platforms.elevenlabs.html.md#module-arioso.platforms.elevenlabs)           | ElevenLabs Music platform for arioso.                                                |
| [`fal_demucs`](arioso.platforms.fal_demucs.html.md#module-arioso.platforms.fal_demucs)           | Demucs stem separation on fal.ai, for `arioso.separate()` (it generates nothing).    |
| [`foundation_1`](arioso.platforms.foundation_1.html.md#module-arioso.platforms.foundation_1)       | Foundation-1 platform (local, stable-audio-tools in its own environment) for arioso. |
| [`harmonai`](arioso.platforms.harmonai.html.md#module-arioso.platforms.harmonai)               | Harmonai (Dance Diffusion) platform for arioso.                                      |
| [`jen`](arioso.platforms.jen.html.md#module-arioso.platforms.jen)                         | Jen platform for arioso.                                                             |
| [`loudly`](arioso.platforms.loudly.html.md#module-arioso.platforms.loudly)                   | Loudly platform for arioso.                                                          |
| [`lyria2`](arioso.platforms.lyria2.html.md#module-arioso.platforms.lyria2)                   | Google Lyria 2 platform for arioso.                                                  |
| [`lyria_rt`](arioso.platforms.lyria_rt.html.md#module-arioso.platforms.lyria_rt)               | Google Lyria RealTime platform for arioso.                                           |
| [`magenta_rt`](arioso.platforms.magenta_rt.html.md#module-arioso.platforms.magenta_rt)           | Magenta RealTime 2 platform (local, MLX) for arioso.                                 |
| [`mubert`](arioso.platforms.mubert.html.md#module-arioso.platforms.mubert)                   | Mubert platform for arioso.                                                          |
| [`musicgen`](arioso.platforms.musicgen.html.md#module-arioso.platforms.musicgen)               | MusicGen platform for arioso.                                                        |
| [`riffusion`](arioso.platforms.riffusion.html.md#module-arioso.platforms.riffusion)             | Riffusion platform for arioso.                                                       |
| [`stable_audio`](arioso.platforms.stable_audio.html.md#module-arioso.platforms.stable_audio)       | Stable Audio Open platform for arioso.                                               |
| [`stable_audio_25`](arioso.platforms.stable_audio_25.html.md#module-arioso.platforms.stable_audio_25) | Stable Audio 2.5 (hosted on fal.ai) platform for arioso.                             |
| [`stable_audio_3`](arioso.platforms.stable_audio_3.html.md#module-arioso.platforms.stable_audio_3)   | Stable Audio 3 platform (local, Stability's pure-MLX build) for arioso.              |
| [`sunoapi`](arioso.platforms.sunoapi.html.md#module-arioso.platforms.sunoapi)                 | Suno platform (via sunoapi.org) for arioso.                                          |
| [`udio`](arioso.platforms.udio.html.md#module-arioso.platforms.udio)                       | Udio platform (via UdioWrapper) for arioso.                                          |
| [`yue`](arioso.platforms.yue.html.md#module-arioso.platforms.yue)                         | YuE platform for arioso.                                                             |
