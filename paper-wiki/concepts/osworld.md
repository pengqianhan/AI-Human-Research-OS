---
type: Benchmark
title: OSWorld
description: A benchmark for evaluating multimodal computer-use agents on open-ended, real-world desktop tasks executed inside real operating-system environments.
resource: https://arxiv.org/abs/2404.07972
tags:
- benchmarks
- gui-computer-use-agents
- agent-harness-engineering
timestamp: 2026-12-24T00:00:00Z
---

# Definition

OSWorld evaluates computer-use agents on long-horizon, open-ended tasks executed in real desktop-OS environments (file managers, browsers, office applications, and other real software) rather than a simplified simulator, scoring task completion against executable, environment-grounded checks. Its successor line, OSWorld 2.0 (also referenced as OSWorld-Verified in some papers), extends the original task set and evaluation infrastructure. Because it runs real applications rather than scripted mocks, it is a common testbed both for evaluating raw agent capability and for evaluating harness-level mechanisms (memory, verification, workflow guidance) layered on top of a base model.

# Papers

* [RSIAgent](../papers/2609.15364.md) - uses OSWorld 2.0 (0808 offline, 82 tasks) as one of two primary evaluation benchmarks; autonomously-constructed, verifier-gated causal memory raises GLM-5.3/Kimi-K3's partial score from 71.97 to 78.98 and binary accuracy from 37.80 to 42.68, exceeding GPT-6 Astra (72.60) and Claude Opus 5 (70.19) without weight updates.
* [LongHorizon-Harness](../papers/2608.01964.md) - uses OSWorld 2.0 (108 desktop-workflow tasks, official Docker VM infrastructure) as one of three matched-comparison benchmarks for its Manage-Execute-Audit harness, reporting binary and partial accuracy under a hybrid GUI+CLI tool pool where official baselines are GUI-only.
* [UI-Mate](../papers/2608.15930.md) - uses OSWorld-Verified as a primary benchmark for its base training stack (open-weight state-of-the-art general computer-use results) and, via the paired-protocol design of its own new OSWorkerBench, argues OSWorld's instruction-only setup cannot isolate whether a demonstration helps beyond what the instruction alone conveys.
* [RecreationWorld](../papers/2609.22000.md) - cites OSWorld 2.0 as the GUI-operation research line it positions its own hybrid GUI+code recreation task against, and separately uses it as one of five out-of-distribution transfer benchmarks: two model initializations fine-tuned on 35,000 recreation trajectories both finish above their first checkpoint on OSWorld 2.0 alongside four other external benchmarks, evidence the recreation training transfers to a benchmark it was never trained on.
* [AutoGUIWorld](../papers/2610.01215.md) - evaluates on 361 OSWorld tasks (Google Drive tasks excluded) by mean task score with partial credit: fine-tuning Qwen3.5-35B-A3B on image-generated trajectories raises it from 33.0% to 40.8%, with multi-app tasks 12.0 → 20.9 but Chrome tasks 39.0 → 26.0.
* [nanoMuse](../papers/2610.08699.md) - named, with AndroidWorld, MemGUI-Bench, and OS-Harm, as a planned external benchmark for the open personal agent's screen-operating hands; the paper reports no OSWorld results.
* [MiMo-V2.6](../papers/2610.11959.md) - reports OSWorld-Verified at 82.0 (Pro) and 80.8 (Flash), below Claude Opus 5 (83.4), GPT-5.6 Sol (83.0), and Claude Fable 5 (86.0).
* [SoftwareGym](../papers/2610.12611.md) - evaluates on 244 OSWorld tasks from eight application domains with three rollouts per task: Qwen3.5-9B fine-tuned only on synthesized-application trajectories goes from 41.39% to 56.97% Pass@3 and from 28.40% to 46.77% single-run average, against 61.48% and 48.06% for matched-size training on OSWorld-application trajectories.
* [AgentSWE](../papers/2610.13361.md) - one of five Optimization targets: coding agents edit a screenshot ReAct starter against 10 development instances and are scored on 25 held-out ones; starters score 0 to 16 and candidates 4 to 16, gap closure ranges from -9.1 to 12.0, and no run differs significantly from its starter.
* [OpenGCUA](../papers/2610.22200.md) - the 82-task offline subset of OSWorld-v2 v2.1 (26 internet tasks excluded) for all comparisons, scored by mean partial score and full success with the latest attempt per task kept; its full design lifts eight frozen models from 45.3 to 64.9 mean partial score (GPT-6 Astra 67.1 to 75.7, GLM-5.3-Flash 29.6 to 64.9) against batched GUI-only actions.
* [MAI-Gym](../papers/2610.20939.md) - OSWorld-Verified (361 tasks, 100-step limit) is a Task-OOD headline benchmark: MAI-Gym-9B reaches 76.2% from 41.8% for the Qwen3.5-9B base, above UI-Venus-2-9B (70.8%) and within 2.5 points of GPT-5.5; OSWorld 2.0 (108 tasks, 500-step limit) is an Env-OOD test at 3.7 binary and 11.3 partial. Half its 2,000 released tasks are synthesized in OSWorld environments.
* [CarryOn](../papers/2610.18784.md) - full OSWorld 2.0 set (v2026.08.08, 500 steps, partial and binary scores): its context runtime lifts a reproduced Claude Opus 4.7 (max) baseline from 43.9/15.7 to 49.7/19.4 at 35.9% lower cost per task, and lists published results for seven other configurations from the OSWorld 2.0 paper.
* [Hybrid Computer Use](../papers/2610.41432.md) - main evaluation: OSWorld 2.0 full set (108 tasks, 0808) at 72.37 Partial with GPT-6 Astra and 35.19 Binary with Claude Opus 5, and OSWorld 1.0 for ablations and a four-model comparison against CUA Driver.
* [GUI-JEV](../papers/2611.35786.md) - OSWorld-Verified with an external writer for typed text: 62.33 against 63.40 for Qwen-CUA at 2.72 times the speed and 23.23 points above the same-backbone base model; OSWorld-G grounding 75.58; introduces OSWorld-JEV, 129 typing-free tasks, as a complement.
* [OS-Omni](../papers/2611.34232.md) - a cross-platform successor to the single-desktop OSWorld setting, with 300 v1 tasks across six platforms and persistent service state.
* [MiniSkydive](../papers/2612.35593.md) - OSWorld-Verified, 360 tasks at a 30-step limit: 47.5% average score with DeepSeek-V4.1-Flash, against 47.2% for a reasoning agent and 19.4% for the real-time agent Freefall on the same backbone.
* [Agent-Venus](../papers/2612.39625.md) - OSWorld-Verified at 85.9 (125B) and 83.1 (35B) from 74.2 and 61.2 for the base models, with 38.1% and 65.2% fewer generated tokens; OSWorld 2.1 at 70.4 and 68.5, where harnesses differ and some baselines come from another team's model card.

