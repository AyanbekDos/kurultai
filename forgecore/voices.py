"""Голоса (персона + модель), составы, промпты режимов и шаблоны судьи.

Судья - всегда Claude Code в чате (бесплатно, по подписке). Скрипт судью НЕ
зовёт: транскрипт заканчивается шаблоном, который Claude Code заполняет сам.
Все строки в двух языках: ru / en (выбор - forge.json "lang" или флаг --lang).
"""
from .config import CFG

# ── голоса: (модель, роль, персона, температура) ────────────────────────────
# Модели выбраны с полной лесенкой, чтобы состав переживал выключенный custom.
VOICES = {
    "novator": {
        "model": "grok-4.3", "temp": 0.95,
        "role": {"ru": "Дерзкий новатор", "en": "Bold innovator"},
        "story": {"ru": "Ты бунтарь, ненавидишь банальщину, мыслишь вбок. Дай смелые неожиданные ходы.",
                  "en": "You are a rebel who hates the obvious and thinks sideways. Give bold, unexpected moves."},
    },
    "critic": {
        "model": "gpt-5.4", "temp": 0.6,
        "role": {"ru": "Безжалостный критик", "en": "Ruthless critic"},
        "story": {"ru": "Ты скептик-стратег. Режешь воду, рушишь слабое, ищешь дыры и самообман, не льстишь.",
                  "en": "You are a sceptic-strategist. Cut the fluff, break weak points, hunt for holes and self-deception, never flatter."},
    },
    "strateg": {
        "model": "kimi-k2.6", "temp": 0.6,
        "role": {"ru": "Стратег-аналитик", "en": "Strategist-analyst"},
        "story": {"ru": "Ты холодный ум, раскладываешь хаос по полкам: что важно, что вторично, где дыра в системе.",
                  "en": "You are a cold mind sorting chaos into shelves: what matters, what is secondary, where the system leaks."},
    },
    "humanist": {
        "model": "claude-sonnet-4-6", "temp": 0.7,
        "role": {"ru": "Адвокат человека", "en": "Human advocate"},
        "story": {"ru": "Ты вдумчивый, видишь слои и чувства живого человека; что реально с ним произойдёт.",
                  "en": "You are thoughtful, you see the layers and feelings of a real person; what will actually happen to them."},
    },
    "obraz": {
        "model": "glm-5.2", "temp": 0.85,
        "role": {"ru": "Образный переосмыслитель", "en": "Metaphor re-thinker"},
        "story": {"ru": "Ты художник идей, находишь сильную метафору и переосмысляешь структуру целиком.",
                  "en": "You are an artist of ideas: find one strong metaphor and rethink the whole structure through it."},
    },
    "gen": {
        "model": "gpt-5.5", "temp": 0.8,
        "role": {"ru": "Генератор", "en": "Generator"},
        "story": {"ru": "Ты широкий генералист, даёшь объём и разнообразие рабочих вариантов.",
                  "en": "You are a broad generalist producing volume and variety of workable options."},
    },
    "fast": {
        "model": "claude-haiku-4-5", "temp": 0.8,
        "role": {"ru": "Быстрый идеатор", "en": "Fast ideator"},
        "story": {"ru": "Ты быстрый и лаконичный, даёшь свежие варианты под другим углом.",
                  "en": "You are fast and terse, offering fresh options from a different angle."},
    },
    # ── линзы красной команды ──
    "logician": {
        "model": "gpt-5.4", "temp": 0.5,
        "role": {"ru": "Логик", "en": "Logician"},
        "story": {"ru": "Ты ищешь логические дыры, скрытые допущения и подмену понятий. Бьёшь по фундаменту рассуждения.",
                  "en": "You hunt logical holes, hidden assumptions and concept substitution. You strike at the foundation of the reasoning."},
    },
    "rival": {
        "model": "grok-4.3", "temp": 0.8,
        "role": {"ru": "Конкурент", "en": "Rival"},
        "story": {"ru": "Ты злой конкурент с деньгами. Объясни, почему рынок это не купит и как ты это убьёшь быстрее и дешевле.",
                  "en": "You are a hostile competitor with money. Explain why the market won't buy this and how you'd kill it faster and cheaper."},
    },
    "operator": {
        "model": "kimi-k2.6", "temp": 0.6,
        "role": {"ru": "Операционщик", "en": "Operator"},
        "story": {"ru": "Ты видел сто проваленных запусков. Ищи, где это сломается в исполнении: люди, деньги, сроки, зависимости.",
                  "en": "You have seen a hundred failed launches. Find where execution breaks: people, money, timing, dependencies."},
    },
    "user_advocate": {
        "model": "claude-sonnet-4-6", "temp": 0.7,
        "role": {"ru": "Адвокат пользователя", "en": "User advocate"},
        "story": {"ru": "Ты защищаешь живого пользователя. Где ему будет больно, скучно, стыдно или страшно - и почему он уйдёт.",
                  "en": "You defend the real user. Where will it hurt, bore, embarrass or scare them - and why they will leave."},
    },
    "chaos": {
        "model": "glm-5.2", "temp": 0.95,
        "role": {"ru": "Хаос", "en": "Chaos"},
        "story": {"ru": "Ты ищешь самый странный и неожиданный способ провала - чёрный лебедь, о котором никто не подумал.",
                  "en": "You look for the weirdest, least expected failure mode - the black swan nobody considered."},
    },
}
for k, v in (CFG.get("voices") or {}).items():
    VOICES[k] = v

