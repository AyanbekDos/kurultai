"""Конфигурация forge: ключи, forge.json-оверлей, языковые строки, цены.

Порядок поиска ключей: переменные окружения -> ./.env -> .env рядом с council.py.
Оверлей forge.json ищется: $FORGE_CONFIG -> ./forge.json -> <папка forge>/forge.json.
"""
import json
import os
import sys

L_LANGS = ("ru", "en")

PKG_DIR = os.path.dirname(os.path.abspath(__file__))
FORGE_DIR = os.path.dirname(PKG_DIR)          # папка forge/ рядом с council.py
RUNS_DIR = os.path.join(FORGE_DIR, "runs")

_ENV_FILES = (os.path.join(os.getcwd(), ".env"),
              os.path.join(FORGE_DIR, ".env"))


def _read_env_file(path):
    pairs = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                pairs[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return pairs


def load_key(*names):
    """Первый найденный ключ: окружение, потом .env-файлы."""
    for n in names:
        if os.environ.get(n):
            return os.environ[n]
    for path in _ENV_FILES:
        pairs = _read_env_file(path)
        for n in names:
            if pairs.get(n):
                return pairs[n]
    return ""


# ── ключи провайдеров ────────────────────────────────────────────────────────
# "custom" = любой OpenAI-совместимый эндпоинт (свой прокси, vLLM, LiteLLM...).
KEYS = {
    "custom_key": load_key("FORGE_CUSTOM_API_KEY"),
    "custom_url": load_key("FORGE_CUSTOM_BASE_URL"),
    "pplx_key": load_key("PERPLEXITY_API_KEY"),
    "openrouter_key": load_key("OPENROUTER_API_KEY"),
}


# ── дефолты, поверх которых ложится forge.json ──────────────────────────────
DEFAULTS = {
    "lang": "en",                 # в репо-конфиге ставим "ru"
    "custom_name": "custom",      # как подписывать custom-провайдера в отчётах
    "max_workers": 8,
    "http_timeout": 150,
    "retry_empty": 1,
    # Нижняя планка max_tokens по моделям: thinking-модели съедают бюджет на
    # размышления, и ответ обрезается. Планка поднимает лимит любого режима.
    "model_min_tokens": {
        "glm-5.2": 6000,
        "kimi-k2.6": 5000,
    },
    # Модели для быстрой проверки провайдеров командой doctor.
    "doctor_models": {
        "custom": "claude-haiku-4-5",
        "pplx": "sonar",
        "openrouter": "moonshotai/kimi-k2.6",
    },
    # Примерные цены $ за миллион токенов (in, out). Это ОЦЕНКИ для ориентира,
    # правятся в forge.json -> "prices". Неизвестная модель = цена не считается.
    "prices": {
        "grok-4.3": [5.0, 15.0],
        "glm-5.2": [0.6, 2.2],
        "claude-sonnet-4-6": [3.0, 15.0],
        "claude-opus-4-8": [5.0, 25.0],
        "claude-haiku-4-5": [1.0, 5.0],
        "kimi-k2.6": [0.6, 2.5],
        "kimi-k2.7-code": [0.6, 2.5],
        "gpt-5.5": [1.25, 10.0],
        "gpt-5.4": [1.25, 10.0],
        "deepseek-v4-pro": [0.3, 1.2],
        "deepseek-v4-flash": [0.15, 0.6],
        "MiniMax-M3": [0.4, 2.2],
        "sonar": [1.0, 1.0],
    },
    # Оверлеи составов (сливаются с дефолтами из voices.py / providers.py):
    "ladder": {},
    "voices": {},
    "presets": {},
    "fusion_panels": {},
    "voters": [],
}


def _config_path():
    cand = [os.environ.get("FORGE_CONFIG", ""),
            os.path.join(os.getcwd(), "forge.json"),
            os.path.join(FORGE_DIR, "forge.json")]
    for p in cand:
        if p and os.path.isfile(p):
            return p
    return ""


def load_config():
    """DEFAULTS + оверлей forge.json (словари сливаются на один уровень вглубь)."""
    cfg = {k: (dict(v) if isinstance(v, dict) else (list(v) if isinstance(v, list) else v))
           for k, v in DEFAULTS.items()}
    path = _config_path()
    if path:
        try:
            with open(path, encoding="utf-8") as f:
                overlay = json.load(f)
        except (OSError, ValueError) as e:
            raise SystemExit(f"forge.json сломан ({path}): {e}")
        for k, v in overlay.items():
            if k not in DEFAULTS:
                print(f"forge.json: неизвестный ключ '{k}' - пропущен "
                      f"(знаю: {', '.join(sorted(DEFAULTS))})", file=sys.stderr)
                continue
            if v is None:
                continue  # null в оверлее = оставить дефолт, не ломать типы
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
    if cfg["lang"] not in L_LANGS:
        raise SystemExit(f"forge.json: lang='{cfg['lang']}' не поддержан, "
                         f"доступно: {', '.join(L_LANGS)}")
    cfg["config_path"] = path
    return cfg


CFG = load_config()


# ── языковые строки CLI и транскриптов ──────────────────────────────────────
L = {
    "ru": {
        "no_keys": "Нет ни одного ключа провайдера (FORGE_CUSTOM_API_KEY, "
                   "PERPLEXITY_API_KEY, OPENROUTER_API_KEY) - звонить моделям нечем.",
        "round_start": "раунд {n}: {k} голосов параллельно: {names}",
        "panel_start": "панель: {k} моделей параллельно: {names}",
        "done_line": "ГОТОВО -> судью заполняет Claude Code",
        "silent": "(все провайдеры молчат)",
        "grounding": "веб-грунт (Sonar)...",
        "resume_hint": "Дожать молчунов: python3 {entry} resume {path}",
        "stats_title": "## Статистика прогона",
        "stats_head": "| голос | модель | провайдер | время | токены in/out | ~цена |",
        "totals": "итого",
        "no_file": "Нет файла: {path}",
        "unknown_preset": "Неизвестный пресет '{p}'. Доступно: {opts}",
        "resumed_note": "(дожато при resume)",
        "web_ground_yes": "да",
        "web_ground_no": "нет",
        "question_label": "Вопрос",
        "topic_label": "Тема",
        "target_label": "Цель атаки",
        "options_label": "Варианты",
        "round_label": "Раунд",
        "attacks_label": "Атаки",
        "duel_label": "Дуэль",
        "estimates_label": "Оценки",
        "confidence_block": "### Уверенность голосов (из финального раунда)",
        "tally_block": "### Итоговая таблица турнира (подсчёт кодом, по голосам панели)",
        "delphi_block": "### Сводка оценок по раундам",
        "killshots_block": "### Все kill-shots по убыванию тяжести",
        "median": "медиана",
        "spread": "разброс",
        "wins": "побед",
        "voice": "голос",
        "model": "модель",
        "value": "оценка",
        "conf": "уверенность",
        "option": "вариант",
        "severity": "тяжесть",
        "author": "автор",
    },
    "en": {
        "no_keys": "No provider keys found (FORGE_CUSTOM_API_KEY, PERPLEXITY_API_KEY, "
                   "OPENROUTER_API_KEY) - nothing to call models with.",
        "round_start": "round {n}: {k} voices in parallel: {names}",
        "panel_start": "panel: {k} models in parallel: {names}",
        "done_line": "DONE -> judge section is filled by Claude Code",
        "silent": "(all providers silent)",
        "grounding": "web grounding (Sonar)...",
        "resume_hint": "Re-ask silent models: python3 {entry} resume {path}",
        "stats_title": "## Run stats",
        "stats_head": "| voice | model | provider | time | tokens in/out | ~cost |",
        "totals": "total",
        "no_file": "File not found: {path}",
        "unknown_preset": "Unknown preset '{p}'. Available: {opts}",
        "resumed_note": "(recovered via resume)",
        "web_ground_yes": "yes",
        "web_ground_no": "no",
        "question_label": "Question",
        "topic_label": "Topic",
        "target_label": "Attack target",
        "options_label": "Options",
        "round_label": "Round",
        "attacks_label": "Attacks",
        "duel_label": "Duel",
        "estimates_label": "Estimates",
        "confidence_block": "### Voice confidence (from the final round)",
        "tally_block": "### Tournament standings (tallied by code from panel votes)",
        "delphi_block": "### Estimate summary per round",
        "killshots_block": "### All kill-shots by severity",
        "median": "median",
        "spread": "spread",
        "wins": "wins",
        "voice": "voice",
        "model": "model",
        "value": "estimate",
        "conf": "confidence",
        "option": "option",
        "severity": "severity",
        "author": "author",
    },
}


def tr(lang, key, **kw):
    s = L.get(lang, L["en"]).get(key, L["en"].get(key, key))
    return s.format(**kw) if kw else s