# Notes

Results across these papers are not directly comparable: RSIAgent and LongHorizon-Harness both use the 0808-offline OSWorld 2.0 split but different backbone models, tool pools (RSIAgent's code-as-policy harness vs. LongHorizon-Harness's hybrid GUI+CLI pool), and mechanisms under test (frozen causal memory vs. an externalized Manage-Execute-Audit state layer), so neither paper's reported gain isolates the other's contribution. UI-Mate uses the OSWorld-Verified variant rather than 2.0, and its own stated motivation for introducing OSWorkerBench is precisely that OSWorld's instruction-only task format cannot measure what a same-task demonstration adds — a limitation this wiki's other two OSWorld-using papers do not address, since neither evaluates demonstration-conditioned performance. RecreationWorld's use is different in kind from all three papers above: rather than reporting a single-point OSWorld 2.0 score for a fixed mechanism, it tracks OSWorld 2.0 performance across two training checkpoint sweeps to evidence transfer from a differently-structured source task (application recreation) — its own paper is explicit that the resulting score trajectories are "not uniformly monotonic," so the OSWorld 2.0 numbers should be read as "finished above the first checkpoint," not as a smooth improvement curve.

SoftwareGym's headline numbers are Pass@3, task-level success across three rollouts at temperature 1, on a 244-task subset. They are not comparable with the single-run or partial-credit scores above; its own appendix gives single-run averages, which are several points lower (Seed 2.1 Pro is 79.51% Pass@3 and 70.41% as a three-run average).

OpenGCUA and RSIAgent both use an 82-task offline OSWorld 2.0 split but different versions (v2.1 against 0808) and different harnesses: OpenGCUA's GPT-6 Astra scores 67.1 (batched GUI) and 75.7 (full design) in its own harness, while RSIAgent quotes 72.60 from official reports. OpenGCUA reports selected single runs without variance and keeps the latest attempt per task, not the best, so its numbers are best compared within its own tables.

MAI-Gym's OSWorld-Verified result is in-environment: its RL tasks are synthesized inside OSWorld environments, though no benchmark task is used, and most of its baselines come from published reports run in other harnesses. Its OSWorld 2.0 figures (3.7/11.3 for MAI-Gym-9B, 20.3/54.8 for Claude Opus 4.8) use all 108 tasks with a 500-step limit, unlike the 82-task offline splits that OpenGCUA and RSIAgent report.

CarryOn quotes Claude Opus 4.8 (max) at 18.5 binary and 49.3 partial from the OSWorld 2.0 paper's published 500-step results, while MAI-Gym's note records 20.3/54.8 for Claude Opus 4.8 on all 108 tasks at 500 steps. The two notes do not establish why the figures differ, so comparisons with Claude Opus 4.8 on OSWorld 2.0 should name their source. CarryOn's own like-for-like comparison is with its reproduced Claude Opus 4.7 baseline (43.9 partial).
