# Kurultai

**A council of rival AI models that attacks your idea - then Claude Code reads the transcript and names what none of them saw.**

Zero dependencies (pure Python stdlib, one folder, any `python3`). Five model families (Grok, GPT, GLM, Kimi, Claude), queried in parallel, each through a provider fallback ladder. The judge step costs no extra API call: it runs in the Claude Code chat you already have open.

## Proof before pitch

Before this repo went public, its own launch post was fed to the council. Five attackers, fifteen kill-shots, five rated lethal:

```
+------------------------------------------------+
| KURULTAI VERDICT · redteam · 5 voices          |
| kill-shots: 15 · max: 5/5 (rival)              |
| severity: 5/5 x5 · 4/5 x6 · 3/5 x4             |
| top: Title + first sentence is pure self-c...  |
| survival: draft DOA - rewritten as evidence    |
+------------------------------------------------+
```

Grok: *"pure self-congratulatory bait."* Kimi: *"You brought a landing page to a workshop."* Sonnet caught that the draft's sample output looked *"cherry-picked and unnaturally clean."* The post was rewritten from scratch around their verdict.

The full transcript is in [`examples/launch-post-redteam.md`](examples/launch-post-redteam.md) - model outputs unedited; the judge section, the card's survival line and an intro note were added by the chair (Claude Code), which is the designed workflow. The provider column of its run-stats table shows the ladder rerouting mid-run (the raw console log with the `http 503` fallback notes is [next to it](examples/launch-post-redteam-console.txt)). Total attacker cost: $0.04.

Bonus experiment: a fresh solo Claude Fable 5 session got the same attack brief as the council. Neither won clean - solo found 4 strikes the council missed, the council found 3 solo missed. Scoreboard, caveats and both raw outputs: [`examples/solo-fable5-vs-council.md`](examples/solo-fable5-vs-council.md).

## Quickstart

One key is enough (OpenRouter alone covers every default model; Perplexity alone covers only part of the panels - it is a grounding and fallback rung):

```bash
cd kurultai                             # after git clone / download
export OPENROUTER_API_KEY=sk-or-...     # or put it in .env (see .env.example)
python3 council.py doctor               # who's alive
python3 council.py "should I extract this into a library or keep it in the app?"
```

A bare argument means **redteam** - the default mode: five lenses (logician, hostile competitor, operator, user advocate, chaos agent) strike your idea with severity-rated kill-shots, and each must propose the minimal fix that defuses its worst strike. Top strikes print to the terminal; the full transcript lands in `runs/` as `.md` + `.json`.

## The judge step

The script deliberately does **not** call a judge model. Every transcript ends with a structured verdict template:

> **Consensus** · **Contradictions** · **Partial coverage** · **Unique insights** · **Blind spots** (what NOBODY on the panel saw) - then a hard synthesis.

Open the transcript in [Claude Code](https://claude.com/claude-code) and it fills the verdict in chat - no extra API call; synthesis runs on the subscription you already pay for. A bundled skill (`.claude/skills/kurultai/`) makes it one step: type the question, Claude convenes the council, waits, judges. The template is plain markdown, so any capable chat works as the chair.

## Is this just another LLM wrapper?

Partly, yes - it calls models. The orchestration is the argument:

- Personas simulated by ONE model share that model's priors; rival **families** disagree for real. (In the example transcript, GPT and Grok land different 5/5 strikes on different grounds.)
- The numbers are computed by **code** from parsed output, not narrated by a model playing all the parts: severity spreads, confidence medians in debate, duel tallies in tournament.
- Debate rounds are anonymized and rotated against anchoring; tournament duels alternate presentation order so position bias cancels out.
- A dead provider never kills a run: per-model ladder `custom endpoint -> Perplexity -> OpenRouter`, retries on 429/5xx, and `resume` re-asks silent models into a new revision (transcripts are append-only, originals never touched).

If family diversity doesn't matter for your question, a single-model persona sim is genuinely cheaper. This tool is for when it does.

## The other four modes

```bash
python3 council.py debate "ship a free tier?" decision 2   # anonymous argument, N rounds,
                                                           # confidence median tallied by code
python3 council.py fusion question.md quality              # independent panel + web grounding (Sonar)
python3 council.py tournament options.md                   # 2-6 options fight pairwise duels, panel votes
python3 council.py delphi "how many users churn in month 1?" 2   # Delphi-method numeric estimates
```

Service: `doctor` (which providers are alive), `resume runs/<run>.json` (re-ask only the silent models), `stats` (how often each provider rescued a call), `voices` (voices, presets, ladders).

## Cost honesty

Attackers cost real API money. Every transcript includes a per-voice table: provider used, time, tokens in/out, estimated price (rates are editable in `forge.json`). Typical runs: redteam a few cents, 5-voice 2-round debate tens of cents. The judge adds nothing on top of your existing subscription.

## Setup details

Keys are read from environment variables, then `.env` in the current directory, then `.env` next to `council.py` (see [`.env.example`](.env.example)):

- `OPENROUTER_API_KEY` - recommended; the safety net for every default model
- `PERPLEXITY_API_KEY` - optional; second rung + web grounding for `fusion`
- `FORGE_CUSTOM_BASE_URL` + `FORGE_CUSTOM_API_KEY` - optional first rung: any OpenAI-compatible endpoint (your proxy, vLLM, LiteLLM, Ollama's compat API)

Optional `forge.json` next to `council.py` overlays everything: language (`en`/`ru` - all prompts, personas and judge templates ship in both), custom voices and presets, ladders for your own models, prices, parallelism. Example:

```json
{
  "lang": "en",
  "voices": { "pirate": { "model": "grok-4.3", "temp": 0.9,
              "role": {"en": "Pirate"}, "story": {"en": "You are a pirate. Argue accordingly."} } },
  "presets": { "crew": { "voices": ["pirate", "critic", "humanist"], "rounds": 2 } },
  "ladder": { "my-model": [["custom", "my-model-id"]] }
}
```

Requires Python 3.8+. Windows: works under `py -3` / WSL; colors auto-disable when output is not a TTY.

## Anatomy

```
council.py        CLI entry (bare argument = redteam)
forgecore/
  config.py       keys, forge.json overlay, i18n strings, prices
  providers.py    raw HTTP, the provider ladder, retries, doctor
  voices.py       personas, presets, prompts, judge templates (en/ru)
  engine.py       parallel rounds, transcripts, resume, stats
  modes.py        redteam / debate / fusion / tournament / delphi
tests/            pure-logic unit tests, no network: python3 -m unittest discover -s tests
examples/         the launch-post red-team run: input, transcript, console log
runs/             your transcripts (append-only, gitignored)
```

## License

MIT. See [LICENSE](LICENSE).
