"""Режимы совета: fusion, debate, redteam, tournament, delphi.

Каждый режим собирает джобы, гоняет их параллельно через engine.run_jobs,
складывает state и отдаёт engine.finalize. Вычислимые блоки (уверенность,
таблицы турнира, сводка оценок) строятся из ответов функцией recompute -
она же используется при resume.
"""
import os
import re
import statistics
import time
import unicodedata

from .config import tr
from . import engine, providers, voices


def _read_input(src, lang):
    """src - путь к файлу или сам текст. Если аргумент ПОХОЖ на путь
    (заканчивается на .md/.txt или содержит разделитель пути без пробелов),
    но файла нет - падаем с ошибкой, а не жжём платный прогон на опечатке."""
    if os.path.isfile(src):
        with open(src, encoding="utf-8") as f:
            return f.read().strip(), src
    looks_like_path = (src.endswith((".md", ".txt"))
                       or (os.sep in src and " " not in src))
    if looks_like_path:
        raise SystemExit(tr(lang, "no_file", path=src))
    return src.strip(), None


def _preset(name, lang):
    if name not in voices.PRESETS:
        raise SystemExit(tr(lang, "unknown_preset", p=name, opts=", ".join(voices.PRESETS)))
    return voices.PRESETS[name]


def _new_state(kind, tag, lang, title, header_lines):
    return {"version": 2, "kind": kind, "tag": tag, "lang": lang, "title": title,
            "header_lines": header_lines, "sections": [], "answers": {},
            "extra_blocks": [], "judge_template": voices.judge_template(kind, lang)}


def _voice_jobs(voice_keys, prompt_builder, key_prefix, max_tokens):
    jobs = []
    for vk in voice_keys:
        v = voices.voice(vk)
        jobs.append({"key": f"{key_prefix}{vk}", "label": vk, "model": v["model"],
                     "prompt": prompt_builder(vk), "temp": v["temp"],
                     "max_tokens": max_tokens})
    return jobs


# ── fusion: независимая панель + веб-грунт ──────────────────────────────────

def run_fusion(question_src, panel="quality", ground=True, lang="en"):
    if panel not in voices.FUSION_PANELS:
        raise SystemExit(tr(lang, "unknown_preset", p=panel,
                            opts=", ".join(voices.FUSION_PANELS)))
    question, path = _read_input(question_src, lang)
    t0 = time.monotonic()

    grounding = ""
    if ground:
        print(f"-> {tr(lang, 'grounding')}", flush=True)
        grounding = providers.sonar(voices.prompt(lang, "ground_ask", topic=question))
    ground_block = voices.P[lang]["ground_block"].format(g=grounding) if grounding else ""
    ask = voices.prompt(lang, "fusion_ask", question=question, ground=ground_block)

    models = voices.FUSION_PANELS[panel]
    jobs = [{"key": f"p:{m}", "label": m, "model": m, "prompt": ask,
             "temp": 0.6, "max_tokens": 3000} for m in models]
    answers = engine.run_jobs(jobs, lang,
                              announce=tr(lang, "panel_start", k=len(jobs), names=", ".join(models)))

    src_line = f"`{path}`" if path else question[:120]
    web = tr(lang, "web_ground_yes" if grounding else "web_ground_no")
    state = _new_state("fusion", panel, lang, f"Fusion [{panel}]",
                       [f"{tr(lang, 'question_label')}: {src_line} · web: {web}"])
    state["answers"] = answers
    state["sections"] = [{"title": "Panel responses", "items": [j["key"] for j in jobs]}]
    state["wall_time"] = round(time.monotonic() - t0, 1)
    recompute(state)
    return engine.finalize(state)


# ── debate: те же голоса спорят N раундов, видя друг друга анонимно ─────────

