import asyncio
import json
import re
import time
from typing import Any

import httpx

from ..config import settings
from ..core.guardrails import redact_secrets, validate_outbound_url

PROVIDER_DEFAULT_BASE_URLS: dict[str, str] = {
    "deepseek": "https://api.deepseek.com/v1",
    "kimi": "https://api.moonshot.cn/v1",
    "minimax": "https://api.minimaxi.com/v1",
    "zai": "https://open.bigmodel.cn/api/paas/v4",
    "mimo": "https://api.xiaomimimo.com/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "claude": "https://api.anthropic.com/v1",
    "openai": "https://api.openai.com/v1",
}

PROVIDER_FALLBACK_MODELS: dict[str, list[str]] = {
    "deepseek": ["deepseek-chat", "deepseek-reasoner"],
    "kimi": ["kimi-k2-0711-preview", "moonshot-v1-128k"],
    "minimax": ["MiniMax-M1", "MiniMax-Text-01"],
    "zai": ["glm-4-plus", "glm-4-air"],
    "mimo": ["MiMo-7B-RL", "MiMo-VL-7B"],
    "gemini": ["gemini-2.5-pro", "gemini-2.5-flash"],
    "claude": ["claude-3-7-sonnet-20250219", "claude-3-5-haiku-20241022"],
    "openai": ["gpt-4o", "o3-mini"],
    "custom": ["custom-model"],
}


def mask_api_key(key: str | None) -> str | None:
    if not key:
        return None
    k = key.strip()
    if len(k) <= 10:
        return "*" * len(k)
    return f"{k[:6]}...{k[-4:]}"


def normalize_base_url(provider: str, base_url: str | None) -> str:
    raw = (base_url or "").strip()
    if not raw or raw == "https://api.example.com/v1/chat/completions":
        if provider == "deepseek" and settings.deepseek_base_url:
            raw = settings.deepseek_base_url
        else:
            raw = PROVIDER_DEFAULT_BASE_URLS.get(provider, "https://api.openai.com/v1")

    raw = raw.rstrip("/")
    for suffix in ("/chat/completions", "/messages", "/models"):
        if raw.endswith(suffix):
            raw = raw[: -len(suffix)].rstrip("/")
            break
    return validate_outbound_url(raw)


def resolve_effective_api_key(provider: str, explicit_key: str | None) -> str:
    if explicit_key and explicit_key.strip():
        return explicit_key.strip()
    env_map = {
        "deepseek": settings.deepseek_api_key,
        "openai": settings.openai_api_key,
        "claude": settings.anthropic_api_key,
        "gemini": settings.gemini_api_key,
    }
    return (env_map.get(provider) or "").strip()


async def fetch_remote_models(
    provider: str,
    api_key: str | None = None,
    base_url: str | None = None,
) -> tuple[list[str], str, str, str]:
    """
    Query the provider's real /models endpoint.
    Returns: (models, resolved_base_url, source['remote'|'fallback'], message)
    """
    resolved_base = normalize_base_url(provider, base_url)
    effective_key = resolve_effective_api_key(provider, api_key)

    if not effective_key:
        fallback = PROVIDER_FALLBACK_MODELS.get(provider, ["model-v1"])
        return fallback, resolved_base, "fallback", "未提供 API Key，返回预设模型列表"

    is_official_anthropic = provider == "claude" and "anthropic.com" in resolved_base
    headers: dict[str, str] = {"Accept": "application/json"}
    if is_official_anthropic:
        headers["x-api-key"] = effective_key
        headers["anthropic-version"] = "2023-06-01"
    else:
        headers["Authorization"] = f"Bearer {effective_key}"

    url = f"{resolved_base}/models"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(url, headers=headers)
            if resp.status_code >= 400:
                detail = resp.text[:240]
                fallback = PROVIDER_FALLBACK_MODELS.get(provider, ["model-v1"])
                return (
                    fallback,
                    resolved_base,
                    "fallback",
                    f"远端返回 HTTP {resp.status_code}: {detail}",
                )
            payload = resp.json()
            raw_items = payload.get("data") if isinstance(payload, dict) else payload
            model_ids: list[str] = []
            if isinstance(raw_items, list):
                for item in raw_items:
                    if isinstance(item, dict) and item.get("id"):
                        model_ids.append(str(item["id"]))
                    elif isinstance(item, str):
                        model_ids.append(item)

            if model_ids:
                # Deduplicate while preserving order
                seen: set[str] = set()
                unique = [m for m in model_ids if not (m in seen or seen.add(m))]
                return unique, resolved_base, "remote", f"成功从 {url} 拉取 {len(unique)} 个模型"

            fallback = PROVIDER_FALLBACK_MODELS.get(provider, ["model-v1"])
            return fallback, resolved_base, "fallback", "远端未返回标准 data[].id 列表，使用预设模型"
    except Exception as exc:
        fallback = PROVIDER_FALLBACK_MODELS.get(provider, ["model-v1"])
        return fallback, resolved_base, "fallback", f"请求 {url} 失败: {exc}"


