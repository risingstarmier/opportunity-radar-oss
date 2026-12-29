from __future__ import annotations

import os
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import load_categories, load_external_links
from .http import validate_url_syntax_and_host
from .models import AppSetting, Source

LLM_PROVIDERS: dict[str, dict[str, Any]] = {
    "deepseek": {
        "label": "DeepSeek 官方",
        "group": "china",
        "tagline": "可刷新账号的模型列表",
        "base_url": "https://api.deepseek.com/v1",
        "default_model": "deepseek-flash",
        "models": [
            "deepseek-flash",
            "deepseek-v4-pro",
            "deepseek-chat",
            "deepseek-reasoner"
        ],
        "get_key_url": "https://platform.deepseek.com/api_keys",
        "key_optional": False
    },
    "qwen": {
        "label": "通义千问 · 阿里云百炼",
        "group": "china",
        "tagline": "可刷新账号的模型列表",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "default_model": "qwen3.8-flash",
        "models": [
            "qwen3.8-flash",
            "qwen4-max",
            "qwen3.8-max",
            "qwen-plus"
        ],
        "get_key_url": "https://bailian.console.aliyun.com/",
        "key_optional": False
    },
    "kimi": {
        "label": "Kimi · 月之暗面",
        "group": "china",
        "tagline": "可刷新账号的模型列表",
        "base_url": "https://api.moonshot.cn/v1",
        "default_model": "kimi-k3.1-pro",
        "models": [
            "kimi-k3.1-pro",
            "kimi-k3",
            "kimi-k2.6"
        ],
        "get_key_url": "https://platform.moonshot.cn/console/api-keys",
        "key_optional": False
    },
    "zhipu": {
        "label": "智谱清言 · GLM",
        "group": "china",
        "tagline": "可刷新账号的模型列表",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "default_model": "glm-5.3-flash",
        "models": [
            "glm-5.3-flash",
            "glm-5.4",
            "glm-5.3"
        ],
        "get_key_url": "https://open.bigmodel.cn/usercenter/apikeys",
        "key_optional": False
    },
    "doubao": {
        "label": "豆包 · 火山方舟",
        "group": "china",
        "tagline": "也可填写火山方舟的接入点 ID",
        "base_url": "https://ark.cn-beijing.volces.com/api/v3",
        "default_model": "doubao-seed-2-1-lite-260915",
        "models": [
            "doubao-seed-2-1-lite-260915",
            "doubao-seed-2-1-pro-260915",
            "doubao-seed-2-1-turbo-260628"
        ],
        "get_key_url": "https://console.volcengine.com/ark",
        "key_optional": False
    },
    "siliconflow": {
        "label": "硅基流动 SiliconFlow",
        "group": "china",
        "tagline": "可刷新账号的模型列表",
        "base_url": "https://api.siliconflow.cn/v1",
        "default_model": "deepseek-ai/DeepSeek-V4.1-Flash",
        "models": [
            "deepseek-ai/DeepSeek-V4.1-Flash",
            "deepseek-ai/DeepSeek-V3.2",
            "Qwen/Qwen3-32B"
        ],
        "get_key_url": "https://cloud.siliconflow.cn/account/ak",
        "key_optional": False
    },
    "minimax": {
        "label": "MiniMax",
        "group": "china",
        "tagline": "可刷新账号的模型列表",
        "base_url": "https://api.minimax.cn/v1",
        "default_model": "MiniMax-M4",
        "models": [
            "MiniMax-M4",
            "MiniMax-M3.1-Flash",
            "MiniMax-M4-Highspeed"
        ],
        "get_key_url": "https://platform.minimaxi.com/",
        "key_optional": False
    },
    "openai": {
        "label": "OpenAI",
        "group": "global",
        "tagline": "可刷新账号的模型列表",
        "base_url": "https://api.openai.com/v1",
        "default_model": "gpt-5.4-mini",
        "models": [
            "gpt-5.4-mini",
            "gpt-6.3-astra",
            "gpt-5.4-nano"
        ],
        "get_key_url": "https://platform.openai.com/api-keys",
        "key_optional": False
    },
    "gemini": {
        "label": "Google Gemini",
        "group": "global",
        "tagline": "可刷新账号的模型列表",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "default_model": "gemini-4-carbon",
        "models": [
            "gemini-4-carbon",
            "gemini-4-neon",
            "gemini-helium",
            "gemini-3.8-flash"
        ],
        "get_key_url": "https://aistudio.google.com/apikey",
        "key_optional": False
    },
    "openrouter": {
        "label": "OpenRouter",
        "group": "global",
        "tagline": "可刷新账号的模型列表",
        "base_url": "https://openrouter.ai/api/v1",
        "default_model": "anthropic/claude-sonnet-4.6",
        "models": [
            "anthropic/claude-sonnet-4.6",
            "google/gemini-3.8-flash"
        ],
        "get_key_url": "https://openrouter.ai/keys",
        "key_optional": False
    },
    "ollama": {
        "label": "本地 Ollama",
        "group": "global",
        "tagline": "从本机读取已安装的模型",
        "base_url": "http://127.0.0.1:11434/v1",
        "default_model": "qwen3.5:4b",
        "models": [
            "qwen3.5:4b",
            "qwen3.5:9b",
            "qwen3:8b",
            "deepseek-r1:8b"
        ],
        "get_key_url": "https://ollama.com/",
        "key_optional": True
    },
    "custom": {
        "label": "自定义兼容接口",
        "group": "global",
        "tagline": "任意 OpenAI 兼容中转站或企业网关",
        "base_url": "",
        "default_model": "",
        "models": [],
        "get_key_url": "",
        "key_optional": False
    }
}

