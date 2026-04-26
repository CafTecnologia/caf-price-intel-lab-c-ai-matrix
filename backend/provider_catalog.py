from __future__ import annotations

from copy import deepcopy
from typing import Any

from .config import settings


PROVIDER_DEFINITIONS: dict[str, dict[str, Any]] = {
    "demo": {
        "name": "demo",
        "label": "Demo local",
        "notes": "Prueba local sin API externa. Reconstruye items y deja fuentes/costos como N/D.",
        "default_model": "demo-local",
        "models": [
            {"id": "demo-local", "label": "Demo local"},
        ],
        "default_base_url": "",
        "supports_api_key": False,
        "supports_base_url": False,
        "default_options": {},
    },
    "openai": {
        "name": "openai",
        "label": "OpenAI",
        "notes": "Modelos actuales verificados en la documentacion oficial: gpt-5.2, gpt-5-mini y gpt-5-nano.",
        "default_model": "gpt-5.2",
        "models": [
            {"id": "gpt-5.2", "label": "gpt-5.2"},
            {"id": "gpt-5-mini", "label": "gpt-5-mini"},
            {"id": "gpt-5-nano", "label": "gpt-5-nano"},
        ],
        "default_base_url": "https://api.openai.com/v1",
        "supports_api_key": True,
        "supports_base_url": True,
        "default_options": {"web_search": True},
    },
    "deepseek": {
        "name": "deepseek",
        "label": "DeepSeek",
        "notes": "La API oficial expone deepseek-reasoner y deepseek-chat, ambos sobre DeepSeek-V3.2. En esta app DeepSeek no tiene una herramienta de busqueda web conectada, asi que sirve mejor para extraccion y razonamiento que para benchmarking comercial con fuentes externas.",
        "default_model": "deepseek-reasoner",
        "models": [
            {"id": "deepseek-reasoner", "label": "deepseek-reasoner"},
            {"id": "deepseek-chat", "label": "deepseek-chat"},
        ],
        "default_base_url": "https://api.deepseek.com",
        "supports_api_key": True,
        "supports_base_url": True,
        "default_options": {},
    },
    "gemini": {
        "name": "gemini",
        "label": "Gemini",
        "notes": "Modelos actuales verificados en docs oficiales para texto/documentos: gemini-3.1-pro-preview, gemini-3-flash-preview, gemini-3.1-flash-lite-preview, gemini-2.5-pro, gemini-2.5-flash y gemini-2.5-flash-lite.",
        "default_model": "gemini-2.5-pro",
        "models": [
            {"id": "gemini-3.1-pro-preview", "label": "gemini-3.1-pro-preview"},
            {"id": "gemini-3-flash-preview", "label": "gemini-3-flash-preview"},
            {"id": "gemini-3.1-flash-lite-preview", "label": "gemini-3.1-flash-lite-preview"},
            {"id": "gemini-2.5-pro", "label": "gemini-2.5-pro"},
            {"id": "gemini-2.5-flash", "label": "gemini-2.5-flash"},
            {"id": "gemini-2.5-flash-lite", "label": "gemini-2.5-flash-lite"},
        ],
        "default_base_url": "https://generativelanguage.googleapis.com/v1beta",
        "supports_api_key": True,
        "supports_base_url": True,
        "default_options": {"web_search": True},
    },
    "claude": {
        "name": "claude",
        "label": "Claude",
        "notes": "Modelos actuales verificados en docs oficiales: claude-opus-4-1-20250805, claude-opus-4-20250514 y claude-sonnet-4-20250514.",
        "default_model": "claude-sonnet-4-20250514",
        "models": [
            {"id": "claude-opus-4-1-20250805", "label": "claude-opus-4-1-20250805"},
            {"id": "claude-opus-4-20250514", "label": "claude-opus-4-20250514"},
            {"id": "claude-sonnet-4-20250514", "label": "claude-sonnet-4-20250514"},
        ],
        "default_base_url": "https://api.anthropic.com",
        "supports_api_key": True,
        "supports_base_url": True,
        "default_options": {},
    },
}

LEGACY_MODEL_ALIASES: dict[str, dict[str, str]] = {
    "openai": {
        "gpt-5.4": "gpt-5.2",
        "gpt-5.4-mini": "gpt-5-mini",
        "gpt-5.4-nano": "gpt-5-nano",
    },
    "claude": {
        "claude-opus-4-7": "claude-opus-4-1-20250805",
        "claude-sonnet-4-6": "claude-sonnet-4-20250514",
        "claude-haiku-4-5": "claude-sonnet-4-20250514",
    },
}