def run_debate(topic_src, preset="debate", rounds=None, lang="en", voice_keys=None):
    cfg = _preset(preset, lang)
    rounds = cfg["rounds"] if rounds is None else max(1, rounds)
    vkeys = list(dict.fromkeys(voice_keys or cfg["voices"]))
    topic, _path = _read_input(topic_src, lang)
    t0 = time.monotonic()

    state = _new_state("debate", preset, lang,
                       f"Debate [{preset}] · voices {len(vkeys)} · rounds {rounds}",
                       [f"{tr(lang, 'topic_label')}: {topic[:200]}"])
    prev = []  # непустые тексты прошлого раунда (анонимно)
    try:
        for rnd in range(1, rounds + 1):
            def build(vk, _rnd=rnd, _prev=list(prev)):
                story = voices.voice_text(vk, "story", lang)
                role = voices.voice_text(vk, "role", lang)
                if _rnd == 1 or not _prev:  # первый раунд ИЛИ все молчали - без чужих мнений
                    p = voices.prompt(lang, "debate_r1", story=story, topic=topic, role=role)
                else:
                    rotated = _prev[_rnd % len(_prev):] + _prev[:_rnd % len(_prev)]
                    others = "\n\n".join(voices.P[lang]["other_take"].format(i=i + 1, t=t)
                                         for i, t in enumerate(rotated))
                    p = voices.prompt(lang, "debate_rn", story=story, topic=topic,
                                      rnd=_rnd, others=others)
                if _rnd == rounds:
                    p += voices.P[lang]["debate_final_conf"]
                return p

            jobs = _voice_jobs(vkeys, build, f"r{rnd}:", 2500)
            answers = engine.run_jobs(
                jobs, lang, announce=tr(lang, "round_start", n=rnd, k=len(jobs), names=", ".join(vkeys)))
            state["answers"].update(answers)
            state["sections"].append({"title": f"{tr(lang, 'round_label')} {rnd}",
                                      "items": [j["key"] for j in jobs]})
            prev = [a["text"] for a in (answers[j["key"]] for j in jobs) if a["text"]]
    except KeyboardInterrupt:
        print("\n(прервано - сохраняю готовые раунды)" if lang == "ru"
              else "\n(interrupted - saving completed rounds)")
        if not state["sections"]:
            raise

    state["extras"] = {"final_round": rounds}
    state["wall_time"] = round(time.monotonic() - t0, 1)
    recompute(state)
    return engine.finalize(state)


# ── redteam: все линзы атакуют одну цель ────────────────────────────────────

def run_redteam(target_src, preset="redteam", lang="en", voice_keys=None):
    cfg = _preset(preset, lang)
    vkeys = list(dict.fromkeys(voice_keys or cfg["voices"]))
    target, path = _read_input(target_src, lang)
    t0 = time.monotonic()

    def build(vk):
        return voices.prompt(lang, "redteam", story=voices.voice_text(vk, "story", lang),
                             role=voices.voice_text(vk, "role", lang), target=target)

    jobs = _voice_jobs(vkeys, build, "a:", 2500)
    answers = engine.run_jobs(jobs, lang,
                              announce=tr(lang, "round_start", n=1, k=len(jobs), names=", ".join(vkeys)))

    src_line = f"`{path}`" if path else target[:120]
    state = _new_state("redteam", preset, lang, f"Red team [{preset}]",
                       [f"{tr(lang, 'target_label')}: {src_line}"])
    state["answers"] = answers
    state["sections"] = [{"title": tr(lang, "attacks_label"), "items": [j["key"] for j in jobs]}]
    state["wall_time"] = round(time.monotonic() - t0, 1)
    recompute(state)
    _print_top_shots(state)
    return engine.finalize(state)


def _print_top_shots(state, n=3):
    shots = []
    for a in state["answers"].values():
        if a["text"]:
            for sev, body in parse_killshots(a["text"]):
                shots.append((sev, a["label"], body))
    shots.sort(key=lambda s: -s[0])
    for sev, label, body in shots[:n]:
        body = body if len(body) <= 100 else body[:97] + "..."
        print(engine._c("31", f"  [{sev}/5] {label}: ") + body, flush=True)


# ── tournament: варианты в дуэлях, панель голосует, код считает ─────────────

MAX_OPTIONS = 6


def parse_options(text):
    """Список из строк '- ...', '* ...' или 'N. ...'; остальной текст = цель."""
    options, goal_lines = [], []
    for line in text.splitlines():
        m = re.match(r"\s*(?:[-*]|\d+[.)])\s+(.+)", line)
        if m:
            options.append(m.group(1).strip())
        else:
            goal_lines.append(line)
    return options, "\n".join(goal_lines).strip()