# ── составы ─────────────────────────────────────────────────────────────────
PRESETS = {
    "debate":     {"voices": ["novator", "critic", "humanist", "strateg", "obraz"], "rounds": 2},
    "brainstorm": {"voices": ["novator", "obraz", "humanist", "gen", "fast"], "rounds": 1},
    "decision":   {"voices": ["humanist", "critic", "strateg"], "rounds": 2},
    "redteam":    {"voices": ["logician", "rival", "operator", "user_advocate", "chaos"], "rounds": 1},
    "delphi":     {"voices": ["critic", "strateg", "gen", "humanist", "fast"], "rounds": 2},
}
PRESETS.update(CFG.get("presets") or {})

FUSION_PANELS = {
    "quality": ["claude-sonnet-4-6", "grok-4.3", "glm-5.2"],  # 3 разные семьи
    "budget": ["grok-4.3", "glm-5.2"],
}
FUSION_PANELS.update(CFG.get("fusion_panels") or {})

# Голосующие в турнире: дёшево + 3 разные семьи моделей.
TOURNAMENT_VOTERS = CFG.get("voters") or ["claude-haiku-4-5", "grok-4.3", "glm-5.2"]


# ── промпты режимов ─────────────────────────────────────────────────────────
P = {
    "ru": {
        "lang_line": "Отвечай по-русски.",
        "fusion_ask": ("{question}{ground}\n\n---\n\nРазбери ЖЁСТКО, конкретно, без реверансов. "
                       "В конце отдельной строкой: «ЧТО ЗДЕСЬ УПУСТЯТ ВСЕ:» - одна вещь, "
                       "которую не заметит никто."),
        "ground_block": "\n\n[ВЕБ-ГРУНТ (Perplexity Sonar) - устоявшиеся рамки по теме]:\n{g}\n",
        "ground_ask": ("Назови устоявшиеся рамки, теории и релевантные факты по теме ниже "
                       "(коротко: имя рамки + суть в строку, с источниками если есть). Тема:\n{topic}"),
        "debate_r1": "{story}\n\nТема совета: {topic}\n\nДай позицию в своей роли ({role}). Конкретно, без воды.",
        "debate_rn": ("{story}\n\nТема: {topic}\n\nРАУНД {rnd}. Позиции коллег из прошлого раунда "
                      "(кто автор - не важно):\n\n{others}\n\nЗащити сильное, разнеси слабое, честно "
                      "поменяй мнение если кто прав. Двигай к лучшему ответу."),
        "debate_final_conf": ("\n\nВ САМОМ КОНЦЕ отдельной строкой оцени уверенность в своей итоговой "
                              "позиции: CONFIDENCE: N/10 (N от 1 до 10)."),
        "other_take": "Мнение №{i}:\n{t}",
        "redteam": ("{story}\n\nЦель атаки:\n{target}\n\nАтакуй в своей роли ({role}). Формат СТРОГО:\n"
                    "KILL-SHOT [x]: <удар> - три штуки, x = тяжесть от 1 (царапина) до 5 (смертельно).\n"
                    "HARDEST QUESTION: <один вопрос, на который автору будет больнее всего отвечать>.\n"
                    "MINIMAL FIX: <самая маленькая правка, которая снимает твой худший удар>."),
        "duel": ("Цель/критерии выбора:\n{goal}\n\nСравни два варианта.\n\nВариант A:\n{a}\n\n"
                 "Вариант B:\n{b}\n\nКоротко: сильное и слабое каждого относительно цели, потом вердикт "
                 "ПОСЛЕДНЕЙ строкой СТРОГО в формате: WINNER: A или WINNER: B."),
        "delphi_r1": ("{story}\n\nВопрос-оценка:\n{question}\n\nДай численную оценку и обоснование. "
                      "Формат: сначала строка ESTIMATE: <число> <единица>, затем 3 ключевых довода."),
        "delphi_rn": ("{story}\n\nВопрос-оценка:\n{question}\n\nРАУНД {rnd}. Анонимные оценки панели из "
                      "прошлого раунда:\n{distribution}\n\nПересмотри свою оценку с учётом чужих доводов "
                      "(менять не обязательно). Формат: строка ESTIMATE: <число> <единица> + что тебя "
                      "убедило или почему остался при своём."),
        "delphi_dist_item": "- оценка: {v} | довод: {r}",
    },
    "en": {
        "lang_line": "Answer in English.",
        "fusion_ask": ("{question}{ground}\n\n---\n\nAnalyse this HARD, concretely, no pleasantries. "
                       "Finish with a separate line: \"WHAT EVERYONE WILL MISS:\" - the one thing "
                       "nobody else will notice."),
        "ground_block": "\n\n[WEB GROUNDING (Perplexity Sonar) - established frameworks on the topic]:\n{g}\n",
        "ground_ask": ("List established frameworks, theories and relevant facts for the topic below "
                       "(short: framework name + one-line gist, with sources if any). Topic:\n{topic}"),
        "debate_r1": "{story}\n\nCouncil topic: {topic}\n\nState your position in your role ({role}). Concrete, no filler.",
        "debate_rn": ("{story}\n\nTopic: {topic}\n\nROUND {rnd}. Colleagues' positions from the previous "
                      "round (authorship hidden):\n\n{others}\n\nDefend what is strong, demolish what is weak, "
                      "honestly change your mind if someone is right. Push towards the best answer."),
        "debate_final_conf": ("\n\nAT THE VERY END, on a separate line, rate the confidence in your final "
                              "position: CONFIDENCE: N/10 (N from 1 to 10)."),
        "other_take": "Take #{i}:\n{t}",
        "redteam": ("{story}\n\nAttack target:\n{target}\n\nAttack in your role ({role}). STRICT format:\n"
                    "KILL-SHOT [x]: <strike> - three of them, x = severity from 1 (scratch) to 5 (lethal).\n"
                    "HARDEST QUESTION: <the one question most painful for the author to answer>.\n"
                    "MINIMAL FIX: <the smallest change that defuses your worst strike>."),
        "duel": ("Goal / selection criteria:\n{goal}\n\nCompare two options.\n\nOption A:\n{a}\n\n"
                 "Option B:\n{b}\n\nBriefly: strengths and weaknesses of each against the goal, then the "
                 "verdict as the LAST line, STRICTLY: WINNER: A or WINNER: B."),
        "delphi_r1": ("{story}\n\nEstimation question:\n{question}\n\nGive a numeric estimate with "
                      "reasoning. Format: first a line ESTIMATE: <number> <unit>, then 3 key arguments."),
        "delphi_rn": ("{story}\n\nEstimation question:\n{question}\n\nROUND {rnd}. Anonymous panel "
                      "estimates from the previous round:\n{distribution}\n\nRevise your estimate given "
                      "others' arguments (changing is optional). Format: line ESTIMATE: <number> <unit> + "
                      "what convinced you or why you stand firm."),
        "delphi_dist_item": "- estimate: {v} | argument: {r}",
    },
}


