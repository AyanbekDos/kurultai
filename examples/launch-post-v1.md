Target: this is a draft Reddit launch post for r/ClaudeCode. Attack the POST (hook, credibility, structure, what will get it downvoted or removed), not just the product.

---

TITLE: I made Claude Code the free judge of a council of rival AI models - then let them tear my ideas apart

BODY:

Every model flatters you. Ask Claude to critique your plan and you get three polite nits. Ask GPT and you get three confident answers that contradict Claude's. You end up not knowing whom to trust.

So I stopped asking one model. Kurultai is a zero-dependency Python CLI (pure stdlib, one folder, no pip install) that convenes five attackers from rival model families - a logician, a hostile competitor, an operator, a user advocate, and a chaos agent (Grok, GPT, Kimi, GLM, Claude) - and lets them strike your idea with rated kill-shots:

    python3 council.py "I want to launch a paid AI newsletter"

    [5/5] rival: 2,000 free AI newsletters launched this month; your moat is a feeling.
    [4/5] operator: your funnel needs 40 hrs/week you don't have.
    [4/5] logician: "paid" and "growth" goals contradict at your list size.

Each attacker must also give the minimal fix that defuses its worst strike. Then the transcript ends with a judge template - and here is the trick: the script never calls a judge API. You open the transcript in Claude Code, and the subscription you already pay for fills in the verdict: what the attackers agree on, where they contradict each other, and what NONE of them saw. Judge cost: $0.

Under the hood, every model runs through a provider ladder (custom endpoint -> Perplexity -> OpenRouter), so a dead provider never kills a run - the day I finished it, my primary proxy was down with 503s and the council just rerouted mid-flight. Silent models get re-asked later with `resume`, which writes a new revision instead of touching the original transcript.

One OpenRouter key is enough to start. A bundled Claude Code skill makes the whole loop one step: type the question, Claude convenes the council, waits, and judges.

MIT, on GitHub: <LINK>

What idea would you feed to the council first?