VOICE_PRESETS: dict[str, dict[str, Any]] = {
    "siliconflow": {
        "label": "硅基流动语音（CosyVoice2 + SenseVoice）",
        "tagline": "推荐：中英混读极自然，支持早报播报与语音提问（可与 DeepSeek 推理双 Key 搭配）",
        "base_url": "https://api.siliconflow.cn/v1",
        "tts_model": "FunAudioLLM/CosyVoice2-0.5B",
        "asr_model": "FunAudioLLM/SenseVoiceSmall",
        "get_key_url": "https://cloud.siliconflow.cn/account/ak",
        "voices": [
            {"id": "FunAudioLLM/CosyVoice2-0.5B:claire", "label": "Claire · 温柔女声（推荐早报）"},
            {"id": "FunAudioLLM/CosyVoice2-0.5B:anna", "label": "Anna · 稳重女声"},
            {"id": "FunAudioLLM/CosyVoice2-0.5B:bella", "label": "Bella · 清晰活力女声"},
            {"id": "FunAudioLLM/CosyVoice2-0.5B:alex", "label": "Alex · 沉稳男声"},
            {"id": "FunAudioLLM/CosyVoice2-0.5B:charles", "label": "Charles · 磁性男声"},
            {"id": "FunAudioLLM/CosyVoice2-0.5B:david", "label": "David · 轻快男声"},
        ],
    },
    "browser": {
        "label": "浏览器原生语音（完全免费 · 免 Key）",
        "tagline": "直接调用系统自带朗读与麦克风听写，0 成本开箱即用",
        "base_url": "",
        "tts_model": "browser",
        "asr_model": "browser",
        "get_key_url": "",
        "voices": [],
    },
    "openai": {
        "label": "OpenAI / 兼容语音接口",
        "tagline": "标准 OpenAI /audio/speech 与 /audio/transcriptions 接口",
        "base_url": "https://api.openai.com/v1",
        "tts_model": "gpt-4o-mini-tts",
        "asr_model": "whisper-1",
        "get_key_url": "https://platform.openai.com/api-keys",
        "voices": [
            {"id": "alloy", "label": "Alloy · 平衡自然"},
            {"id": "nova", "label": "Nova · 明快女声"},
            {"id": "echo", "label": "Echo · 沉稳男声"},
        ],
    },
}

