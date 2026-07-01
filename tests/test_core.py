"""Тесты чистой логики forge (unittest, без сети).

Запуск: python3 -m unittest discover -s forge/tests -v
Сетевые вызовы подменяются фейковым транспортом через providers._dispatch.
"""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from forgecore import config, engine, modes, providers  # noqa: E402


class TestConfig(unittest.TestCase):
    def test_defaults_survive_overlay(self):
        cfg = config.load_config()
        self.assertIn("prices", cfg)
        self.assertIn("max_workers", cfg)

    def test_env_file_parsing(self):
        with tempfile.NamedTemporaryFile("w", suffix=".env", delete=False) as f:
            f.write("# comment\nFOO_KEY = 'secret' \nBAR=\"x\"\nBROKEN LINE\n")
            path = f.name
        try:
            pairs = config._read_env_file(path)
            self.assertEqual(pairs["FOO_KEY"], "secret")
            self.assertEqual(pairs["BAR"], "x")
        finally:
            os.unlink(path)

    def test_tr_fallback_to_en(self):
        self.assertTrue(config.tr("ru", "median"))
        self.assertEqual(config.tr("xx", "median"), config.tr("en", "median"))


class TestParsers(unittest.TestCase):
    def test_confidence(self):
        self.assertEqual(modes.parse_confidence("бла\nCONFIDENCE: 7/10"), 7)
        self.assertEqual(modes.parse_confidence("УВЕРЕННОСТЬ - 9 / 10"), 9)
        self.assertIsNone(modes.parse_confidence("нет оценки"))

    def test_estimate_plain(self):
        self.assertEqual(modes.parse_estimate("ESTIMATE: 150 пользователей"), 150.0)

    def test_estimate_suffixes(self):
        self.assertEqual(modes.parse_estimate("ESTIMATE: 150k"), 150_000.0)
        self.assertEqual(modes.parse_estimate("ОЦЕНКА: 1.2m USD"), 1_200_000.0)

    def test_estimate_separators(self):
        self.assertEqual(modes.parse_estimate("ESTIMATE: 1,500,000"), 1_500_000.0)
        self.assertEqual(modes.parse_estimate("ESTIMATE: 1,5"), 1.5)
        self.assertEqual(modes.parse_estimate("ESTIMATE: $2 500"), 2500.0)
        self.assertEqual(modes.parse_estimate("ESTIMATE: 1 500 000 тенге"), 1_500_000.0)

    def test_estimate_unit_words_are_not_multipliers(self):
        # первая буква единицы не должна читаться как множитель k/m
        self.assertEqual(modes.parse_estimate("ESTIMATE: 3 месяца"), 3.0)
        self.assertEqual(modes.parse_estimate("ESTIMATE: 3 months"), 3.0)
        self.assertEqual(modes.parse_estimate("ОЦЕНКА: 150 минут"), 150.0)
        self.assertEqual(modes.parse_estimate("ESTIMATE: 2 m"), 2_000_000.0)

    def test_estimate_newline_and_negative(self):
        self.assertEqual(modes.parse_estimate("ESTIMATE: 100\n\n1. довод"), 100.0)
        self.assertEqual(modes.parse_estimate("ESTIMATE: -20 процентов"), -20.0)

    def test_winner_last_wins(self):
        self.assertEqual(modes.parse_winner("сначала A лучше... WINNER: B"), "B")
        self.assertEqual(modes.parse_winner("ПОБЕДИТЕЛЬ: **A**"), "A")
        self.assertIsNone(modes.parse_winner("ничья"))

    def test_killshots(self):
        text = "KILL-SHOT [5]: смертельно\nKILL-SHOT [2]: царапина\nмусор"
        self.assertEqual(modes.parse_killshots(text),
                         [(5, "смертельно"), (2, "царапина")])

    def test_read_input_missing_path_exits(self):
        with self.assertRaises(SystemExit):
            modes._read_input("no-such-file.md", "ru")
        with self.assertRaises(SystemExit):
            modes._read_input("subdir/no-such-file", "ru")
        # обычный текст (с пробелами) - не путь
        self.assertEqual(modes._read_input("вопрос из текста?", "ru"),
                         ("вопрос из текста?", None))

    def test_options_parsing(self):
        text = "Цель: выбрать имя.\n\n- Вариант раз\n* Вариант два\n3. Вариант три\n"
        options, goal = modes.parse_options(text)
        self.assertEqual(options, ["Вариант раз", "Вариант два", "Вариант три"])
        self.assertIn("Цель", goal)


