---
type: Topic
title: Agent test-time scaling
description: Papers about spending more inference-time compute on one agent task (more candidate actions or trajectories, stronger verification, or more improvement rounds) and about when that compute turns into higher task success.
tags:
- test-time-scaling
- verification
- agent-evaluation
- long-horizon-agents
timestamp: 2026-12-23T00:00:00Z
---

# Scope

This topic tracks how extra compute at inference time, on a single task, raises an agent's success. It covers four levers: more candidates per step (action scaling), more complete trajectories with a selector (parallel trajectory scaling), refinement runs conditioned on earlier attempts (sequential scaling), and more improvement rounds inside one run (budget scaling). It also covers the verifiers that decide which candidate wins, and the cost accounting needed to compare levers. Weight updates belong to [Agent fine-tuning](agent-fine-tuning.md) and persistent changes to skills or harnesses to [Agent self-evolution](agent-self-evolution.md); papers appear here when they measure how success changes with inference budget.

# Papers

* [LLM-as-a-Verifier](../papers/2607.05391.md) - scales the *selector* for parallel trajectories: a training-free verifier scored from the expectation over score-token logits, scaled by granularity, repeated evaluation, and criteria decomposition, with a probabilistic pivot tournament that keeps best-of-N selection affordable.
* [AREX-2](../papers/2609.38288.md) - scales *rounds within one task*: defines self-improvement as best-so-far score rising with the round budget, splits it into gain per round and number of productive rounds, and trains the model on long improvement trajectories so later rounds stay productive.
* [Mid-Harness](../papers/2609.39982.md) - scales *actions within one trajectory*: samples several candidate actions per step and verifies them before execution at the model-harness boundary, and shows this composes with Best-of-T and Sequential Refine at lower estimated token cost than more trajectories alone.
* [RSIGame](../papers/2609.39045.md) - scales *development rounds within one task* and measures the scaling curve directly (Figure 3, 40 GameCraft-Bench tasks): under the same per-round budget, Play2Code plateaus or regresses as rounds are added while RSIGame keeps converting rounds into quality, and the gain splits into a local explore-diagnose-improve loop that is volatile on its own and a global monitor that retains the best checkpoint and stops at saturation, matching much longer fixed-budget runs with fewer rounds.
* [Harness²](../papers/2610.14224.md) - scales *harness edits for one task*: parallel recursion composes from k candidates of each scope and their runs, sequential recursion chains k edit steps; both rise monotonically from k = 1 to 5 on WorkBuddy-Bench Code and Office (parallel 76.5 to 80.8 and 79.5 to 83.4), while per-task revision without probes and retrieval memory gain less or inconsistently.
* [What Does Multi-Turn RL Really Improve](../papers/2611.06483.md) - separates *sampling breadth* (K trajectories) from *interaction depth* (T turns per trajectory) in Pass@(K,T), and shows RL's advantage over the base model needs a large T even at k = 8; shrinking T can reverse it.
* [CompoundingKernel](../papers/2611.19230.md) - in parallel kernel search, throughput rose 3.6x when one warm restart took builds out of the GPU lock, and an LLM controller beat a coded UCB tree on 35 of 38 problems at equal wall time by making 2.4x as many correct attempts, not by better picks; the report puts the limit on scale at reliable measurements per hour, not agent count.
* [Toy Challenge](../papers/2612.26079.md) - raising reasoning effort from low to high lifts overall success by 5.6 to 25.2 points across six models but removes 30.2% of remaining failures on visible-cue tasks against 18.5% on exploration and rule-induction tasks; the top model leads while writing the fewest tokens per step (126).
* [SMAT](../papers/2612.34628.md) - compares one collaborating team with pass@k and Union@k of independent runs at matched cost; doubling independent FFmpeg runs from 8 to 16 adds under one point, while the team reaches 48.67%.
* [Decentralized Agent Swarms](../papers/2612.31265.md) - scales the number of agents at a fixed time horizon; eight agents gain about 10 points on two-hour ProgramBench but little or nothing over one agent on NL2RepoBench, while making 14.1 to 60.0 times as many model calls.

# Synthesis

The three papers spend compute at different points of one run. LLM-as-a-Verifier waits until trajectories are complete and picks the best; Mid-Harness intervenes before every action, so a bad command never reaches the environment; AREX-2 gives one agent many rounds and makes the model itself responsible for using them. They agree that generation is rarely the bottleneck. LLM-as-a-Verifier cites a 98.9% oracle Pass@K on Terminal-Bench V2, and Mid-Harness shows a frontier verifier raising TMAX-9B from 50.00% to 68.03% on the same generator's samples. Both conclude that the selector decides how much of that headroom is realized: Mid-Harness finds that extra candidates barely help under a weak listwise self-verifier, and that pairwise comparison, LLM-as-a-Verifier's own tournament format, works best. The two connect directly, since Mid-Harness reuses LLM-as-a-Verifier's pivot tournament for actions and its trajectory selector for composition.

