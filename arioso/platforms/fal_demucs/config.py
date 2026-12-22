"""``fal-ai/demucs`` configuration (from the endpoint's API page, 2026-12-22)."""

_FOUR = ["vocals", "drums", "bass", "other"]
_SIX = [*_FOUR, "guitar", "piano"]

PLATFORM_CONFIG = {
    "name": "fal_demucs",
    "display_name": "Demucs stem separation (fal.ai)",
    "website": "https://fal.ai/models/fal-ai/demucs",
    "tier": "mid_level",
    "access_type": "rest_api",
    "weights_license": "unclear",
    "commercial_use": "provider terms",
    "auth": {"type": "api_key", "env_var": "FAL_KEY"},
    "dependencies": [],
    "optional_dependencies": ["fal-client", "requests", "soundfile"],
    "param_map": {},
    "supported_affordances": [],
    "operations": ["separate"],
    "on_unsupported_param": "warn",
    "output": {"default_format": "wav", "returns": "url"},
    "separate": {
        "endpoint": "fal-ai/demucs",
        "usd_per_second": 0.0007,
        # model -> the stems it returns
        "models": {
            "htdemucs": _FOUR,
            "htdemucs_ft": _FOUR,
            "htdemucs_6s": _SIX,
            "hdemucs_mmi": _FOUR,
            "mdx": _FOUR,
            "mdx_extra": _FOUR,
            "mdx_q": _FOUR,
            "mdx_extra_q": _FOUR,
        },
        "default_model": "htdemucs",
        "six_stem_model": "htdemucs_6s",
        "output_formats": ["wav", "mp3"],
    },
}