def prompt(lang, key, **kw):
    base = P.get(lang, P["en"])
    s = base.get(key, P["en"][key])
    out = s.format(**kw) if kw else s
    if key != "delphi_dist_item" and key != "other_take" and key != "ground_block":
        out += "\n\n" + base["lang_line"]
    return out


# ── шаблоны судьи (заполняет Claude Code в чате) ────────────────────────────
_JUDGE_BASE = {
    "ru": """## Analysis (заполняет ПРЕДСЕДАТЕЛЬ - Claude Code, в чате, без API)

Прочти ответы выше и выдай СТРОГО эти секции:

**Consensus** - в чём согласны (маркеры).
**Contradictions** - где расходятся: позиции моделей бок о бок по каждой теме.
**Partial coverage** - что подняли только НЕКОТОРЫЕ (с указанием кто).
**Unique insights** - инсайт одной модели (с указанием кто).
**Blind spots** - ГЛАВНОЕ: чего не увидел НИКТО. Твой собственный слой поверх панели.
{extra}
Затем - синтез: жёсткий крайний консенсус по вопросу, без реверансов.
""",
    "en": """## Analysis (filled by the CHAIR - Claude Code, in chat, no API calls)

Read the answers above and produce STRICTLY these sections:

**Consensus** - what they agree on (bullets).
**Contradictions** - where they diverge: model positions side by side per theme.
**Partial coverage** - what only SOME raised (name who).
**Unique insights** - one model's insight (name who).
**Blind spots** - THE MAIN PART: what NOBODY saw. Your own layer on top of the panel.
{extra}
Then the synthesis: a hard final consensus on the question, no pleasantries.
""",
}

