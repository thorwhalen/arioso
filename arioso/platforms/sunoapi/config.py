"""Suno (via sunoapi.org) platform configuration."""

PLATFORM_CONFIG = {
    "name": "sunoapi",
    "display_name": "Suno (via sunoapi.org)",
    "website": "https://sunoapi.org",
    "tier": "structured",
    "access_type": "rest_api",
    "weights_license": "proprietary",
    "commercial_use": "provider terms",
    "auth": {
        "type": "bearer_token",
        "env_var": "SUNO_API_KEY",
    },
    "dependencies": ["requests"],
    # title/description/minimum/maximum/choices: what param_schema reports
    # (arioso.schema); Suno's own UI names ("Styles", "Audio Influence") as titles.
    # No `default` where the API decides when the value is left out: a form would
    # send it. `neutral` is where a slider starts (a hint, never sent by itself).
    "param_map": {
        "prompt": {
            "native_name": "prompt",
            "required": True,
            "title": "Song description",
            "description": "What the song is about and how it should feel. With "
            "Styles or Lyrics given, it is used as the style when Styles is empty. "
            "Optional for a cover or an extension: the audio is enough.",
            "multiline": True,
            "optional_for": ["cover", "extend"],
        },
        "genre": {
            "native_name": "style",
            "adapter_handled": True,
            "title": "Styles",
            "description": "Genres, instruments, moods and production (e.g. "
            "'dreamy synth-pop, female vocals, 90 bpm'). Up to 1,000 characters.",
        },
        "lyrics": {
            "native_name": "prompt",
            "adapter_handled": True,
            "title": "Lyrics",
            "description": "Your lyrics, with [Verse]/[Chorus] tags if you like. "
            "Up to 5,000 characters on V6. Leave empty rather than guess: "
            "wrong lyrics are sung.",
            "multiline": True,
        },
        "title": {"native_name": "title", "title": "Title"},
        "instrumental": {
            "native_name": "instrumental",
            "title": "Instrumental",
            "description": "No vocals; lyrics are ignored.",
            "default": False,
        },
        "negative_prompt": {
            "native_name": "negativeTags",
            "title": "Exclude styles",
            "description": "Styles, instruments or traits to keep out.",
        },
        "model": {
            "native_name": "model",
            "native_default": "V6",
            "title": "Model",
            "choices": [
                "V6",
                "V6_WILD",
                "V6_MINI",
                "V5_5",
                "V5",
                "V4_5PLUS",
                "V4_5ALL",
                "V4_5",
                "V4",
            ],
            "default_env_var": "SUNO_DEFAULT_MODEL",
        },
        "duration": {
            "native_name": "duration",
            "adapter_handled": True,
            "title": "Duration",
            "description": "Target length in seconds (V5_5 and the V6 family only); "
            "empty lets Suno decide.",
            "minimum": 10,
            "maximum": 360,
            "unset": 0,  # 0 (the adapter's default) lets Suno decide
            "advanced": True,
        },
        "continue_from": {
            "native_name": "continue_clip_id",
            "type": str,
            "title": "Extend clip",
            "description": "The id of a Suno clip to continue.",
        },
        "continue_at": {
            "native_name": "continue_at",
            "title": "Extend from (s)",
            "description": "Where in the clip the continuation starts, in seconds.",
            "minimum": 0,
        },
        "audio_input": {
            "native_name": "uploadUrl",
            "adapter_handled": True,
            "title": "Audio",
            "description": "A clip to cover (upload-cover): the result keeps its "
            "melody and structure in the new style. Up to 8 minutes.",
        },
        "audio_input_strength": {
            "native_name": "audioWeight",
            "adapter_handled": True,
            "title": "Audio Influence",
            "description": "How closely the result follows the uploaded audio.",
            "neutral": 0.5,
            "scale_labels": ["Loose", "Faithful"],
            "requires": ["audio_input"],
        },
    },
    "supported_affordances": [
        "prompt",
        "genre",
        "lyrics",
        "title",
        "instrumental",
        "negative_prompt",
        "model",
        "duration",
        "continue_from",
        "continue_at",
        "audio_input",
        "audio_input_strength",
    ],
    # Suno-only generate controls, passed to the adapter under these names. All
    # custom mode only (they need genre, title or lyrics): `requires_any` says so.
    "adapter_params": {
        "weirdness": {
            "type": float,
            "title": "Weirdness",
            "description": "How far Suno strays from the expected; 0.5 is its "
            "normal result (weirdnessConstraint).",
            "minimum": 0,
            "maximum": 1,
            "neutral": 0.5,
            "scale_labels": ["Safe", "Chaos"],
            "requires_any": ["genre", "title", "lyrics"],
            "requires_any_for": ["generate"],
        },
        "style_weight": {
            "type": float,
            "title": "Style Influence",
            "description": "How strictly the Styles text is followed (styleWeight).",
            "minimum": 0,
            "maximum": 1,
            "neutral": 0.5,
            "scale_labels": ["Loose", "Strong"],
            "requires_any": ["genre", "title", "lyrics"],
            "requires_any_for": ["generate"],
        },
        "vocal_gender": {
            "type": str,
            "title": "Vocal Gender",
            "description": "Preferred singing voice: m or f (vocalGender).",
            "choices": ["m", "f"],
            "requires_any": ["genre", "title", "lyrics"],
            "requires_any_for": ["generate"],
            "operations": ["generate"],
        },
        "variety": {
            "type": int,
            "title": "Variety",
            "description": "How much the takes of one generation differ, 0-4 "
            "(Suno's default is 1).",
            "minimum": 0,
            "maximum": 4,
            "advanced": True,
            "requires_any": ["genre", "title", "lyrics"],
            "requires_any_for": ["generate"],
            "operations": ["generate"],
        },
    },
    # Stem separation (arioso.separate), from the live docs of
    # /api/v1/vocal-removal/generate (2026-12-16). Each call is billed, and separating the
    # same mix again is billed again (no server-side cache). Stem URLs live 14 days.
    "separate": {
        "endpoint": "/api/v1/vocal-removal/generate",
        "status_endpoint": "/api/v1/vocal-removal/record-info",
        # arioso's `stems` request -> Suno's `type`
        "types": {"vocals": "separate_vocal", "all": "split_stem"},
        # The stems each type returns, by arioso's names (see arioso.separation.STEM_NAMES)
        "stems": {
            "separate_vocal": ["vocals", "instrumental"],
            "split_stem": [
                "vocals", "backing_vocals", "drums", "bass", "guitar", "keyboard",
                "percussion", "strings", "synth", "fx", "brass", "woodwinds",
            ],
        },
        # Credits per call, as the endpoint's docs state them (2026-12-16).
        "credits": {"separate_vocal": 10, "split_stem": 50, "split_stem_advanced": 20},
        "max_upload_mb": 20,
        # `stem_name=` (Suno's split_stem_advanced): one named instrument, these names.
        "stem_names": [
        "Lead Vocal", "Drum Kit", "Kick", "Snare", "Risers", "Bass", "Backing Vocals",
        "Piano", "Electric Guitar", "Percussion", "String Section", "Synth",
        "Acoustic Guitar", "Sound Effects", "Synth Pad", "Synth Bass", "Guitar",
        "Brass Section", "Organ", "Electronic Drum Kit", "Lead Electric Guitar",
        "Synth Keys", "Rhythm Electric Guitar", "Electric Piano", "Upright Bass",
        "Keyboards", "Distorted Electric Guitar", "Synth Strings", "Synth Lead",
        "Woodwinds", "Rhythm Acoustic Guitar", "Flute", "Harp", "Tambourine",
        "Trumpet", "Arpeggiator", "Accordion", "Fiddle", "Pedal Steel Guitar",
        "Synth Voice", "Violin", "Digital Piano", "Synth Brass", "Mandolin", "Choir",
        "Banjo", "Bells", "Clarinet", "Tenor Saxophone", "Trombone", "Shaker",
        "French Horn", "Glockenspiel", "Electric Bass", "Cello", "Timpani",
        "Harmonica", "Marimba", "Vibraphone", "Lap Steel Guitar", "Saxophone",
        "Orchestra", "Horns", "Cymbals", "Hand Clap", "Oboe", "Celesta", "Congas",
        "Drone", "Alto Saxophone", "Double Bass", "Ukulele", "Harpsichord",
        "Baritone Saxophone", "Xylophone", "Tuba", "Bass Guitar", "Whistle",
        "Lead Guitar", "Rhodes", "808", "Bongos", "Bassoon", "Cowbell", "Viola",
        "Sitar", "Steel Drums", "Piccolo", "Theremin", "Bagpipes", "Hi-Hat",
        "Music Box", "Melodica", "Tabla", "Koto", "Djembe", "Taiko", "Didgeridoo",
        ],
    },
    "on_unsupported_param": "warn",
    "output": {
        "default_format": "mp3",
        "sample_rate": 44100,
        "returns": "url",
    },
    "api": {
        "base_url": "https://api.sunoapi.org",
        "generate_endpoint": {
            "method": "post",
            "path": "/api/v1/generate",
        },
    },
}