DEFAULT_VOICE: dict[str, Any] = {
    "provider": "siliconflow",
    "base_url": "https://api.siliconflow.cn/v1",
    "api_key": "",
    "tts_model": "FunAudioLLM/CosyVoice2-0.5B",
    "tts_voice": "FunAudioLLM/CosyVoice2-0.5B:claire",
    "asr_model": "FunAudioLLM/SenseVoiceSmall",
    "speed": 1.0,
}

DEFAULT_PROFILE: dict[str, Any] = {
    "radar_name": "机会雷达",
    "radar_subtitle": "通用机会发现与智能提炼工作台",
    "focus_topic": "",
    "region_mode": "global",
    "exclude_regions": [],
    "user_stage": "any",
    "preferences_note": "",
    "wizard_completed": False,
    "auto_sync_hours": 24,
    "target_funding": "any",  # "any" | "funded_only" | "full_only"
    "must_keywords": [],
    "exclude_keywords": [],
    "background_brief": "",
    "share_personal_context": False,
    "rsshub_base_url": "",
}

DEFAULT_LLM: dict[str, Any] = {
    "provider": "deepseek",
    "base_url": "https://api.deepseek.com/v1",
    "model": LLM_PROVIDERS["deepseek"]["default_model"],
    "api_key": "",
    "auto_enrich_on_sync": True,
    "daily_enrich_limit": 40,
    "daily_enriched_date": "",
    "daily_enriched_count": 0,
}


def mask_api_key(key: str) -> str:
    clean = (key or "").strip()
    if not clean:
        return ""
    if clean == "ollama":
        return "本地免 Key"
    if len(clean) <= 8:
        return "*" * len(clean)
    return f"{clean[:4]}••••{clean[-4:]}"


def _read_setting(db: Session, key: str) -> dict[str, Any] | None:
    row = db.get(AppSetting, key)
    if row is None or not isinstance(row.value, dict):
        return None
    return dict(row.value)


def _write_setting(db: Session, key: str, value: dict[str, Any]) -> dict[str, Any]:
    row = db.get(AppSetting, key)
    if row is None:
        row = AppSetting(key=key, value=dict(value), updated_at=datetime.now(UTC))
        db.add(row)
    else:
        row.value = dict(value)
        row.updated_at = datetime.now(UTC)
    db.commit()
    return dict(row.value)


def get_profile(db: Session) -> dict[str, Any]:
    stored = _read_setting(db, "profile") or {}
    merged = {**DEFAULT_PROFILE, **stored}
    if merged["region_mode"] not in {"global", "overseas_only", "china_only"}:
        merged["region_mode"] = "global"
    for lk in ("exclude_regions", "must_keywords", "exclude_keywords"):
        if not isinstance(merged.get(lk), list):
            merged[lk] = []
    if merged.get("target_funding") not in {"any", "funded_only", "full_only"}:
        merged["target_funding"] = "any"
    try:
        merged["auto_sync_hours"] = max(0, min(168, int(merged.get("auto_sync_hours", 24))))
    except (TypeError, ValueError):
        merged["auto_sync_hours"] = 24
    return merged


def model_profile(db: Session) -> dict[str, Any]:
    """Private notes are local unless the user opts in on this device."""
    profile = get_profile(db)
    if profile.get("share_personal_context") is not True:
        profile.update(background_brief="", preferences_note="", share_personal_context=False)
    return profile