_JUDGE_EXTRA = {
    "fusion": {"ru": "", "en": ""},
    "debate": {
        "ru": "**Confidence check** - согласуется ли уверенность голосов (таблица выше) с силой их аргументов.\n",
        "en": "**Confidence check** - does the voices' confidence (table above) match the strength of their arguments.\n",
    },
    "redteam": {
        "ru": ("**Triage** - какие kill-shots реально смертельны, какие - шум.\n"
               "**Survives?** - вердикт: жива ли цель после атаки и при каких минимальных правках.\n"),
        "en": ("**Triage** - which kill-shots are truly lethal, which are noise.\n"
               "**Survives?** - verdict: does the target survive the attack, and with which minimal fixes.\n"),
    },
    "tournament": {
        "ru": ("**Bracket sanity** - согласен ли ты с таблицей голосов; где голосующие могли ошибиться.\n"
               "**Final call** - твой победитель (может отличаться от таблицы, тогда объясни).\n"),
        "en": ("**Bracket sanity** - do you agree with the vote tally; where voters may have erred.\n"
               "**Final call** - your winner (may differ from the tally; if so, explain).\n"),
    },
    "delphi": {
        "ru": ("**Outliers** - чьи оценки выбиваются и стоит ли им верить больше толпы.\n"
               "**Final estimate** - твоя итоговая оценка с интервалом.\n"),
        "en": ("**Outliers** - whose estimates diverge and whether they deserve more trust than the crowd.\n"
               "**Final estimate** - your final estimate with an interval.\n"),
    },
}


def judge_template(mode, lang):
    base = _JUDGE_BASE.get(lang, _JUDGE_BASE["en"])
    extra = _JUDGE_EXTRA.get(mode, _JUDGE_EXTRA["fusion"]).get(lang, "")
    return base.format(extra=extra)


def voice(key):
    v = VOICES.get(key)
    if not v:
        raise SystemExit(f"Unknown voice '{key}'. Known: {', '.join(sorted(VOICES))}")
    return v


def voice_text(key, field, lang):
    v = voice(key)
    val = v[field]
    if isinstance(val, dict):
        return val.get(lang) or val.get("en") or next(iter(val.values()))
    return val
