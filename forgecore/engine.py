"""Движок прогонов: параллельный опрос, транскрипты, resume, статистика.

Транскрипт всегда рендерится из state (JSON рядом с .md) - поэтому любой режим
и resume используют один и тот же рендерер. Файлы прогонов никогда не
перезаписываются: resume пишет НОВУЮ пару файлов (-r2, -r3...), старая
архивируется как есть.
"""
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

from .config import CFG, FORGE_DIR, RUNS_DIR, tr
from . import providers

STATS_PATH = os.path.join(RUNS_DIR, "_stats.jsonl")


def rel(path):
    """relpath без сюрпризов: на Windows при другом диске отдаёт абсолютный."""
    try:
        return os.path.relpath(path)
    except ValueError:
        return path


def _entry():
    """Путь до council.py относительно текущей папки - для подсказок."""
    return rel(os.path.join(FORGE_DIR, "council.py"))

_TTY = sys.stdout.isatty()


def _c(code, s):
    return f"\x1b[{code}m{s}\x1b[0m" if _TTY else s


def _fmt_tok(n):
    return f"{n / 1000:.1f}k" if n >= 1000 else str(n)


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40] or "run"


def est_cost(model, usage):
    """Примерная цена вызова в $ или None, если цены модели нет в конфиге."""
    if not usage:
        return None
    price = CFG["prices"].get(model)
    if not price:
        return None
    return usage["in"] / 1e6 * price[0] + usage["out"] / 1e6 * price[1]


def _rung(model, provider):
    for i, (prov, _mid) in enumerate(providers.LADDER.get(model, [])):
        if prov == provider:
            return i
    return -1


def run_jobs(jobs, lang, announce=""):
    """Параллельный опрос. jobs: [{key, label, model, prompt, temp, max_tokens}].
    Возвращает dict key -> запись ответа (job + результат ask_model)."""
    if announce:
        print(_c("36", f"-> {announce}"), flush=True)
    results = {}
    total = len(jobs)
    workers = min(CFG["max_workers"], max(total, 1))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {pool.submit(providers.ask_model, j["model"], j["prompt"],
                            j.get("temp", 0.6), j.get("max_tokens", 3000)): j
                for j in jobs}
        done = 0
        for fut in as_completed(futs):
            job = futs[fut]
            rec = dict(job)
            try:
                rec.update(fut.result())
            except Exception as e:  # внутренний сбой не должен ронять весь раунд
                rec.update({"text": None, "provider": None, "usage": None, "elapsed": 0,
                            "attempts": [{"provider": None, "ok": False,
                                          "note": f"internal: {type(e).__name__}: {str(e)[:60]}",
                                          "elapsed": 0}]})
            results[job["key"]] = rec
            done += 1
            _print_result_line(rec, done, total)
    return results


def _print_result_line(rec, done, total):
    name = rec.get("label") or rec["model"]
    tried = ", ".join(f"{providers.provider_label(a['provider'])}: {a['note']}"
                      for a in rec.get("attempts", []))
    if rec["text"]:
        prov = providers.provider_label(rec["provider"])
        bits = [f"{done}/{total}", name, rec["model"], "via", prov, f"{rec['elapsed']}s"]
        if rec.get("usage"):
            bits.append(f"{_fmt_tok(rec['usage']['in'])}->{_fmt_tok(rec['usage']['out'])} tok")
        cost = est_cost(rec["model"], rec.get("usage"))
        if cost is not None:
            bits.append(f"~${cost:.3f}")
        line = " ".join(bits)
        if tried:
            line += f" (fallback after {tried})"
        print(_c("32", "  + ") + line, flush=True)
    else:
        print(_c("31", "  x ") + f"{done}/{total} {name} {rec['model']}: silent"
              + (f" (tried {tried})" if tried else ""), flush=True)


# ── рендер транскрипта из state ─────────────────────────────────────────────

def render_md(state):
    lang = state.get("lang", "en")
    lines = [f"# {state['title']}", ""]
    lines += state.get("header_lines", [])
    for section in state["sections"]:
        lines += ["", f"## {section['title']}", ""]
        parts = []
        for key in section["items"]:
            a = state["answers"][key]
            prov = providers.provider_label(a["provider"]) if a["provider"] else "-"
            head = f"### {a['label']} ({a['model']} / {prov})"
            if a.get("resumed"):
                head += " " + tr(lang, "resumed_note")
            parts.append(f"{head}\n\n{a['text'] or tr(lang, 'silent')}")
        lines.append("\n\n----------\n\n".join(parts))
    for block in state.get("extra_blocks", []):
        lines += ["", block["md"]]
    lines += ["", _stats_block(state)]
    silent = [k for k, a in state["answers"].items() if not a["text"]]
    if silent:
        lines += ["", tr(lang, "resume_hint", entry=_entry(),
                         path=rel(state["state_path"]))]
    lines += ["", state["judge_template"], ""]
    return "\n".join(lines)


def _stats_block(state):
    lang = state.get("lang", "en")
    rows = [tr(lang, "stats_title"), "",
            tr(lang, "stats_head"),
            "|---|---|---|---|---|---|"]
    t_in = t_out = 0
    t_cost = 0.0
    cost_known = False
    for section in state["sections"]:
        for key in section["items"]:
            a = state["answers"][key]
            u = a.get("usage") or {}
            t_in += u.get("in", 0)
            t_out += u.get("out", 0)
            cost = est_cost(a["model"], a.get("usage"))
            if cost is not None:
                t_cost += cost
                cost_known = True
            prov = providers.provider_label(a["provider"]) if a["provider"] else "-"
            rows.append("| {} | {} | {} | {}s | {}/{} | {} |".format(
                a["label"], a["model"], prov, a.get("elapsed", "-"),
                _fmt_tok(u.get("in", 0)), _fmt_tok(u.get("out", 0)),
                f"${cost:.3f}" if cost is not None else "-"))
    rows.append("| **{}** | | | {}s | {}/{} | {} |".format(
        tr(lang, "totals"), state.get("wall_time", "-"),
        _fmt_tok(t_in), _fmt_tok(t_out),
        f"~${t_cost:.2f}" if cost_known else "-"))
    return "\n".join(rows)