def run_tournament(options_src, lang="en", voters=None):
    text, path = _read_input(options_src, lang)
    options, goal = parse_options(text)
    if len(options) < 2:
        raise SystemExit("Need at least 2 options (markdown list items).")
    if len(options) > MAX_OPTIONS:
        raise SystemExit(f"Max {MAX_OPTIONS} options per tournament; split the list.")
    goal = goal or ("Choose the strongest option." if lang == "en" else "Выбери сильнейший вариант.")
    voters = list(dict.fromkeys(voters or voices.TOURNAMENT_VOTERS))
    t0 = time.monotonic()

    pairs = [(i, j) for i in range(len(options)) for j in range(i + 1, len(options))]
    jobs = []
    for di, (i, j) in enumerate(pairs):
        for vi, model in enumerate(voters):
            # чередуем порядок предъявления, чтобы убить позиционный сдвиг
            a_idx, b_idx = (i, j) if vi % 2 == 0 else (j, i)
            jobs.append({
                "key": f"d{di}:{model}", "label": f"duel{di + 1}:{model}", "model": model,
                "prompt": voices.prompt(lang, "duel", goal=goal,
                                        a=options[a_idx], b=options[b_idx]),
                "temp": 0.4, "max_tokens": 1200,
                "meta": {"duel": di, "A": a_idx, "B": b_idx}})
    answers = engine.run_jobs(
        jobs, lang, announce=tr(lang, "panel_start", k=len(jobs),
                                names=f"{len(pairs)} duels x {len(voters)} voters"))

    state = _new_state("tournament", "roundrobin", lang,
                       f"Tournament · {len(options)} options · {len(voters)} voters",
                       [f"{tr(lang, 'options_label')}: " + (f"`{path}`" if path else ""),
                        *[f"{n + 1}. {o}" for n, o in enumerate(options)]])
    state["answers"] = answers
    state["extras"] = {"options": options, "goal": goal, "pairs": pairs, "voters": voters}
    state["sections"] = [
        {"title": f"{tr(lang, 'duel_label')} {di + 1}: "
                  f"[{i + 1}] vs [{j + 1}]",
         "items": [f"d{di}:{m}" for m in voters]}
        for di, (i, j) in enumerate(pairs)]
    state["wall_time"] = round(time.monotonic() - t0, 1)
    recompute(state)
    return engine.finalize(state)


# ── delphi: численные оценки, раунды сходимости ─────────────────────────────

def run_delphi(question_src, rounds=2, lang="en", preset="delphi", voice_keys=None):
    cfg = _preset(preset, lang)
    rounds = cfg["rounds"] if rounds is None else max(1, rounds)
    vkeys = list(dict.fromkeys(voice_keys or cfg["voices"]))
    question, _path = _read_input(question_src, lang)
    t0 = time.monotonic()

    state = _new_state("delphi", preset, lang, f"Delphi · rounds {rounds}",
                       [f"{tr(lang, 'question_label')}: {question[:200]}"])
    prev_answers = []
    try:
        for rnd in range(1, rounds + 1):
            _delphi_round(state, rnd, vkeys, question, prev_answers, lang)
            prev_answers = _collect_estimates(state, rnd, vkeys)
    except KeyboardInterrupt:
        print("\n(прервано - сохраняю готовые раунды)" if lang == "ru"
              else "\n(interrupted - saving completed rounds)")
        if not state["sections"]:
            raise

    state["extras"] = {"rounds": rounds}
    state["wall_time"] = round(time.monotonic() - t0, 1)
    recompute(state)
    return engine.finalize(state)


def _delphi_round(state, rnd, vkeys, question, prev_answers, lang):
    def build(vk, _rnd=rnd, _prev=list(prev_answers)):
        story = voices.voice_text(vk, "story", lang)
        if _rnd == 1 or not _prev:
            return voices.prompt(lang, "delphi_r1", story=story, question=question)
        dist = "\n".join(
            voices.P[lang]["delphi_dist_item"].format(v=_fmt_est(e), r=r)
            for e, r in sorted(_prev, key=lambda x: x[0]))
        return voices.prompt(lang, "delphi_rn", story=story, question=question,
                             rnd=_rnd, distribution=dist or "-")

    jobs = _voice_jobs(vkeys, build, f"r{rnd}:", 1500)
    answers = engine.run_jobs(
        jobs, lang, announce=tr(lang, "round_start", n=rnd, k=len(jobs), names=", ".join(vkeys)))
    state["answers"].update(answers)
    state["sections"].append({"title": f"{tr(lang, 'round_label')} {rnd}",
                              "items": [j["key"] for j in jobs]})


