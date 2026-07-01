"""Провайдеры: сырые HTTP-вызовы + лесенка custom -> Perplexity -> OpenRouter.

Чистый stdlib. Каждая модель ходит по своей лесенке; молчит модель - ретрай,
падает провайдер - следующий провайдер. Одна немая модель не роняет прогон.
Все вызовы потокобезопасны (без общего изменяемого состояния).
"""
import json
import sys
import time
import urllib.error
import urllib.request

from .config import CFG, KEYS

OPENROUTER_URL = "https://openrouter.ai/api/v1"
PPLX_AGENT_URL = "https://api.perplexity.ai/v1/agent"
PPLX_CHAT_URL = "https://api.perplexity.ai/chat/completions"

# Коды HTTP, при которых стоит ретрайнуть ТОГО ЖЕ провайдера (перегруз/лимит),
# а не сразу уходить на следующий.
_RETRYABLE = {429, 500, 502, 503, 504}


class ProviderHTTPError(RuntimeError):
    def __init__(self, code, body):
        super().__init__(f"HTTP {code}: {body[:200]}")
        self.code = code


class ProviderAPIError(RuntimeError):
    """HTTP 200, но в теле - ошибка API (модерация, лимит, обрыв генерации)."""


def _as_text(content):
    """Content бывает строкой или списком частей - приводим к строке."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(str(c.get("text", "")) if isinstance(c, dict) else str(c)
                         for c in content)
    return "" if content is None else str(content)


def _http_json(url, payload, headers, timeout=None):
    timeout = timeout or CFG["http_timeout"]
    data = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode("utf-8", "replace")
        except Exception:
            body = ""
        raise ProviderHTTPError(e.code, body) from None


def _usage_from(data):
    u = data.get("usage") or {}
    tin = u.get("prompt_tokens", u.get("input_tokens", 0)) or 0
    tout = u.get("completion_tokens", u.get("output_tokens", 0)) or 0
    return {"in": int(tin), "out": int(tout)} if (tin or tout) else None


def _call_openai(base_url, key, model_id, prompt, temp, max_tokens):
    """OpenAI-совместимый /chat/completions - для custom-эндпоинта и OpenRouter."""
    payload = {"model": model_id,
               "messages": [{"role": "user", "content": prompt}],
               "temperature": temp}
    if max_tokens:
        payload["max_tokens"] = max_tokens
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    data = _http_json(base_url.rstrip("/") + "/chat/completions", payload, headers)
    if isinstance(data, dict) and data.get("error"):
        err = data["error"]
        msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
        raise ProviderAPIError(str(msg)[:120])
    txt = _as_text((data.get("choices") or [{}])[0].get("message", {}).get("content"))
    return txt, _usage_from(data)


def _call_pplx_agent(model_id, prompt, temp, max_tokens):
    """Perplexity Agent API - другой формат (input-строка, output[].content[].text)."""
    payload = {"model": model_id, "input": prompt, "instructions": "",
               "max_output_tokens": max(max_tokens or 3000, 1500), "temperature": temp}
    headers = {"Authorization": f"Bearer {KEYS['pplx_key']}",
               "Content-Type": "application/json"}
    data = _http_json(PPLX_AGENT_URL, payload, headers)
    parts = [_as_text(c.get("text", "")) for item in data.get("output", [])
             for c in item.get("content", []) if c.get("type") == "output_text"]
    return "\n".join(p for p in parts if p), _usage_from(data)


# ── лесенка провайдеров на каждую модель ────────────────────────────────────
# Запись - список (провайдер, id-модели-у-провайдера) по порядку попыток.
# forge.json -> "ladder" добавляет/переопределяет модели.
LADDER = {
    "grok-4.3":          [["custom", "grok-4.3"], ["pplx", "xai/grok-4.3"], ["openrouter", "x-ai/grok-4.3"]],
    "glm-5.2":           [["custom", "glm-5.2"], ["openrouter", "z-ai/glm-5.2"]],
    "claude-sonnet-4-6": [["custom", "claude-sonnet-4-6"], ["pplx", "anthropic/claude-sonnet-4-6"], ["openrouter", "anthropic/claude-sonnet-4.6"]],
    "claude-opus-4-8":   [["custom", "claude-opus-4-8"], ["openrouter", "anthropic/claude-opus-4.8"]],
    "claude-haiku-4-5":  [["custom", "claude-haiku-4-5"], ["pplx", "anthropic/claude-haiku-4-5"], ["openrouter", "anthropic/claude-haiku-4.5"]],
    "kimi-k2.6":         [["custom", "kimi-k2.6"], ["openrouter", "moonshotai/kimi-k2.6"]],
    "kimi-k2.7-code":    [["custom", "kimi-k2.7-code"], ["openrouter", "moonshotai/kimi-k2.7-code"]],
    "gpt-5.5":           [["custom", "gpt-5.5"], ["pplx", "openai/gpt-5.5"], ["openrouter", "openai/gpt-5.5"]],
    "gpt-5.4":           [["custom", "gpt-5.4"], ["pplx", "openai/gpt-5.4"], ["openrouter", "openai/gpt-5.4"]],
    # только custom (фоллбека нет - при выключенном custom просто выпадают):
    "deepseek-v4-pro":   [["custom", "deepseek-v4-pro"]],
    "deepseek-v4-flash": [["custom", "deepseek-v4-flash"]],
    "MiniMax-M3":        [["custom", "MiniMax-M3"]],
}
LADDER.update(CFG.get("ladder") or {})


_KNOWN_PROVIDERS = ("custom", "pplx", "openrouter")


def any_provider_available():
    return any(provider_available(p) for p in _KNOWN_PROVIDERS)


def provider_available(provider):
    if provider == "custom":
        return bool(KEYS["custom_key"] and KEYS["custom_url"])
    if provider == "pplx":
        return bool(KEYS["pplx_key"])
    if provider == "openrouter":
        return bool(KEYS["openrouter_key"])
    return False


def provider_label(provider):
    return CFG["custom_name"] if provider == "custom" else provider


def _dispatch(provider, model_id, prompt, temp, max_tokens):
    if provider == "custom":
        return _call_openai(KEYS["custom_url"], KEYS["custom_key"], model_id, prompt, temp, max_tokens)
    if provider == "openrouter":
        return _call_openai(OPENROUTER_URL, KEYS["openrouter_key"], model_id, prompt, temp, max_tokens)
    if provider == "pplx":
        return _call_pplx_agent(model_id, prompt, temp, max_tokens)
    raise ValueError(f"unknown provider {provider}")


def ask_model(model, prompt, temp=0.6, max_tokens=3000, retry_empty=None):
    """Лесенка провайдеров + ретраи. Возвращает запись-словарь:
    {text, provider, usage, elapsed, attempts:[{provider, ok, note, elapsed}]}
    text=None, provider=None - если все молчат.
    """
    retry_empty = CFG["retry_empty"] if retry_empty is None else retry_empty
    floor = (CFG.get("model_min_tokens") or {}).get(model)
    if floor and max_tokens:
        max_tokens = max(max_tokens, floor)
    attempts = []
    t_start = time.monotonic()
    for entry in LADDER.get(model, []):
        try:
            provider, mid = entry
        except (TypeError, ValueError):
            attempts.append({"provider": None, "ok": False,
                             "note": f"bad ladder entry: {entry!r}"[:80], "elapsed": 0})
            continue
        if provider not in _KNOWN_PROVIDERS:
            attempts.append({"provider": provider, "ok": False,
                             "note": "unknown provider (forge.json ladder?)", "elapsed": 0})
            continue
        if not provider_available(provider):
            continue
        tries = retry_empty + 1
        attempt = 0
        while attempt < tries:
            attempt += 1
            t0 = time.monotonic()
            try:
                txt, usage = _dispatch(provider, mid, prompt, temp, max_tokens)
            except ProviderHTTPError as e:
                attempts.append({"provider": provider, "ok": False,
                                 "note": f"http {e.code}", "elapsed": round(time.monotonic() - t0, 1)})
                if e.code in _RETRYABLE and attempt < tries:
                    time.sleep(1.5 * attempt)
                    continue
                break  # невосстановимая ошибка - к следующему провайдеру
            except Exception as e:
                note = type(e).__name__ + (f": {str(e)[:60]}" if str(e) else "")
                attempts.append({"provider": provider, "ok": False,
                                 "note": note, "elapsed": round(time.monotonic() - t0, 1)})
                break  # сеть/таймаут/формат/ошибка API - к следующему провайдеру
            if txt and txt.strip():
                return {"text": txt.strip(), "provider": provider, "usage": usage,
                        "elapsed": round(time.monotonic() - t_start, 1), "attempts": attempts}
            attempts.append({"provider": provider, "ok": False, "note": "empty",
                             "elapsed": round(time.monotonic() - t0, 1)})
            time.sleep(0.8 * attempt)  # пустой ответ - ретрай того же провайдера
    return {"text": None, "provider": None, "usage": None,
            "elapsed": round(time.monotonic() - t_start, 1), "attempts": attempts}


def sonar(prompt, timeout=45):
    """Веб-поиск Perplexity Sonar. Мягкий деградейт: нет ключа или упал -
    ПУСТАЯ строка (ошибку никогда не выдаём за результат поиска)."""
    if not KEYS["pplx_key"]:
        return ""
    try:
        data = _http_json(
            PPLX_CHAT_URL,
            {"model": "sonar", "messages": [{"role": "user", "content": prompt}]},
            {"Authorization": f"Bearer {KEYS['pplx_key']}", "Content-Type": "application/json"},
            timeout=timeout)
        return _as_text(data["choices"][0]["message"]["content"])
    except Exception as e:
        print(f"  ! web grounding failed, continuing without it: "
              f"{type(e).__name__}: {str(e)[:80]}", file=sys.stderr)
        return ""


def doctor():
    """Быстрая проверка: какой провайдер жив. Возвращает [(имя, статус, секунды)]."""
    rows = []
    for provider in ("custom", "pplx", "openrouter"):
        name = provider_label(provider)
        if not provider_available(provider):
            rows.append((name, "no key", 0.0))
            continue
        mid = CFG["doctor_models"].get(provider)
        t0 = time.monotonic()
        try:
            if provider == "pplx":
                data = _http_json(
                    PPLX_CHAT_URL,
                    {"model": mid, "messages": [{"role": "user", "content": "Reply with exactly: OK"}],
                     "max_tokens": 16},
                    {"Authorization": f"Bearer {KEYS['pplx_key']}", "Content-Type": "application/json"},
                    timeout=30)
                ok = bool(data.get("choices"))
            else:
                txt, _ = _dispatch(provider, mid, "Reply with exactly: OK", 0.0, 16)
                ok = bool(txt and txt.strip())
            rows.append((name, "OK" if ok else "empty", round(time.monotonic() - t0, 1)))
        except Exception as e:
            note = f"http {e.code}" if isinstance(e, ProviderHTTPError) else type(e).__name__
            rows.append((name, f"FAIL ({note})", round(time.monotonic() - t0, 1)))
    return rows
