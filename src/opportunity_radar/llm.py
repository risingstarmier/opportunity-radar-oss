from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import httpx


def _is_loopback_base(base_url: str) -> bool:
    host = (urlsplit(base_url).hostname or "").strip("[]").lower()
    return host in {"127.0.0.1", "localhost", "::1"}


@dataclass(slots=True)
class LLMResponse:
    content: str
    model: str
    latency_ms: int
    prompt_tokens: int = 0
    completion_tokens: int = 0


class LLMClient:
    """Minimal OpenAI-compatible chat completions client over httpx."""

    def __init__(self, *, base_url: str, api_key: str, model: str, timeout: float = 60.0) -> None:
        self.base_url = base_url.strip().rstrip("/")
        self.api_key = api_key.strip()
        self.model = model.strip()
        self.timeout = timeout
        if not self.base_url or not self.api_key or not self.model:
            raise ValueError("LLM 配置不完整（需要 base_url、api_key、model）")

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        json_mode: bool = False,
        temperature: float = 0.15,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        endpoint = f"{self.base_url}/chat/completions"
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if self.model.startswith(("gpt-5", "gpt-6")):
            payload["max_completion_tokens"] = payload.pop("max_tokens")
            payload.pop("temperature")
        if self.model.startswith("kimi-k"):
            payload.pop("temperature")
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        t0 = time.perf_counter()
        with httpx.Client(timeout=self.timeout, trust_env=not _is_loopback_base(self.base_url)) as client:
            resp = client.post(
                endpoint,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            if resp.status_code in (400, 422) and json_mode:
                # Some compatible endpoints reject response_format; retry cleanly without it
                payload.pop("response_format", None)
                resp = client.post(
                    endpoint,
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
            resp.raise_for_status()
            data = resp.json()
        latency_ms = int((time.perf_counter() - t0) * 1000)
        choice = (data.get("choices") or [{}])[0]
        content = str((choice.get("message") or {}).get("content") or "").strip()
        usage = data.get("usage") or {}
        return LLMResponse(
            content=content,
            model=str(data.get("model") or self.model),
            latency_ms=latency_ms,
            prompt_tokens=int(usage.get("prompt_tokens") or 0),
            completion_tokens=int(usage.get("completion_tokens") or 0),
        )


def extract_json_object(raw_text: str) -> dict[str, Any]:
    text = (raw_text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\n|\n```$", "", text).strip()
    start = text.find("{")
    if start < 0:
        raise ValueError("LLM 返回内容中未找到 JSON 对象")
    obj, _ = json.JSONDecoder().raw_decode(text[start:])
    if not isinstance(obj, dict):
        raise TypeError("LLM 返回的顶层 JSON 不是对象")
    return obj


def list_remote_models(*, base_url: str, api_key: str, timeout: float = 15.0) -> dict[str, Any]:
    """Fetch live model IDs from any OpenAI-compatible GET {base_url}/models endpoint."""
    clean_base = base_url.strip().rstrip("/")
    clean_key = api_key.strip()
    if not clean_base:
        return {"ok": False, "models": [], "message": "请先填写接口地址（Base URL）"}
    endpoint = f"{clean_base}/models"
    headers = {"Accept": "application/json"}
    if clean_key:
        headers["Authorization"] = f"Bearer {clean_key}"
    try:
        with httpx.Client(timeout=timeout, trust_env=not _is_loopback_base(clean_base)) as client:
            resp = client.get(endpoint, headers=headers)
            resp.raise_for_status()
            data = resp.json()
        raw_items = data.get("data") if isinstance(data, dict) else (data if isinstance(data, list) else [])
        non_chat_hints = (
            "embedding",
            "rerank",
            "whisper",
            "tts",
            "cosyvoice",
            "fish-speech",
            "sensevoice",
            "dall-e",
            "flux",
            "stable-diffusion",
            "moderation",
            "bge-",
            "kolors",
        )
        models: list[str] = []
        seen: set[str] = set()
        for row in raw_items or []:
            mid = str(row.get("id") if isinstance(row, dict) else row).strip()
            if not mid or mid in seen:
                continue
            low = mid.lower()
            if any(h in low for h in non_chat_hints):
                continue
            seen.add(mid)
            models.append(mid)
        models.sort(key=lambda m: (len(m), m.lower()))
        return {
            "ok": True,
            "models": models[:180],
            "total": len(models),
            "message": f"已实时拉取 {len(models)} 个可用对话模型",
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "ok": False,
            "models": [],
            "total": 0,
            "message": f"拉取模型列表失败：{exc}",
        }


def test_llm_connection(*, base_url: str, api_key: str, model: str) -> dict[str, Any]:
    try:
        client = LLMClient(base_url=base_url, api_key=api_key, model=model, timeout=20.0)
        res = client.chat(
            [
                {"role": "system", "content": "Reply with OK."},
                {"role": "user", "content": "ping"},
            ],
            json_mode=False,
            temperature=0.0,
            max_tokens=16,
        )
        return {
            "ok": True,
            "model": res.model,
            "latency_ms": res.latency_ms,
            "message": f"连通成功（{res.model} · {res.latency_ms} ms）",
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "ok": False,
            "model": model,
            "latency_ms": 0,
            "message": f"连通失败：{exc}",
        }