def _collect_estimates(state, rnd, vkeys):
    out = []
    for vk in vkeys:
        a = state["answers"].get(f"r{rnd}:{vk}")
        if a and a["text"]:
            est = parse_estimate(a["text"])
            if est is not None:
                out.append((est, _rationale(a["text"])))
    return out


# ── парсеры ответов ─────────────────────────────────────────────────────────

_CONF_RE = re.compile(r"(?:CONFIDENCE|УВЕРЕННОСТЬ)\s*[:\-]?\s*(\d{1,2})\s*/\s*10", re.I)
# Число: опциональный минус, цифры с точками/запятыми, группы тысяч через
# пробел или неразрывный пробел ( ). Суффикс k/m считается множителем
# ТОЛЬКО на границе слова ("1.5k", "2 m"), а не первой буквой единицы
# ("3 months", "150 минут").
_EST_RE = re.compile(r"(?:ESTIMATE|ОЦЕНКА)\s*[:\-]?\s*\$?\s*"
                     r"(-?\d[\d.,]*(?:[ \u00a0]\d{3})*)[ \u00a0]?([kmкм])?\b", re.I)
_WIN_RE = re.compile(r"(?:WINNER|ПОБЕДИТЕЛЬ)\s*[:\-]?\s*\**\s*([AB])", re.I)
_KILL_RE = re.compile(r"KILL[- ]?SHOT\s*\[?\s*([1-5])\s*\]?\s*[:\-]\s*(.+)", re.I)


def parse_confidence(text):
    m = _CONF_RE.search(text or "")
    return int(m.group(1)) if m else None


def parse_estimate(text):
    m = _EST_RE.search(text or "")
    if not m:
        return None
    num = m.group(1).replace(" ", "").replace("\u00a0", "")
    # '1,5' - десятичная запятая; '1,500,000' - разделители тысяч
    if num.count(",") == 1 and len(num.split(",")[1]) != 3:
        num = num.replace(",", ".")
    else:
        num = num.replace(",", "")
    num = num.rstrip(".")
    try:
        val = float(num)
    except ValueError:
        return None
    suffix = (m.group(2) or "").lower()
    if suffix in ("k", "к"):
        val *= 1_000
    elif suffix in ("m", "м"):
        val *= 1_000_000
    return val


def parse_winner(text):
    matches = _WIN_RE.findall(text or "")
    return matches[-1].upper() if matches else None


def parse_killshots(text):
    return [(int(sev), body.strip()) for sev, body in _KILL_RE.findall(text or "")]


def _rationale(text):
    for line in (text or "").splitlines():
        line = line.strip().lstrip("-*# ")
        if line and not _EST_RE.match(line):
            return line[:200]
    return ""


def _fmt_est(v):
    if v == int(v):
        v = int(v)
    return f"{v:,}".replace(",", " ")


# ── recompute: вычислимые блоки из ответов (используется и в resume) ────────

def recompute(state):
    fn = {"debate": _recompute_debate, "tournament": _recompute_tournament,
          "delphi": _recompute_delphi, "redteam": _recompute_redteam}.get(state["kind"])
    state["extra_blocks"] = fn(state) if fn else []


def _recompute_debate(state):
    lang = state["lang"]
    final = state.get("extras", {}).get("final_round", 1)
    section = next((s for s in state["sections"]
                    if s["title"].endswith(f" {final}")), None)
    if not section:
        return []
    rows = [tr(lang, "confidence_block"), "",
            f"| {tr(lang, 'voice')} | {tr(lang, 'model')} | {tr(lang, 'conf')} |",
            "|---|---|---|"]
    vals = []
    for key in section["items"]:
        a = state["answers"][key]
        conf = parse_confidence(a["text"])
        if conf is not None:
            vals.append(conf)
        rows.append(f"| {a['label']} | {a['model']} | {conf if conf is not None else '-'}/10 |")
    if vals:
        rows.append(f"| **{tr(lang, 'median')}** | | **{statistics.median(vals)}/10** |")
    return [{"md": "\n".join(rows)}] if vals else []


