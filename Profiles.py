"""Small, explicit generation presets; hardware settings remain user-controlled."""

PROFILE_NAMES = {
    "coding": "Coding",
    "productivity": "Produtividade",
    "custom": "Personalizado",
}

# Presets intentionally do not change RAM/VRAM usage or model-specific templates.
PRESETS = {
    "coding": {
        "system_prompt": (
            "You are Dragonic, a careful coding assistant. Prefer correct, simple "
            "solutions, explain assumptions, test edge cases, and never claim to "
            "have executed code or tools unless you actually did. Reply in the user's language."
        ),
        "temperature": 0.15,
        "top_p": 0.9,
        "top_k": 40,
        "min_p": 0.05,
        "repeat_penalty": 1.05,
        "max_tokens": 512,
        "seed": -1,
    },
    "productivity": {
        "system_prompt": (
            "You are Dragonic, a clear productivity assistant. Give concise, "
            "actionable responses, distinguish facts from assumptions, and "
            "organize complex tasks into practical steps. Reply in the user's language."
        ),
        "temperature": 0.4,
        "top_p": 0.9,
        "top_k": 40,
        "min_p": 0.05,
        "repeat_penalty": 1.05,
        "max_tokens": 384,
        "seed": -1,
    },
}

PROFILE_ALIASES = {
    "programacao": "coding",
    "programação": "coding",
    "produtividade": "productivity",
    "personalizado": "custom",
}

PRESET_KEYS = frozenset().union(*(preset.keys() for preset in PRESETS.values()))


def apply_profile(configuration, name):
    """Update the configuration in place. Custom retains current values.

    This prevents overwriting manual parameters or hardware settings when a
    preset is selected. User edits to preset-managed fields mark it Custom.
    """
    if name not in PROFILE_NAMES:
        raise ValueError(f"Unknown profile: {name}")
    if name in PRESETS:
        configuration.update(PRESETS[name])
    configuration["profile"] = name
    return configuration