AREX-2 locates the bottleneck elsewhere: in whether the policy can keep turning rounds into progress. On Frontier-CS, its trained model is still gaining in the fifth hour while two baselines plateau within two to three hours, and its BrowseComp accuracy keeps rising with turns even with no correctness feedback. The verifier-centric papers instead keep the generator fixed. The levers can therefore stack: Mid-Harness's composed results already show action and trajectory scaling adding up, but no paper here has combined a trained long-horizon policy with per-action verification.

Cost reporting differs across the three. Mid-Harness reports idealized parallel latency, verifier tokens, and reference-priced dollars; LLM-as-a-Verifier states its tournament's cost as O(Nk²) comparisons rather than O(N²); AREX-2 reports budgets in hours and turns. A shared cost unit would be needed to say which lever is cheapest for a given gain.

Harness² adds another lever to this topic's four: compute spent on the harness for this one task. Parallel recursion widens the pool of candidate harnesses and their runs, and sequential recursion deepens a chain of edits, the harness analogue of AREX-2's rounds. Both rise monotonically from k = 1 to 5 on WorkBuddy-Bench, while Harness Scaling (per-task revision without probes) regresses between k = 2 and 3 and ReasoningBank's memory-aware scaling fluctuates. Like LLM-as-a-Verifier and Mid-Harness it ends with a selector over complete outputs, and its failure analysis repeats their lesson that selection is where gains leak: one case picks a 55-point output over a 95-point one. It reports cost as total tokens, a fourth unit beside the three already used here.

What Does Multi-Turn RL Really Improve adds an interaction with training to this topic's levers. More turns per trajectory is worth more to an RL-trained policy than to its base model, and at small T the order can flip, so a budget curve depends on how the weights were trained and not only on the task. This fits AREX-2's finding that training changes how long extra rounds stay productive, though AREX-2 trains on improvement trajectories and this paper on task success (reader connection). Mid-Harness's verifiers are weakest on late, state-dependent steps, which is where the RL policy here gains its edge, so combining them could be complementary or redundant, and no paper here has tested it (reader inference).

[Toy Challenge](../papers/2612.26079.md) varies a lever the other papers here hold fixed: reasoning per step rather than candidates, trajectories, or rounds. More thinking per step helps least where the agent must gather new evidence by acting, so for exploration and rule induction, compute spent on more or better-chosen interaction (probing, resetting, verifying) may matter more than longer deliberation; the paper does not test that alternative (reader inference).

[SMAT](../papers/2612.34628.md) adds collaboration as a lever: compute goes to agents that build on each other's work inside one attempt. Its reference point, Union@k, needs no selector and credits every partial success, so it is a stronger bar than the best-of-k results above. The team clears it on four of five tightly coupled programs. On largely sequential Terminal-Bench tasks the gain over pass@k is small (2.98 points), which fits the idea that collaboration pays when work can be divided (reader inference).

[Decentralized Agent Swarms](../papers/2612.31265.md) is a caution about the collaboration lever. It fixes time, not compute, and still finds little gain on several benchmarks, and its headline percentages start from a one-agent swarm that already scores below the plain agent. A matched-compute reference such as SMAT's Union@k is what would tell collaboration apart from simply spending more (reader observation).

# Open Questions

* At a matched token or dollar budget, which lever gives the most success on the same benchmark: more actions per step, more trajectories, more rounds, or more reasoning effort for a single candidate? Mid-Harness lists the last comparison as untested.
* Does a policy trained for long-horizon improvement (AREX-2) still benefit from per-action verification (Mid-Harness), or does training absorb the gain verification provides?
* Verifiers err most on later, state-dependent steps (Mid-Harness: 68.13% teacher agreement at turns 1-4 against 54.07% at turns 17-32). Can verification effort be spent adaptively on irreversible or environment-changing actions, and how much of the gain does that keep?
* AREX-2's decomposition into gain per round (r̄) and productive rounds (T*) is defined but not estimated. Can it be measured for verifier-based methods too, so that "keeps improving with budget" becomes a comparable number across papers?
* RSIGame's development-time scaling depends on a monitor that can compare whole builds without the benchmark's rubric. AREX-2 and Mid-Harness use verifiers tied to the task's own success signal. When no cheap external verifier exists, how much of round-level scaling survives with a proxy monitor, and how should the proxy be audited (RSIGame uses a 20-task free-play study) before its best-checkpoint decisions are trusted?
* At matched tokens, does editing the harness for a task (Harness²) beat sampling more trajectories under the original harness with the same selector? The paper specifies a Best-of-k baseline but reports no number for it in the text or tables.
* If RL-trained policies need more turns to show their advantage, does action verification (Mid-Harness) or best-of-T selection recover that advantage at tight budgets, or does it only help policies trained under tight budgets, as BudgetMix does?