async def test_model_connection(
    model_name: str,
    provider: str,
    api_key: str | None = None,
    base_url: str | None = None,
) -> dict[str, Any]:
    """
    Send a minimal real completion request to verify connectivity and latency.
    """
    resolved_base = normalize_base_url(provider, base_url)
    effective_key = resolve_effective_api_key(provider, api_key)
    if not effective_key:
        return {
            "ok": False,
            "latencyMs": 0,
            "model": model_name,
            "replyPreview": "",
            "error": "未配置该模型的 API Key，请编辑或重新添加密钥",
        }

    is_official_anthropic = provider == "claude" and "anthropic.com" in resolved_base
    t0 = time.perf_counter()

    try:
        async with httpx.AsyncClient(timeout=25.0) as client:
            if is_official_anthropic:
                url = f"{resolved_base}/messages"
                headers = {
                    "x-api-key": effective_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                }
                body = {
                    "model": model_name,
                    "max_tokens": 16,
                    "messages": [{"role": "user", "content": "Reply with OK"}],
                }
                resp = await client.post(url, headers=headers, json=body)
            else:
                url = f"{resolved_base}/chat/completions"
                headers = {
                    "Authorization": f"Bearer {effective_key}",
                    "Content-Type": "application/json",
                }
                body = {
                    "model": model_name,
                    "max_tokens": 16,
                    "temperature": 0,
                    "messages": [{"role": "user", "content": "Reply with OK"}],
                }
                resp = await client.post(url, headers=headers, json=body)

            elapsed_ms = int((time.perf_counter() - t0) * 1000)
            if resp.status_code >= 400:
                return {
                    "ok": False,
                    "latencyMs": elapsed_ms,
                    "model": model_name,
                    "replyPreview": "",
                    "error": f"HTTP {resp.status_code}: {resp.text[:300]}",
                }

            data = resp.json()
            preview = ""
            if is_official_anthropic:
                blocks = data.get("content", [])
                if blocks and isinstance(blocks[0], dict):
                    preview = str(blocks[0].get("text", ""))[:80]
            else:
                choices = data.get("choices", [])
                if choices and isinstance(choices[0], dict):
                    msg = choices[0].get("message", {})
                    preview = str(msg.get("content") or msg.get("reasoning_content") or "")[:80]

            return {
                "ok": True,
                "latencyMs": elapsed_ms,
                "model": model_name,
                "replyPreview": preview.strip() or "OK",
                "error": None,
            }
    except Exception as exc:
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        return {
            "ok": False,
            "latencyMs": elapsed_ms,
            "model": model_name,
            "replyPreview": "",
            "error": str(exc),
        }


def extract_json_block(raw_text: str) -> Any:
    """Robustly parse a JSON object/array from an LLM response (fenced or inline)."""
    text = (raw_text or "").strip()
    if not text:
        return None

    # 1. Direct JSON parse
    try:
        return json.loads(text)
    except Exception:
        pass

    # 2. Fenced ```json ... ``` or ``` ... ``` block
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, flags=re.IGNORECASE)
    if fence_match:
        try:
            return json.loads(fence_match.group(1).strip())
        except Exception:
            pass

    # 3. First balanced {...} or [...] slice
    for opener, closer in (("{", "}"), ("[", "]")):
        start = text.find(opener)
        end = text.rfind(closer)
        if start != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except Exception:
                pass
    return None


