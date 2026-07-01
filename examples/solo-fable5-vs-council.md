# Experiment: solo Fable 5 vs the council, same red-team task

Claude Fable 5 shipped this week. Everyone is testing it solo, so: does a $0.04
council of non-frontier rival models still add anything on top of the strongest
model available?

## Method (and its limits - read these first)

- Target: `examples/launch-post-v1.md` - the identical text both sides attacked.
- Council run: 5 voices (Grok 4.3, GPT 5.4, Kimi k2.6, Sonnet 4.6, GLM 5.2),
  3 kill-shots each, $0.04 in API calls. Transcript: `launch-post-redteam.md`.
- Solo run: a FRESH Claude Fable 5 session (empty context, no knowledge of the
  council output), same attack brief, no cap on the number of kill-shots.
  Cost: no extra API call (subscription). Output below, verbatim.
- Caveats: n=1, one target, one domain. The solo model and the judge are the
  same model family - the judge is grading its own sibling. The "who caught
  what" mapping below is judgment-based; both raw transcripts ship in this
  folder so you can re-score it yourself. This is an anecdote with receipts,
  not a benchmark.

## Scoreboard (as mapped by the judge)

| | council (5 models) | solo Fable 5 |
|---|---|---|
| kill-shots produced | 15 (capped 3/voice) | 12 (uncapped) |
| lethal (5/5) | 5 | 2 |
| unique catches | 3 | 4 |
| API cost | $0.04 | $0 extra |

**Shared core** - both independently landed the same five main strikes: the post
is marketing dressed as a community post; the demo output looks fabricated; the
"free judge / $0" framing collapses under pedantry; self-promo / wrong-sub
removal risk; no verifiable proof of life.

**Solo Fable 5 caught, council missed:**
1. Prior art: "this is just Karpathy's llm-council" - the saturated-genre reflex
   downvote. No council voice mentioned it.
2. The core self-contradiction: the premise is "you can't trust any single
   model", the solution trusts a single model as judge - which also sits on the
   attacker panel.
3. The 503-proxy anecdote invites ToS-dogpiling ("you route frontier models
   through a custom proxy?").
4. The persona-to-model mapping (why is Kimi "the operator"?) is arbitrary and
   unexplained - guaranteed first technical question.

**Council caught, solo Fable 5 missed:**
1. The AutoModerator spam-signature: GitHub link + engagement-bait closer is a
   removal *pattern*, not just a style problem (chaos, GLM).
2. The safety black swan: the judge model might refuse to process an
   aggressively adversarial transcript at all (chaos, GLM).
3. The opening line "every model flatters you" *insults the reader's workflow*
   and is factually attackable - the reader starts arguing with sentence one
   (user advocate / Sonnet + logician / GPT, from two different lenses).

**Judge's take:** neither side won clean. Solo Fable 5 was sharper per-shot and
found the deepest single strike (the self-contradiction). The council's spread
of lenses caught operational failure modes (moderation mechanics, safety edge
case, reader psychology) that one brain - even this one - walked past. The final
rewrite used both lists. That is the point of the tool: not "the council beats
the best model", but "the best model plus a council of rivals misses less than
either alone" - and the judge seat is where the strongest model earns its keep.

## Solo Fable 5 output, verbatim

```
KILL-SHOT [5]: The demo output is obviously hand-written marketing copy, not real model output - "2,000 free AI newsletters launched this month" and "your funnel needs 40 hrs/week you don't have" are invented statistics and personal facts no model could know from a one-line prompt. Commenters will screenshot this and note the flagship demo of your anti-hallucination tool is itself a confident hallucination.
KILL-SHOT [5]: The post reads AI-written - polished rhetorical triads, "and here is the trick:", "Judge cost: $0.", and the engagement-bait closer "What idea would you feed to the council first?" r/ClaudeCode in 2026 executes "AI slop launch post" on sight; top comment writes itself: "did the council review this post?"
KILL-SHOT [4]: "This is just Karpathy's llm-council" - multi-model debate/council tools are a saturated genre with a famous prior. The post never acknowledges prior art or says what's different, triggering the instant "seen it 50 times" downvote reflex.
KILL-SHOT [4]: The obvious wrapper attack goes unanswered: "Why five paid API calls when one prompt - 'attack my idea from five hostile perspectives' - to Claude does this for free?" The post asserts model diversity matters but shows zero evidence that cross-family attackers find things one model with five personas doesn't.
KILL-SHOT [4]: Self-contradiction at the core: the premise is "every model flatters you, you don't know whom to trust" - the solution is to trust Claude as final judge, while Claude is also one of the five attackers. The post's own logician persona would rate this 5/5.
KILL-SHOT [4]: "Free judge" / "Judge cost: $0" collapses under pedantry - the judge requires a paid Claude Code subscription, the attackers require a paid OpenRouter key, and the "trick" is literally not building the feature (you paste a file into a chat you already pay for). Title's strongest word is its most attackable claim.
KILL-SHOT [3]: No proof of life: no screenshot, no asciinema, no linked real transcript, no cost-per-run or time-per-run numbers, and (as drafted) a literal `<LINK>` placeholder. Pure prose launch posts with nothing verifiable get skimmed and skipped.
KILL-SHOT [3]: Thin subreddit relevance + self-promo exposure - the tool is a generic multi-model CLI; the Claude Code tie-in (paste transcript, bundled skill) reads as a shoehorn to justify posting here, giving mods an easy removal under promotion rules and readers an easy "wrong sub."
KILL-SHOT [2]: "The day I finished it, my primary proxy was down with 503s" - unverifiable anecdote that also reveals you're routing frontier models through a "custom endpoint" proxy, inviting ToS-violation dogpiling and distrust of the whole ladder.
KILL-SHOT [2]: "Zero-dependency, pure stdlib" leads the pitch but is contradicted one paragraph later by dependence on five external paid APIs plus a provider ladder - a flex nobody asked for, spent on the sentence that should say what the tool actually is.
KILL-SHOT [2]: The persona-to-model mapping "(Grok, GPT, Kimi, GLM, Claude)" is presented as meaningful but is arbitrary and unexplained - why is Kimi the operator? First technical question in comments, no answer in post.
KILL-SHOT [1]: Title is 20 words, buries the noun (a CLI), and reads as clickbait - "then let them tear my ideas apart" promises drama the body's fabricated demo can't cash.

HARDEST QUESTION: Show one real, unedited council transcript where the five rival models caught something that a single "attack this from five hostile perspectives" prompt to Claude missed - and tell us what that run cost in API fees.

MINIMAL FIX: Replace the stylized fake demo with one real, unedited transcript from an actual run (linked gist or screenshot, warts and all) - real output simultaneously kills the fabrication strike, anchors the "AI-written slop" suspicion, and gives the wrapper skeptics something concrete to argue with.
```

Note the solo run's HARDEST QUESTION: it demanded exactly this document.
