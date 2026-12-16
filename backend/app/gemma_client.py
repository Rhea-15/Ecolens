import asyncio
import base64

import httpx
from google import genai
from google.genai import types

from .config import Settings, get_settings


class ModelProviderError(Exception):
    """Raised when the model provider cannot return a usable answer."""


async def check_provider() -> tuple[bool, str]:
    """Used by /api/health. Returns (ready, human-readable detail)."""
    settings = get_settings()

    if settings.gemma_provider == "ollama":
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                r = await client.get(f"{settings.ollama_base_url}/api/tags")
                r.raise_for_status()
                names = [m.get("name", "") for m in r.json().get("models", [])]
        except httpx.HTTPError:
            return False, f"Cannot reach Ollama at {settings.ollama_base_url}. Is Ollama running?"

        model = settings.ollama_model
        installed = model in names or (":" not in model and f"{model}:latest" in names)
        if installed:
            return True, f"Ollama model {model} is ready"
        return False, f"Model '{model}' is not installed. Run: ollama pull {model}"

    if settings.gemma_provider == "gemini_api":
        if settings.gemma_api_key:
            return True, f"Gemini API model {settings.gemma_api_model} configured"
        return False, "GEMMA_API_KEY is not set"

    return False, f"Unknown GEMMA_PROVIDER: {settings.gemma_provider}"


async def _call_ollama(settings: Settings, full_prompt: str, image_bytes: bytes) -> tuple[str, str]:
    b64 = base64.b64encode(image_bytes).decode("ascii")
    payload = {
        "model": settings.ollama_model,
        "stream": False,
        "format": "json",
        "messages": [
            {"role": "user", "content": full_prompt, "images": [b64]},
        ],
        "options": {"temperature": 0.1},
    }
    try:
        async with httpx.AsyncClient(timeout=180) as client:
            r = await client.post(f"{settings.ollama_base_url}/api/chat", json=payload)
    except httpx.HTTPError as exc:
        raise ModelProviderError(
            f"Cannot reach Ollama at {settings.ollama_base_url} ({exc.__class__.__name__}). Is Ollama running?"
        )

    if r.status_code == 404:
        raise ModelProviderError(
            f"Model '{settings.ollama_model}' not found in Ollama. "
            f"Run: ollama pull {settings.ollama_model}, or fix OLLAMA_MODEL in .env to match `ollama list`."
        )
    if r.status_code >= 400:
        raise ModelProviderError(f"Ollama returned HTTP {r.status_code}: {r.text[:300]}")

    try:
        return r.json()["message"]["content"], settings.ollama_model
    except (KeyError, ValueError) as exc:
        raise ModelProviderError(f"Unexpected Ollama response: {exc}")


async def _call_gemini_api(
    settings: Settings, full_prompt: str, image_bytes: bytes, mime: str
) -> tuple[str, str]:
    if not settings.gemma_api_key:
        raise ModelProviderError("GEMMA_API_KEY is not set in backend/.env")

    client = genai.Client(api_key=settings.gemma_api_key)
    candidates = [settings.gemma_api_model]
    for fallback in ("gemma-4-31b-it", "gemini-2.5-flash"):
        if fallback not in candidates:
            candidates.append(fallback)

    last_exc: Exception | None = None
    for model_name in candidates:
        for attempt in range(2):
            try:
                response = await client.aio.models.generate_content(
                    model=model_name,
                    contents=[
                        types.Part.from_bytes(data=image_bytes, mime_type=mime),
                        full_prompt,
                    ],
                    config=types.GenerateContentConfig(temperature=0.1),
                )
                text = response.text or ""
                if not text.strip():
                    raise ModelProviderError("Gemini API returned an empty response")
                return text, model_name
            except Exception as exc:
                last_exc = exc
                msg = str(exc)
                transient = any(code in msg for code in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED"))
                if transient and attempt == 0:
                    await asyncio.sleep(1.5)
                    continue
                if transient:
                    break
                raise ModelProviderError(f"Gemini API error: {exc}")

    raise ModelProviderError(f"Gemini API error: {last_exc}")


async def run_gemma_vision(system: str, user: str, image_bytes: bytes, mime: str) -> tuple[str, str]:
    """Returns (raw_text, model_name). Raises ModelProviderError on any failure."""
    settings = get_settings()

    # Gemma models on the Gemini API may not accept a separate system instruction,
    # so the system prompt is prepended to the user turn for both providers.
    full_prompt = f"{system}\n\n{user}"

    if settings.gemma_provider == "ollama":
        return await _call_ollama(settings, full_prompt, image_bytes)

    if settings.gemma_provider == "gemini_api":
        try:
            return await _call_gemini_api(settings, full_prompt, image_bytes, mime)
        except ModelProviderError as api_err:
            if any(code in str(api_err) for code in ("503", "UNAVAILABLE", "429")):
                try:
                    return await _call_ollama(settings, full_prompt, image_bytes)
                except ModelProviderError:
                    pass
            raise api_err

    raise ModelProviderError(f"Unknown GEMMA_PROVIDER: {settings.gemma_provider}")