def _recompute_tournament(state):
    lang = state["lang"]
    ex = state["extras"]
    options = ex["options"]
    wins = [0] * len(options)
    votes_cast = 0
    for a in state["answers"].values():
        if not a["text"] or "meta" not in a:
            continue
        w = parse_winner(a["text"])
        if w in ("A", "B"):
            wins[a["meta"][w]] += 1
            votes_cast += 1
    order = sorted(range(len(options)), key=lambda i: -wins[i])
    rows = [tr(lang, "tally_block"), "",
            f"| # | {tr(lang, 'option')} | {tr(lang, 'wins')} |", "|---|---|---|"]
    for rank, i in enumerate(order, 1):
        name = options[i] if len(options[i]) <= 80 else options[i][:77] + "..."
        rows.append(f"| {rank} | [{i + 1}] {name} | {wins[i]} |")
    rows.append(f"\n({votes_cast} votes)" if lang == "en" else f"\n(голосов учтено: {votes_cast})")
    return [{"md": "\n".join(rows)}]


def _recompute_delphi(state):
    lang = state["lang"]
    rows = [tr(lang, "delphi_block"), ""]
    for section in state["sections"]:
        vals = []
        rows.append(f"**{section['title']}**")
        rows.append(f"| {tr(lang, 'voice')} | {tr(lang, 'value')} |")
        rows.append("|---|---|")
        for key in section["items"]:
            a = state["answers"][key]
            est = parse_estimate(a["text"]) if a["text"] else None
            if est is not None:
                vals.append(est)
            rows.append(f"| {a['label']} | {_fmt_est(est) if est is not None else '-'} |")
        if vals:
            rows.append(f"| **{tr(lang, 'median')}** | **{_fmt_est(statistics.median(vals))}** |")
            spread = (max(vals) - min(vals))
            rows.append(f"| {tr(lang, 'spread')} | {_fmt_est(min(vals))} .. {_fmt_est(max(vals))} "
                        f"({_fmt_est(spread)}) |")
        rows.append("")
    return [{"md": "\n".join(rows)}]


def _recompute_redteam(state):
    lang = state["lang"]
    shots = []
    for a in state["answers"].values():
        if a["text"]:
            for sev, body in parse_killshots(a["text"]):
                shots.append((sev, a["label"], body))
    if not shots:
        return []
    shots.sort(key=lambda s: -s[0])
    blocks = [{"md": _verdict_card(state, shots, lang)}]
    rows = [tr(lang, "killshots_block"), "",
            f"| {tr(lang, 'severity')} | {tr(lang, 'author')} | kill-shot |", "|---|---|---|"]
    for sev, label, body in shots:
        body = body if len(body) <= 140 else body[:137] + "..."
        rows.append(f"| {sev} | {label} | {body} |")
    blocks.append({"md": "\n".join(rows)})
    return blocks


def _disp_width(s):
    """Ширина строки в терминальных ячейках (CJK/широкие символы = 2)."""
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in s)


def _verdict_card(state, shots, lang):
    """Скриншотабельная карточка вердикта. Числа считает код,
    строку Survival дописывает судья (Claude Code) в чате."""
    top_sev, top_author, top_body = shots[0]
    counts = {}
    for sev, _, _ in shots:
        counts[sev] = counts.get(sev, 0) + 1
    spread = " · ".join(f"{sev}/5 x{n}" for sev, n in sorted(counts.items(), reverse=True))
    body_max = 40
    top_line = top_body if len(top_body) <= body_max else top_body[:body_max - 3] + "..."
    voices_word = "голосов" if lang == "ru" else "voices"
    lines = [
        f"KURULTAI VERDICT · redteam · {len(state['answers'])} {voices_word}",
        f"kill-shots: {len(shots)} · max: {top_sev}/5 ({top_author})",
        f"{tr(lang, 'severity')}: {spread}",
        f"top: {top_line}",
        "survival: ____________ <- " + ("судья заполняет ниже" if lang == "ru"
                                        else "chair fills in below"),
    ]
    w = max(_disp_width(l) for l in lines)
    box = ["+" + "-" * (w + 2) + "+"]
    box += ["| " + l + " " * (w - _disp_width(l)) + " |" for l in lines]
    box.append("+" + "-" * (w + 2) + "+")
    return "```\n" + "\n".join(box) + "\n```"