def update_profile(db: Session, patch: dict[str, Any]) -> dict[str, Any]:
    current = get_profile(db)
    for k in DEFAULT_PROFILE:
        if k in patch and patch[k] is not None:
            val = patch[k]
            if k in {"exclude_regions", "must_keywords", "exclude_keywords"} and isinstance(val, list):
                current[k] = [str(x).strip() for x in val if str(x).strip()]
            elif k == "auto_sync_hours":
                current[k] = max(0, min(168, int(val)))
            elif isinstance(val, str):
                current[k] = val.strip()
            else:
                current[k] = val
    if not current["radar_name"]:
        current["radar_name"] = "机会雷达"
    if current["region_mode"] not in {"global", "overseas_only", "china_only"}:
        current["region_mode"] = "global"
    return _write_setting(db, "profile", current)


def _provider_key_slot(provider: str, base_url: str) -> str:
    if provider == "custom":
        host = (urlsplit(base_url or "").netloc or "custom").lower()
        return f"custom:{host}"
    return provider


def get_llm_raw(db: Session) -> dict[str, Any]:
    """Internal helper returning effective LLM config including raw key (never expose directly)."""
    stored = _read_setting(db, "llm") or {}
    merged = {**DEFAULT_LLM, **stored}
    prov = str(merged.get("provider") or "deepseek").strip().lower()
    if prov not in LLM_PROVIDERS:
        prov = "custom"
    merged["provider"] = prov
    key_optional = bool(LLM_PROVIDERS[prov].get("key_optional", False))

    provider_keys: dict[str, str] = {}
    if isinstance(stored.get("provider_keys"), dict):
        provider_keys = {
            str(k): str(v).strip()
            for k, v in stored["provider_keys"].items()
            if str(v).strip()
        }
    legacy_key = str(merged.get("api_key") or "").strip()
    slot = _provider_key_slot(prov, str(merged.get("base_url") or ""))
    # Seamless migration: if legacy api_key exists and provider_keys hasn't been populated yet
    if legacy_key and not provider_keys and not key_optional:
        provider_keys[slot] = legacy_key

    db_key = provider_keys.get(slot, "")

    env_key = (
        os.getenv("OPPORTUNITY_RADAR_API_KEY")
        or (os.getenv("DEEPSEEK_API_KEY") if prov == "deepseek" else "")
        or (os.getenv("OPENAI_API_KEY") if prov == "openai" else "")
        or ""
    ).strip()

    if key_optional:
        effective_key = "ollama"
        key_source = "local"
    elif db_key:
        effective_key = db_key
        key_source = "db"
    elif env_key:
        effective_key = env_key
        key_source = "env"
    else:
        effective_key = ""
        key_source = "none"

    env_base = os.getenv("OPPORTUNITY_RADAR_BASE_URL") or os.getenv("DEEPSEEK_BASE_URL") or ""
    env_model = os.getenv("OPPORTUNITY_RADAR_MODEL") or ""
    if not str(merged.get("base_url") or "").strip() and env_base:
        merged["base_url"] = env_base.strip()
    if not str(merged.get("model") or "").strip() and env_model:
        merged["model"] = env_model.strip()

    today = datetime.now(UTC).date().isoformat()
    if merged.get("daily_enriched_date") != today:
        merged["daily_enriched_date"] = today
        merged["daily_enriched_count"] = 0

    merged["provider_keys"] = provider_keys
    merged["effective_api_key"] = effective_key
    merged["key_source"] = key_source
    merged["has_api_key"] = bool(effective_key)
    return merged


def get_llm_public(db: Session) -> dict[str, Any]:
    raw = get_llm_raw(db)
    return {
        "provider": raw["provider"],
        "base_url": raw["base_url"],
        "model": raw["model"],
        "has_api_key": raw["has_api_key"],
        "api_key_masked": mask_api_key(raw["effective_api_key"]),
        "key_source": raw["key_source"],
        "auto_enrich_on_sync": bool(raw.get("auto_enrich_on_sync", True)),
        "daily_enrich_limit": int(raw.get("daily_enrich_limit", 40)),
        "daily_enriched_count": int(raw.get("daily_enriched_count", 0)),
        "providers": LLM_PROVIDERS,
    }