class TestCost(unittest.TestCase):
    def test_known_model(self):
        cost = engine.est_cost("claude-haiku-4-5", {"in": 1_000_000, "out": 1_000_000})
        self.assertAlmostEqual(cost, 1.0 + 5.0)

    def test_unknown_model_or_no_usage(self):
        self.assertIsNone(engine.est_cost("no-such-model", {"in": 10, "out": 10}))
        self.assertIsNone(engine.est_cost("claude-haiku-4-5", None))


def _fake_dispatch(answers):
    """answers: model_id -> текст или Exception."""
    def dispatch(provider, model_id, prompt, temp, max_tokens):
        val = answers.get(model_id, "")
        if isinstance(val, Exception):
            raise val
        return val, {"in": 100, "out": 50}
    return dispatch


class TestLadder(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(providers.KEYS, {
            "custom_key": "k", "custom_url": "http://x", "pplx_key": "k",
            "openrouter_key": "k"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_first_rung_answers(self):
        with mock.patch.object(providers, "_dispatch", _fake_dispatch({"grok-4.3": "ответ"})):
            rec = providers.ask_model("grok-4.3", "q", retry_empty=0)
        self.assertEqual(rec["text"], "ответ")
        self.assertEqual(rec["provider"], "custom")

    def test_fallback_on_error(self):
        def dispatch(provider, model_id, prompt, temp, max_tokens):
            if provider == "custom":
                raise providers.ProviderHTTPError(401, "no")
            return "спасён", None
        with mock.patch.object(providers, "_dispatch", dispatch):
            rec = providers.ask_model("grok-4.3", "q", retry_empty=0)
        self.assertEqual(rec["text"], "спасён")
        self.assertEqual(rec["provider"], "pplx")
        self.assertEqual(rec["attempts"][0]["note"], "http 401")

    def test_all_silent(self):
        with mock.patch.object(providers, "_dispatch", _fake_dispatch({})), \
             mock.patch("time.sleep"):
            rec = providers.ask_model("glm-5.2", "q", retry_empty=0)
        self.assertIsNone(rec["text"])
        self.assertIsNone(rec["provider"])
        self.assertTrue(all(not a["ok"] for a in rec["attempts"]))

    def test_retry_on_429_same_provider(self):
        calls = []
        def dispatch(provider, model_id, prompt, temp, max_tokens):
            calls.append(provider)
            if len(calls) == 1:
                raise providers.ProviderHTTPError(429, "slow down")
            return "после ретрая", None
        with mock.patch.object(providers, "_dispatch", dispatch), mock.patch("time.sleep"):
            rec = providers.ask_model("grok-4.3", "q", retry_empty=1)
        self.assertEqual(rec["text"], "после ретрая")
        self.assertEqual(calls, ["custom", "custom"])


class TestEngineAndModes(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(providers.KEYS, {
            "custom_key": "k", "custom_url": "http://x", "pplx_key": "",
            "openrouter_key": ""})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.tmp = tempfile.mkdtemp()
        for m in (engine,):
            p = mock.patch.object(m, "RUNS_DIR", self.tmp)
            p.start()
            self.addCleanup(p.stop)
        p2 = mock.patch.object(engine, "STATS_PATH", os.path.join(self.tmp, "_stats.jsonl"))
        p2.start()
        self.addCleanup(p2.stop)

    def _fusion_answers(self):
        return {m: f"мнение {m}\nЧТО ЗДЕСЬ УПУСТЯТ ВСЕ: пустота"
                for m in ("claude-sonnet-4-6", "grok-4.3", "glm-5.2")}

    def test_fusion_end_to_end(self):
        with mock.patch.object(providers, "_dispatch",
                               _fake_dispatch(self._fusion_answers())):
            md_path = modes.run_fusion("вопрос инлайном?", panel="quality",
                                       ground=False, lang="ru")
        md = open(md_path, encoding="utf-8").read()
        self.assertIn("Panel responses", md)
        self.assertIn(config.CFG["custom_name"], md)
        self.assertIn("Статистика прогона", md)
        self.assertIn("Blind spots", md)
        js = json.load(open(md_path.replace(".md", ".json"), encoding="utf-8"))
        self.assertEqual(js["kind"], "fusion")
        self.assertEqual(len(js["answers"]), 3)

    def test_debate_confidence_block(self):
        texts = {
            "grok-4.3": "позиция\nCONFIDENCE: 8/10",
            "gpt-5.4": "позиция\nCONFIDENCE: 5/10",
            "kimi-k2.6": "позиция\nCONFIDENCE: 7/10",
        }
        with mock.patch.object(providers, "_dispatch", _fake_dispatch(texts)):
            md_path = modes.run_debate("тема", preset="decision", rounds=1, lang="ru",
                                       voice_keys=["novator", "critic", "strateg"])
        md = open(md_path, encoding="utf-8").read()
        self.assertIn("Уверенность голосов", md)
        self.assertIn("**7/10**", md)  # медиана

    def test_tournament_tally(self):
        # B всегда побеждает; порядок предъявления чередуется по голосующим,
        # так что победы должны корректно проецироваться обратно на варианты.
        with mock.patch.object(providers, "_dispatch",
                               _fake_dispatch({m: "разбор...\nWINNER: B"
                                               for m in ("claude-haiku-4-5", "grok-4.3", "glm-5.2")})):
            with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False,
                                             dir=self.tmp) as f:
                f.write("Цель: тест.\n\n- альфа\n- бета\n")
                opts = f.name
            md_path = modes.run_tournament(opts, lang="ru")
        js = json.load(open(md_path.replace(".md", ".json"), encoding="utf-8"))
        wins_block = next(b["md"] for b in js["extra_blocks"])
        # voter0 видит (альфа=A, бета=B) -> B=бета; voter1 видит (бета=A, альфа=B)
        # -> B=альфа; voter2 снова бета. Итог: бета 2, альфа 1.
        self.assertIn("| 1 | [2] бета | 2 |", wins_block)
        self.assertIn("| 2 | [1] альфа | 1 |", wins_block)

    def test_delphi_median(self):
        texts = {
            "gpt-5.4": "ESTIMATE: 100 штук\n- довод",
            "kimi-k2.6": "ESTIMATE: 200 штук\n- довод",
            "gpt-5.5": "ESTIMATE: 400 штук\n- довод",
        }
        with mock.patch.object(providers, "_dispatch", _fake_dispatch(texts)):
            md_path = modes.run_delphi("сколько штук?", rounds=1, lang="ru",
                                       voice_keys=["critic", "strateg", "gen"])
        md = open(md_path, encoding="utf-8").read()
        self.assertIn("**200**", md)

    def test_redteam_killshot_table_and_verdict_card(self):
        text = ("KILL-SHOT [5]: всё умрёт\nKILL-SHOT [1]: мелочь\n"
                "HARDEST QUESTION: зачем?\nMINIMAL FIX: убрать всё")
        answers = {m: text for m in ("gpt-5.4", "grok-4.3", "kimi-k2.6",
                                     "claude-sonnet-4-6", "glm-5.2")}
        with mock.patch.object(providers, "_dispatch", _fake_dispatch(answers)):
            md_path = modes.run_redteam("идея: продавать снег зимой", lang="ru")
        md = open(md_path, encoding="utf-8").read()
        self.assertIn("kill-shots", md.lower())
        first_row = [l for l in md.splitlines() if l.startswith("| 5 |")]
        self.assertTrue(first_row)
        self.assertIn("KURULTAI VERDICT", md)
        self.assertIn("max: 5/5", md)
        self.assertIn("survival: ", md)

    def test_route_default_to_redteam(self):
        import council
        self.assertEqual(council.route_default(["моя идея"]), ["redteam", "моя идея"])
        self.assertEqual(council.route_default(["debate", "тема"]), ["debate", "тема"])
        self.assertEqual(council.route_default(["--help"]), ["--help"])
        self.assertEqual(council.route_default([]), [])

    def test_model_min_tokens_floor(self):
        seen = {}
        def dispatch(provider, model_id, prompt, temp, max_tokens):
            seen["max_tokens"] = max_tokens
            return "ок", None
        with mock.patch.object(providers, "_dispatch", dispatch):
            providers.ask_model("glm-5.2", "q", max_tokens=2500, retry_empty=0)
        self.assertGreaterEqual(seen["max_tokens"], 6000)

    def test_resume_writes_new_pair_and_keeps_original(self):
        # первый прогон: glm молчит
        answers = {"claude-sonnet-4-6": "ок", "grok-4.3": "ок"}
        with mock.patch.object(providers, "_dispatch", _fake_dispatch(answers)), \
             mock.patch("time.sleep"):
            md_path = modes.run_fusion("вопрос", panel="quality", ground=False, lang="ru")
        js_path = md_path.replace(".md", ".json")
        original = open(md_path, encoding="utf-8").read()
        self.assertIn("молчат", original)
        self.assertIn("resume", original)
        # resume: glm ожил
        with mock.patch.object(providers, "_dispatch",
                               _fake_dispatch({**answers, "glm-5.2": "дожали"})):
            new_md = engine.resume(js_path)
        self.assertNotEqual(new_md, md_path)
        self.assertIn("-r2", new_md)
        # архив нетронут, в новом файле молчунов нет
        self.assertEqual(open(md_path, encoding="utf-8").read(), original)
        new = open(new_md, encoding="utf-8").read()
        self.assertIn("дожали", new)
        self.assertIn("дожато при resume", new)
        self.assertNotIn("(все провайдеры молчат)", new)

    def test_debate_survives_fully_silent_round(self):
        # раунд 1 весь молчит - раунд 2 не должен падать (ZeroDivision), а
        # прогон должен дописаться до конца с resume-подсказкой
        with mock.patch.object(providers, "_dispatch", _fake_dispatch({})), \
             mock.patch("time.sleep"):
            md_path = modes.run_debate("тема", preset="decision", rounds=2, lang="ru",
                                       voice_keys=["novator", "critic"])
        md = open(md_path, encoding="utf-8").read()
        self.assertIn("Раунд 2", md)
        self.assertIn("resume", md)

    def test_tournament_resume_keeps_meta_and_recounts(self):
        voters_texts = {"claude-haiku-4-5": "WINNER: B", "grok-4.3": "WINNER: B"}
        with mock.patch.object(providers, "_dispatch", _fake_dispatch(voters_texts)), \
             mock.patch("time.sleep"):
            with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False,
                                             dir=self.tmp) as f:
                f.write("Цель: тест.\n\n- альфа\n- бета\n")
                opts = f.name
            md_path = modes.run_tournament(opts, lang="ru")   # glm молчит
        js_path = md_path.replace(".md", ".json")
        with mock.patch.object(providers, "_dispatch",
                               _fake_dispatch({**voters_texts, "glm-5.2": "WINNER: B"})):
            new_md = engine.resume(js_path)
        js = json.load(open(new_md.replace(".md", ".json"), encoding="utf-8"))
        # у дожатого голоса должна сохраниться meta, и его голос учтён в таблице
        glm_key = [k for k in js["answers"] if "glm" in k][0]
        self.assertIn("meta", js["answers"][glm_key])
        tally = next(b["md"] for b in js["extra_blocks"])
        self.assertIn("голосов учтено: 3", tally)

    def test_resume_bad_state_path_friendly_exit(self):
        with self.assertRaises(SystemExit):
            engine.resume(os.path.join(self.tmp, "no-such.json"))

    def test_finalize_never_overwrites_same_second(self):
        with mock.patch.object(providers, "_dispatch",
                               _fake_dispatch(self._fusion_answers())):
            p1 = modes.run_fusion("вопрос", panel="budget", ground=False, lang="ru")
            p2 = modes.run_fusion("вопрос", panel="budget", ground=False, lang="ru")
        self.assertNotEqual(p1, p2)
        self.assertTrue(os.path.exists(p1) and os.path.exists(p2))

    def test_stats_jsonl_written(self):
        with mock.patch.object(providers, "_dispatch",
                               _fake_dispatch(self._fusion_answers())):
            modes.run_fusion("вопрос", panel="budget", ground=False, lang="ru")
        lines = open(os.path.join(self.tmp, "_stats.jsonl"), encoding="utf-8").read().splitlines()
        self.assertEqual(len(lines), 2)
        rec = json.loads(lines[0])
        self.assertEqual(rec["kind"], "fusion")
        self.assertTrue(rec["ok"])
        self.assertEqual(rec["rung"], 0)


if __name__ == "__main__":
    unittest.main()
