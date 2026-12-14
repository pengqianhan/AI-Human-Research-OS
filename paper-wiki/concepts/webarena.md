---
type: Benchmark
title: WebArena
description: Self-hosted realistic web environment of 812 long-horizon tasks across e-commerce, shop admin, GitLab, Reddit-style forum, map, and wiki sites, scored by functional evaluators; the standard testbed for browser agents and, through its sites and the smaller WebArena-Lite subset, for web-agent fine-tuning.
resource: https://arxiv.org/abs/2307.13854
tags:
- benchmarks
- web-agents
- browser-agents
timestamp: 2026-12-14T00:00:00Z
---

# Definition

WebArena (Zhou et al., arXiv:2307.13854) hosts fully functional, self-contained websites (an online store, its admin panel, GitLab, a Reddit-like forum, a map, and a wiki) and poses 812 natural-language tasks whose outcomes are checked by programmatic evaluators (exact or fuzzy matches on answers, or checks on the resulting site state). Agents act through a browser interface over the page's accessibility tree or screenshots. Papers in this wiki use the full task set, deterministic subsets, or WebArena-Lite, a smaller subset used for training-focused studies.

# Papers

* [OpenHands](../papers/2407.16741.md) - one of 15 integrated benchmarks; its BrowsingAgent with Claude-3.5-Sonnet reaches 15.5% on the 812 tasks, competitive among zero-shot prompting agents but below trained specialists.
* [Agentic ESOpt](../papers/2608.17310.md) - full-parameter evolution-strategies fine-tuning of Qwen3.5-27B on WebArena-Lite: 29.47% → 36.16% without skills and 33.94% → 36.36% with a Trace2Skill bank, with per-category gains on GitLab, OSS, and Map.
* [EnvHarness](../papers/2608.19880.md) - one of five existing environments it wraps with plug-in components that reshape initial state, rules, or task composition while preserving the original verifier.
* [X-Tree](../papers/2609.32993.md) - offline RL testbed with no environment at training time: 256 skills mined from 7,974 Go-Browse trajectories; Qwen2.5-7B normalized SR on 694 deterministic tasks rises from 18.4 (SFT) to 22.9, with gains concentrated on the procedure-heavy admin, GitLab, and shopping sites.
* [From Traces to Agentic Worlds (Trace2Env)](../papers/2610.06100.md) - source of the Web worldbook: 50 gpt-5.6-sol trajectories on WebArena through the Playwright MCP interface; the simulator is then scored on AgentWorldBench's 200 Web records, 151 of which cannot be linked to a construction task (gain over its no-worldbook runtime +4.21 with gpt-5.6-sol, +5.00 with deepseek-v4.1-flash).
* [MAI-Gym](../papers/2610.20939.md) - one of three web benchmarks in its one-command evaluation (812 tasks, 30-step limit, success rate), beside WebVoyager and OnlineMind2Web; its trained model is evaluated only on mobile and computer benchmarks.
* [AutoVend](../papers/2610.36980.md) - cited among long-horizon benchmarks that lengthen the work toward a defined goal, as opposed to a fixed span of simulated time.
* [RSI-Compass](../papers/2612.18769.md) - WebArena-Verified supplies the DualBrain-Web task: 45 hidden tasks over four containerized sites (shopping, shopping admin, Reddit, GitLab).

# Notes

Scores are not comparable across these papers: OpenHands reports the full 812 tasks with a prompting agent, Agentic ESOpt the WebArena-Lite subset, and X-Tree a normalized SR on 694 deterministic tasks that also credits exact-match tasks when the gold string appears in the output. X-Tree's per-site breakdown is a useful reading of the benchmark itself: gains from procedural structure land on admin, GitLab, and shopping, while Reddit, map, and wiki tasks depend more on query formulation.