def update_llm_settings(db: Session, patch: dict[str, Any]) -> dict[str, Any]:
    stored = _read_setting(db, "llm") or dict(DEFAULT_LLM)
    merged = {**DEFAULT_LLM, **stored}
    old_prov = str(merged.get("provider") or "deepseek").strip().lower()
    old_base = str(merged.get("base_url") or "")

    provider_keys: dict[str, str] = {}
    if isinstance(stored.get("provider_keys"), dict):
        provider_keys = {
            str(k): str(v).strip()
            for k, v in stored["provider_keys"].items()
            if str(v).strip()
        }
    legacy_key = str(merged.get("api_key") or "").strip()
    if legacy_key and not provider_keys:
        provider_keys[_provider_key_slot(old_prov, old_base)] = legacy_key

    if "provider" in patch and patch["provider"] is not None:
        prov = str(patch["provider"]).strip().lower()
        if prov in LLM_PROVIDERS:
            merged["provider"] = prov
            if not patch.get("base_url") and LLM_PROVIDERS[prov]["base_url"]:
                merged["base_url"] = LLM_PROVIDERS[prov]["base_url"]
            if not patch.get("model") and LLM_PROVIDERS[prov]["default_model"]:
                merged["model"] = LLM_PROVIDERS[prov]["default_model"]
    if "base_url" in patch and patch["base_url"] is not None:
        raw_base = str(patch["base_url"]).strip().rstrip("/")
        if raw_base:
            allow_local = merged["provider"] in {"ollama", "custom"}
            validate_url_syntax_and_host(raw_base, allow_local=allow_local)
        merged["base_url"] = raw_base
    if "model" in patch and patch["model"] is not None:
        merged["model"] = str(patch["model"]).strip()

    new_slot = _provider_key_slot(str(merged["provider"]), str(merged.get("base_url") or ""))
    if patch.get("clear_api_key"):
        provider_keys.pop(new_slot, None)
        merged["api_key"] = ""
    elif "api_key" in patch and patch["api_key"] is not None:
        new_key = str(patch["api_key"]).strip()
        if new_key and "••••" not in new_key and new_key != "本地免 Key":
            provider_keys[new_slot] = new_key

    # Keep legacy api_key strictly synced to CURRENT provider slot (never stale from another provider!)
    merged["provider_keys"] = provider_keys
    merged["api_key"] = provider_keys.get(new_slot, "")

    if "auto_enrich_on_sync" in patch and patch["auto_enrich_on_sync"] is not None:
        merged["auto_enrich_on_sync"] = bool(patch["auto_enrich_on_sync"])
    if "daily_enrich_limit" in patch and patch["daily_enrich_limit"] is not None:
        merged["daily_enrich_limit"] = max(0, min(500, int(patch["daily_enrich_limit"])))
    _write_setting(db, "llm", merged)
    return get_llm_public(db)


def increment_daily_enriched(db: Session, count: int) -> None:
    if count <= 0:
        return
    stored = _read_setting(db, "llm") or dict(DEFAULT_LLM)
    merged = {**DEFAULT_LLM, **stored}
    today = datetime.now(UTC).date().isoformat()
    if merged.get("daily_enriched_date") != today:
        merged["daily_enriched_date"] = today
        merged["daily_enriched_count"] = 0
    merged["daily_enriched_count"] = int(merged.get("daily_enriched_count", 0)) + count
    _write_setting(db, "llm", merged)