def default_runtime_config() -> dict[str, Any]:
    config = {
        "default_provider": settings.default_provider
        if settings.default_provider in PROVIDER_DEFINITIONS
        else "demo",
        "providers": {},
    }

    config["providers"]["demo"] = {
        "api_key": "",
        "model": PROVIDER_DEFINITIONS["demo"]["default_model"],
        "base_url": "",
        "options": {},
    }
    config["providers"]["openai"] = {
        "api_key": settings.openai_api_key,
        "model": settings.openai_model or PROVIDER_DEFINITIONS["openai"]["default_model"],
        "base_url": settings.openai_base_url or PROVIDER_DEFINITIONS["openai"]["default_base_url"],
        "options": {"web_search": settings.openai_enable_web_search},
    }
    config["providers"]["deepseek"] = {
        "api_key": settings.deepseek_api_key,
        "model": settings.deepseek_model or PROVIDER_DEFINITIONS["deepseek"]["default_model"],
        "base_url": settings.deepseek_base_url or PROVIDER_DEFINITIONS["deepseek"]["default_base_url"],
        "options": {},
    }
    config["providers"]["gemini"] = {
        "api_key": settings.gemini_api_key,
        "model": settings.gemini_model or PROVIDER_DEFINITIONS["gemini"]["default_model"],
        "base_url": settings.gemini_base_url or PROVIDER_DEFINITIONS["gemini"]["default_base_url"],
        "options": {},
    }
    config["providers"]["claude"] = {
        "api_key": settings.claude_api_key,
        "model": settings.claude_model or PROVIDER_DEFINITIONS["claude"]["default_model"],
        "base_url": settings.claude_base_url or PROVIDER_DEFINITIONS["claude"]["default_base_url"],
        "options": {},
    }
    return config


def merge_runtime_config(stored: dict[str, Any] | None) -> dict[str, Any]:
    merged = default_runtime_config()
    if not stored:
        return merged

    if stored.get("default_provider") in PROVIDER_DEFINITIONS:
        merged["default_provider"] = stored["default_provider"]

    stored_providers = stored.get("providers") or {}
    for name, definition in PROVIDER_DEFINITIONS.items():
        raw_provider = stored_providers.get(name) or {}
        stored_model = str(raw_provider.get("model", merged["providers"][name]["model"] or definition["default_model"]))
        merged["providers"][name] = {
            "api_key": str(raw_provider.get("api_key", merged["providers"][name]["api_key"])),
            "model": normalize_model_id(name, stored_model),
            "base_url": str(raw_provider.get("base_url", merged["providers"][name]["base_url"])),
            "options": {
                **deepcopy(definition["default_options"]),
                **(merged["providers"][name].get("options") or {}),
                **(raw_provider.get("options") or {}),
            },
        }

    return merged


def public_runtime_config(runtime_config: dict[str, Any]) -> dict[str, Any]:
    payload = {
        "default_provider": runtime_config.get("default_provider", "demo"),
        "providers": {},
    }
    for name, definition in PROVIDER_DEFINITIONS.items():
        current = runtime_config["providers"].get(name, {})
        api_key = current.get("api_key", "")
        payload["providers"][name] = {
            "name": name,
            "label": definition["label"],
            "notes": definition["notes"],
            "models": definition["models"],
            "model": current.get("model", definition["default_model"]),
            "base_url": current.get("base_url", definition["default_base_url"]),
            "options": current.get("options", deepcopy(definition["default_options"])),
            "has_api_key": bool(api_key),
            "api_key_hint": mask_api_key(api_key),
            "configured": is_provider_configured(name, current),
            "supports_api_key": definition["supports_api_key"],
            "supports_base_url": definition["supports_base_url"],
        }
    return payload


def is_provider_configured(provider_name: str, provider_config: dict[str, Any]) -> bool:
    if provider_name == "demo":
        return True
    return bool((provider_config or {}).get("api_key", "").strip())


def mask_api_key(api_key: str) -> str:
    if not api_key:
        return ""
    if len(api_key) <= 8:
        return "*" * len(api_key)
    return f"{api_key[:4]}...{api_key[-4:]}"


def normalize_model_id(provider_name: str, model_name: str) -> str:
    normalized = (model_name or "").strip()
    if not normalized:
        return PROVIDER_DEFINITIONS[provider_name]["default_model"]
    return LEGACY_MODEL_ALIASES.get(provider_name, {}).get(normalized, normalized)