# ── запись прогона ──────────────────────────────────────────────────────────

def finalize(state, suffix="", stats_keys=None):
    """Пишет пару md+json, дописывает _stats.jsonl, печатает путь. Возвращает md-путь.
    Существующие файлы НИКОГДА не перезаписывает (архив): при совпадении имени
    добавляет числовой хвост."""
    os.makedirs(RUNS_DIR, exist_ok=True)
    stamp = f"{datetime.now():%Y%m%d-%H%M%S}"
    base = f"{state['kind']}-{slug(state['tag'])}-{stamp}{suffix}"
    md_path, js_path = _unique_pair(base)
    state["state_path"] = js_path
    with open(js_path, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(render_md(state))
    _append_stats(state, keys=stats_keys)
    lang = state.get("lang", "en")
    print(_c("36", f"\n========== {tr(lang, 'done_line')} ==========="))
    print(rel(md_path), flush=True)
    return md_path


def _unique_pair(base):
    for n in range(100):
        tail = "" if n == 0 else f"-{n + 1}"
        md = os.path.join(RUNS_DIR, base + tail + ".md")
        js = os.path.join(RUNS_DIR, base + tail + ".json")
        if not os.path.exists(md) and not os.path.exists(js):
            return md, js
    raise SystemExit(f"Не смог подобрать свободное имя для {base}")


def _append_stats(state, keys=None):
    """keys - логировать только эти ответы (resume дожимает часть, не всё)."""
    try:
        with open(STATS_PATH, "a", encoding="utf-8") as f:
            for key, a in state["answers"].items():
                if keys is not None and key not in keys:
                    continue
                rec = {"ts": f"{datetime.now():%Y-%m-%d %H:%M:%S}",
                       "kind": state["kind"], "tag": state["tag"], "voice": a["label"],
                       "model": a["model"], "provider": a["provider"],
                       "ok": bool(a["text"]), "elapsed": a.get("elapsed"),
                       "rung": _rung(a["model"], a["provider"]) if a["provider"] else -1,
                       "in": (a.get("usage") or {}).get("in", 0),
                       "out": (a.get("usage") or {}).get("out", 0),
                       "tried": [t.get("note") for t in a.get("attempts", [])]}
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError as e:
        print(f"(stats log skipped: {e})", file=sys.stderr)


# ── resume: дожать молчунов, не трогая архив ────────────────────────────────

def resume(state_path):
    try:
        with open(state_path, encoding="utf-8") as f:
            state = json.load(f)
    except OSError as e:
        raise SystemExit(f"Не открыть state-файл: {e}\n"
                         f"Нужен .json, лежащий рядом с .md прогона в {rel(RUNS_DIR)}/")
    except ValueError as e:
        raise SystemExit(f"Файл {state_path} не похож на state прогона (битый JSON): {e}")
    if "answers" not in state or "sections" not in state:
        raise SystemExit(f"{state_path} - не state-файл forge (нет answers/sections).")
    lang = state.get("lang", "en")
    silent = {k: a for k, a in state["answers"].items() if not a["text"]}
    if not silent:
        print("Nothing to resume: no silent answers." if lang == "en"
              else "Дожимать нечего: молчунов нет.")
        return None
    jobs = [{"key": k, "label": a["label"], "model": a["model"], "prompt": a["prompt"],
             "temp": a.get("temp", 0.6), "max_tokens": a.get("max_tokens", 3000)}
            for k, a in silent.items()]
    t0 = time.monotonic()
    results = run_jobs(jobs, lang, announce=f"resume: {len(jobs)} silent")
    revived = set()
    for k, rec in results.items():
        if rec["text"]:
            # сливаем в старую запись: доп. поля (например meta турнира) не теряем
            merged = dict(state["answers"][k])
            merged.update(rec)
            merged["resumed"] = True
            state["answers"][k] = merged
            revived.add(k)
    state["wall_time"] = round(time.monotonic() - t0, 1)
    # пересобрать вычислимые блоки (уверенность, таблицы) по обновлённым ответам
    from . import modes
    modes.recompute(state)
    n = _resume_number(state_path)
    return finalize(state, suffix=f"-r{n}", stats_keys=revived)


def _resume_number(state_path):
    m = re.search(r"-r(\d+)\.json$", state_path)
    return (int(m.group(1)) + 1) if m else 2


def aggregate_stats():
    """Сводка по _stats.jsonl: как часто какой провайдер выручает."""
    if not os.path.isfile(STATS_PATH):
        return None
    per = {}
    total = ok = rescued = 0
    with open(STATS_PATH, encoding="utf-8") as f:
        for line in f:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            total += 1
            if r.get("ok"):
                ok += 1
                p = providers.provider_label(r.get("provider") or "-")
                d = per.setdefault(p, {"calls": 0, "rescues": 0, "time": 0.0})
                d["calls"] += 1
                d["time"] += r.get("elapsed") or 0
                if (r.get("rung") or 0) > 0:
                    d["rescues"] += 1
                    rescued += 1
    return {"total": total, "ok": ok, "rescued": rescued, "per_provider": per}