def get_voice_raw(db: Session) -> dict[str, Any]:
    """Internal helper returning effective voice config (TTS/ASR) including key."""
    stored = _read_setting(db, "voice") or {}
    merged = {**DEFAULT_VOICE, **stored}
    prov = str(merged.get("provider") or "siliconflow").strip().lower()
    if prov not in VOICE_PRESETS:
        prov = "siliconflow"
    merged["provider"] = prov
    db_key = str(merged.get("api_key") or "").strip()

    # Smart key reuse: if user already saved a siliconflow key in LLM settings, share it seamlessly!
    llm_raw = get_llm_raw(db)
    shared_sf = str((llm_raw.get("provider_keys") or {}).get("siliconflow") or "").strip()
    shared_oa = str((llm_raw.get("provider_keys") or {}).get("openai") or "").strip()

    if prov == "browser":
        effective_key = ""
        key_source = "browser"
    elif db_key:
        effective_key = db_key
        key_source = "db"
    elif prov == "siliconflow" and shared_sf:
        effective_key = shared_sf
        key_source = "llm_shared"
    elif prov == "openai" and shared_oa:
        effective_key = shared_oa
        key_source = "llm_shared"
    elif prov == "siliconflow" and os.getenv("SILICONFLOW_API_KEY", "").strip():
        effective_key = os.getenv("SILICONFLOW_API_KEY", "").strip()
        key_source = "env"
    elif prov == "openai" and os.getenv("OPENAI_API_KEY", "").strip():
        effective_key = os.getenv("OPENAI_API_KEY", "").strip()
        key_source = "env"
    else:
        effective_key = ""
        key_source = "none"

    try:
        speed = max(0.6, min(1.8, float(merged.get("speed", 1.0))))
    except (TypeError, ValueError):
        speed = 1.0
    merged["speed"] = round(speed, 2)
    merged["effective_api_key"] = effective_key
    merged["key_source"] = key_source
    merged["has_cloud_voice"] = bool(prov != "browser" and effective_key)
    return merged


def get_voice_public(db: Session) -> dict[str, Any]:
    raw = get_voice_raw(db)
    return {
        "provider": raw["provider"],
        "base_url": raw["base_url"],
        "tts_model": raw["tts_model"],
        "tts_voice": raw["tts_voice"],
        "asr_model": raw["asr_model"],
        "speed": raw["speed"],
        "has_cloud_voice": raw["has_cloud_voice"],
        "api_key_masked": mask_api_key(raw["effective_api_key"]),
        "key_source": raw["key_source"],
        "presets": VOICE_PRESETS,
    }


def update_voice_settings(db: Session, patch: dict[str, Any]) -> dict[str, Any]:
    stored = _read_setting(db, "voice") or dict(DEFAULT_VOICE)
    merged = {**DEFAULT_VOICE, **stored}
    old_prov = str(merged.get("provider") or "siliconflow").strip().lower()
    if "provider" in patch and patch["provider"] is not None:
        prov = str(patch["provider"]).strip().lower()
        if prov in VOICE_PRESETS:
            merged["provider"] = prov
            if prov != old_prov and not patch.get("api_key"):
                merged["api_key"] = ""  # never leak old provider key!
            preset = VOICE_PRESETS[prov]
            if not patch.get("base_url"):
                merged["base_url"] = preset["base_url"]
            if not patch.get("tts_model"):
                merged["tts_model"] = preset["tts_model"]
            if not patch.get("asr_model"):
                merged["asr_model"] = preset["asr_model"]
            if not patch.get("tts_voice") and preset["voices"]:
                merged["tts_voice"] = preset["voices"][0]["id"]
    if "base_url" in patch and patch["base_url"] is not None:
        raw_base = str(patch["base_url"]).strip().rstrip("/")
        if raw_base:
            validate_url_syntax_and_host(raw_base, allow_local=False)
        merged["base_url"] = raw_base
    for field in ("tts_model", "tts_voice", "asr_model"):
        if field in patch and patch[field] is not None:
            merged[field] = str(patch[field]).strip()
    if "speed" in patch and patch["speed"] is not None:
        merged["speed"] = round(max(0.6, min(1.8, float(patch["speed"]))), 2)
    if patch.get("clear_api_key"):
        merged["api_key"] = ""
    elif "api_key" in patch and patch["api_key"] is not None:
        new_key = str(patch["api_key"]).strip()
        if new_key and "••••" not in new_key:
            merged["api_key"] = new_key
    _write_setting(db, "voice", merged)
    return get_voice_public(db)


