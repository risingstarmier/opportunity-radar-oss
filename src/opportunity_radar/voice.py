from __future__ import annotations

from typing import Any

import httpx
from sqlalchemy.orm import Session

from .http import validate_url_syntax_and_host
from .settings import get_voice_raw

MAX_TTS_CHARS = 1500
MAX_ASR_BYTES = 10 * 1024 * 1024  # 10 MB


def synthesize_speech(
    db: Session,
    *,
    text: str,
    voice_override: str | None = None,
    speed_override: float | None = None,
) -> tuple[bytes, str]:
    """Generate MP3 speech bytes via SiliconFlow CosyVoice2 / OpenAI-compatible /audio/speech."""
    clean_text = (text or "").strip()
    if not clean_text:
        raise ValueError("播报文本不能为空")
    if len(clean_text) > MAX_TTS_CHARS:
        clean_text = clean_text[:MAX_TTS_CHARS]

    cfg = get_voice_raw(db)
    if not cfg["has_cloud_voice"]:
        raise ValueError("未配置云端语音 Key（可切到硅基流动填 Key，或直接使用浏览器免费朗读）")

    base_url = validate_url_syntax_and_host(str(cfg["base_url"]).rstrip("/"), allow_local=False)
    endpoint = f"{base_url}/audio/speech"
    voice_id = (voice_override or cfg["tts_voice"] or "").strip()
    model = str(cfg["tts_model"] or "FunAudioLLM/CosyVoice2-0.5B").strip()
    speed = round(max(0.6, min(1.8, float(speed_override or cfg["speed"] or 1.0))), 2)

    payload: dict[str, Any] = {
        "model": model,
        "input": clean_text,
        "voice": voice_id or f"{model}:claire",
        "response_format": "mp3",
        "speed": speed,
    }
    if cfg["provider"] == "siliconflow":
        payload["sample_rate"] = 32000

    with httpx.Client(timeout=40.0) as client:
        resp = client.post(
            endpoint,
            headers={
                "Authorization": f"Bearer {cfg['effective_api_key']}",
                "Content-Type": "application/json",
            },
            json=payload,
        )
        if resp.status_code >= 400:
            detail = resp.text[:220]
            raise RuntimeError(f"云端语音合成失败（HTTP {resp.status_code}）：{detail}")
        content_type = resp.headers.get("content-type", "audio/mpeg").split(";", 1)[0].strip()
        return resp.content, content_type or "audio/mpeg"


def transcribe_audio(
    db: Session,
    *,
    audio_bytes: bytes,
    filename: str = "voice.webm",
    content_type: str = "audio/webm",
) -> dict[str, Any]:
    """Transcribe short user voice clip via SiliconFlow SenseVoiceSmall / OpenAI /audio/transcriptions."""
    if not audio_bytes:
        raise ValueError("未收到音频数据")
    if len(audio_bytes) > MAX_ASR_BYTES:
        raise ValueError("音频文件超过 10 MB 限制")

    cfg = get_voice_raw(db)
    if not cfg["has_cloud_voice"]:
        raise ValueError("未配置云端语音识别 Key（请填写硅基流动 API Key，或使用浏览器免费听写）")

    base_url = validate_url_syntax_and_host(str(cfg["base_url"]).rstrip("/"), allow_local=False)
    endpoint = f"{base_url}/audio/transcriptions"
    model = str(cfg["asr_model"] or "FunAudioLLM/SenseVoiceSmall").strip()

    with httpx.Client(timeout=35.0) as client:
        resp = client.post(
            endpoint,
            headers={"Authorization": f"Bearer {cfg['effective_api_key']}"},
            data={"model": model},
            files={"file": (filename or "voice.webm", audio_bytes, content_type or "audio/webm")},
        )
        if resp.status_code >= 400:
            raise RuntimeError(f"语音识别失败（HTTP {resp.status_code}）：{resp.text[:200]}")
        data = resp.json()
    text = str(data.get("text") or "").strip()
    return {"ok": True, "text": text, "model": model}
