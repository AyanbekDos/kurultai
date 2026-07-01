#!/usr/bin/env python3
"""forge/council.py - совет моделей (панель + судья) для КРИТИКИ и мозгового
штурма при разработке. Инструмент СРЕДЫ РАЗРАБОТКИ, НЕ часть продукта.

Режимы:
  redteam    - пять линз атакуют одну идею (kill-shots + минимальные правки).
               РЕЖИМ ПО УМОЛЧАНИЮ: `council.py "твоя идея"` = redteam
  fusion     - панель разных моделей отвечает НЕЗАВИСИМО + веб-грунт (Sonar)
  debate     - голоса СПОРЯТ в N раундов (видят друг друга анонимно)
  tournament - варианты сталкиваются в дуэлях, панель голосует, код считает
  delphi     - численные оценки с раундами сходимости (метод Дельфи)
Сервис:
  resume     - дожать молчунов из прошлого прогона (архив не трогается)
  doctor     - проверить, какие провайдеры живы
  stats      - сводка: как часто какой провайдер выручает
  voices     - список голосов, составов и лесенок

Финального судью (свод с Consensus/Contradictions/Blind spots) делает Claude
Code прямо в чате - бесплатно, по подписке. Скрипт судью НЕ зовёт.

Провайдер-лесенка на КАЖДУЮ модель: custom -> Perplexity ->
OpenRouter. Одна немая модель НЕ роняет прогон; молчунов дожимает resume.

Чистый stdlib - запускается ЛЮБЫМ python3. Все модели раунда опрашиваются
ПАРАЛЛЕЛЬНО: раунд идёт столько, сколько самая медленная модель.

Результат - runs/<...>.md + .json (рядом с council.py) (никогда не перезаписываем - архивируем).
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from forgecore import __version__  # noqa: E402
from forgecore.config import CFG, KEYS, tr  # noqa: E402


def _require_keys(lang):
    from forgecore import providers
    if bool(KEYS["custom_key"]) != bool(KEYS["custom_url"]):
        print("! custom-провайдеру нужны ОБА: FORGE_CUSTOM_API_KEY и "
              "FORGE_CUSTOM_BASE_URL (задан только один - ступень пропускается)",
              file=sys.stderr)
    if not providers.any_provider_available():
        sys.exit(tr(lang, "no_keys"))


def _csv(s):
    return [x.strip() for x in s.split(",") if x.strip()] if s else None


_COMMANDS = ("fusion", "debate", "redteam", "tournament", "delphi",
             "resume", "doctor", "stats", "voices")


def route_default(argv):
    """Голый аргумент без имени режима = redteam (режим-лицо):
    python3 council.py "моя идея" == python3 council.py redteam "моя идея"."""
    if argv and argv[0] not in _COMMANDS and not argv[0].startswith("-"):
        return ["redteam"] + argv
    return argv


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="council.py", description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=f"council {__version__} (forgecore)")
    sub = ap.add_subparsers(dest="cmd")

    def add_lang(p):
        p.add_argument("--lang", default=CFG["lang"], choices=["ru", "en"])

    p = sub.add_parser("fusion", help="независимая панель + веб-грунт")
    p.add_argument("question", help="файл с вопросом или сам текст")
    p.add_argument("panel", nargs="?", default="quality",
                   help="состав панели: quality|budget|свой из forge.json (по умолчанию quality)")
    p.add_argument("--no-ground", action="store_true", help="без веб-грунта Sonar")
    add_lang(p)

    p = sub.add_parser("debate", help="спор голосов в N раундов")
    p.add_argument("topic", help="тема (текст или файл)")
    p.add_argument("preset", nargs="?", default="debate",
                   help="состав: debate|brainstorm|decision|свой (по умолчанию debate)")
    p.add_argument("rounds", nargs="?", type=int, default=None,
                   help="число раундов (по умолчанию из пресета)")
    p.add_argument("--voices", help="свой состав: novator,critic,...")
    add_lang(p)

    p = sub.add_parser("redteam", help="пять линз атакуют одну идею")
    p.add_argument("target", help="цель атаки (текст или файл)")
    p.add_argument("--voices", help="свой состав атакующих")
    add_lang(p)

    p = sub.add_parser("tournament", help="дуэли вариантов с голосованием панели")
    p.add_argument("options", help="файл: цель + markdown-список вариантов (2..6)")
    p.add_argument("--voters", help="свои голосующие модели: m1,m2,m3")
    add_lang(p)

    p = sub.add_parser("delphi", help="численные оценки, раунды сходимости")
    p.add_argument("question", help="вопрос-оценка (текст или файл)")
    p.add_argument("rounds", nargs="?", type=int, default=2,
                   help="число раундов (по умолчанию 2)")
    p.add_argument("--voices", help="свой состав оценщиков")
    add_lang(p)

    p = sub.add_parser("resume", help="дожать молчунов из прогона")
    p.add_argument("state", help="путь к .json прогона (лежит рядом с .md)")

    sub.add_parser("doctor", help="проверить живость провайдеров")
    sub.add_parser("stats", help="сводка по провайдерам из всех прогонов")
    sub.add_parser("voices", help="голоса, составы, лесенки")

    args = ap.parse_args(route_default(sys.argv[1:] if argv is None else list(argv)))
    if not args.cmd:
        ap.print_help()
        return 1

    from forgecore import engine, modes, providers, voices as voices_mod

    if args.cmd == "fusion":
        _require_keys(args.lang)
        modes.run_fusion(args.question, panel=args.panel,
                         ground=not args.no_ground, lang=args.lang)
    elif args.cmd == "debate":
        _require_keys(args.lang)
        modes.run_debate(args.topic, preset=args.preset, rounds=args.rounds,
                         lang=args.lang, voice_keys=_csv(args.voices))
    elif args.cmd == "redteam":
        _require_keys(args.lang)
        modes.run_redteam(args.target, lang=args.lang, voice_keys=_csv(args.voices))
    elif args.cmd == "tournament":
        _require_keys(args.lang)
        modes.run_tournament(args.options, lang=args.lang, voters=_csv(args.voters))
    elif args.cmd == "delphi":
        _require_keys(args.lang)
        modes.run_delphi(args.question, rounds=args.rounds, lang=args.lang,
                         voice_keys=_csv(args.voices))
    elif args.cmd == "resume":
        _require_keys(CFG["lang"])
        engine.resume(args.state)
    elif args.cmd == "doctor":
        rows = providers.doctor()
        for name, status, secs in rows:
            mark = "+" if status == "OK" else ("." if status == "no key" else "x")
            print(f"  {mark} {name:<12} {status:<14} {secs}s")
        if any(s.startswith("FAIL") for n, s, _ in rows if n == CFG["custom_name"]):
            print("  (custom-эндпоинт проверяется моделью "
                  f"'{CFG['doctor_models']['custom']}' - если у вас её нет, "
                  "задайте свою в forge.json -> doctor_models.custom)")
        if not any(s == "OK" for _, s, _ in rows):
            return 1
    elif args.cmd == "stats":
        agg = engine.aggregate_stats()
        if not agg:
            print(f"Пока нет прогонов ({engine.rel(engine.STATS_PATH)} пуст).")
            return 0
        print(f"вызовов: {agg['total']} · успешных: {agg['ok']} · "
              f"спасено фоллбеком: {agg['rescued']}")
        for prov, d in sorted(agg["per_provider"].items(), key=lambda x: -x[1]["calls"]):
            avg = d["time"] / d["calls"] if d["calls"] else 0
            print(f"  {prov:<12} ответил {d['calls']:>4} раз · выручал {d['rescues']:>3} раз "
                  f"· среднее {avg:.1f}s")
    elif args.cmd == "voices":
        print("Голоса:")
        for k in voices_mod.VOICES:
            v = voices_mod.voice(k)
            role = voices_mod.voice_text(k, "role", CFG["lang"])
            print(f"  {k:<14} {v['model']:<20} t={v['temp']:<5} {role}")
        print("\nСоставы (debate/redteam/delphi):")
        for name, cfg in voices_mod.PRESETS.items():
            print(f"  {name:<12} {', '.join(cfg['voices'])} · раундов: {cfg['rounds']}")
        print("\nПанели fusion:")
        for name, panel in voices_mod.FUSION_PANELS.items():
            print(f"  {name:<12} {', '.join(panel)}")
        print(f"\nГолосующие tournament: {', '.join(voices_mod.TOURNAMENT_VOTERS)}")
        print("\nЛесенки (доступные провайдеры отмечены +):")
        for model, ladder in providers.LADDER.items():
            rungs = " -> ".join(
                ("+" if providers.provider_available(pr) else "-") + providers.provider_label(pr)
                for pr, _ in ladder)
            print(f"  {model:<20} {rungs}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