def get_effective_categories(db: Session) -> list[dict[str, str]]:
    stored = _read_setting(db, "categories")
    if stored and isinstance(stored.get("items"), list) and stored["items"]:
        cleaned = [
            {"key": str(i["key"]).strip(), "label": str(i["label"]).strip()}
            for i in stored["items"]
            if isinstance(i, dict) and i.get("key") and i.get("label")
        ]
        if cleaned:
            return cleaned
    return load_categories()


def update_categories(db: Session, items: list[dict[str, str]]) -> list[dict[str, str]]:
    cleaned = [
        {"key": str(i["key"]).strip().lower(), "label": str(i["label"]).strip()}
        for i in items
        if i.get("key") and i.get("label")
    ]
    if not cleaned:
        raise ValueError("分类列表不能为空")
    _write_setting(db, "categories", {"items": cleaned})
    return cleaned


def _external_links_state(db: Session) -> dict[str, Any]:
    stored = _read_setting(db, "external_links") or {}
    items = stored.get("items") if isinstance(stored.get("items"), list) else []
    hidden = stored.get("hidden") if isinstance(stored.get("hidden"), list) else []
    return {
        "items": [
            {
                "name": str(x.get("name") or "").strip(),
                "platform": str(x.get("platform") or x.get("name") or "").strip(),
                "url": str(x.get("url") or "").strip(),
                "note": str(x.get("note") or "").strip(),
                "badge": str(x.get("badge") or "快捷外链").strip(),
            }
            for x in items
            if isinstance(x, dict) and x.get("name") and x.get("url")
        ],
        "hidden": [str(u).strip().rstrip("/") for u in hidden if str(u).strip()],
    }


def get_custom_external_links(db: Session) -> list[dict[str, str]]:
    return _external_links_state(db)["items"]


