"""ElevenLabs Music platform configuration."""

PLATFORM_CONFIG = {
    "name": "elevenlabs",
    "display_name": "ElevenLabs Music",
    "website": "https://elevenlabs.io",
    "tier": "structured",
    "access_type": "rest_api",
    "weights_license": "proprietary",
    "commercial_use": "provider terms",
    "auth": {
        "type": "api_key",
        "env_var": "ELEVENLABS_API_KEY",
        "header_name": "xi-api-key",
    },
    "dependencies": ["requests"],
    "optional_dependencies": ["elevenlabs"],
    "param_map": {
        "prompt": {
            "native_name": "prompt",
            "required": True,
            "title": "Prompt",
            "description": "Genre, mood, instruments, structure and story of the "
            "track, in plain words.",
            "multiline": True,
        },
        "duration": {
            "native_name": "music_length_ms",
            "coerce": lambda x: int(x * 1000),
            "coerce_back": lambda x: x / 1000,
            "native_default": 30000,
            "title": "Duration",
            "description": "Length in seconds (3 s to 10 min).",
            "minimum": 3,
            "maximum": 600,
            "default": 30,
        },
        "lyrics": {
            "native_name": None,
            "adapter_handled": True,
            "title": "Lyrics",
            "multiline": True,
        },
        "instrumental": {
            "native_name": "force_instrumental",
            "title": "Instrumental",
            "default": False,
        },
        "model": {
            "native_name": "model_id",
            "native_default": "music_v1",
            "title": "Model",
            "examples": ["music_v1", "music_v2", "music_v2_5"],
        },
        "seed": {
            "native_name": "seed",
            "title": "Seed",
            "advanced": True,
        },
        "output_format": {
            "native_name": "output_format",
            "native_default": "mp3_44100_128",
            "advanced": True,
        },
        "watermark": {
            "native_name": "sign_with_c2pa",
            "title": "C2PA signature",
            "advanced": True,
        },
        "title": {
            "native_name": None,
            "adapter_handled": True,
        },
        "structure": {
            "native_name": None,
            "adapter_handled": True,
            "advanced": True,
        },
    },
    "supported_affordances": [
        "prompt",
        "duration",
        "lyrics",
        "instrumental",
        "model",
        "seed",
        "output_format",
        "watermark",
        "title",
        "structure",
    ],
    "on_unsupported_param": "warn",
    # POST /v1/music/stem-separation (openapi.json, 2026-12-22): multipart in, ZIP out.
    # The spec gives example file names for the six stems only, and no price.
    "separate": {
        "endpoint": "/v1/music/stem-separation",
        # variation -> the stems it gives
        "variations": {
            "two_stems_v1": ["vocals", "instrumental"],
            "six_stems_v1": ["vocals", "drums", "bass", "guitar", "piano", "other"],
        },
        "timeout": 600,
        "max_unzipped_mb": 2000,
    },
    "output": {
        "default_format": "mp3",
        "sample_rate": 44100,
        "returns": "bytes",
    },
    "api": {
        "base_url": "https://api.elevenlabs.io",
        "openapi_spec_url": "https://api.elevenlabs.io/openapi.json",
        "generate_endpoint": {
            "method": "post",
            "path": "/v1/music",
        },
    },
}
