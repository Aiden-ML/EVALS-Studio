import time
from typing import Any
import httpx

from ..config import settings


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
    return raw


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