def get_effective_external_links(db: Session) -> list[dict[str, Any]]:
    """Return user custom external links + domain-matched non-hidden YAML default external links."""
    state = _external_links_state(db)
    hidden = set(state["hidden"])
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for item in state["items"]:
        norm = item["url"].rstrip("/")
        if norm in seen:
            continue
        seen.add(norm)
        out.append({**item, "custom": True})

    active_packs = {
        str(p)
        for p in db.execute(select(Source.pack_name).where(Source.enabled.is_(True))).scalars().all()
        if p
    }
    profile = get_profile(db)
    region_mode = str(profile.get("region_mode") or "global")
    focus_low = f"{profile.get('radar_name', '')} {profile.get('focus_topic', '')}".lower()
    is_astro = bool(
        active_packs & {"astronomy-opportunities", "astronomy-apac-mena-south", "ai-astro-pi-labs-watch", "china-astro-physics-research"}
    ) or any(k in focus_low for k in ("天文", "天体", "astro", "cosmos"))
    is_physics = bool(
        active_packs & {"physics-global-research", "china-astro-physics-research", "europe-four-regions-pack", "uk-ireland-anz-pack"}
    ) or any(k in focus_low for k in ("物理", "physics", "量子", "凝聚态", "高能"))
    is_hk_mo_tw = "hk-mo-tw-research-careers" in active_packs or any(
        k in focus_low for k in ("港澳台", "香港", "澳门", "台湾", "hk", "taiwan")
    )
    is_ru_sg_ea = "russia-sg-eastasia-pack" in active_packs or any(
        k in focus_low for k in ("新加坡", "俄罗斯", "日本", "韩国", "singapore", "russia")
    )
    is_uk_anz = "uk-ireland-anz-pack" in active_packs or any(
        k in focus_low for k in ("英国", "爱尔兰", "澳洲", "澳大利亚", "新西兰", "uk", "ireland", "australia")
    )
    is_eu_cont = "europe-four-regions-pack" in active_packs or any(
        k in focus_low for k in ("北欧", "西欧", "中欧", "南欧", "欧洲", "德国", "瑞士", "荷兰", "法国", "瑞典", "丹麦", "西班牙", "意大利")
    )
    is_china_academic = (
        "china-astro-physics-research" in active_packs
        or (region_mode != "overseas_only" and (is_astro or is_physics) and any(k in focus_low for k in ("国内", "大陆", "中国", "中科院", "高校", "保研", "夏令营")))
    )
    is_tech = bool(
        active_packs & {"ai-tech-opportunities", "top-ai-companies-ats", "china-ai-tech-careers", "hk-mo-tw-research-careers"}
    ) or any(k in focus_low for k in ("ai", "人工智能", "算法", "计算机", "开源", "cs", "软件", "开发", "实习", "就业", "校招"))
    is_china_tech = (
        "china-ai-tech-careers" in active_packs
        or (region_mode != "overseas_only" and is_tech and not (is_hk_mo_tw and "大陆" not in focus_low and "国内" not in focus_low))
    )
    has_specific = is_astro or is_physics or is_tech or is_hk_mo_tw or is_ru_sg_ea or is_uk_anz or is_eu_cont

    for item in load_external_links():
        u = str(item.get("url") or "").strip()
        norm = u.rstrip("/")
        if not norm or norm in hidden or norm in seen:
            continue
        hint = str(item.get("pack_hint") or "universal").strip().lower()
        if hint == "astronomy-opportunities" and not (is_astro and region_mode != "china_only"):
            continue
        if hint == "physics-global-research" and not (is_physics or is_astro):
            continue
        if hint == "hk-mo-tw-research-careers" and not is_hk_mo_tw:
            continue
        if hint == "russia-sg-eastasia-pack" and not is_ru_sg_ea:
            continue
        if hint == "uk-ireland-anz-pack" and not is_uk_anz:
            continue
        if hint == "europe-four-regions-pack" and not is_eu_cont:
            continue
        if hint == "china-astro-physics-research" and not (
            region_mode != "overseas_only" and (is_china_academic or (region_mode == "china_only" and (is_astro or is_physics)))
        ):
            continue
        if hint == "china-ai-tech-careers" and not (
            region_mode != "overseas_only" and (is_china_tech or not has_specific)
        ):
            continue
        if hint == "ai-tech-opportunities" and has_specific and not is_tech:
            continue
        if region_mode == "overseas_only" and hint.startswith("china-"):
            continue
        seen.add(norm)
        clean_item = {k: v for k, v in item.items() if k != "pack_hint"}
        out.append({**clean_item, "custom": False})
    return out


def add_custom_external_link(db: Session, item: dict[str, str]) -> list[dict[str, Any]]:
    state = _external_links_state(db)
    url = validate_url_syntax_and_host(str(item.get("url") or ""), allow_local=False)
    host = (urlsplit(url).hostname or "").removeprefix("www.")
    name = str(item.get("name") or host or url).strip()[:120]
    platform = str(item.get("platform") or host or name).strip()[:60]
    entry = {
        "name": name,
        "platform": platform,
        "url": url,
        "note": str(item.get("note") or "手动添加的常用外部入口").strip()[:240],
        "badge": str(item.get("badge") or "快捷外链").strip()[:30],
    }
    norm = url.rstrip("/")
    state["items"] = [x for x in state["items"] if x["url"].rstrip("/") != norm]
    state["items"].insert(0, entry)
    state["hidden"] = [h for h in state["hidden"] if h != norm]
    _write_setting(db, "external_links", {"items": state["items"][:60], "hidden": state["hidden"]})
    return get_effective_external_links(db)


def delete_custom_external_link(db: Session, url: str) -> list[dict[str, Any]]:
    state = _external_links_state(db)
    norm = url.strip().rstrip("/")
    state["items"] = [x for x in state["items"] if x["url"].rstrip("/") != norm]
    if norm and norm not in state["hidden"]:
        state["hidden"].append(norm)
    _write_setting(db, "external_links", state)
    return get_effective_external_links(db)