async def chat_completion(
    *,
    model_name: str,
    provider: str,
    messages: list[dict[str, str]],
    api_key: str | None = None,
    base_url: str | None = None,
    temperature: float = 0.2,
    max_tokens: int = 4096,
    max_retries: int = 2,
    timeout_sec: float = 90.0,
) -> dict[str, Any]:
    """
    Execute a resilient chat completion with outbound secret redaction and exponential backoff retries.
    Returns: {ok, content, reasoning, latencyMs, usage, model, error}
    """
    resolved_base = normalize_base_url(provider, base_url)
    effective_key = resolve_effective_api_key(provider, api_key)
    if not effective_key:
        return {
            "ok": False,
            "content": "",
            "reasoning": "",
            "latencyMs": 0,
            "usage": {},
            "model": model_name,
            "error": f"模型 {model_name} 未配置有效 API Key",
        }

    # Redact any accidental secrets before sending outbound messages
    sanitized_messages = [
        {"role": m["role"], "content": redact_secrets(m.get("content", ""))}
        for m in messages
    ]

    is_official_anthropic = provider == "claude" and "anthropic.com" in resolved_base
    last_error = "unknown error"

    for attempt in range(max_retries + 1):
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=timeout_sec) as client:
                if is_official_anthropic:
                    system_parts = [m["content"] for m in sanitized_messages if m["role"] == "system"]
                    user_msgs = [m for m in sanitized_messages if m["role"] != "system"]
                    body: dict[str, Any] = {
                        "model": model_name,
                        "max_tokens": max_tokens,
                        "temperature": temperature,
                        "messages": user_msgs,
                    }
                    if system_parts:
                        body["system"] = "\n\n".join(system_parts)
                    resp = await client.post(
                        f"{resolved_base}/messages",
                        headers={
                            "x-api-key": effective_key,
                            "anthropic-version": "2023-06-01",
                            "content-type": "application/json",
                        },
                        json=body,
                    )
                else:
                    resp = await client.post(
                        f"{resolved_base}/chat/completions",
                        headers={
                            "Authorization": f"Bearer {effective_key}",
                            "Content-Type": "application/json",
                        },
                        json={
                            "model": model_name,
                            "temperature": temperature,
                            "max_tokens": max_tokens,
                            "messages": sanitized_messages,
                        },
                    )

            elapsed_ms = int((time.perf_counter() - t0) * 1000)
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < max_retries:
                await asyncio.sleep(0.8 * (2**attempt))
                continue
            if resp.status_code >= 400:
                last_error = f"HTTP {resp.status_code}: {redact_secrets(resp.text[:300])}"
                break

            data = resp.json()
            content = ""
            reasoning = ""
            usage = data.get("usage") or {}
            if is_official_anthropic:
                blocks = data.get("content") or []
                content = "\n".join(
                    str(b.get("text", "")) for b in blocks if isinstance(b, dict) and b.get("type") == "text"
                )
            else:
                choices = data.get("choices") or []
                if choices and isinstance(choices[0], dict):
                    msg = choices[0].get("message") or {}
                    content = str(msg.get("content") or "")
                    reasoning = str(msg.get("reasoning_content") or "")

            return {
                "ok": True,
                "content": content.strip(),
                "reasoning": reasoning.strip(),
                "latencyMs": elapsed_ms,
                "usage": usage,
                "model": model_name,
                "error": None,
            }
        except Exception as exc:
            last_error = redact_secrets(str(exc))
            if attempt < max_retries:
                await asyncio.sleep(0.8 * (2**attempt))
                continue

    return {
        "ok": False,
        "content": "",
        "reasoning": "",
        "latencyMs": 0,
        "usage": {},
        "model": model_name,
        "error": last_error,
    }
