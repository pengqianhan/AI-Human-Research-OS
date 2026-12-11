---
type: Benchmark
title: SWE-bench Verified
description: A human-validated subset of SWE-bench that evaluates agents on resolving real GitHub issues in open-source repositories.
resource: https://www.swebench.com/
tags:
- benchmarks
- software-engineering
- llm-agents
timestamp: 2026-12-11T00:00:00Z
---

# Definition

SWE-bench evaluates coding agents on resolving real GitHub issues from open-source Python repositories, with success judged by the repositories' own test suites. SWE-bench Verified is the human-validated subset in which each task was checked to be solvable and correctly specified, making it the most commonly reported split for agent comparisons.

# Papers

* [Decentralized Multi-Agent Systems with Shared Context](../papers/2606.10662.md) - DeLM reports its main software-engineering results on SWE-bench Verified, with gains up to 10.5 percentage points over the strongest baseline at roughly half the cost per task.
* [LLM-as-a-Verifier](../papers/2607.05391.md) - selects among a heterogeneous three-model candidate pool (Claude Opus 4.5, Gemini 3 Flash, MiniMax M2.5) via its Probabilistic Pivot Tournament, reaching 78.2% and outperforming every individual model's own Pass@1.
* [Code2Skill](../papers/2609.05571.md) - uses SWE-bench Verified as one of eight evaluation benchmarks for CodeSkillBank; all nine protocol-matched model/reasoning-mode pairs improve with retrieved code-derived skills, the most consistent per-benchmark result in the paper's main sweep.
* [RRSI](../papers/2609.24972.md) - out-of-distribution target for a harness evolved only on Terminal-Bench 2.1: +1.8 (82.0 → 83.8) with Claude Opus 4.8 and +2.2 (76.8 → 79.0) with Gemini 3.5 Flash, never scored during search.
* [ZGCM-1](../papers/2609.13356.md) - appendix diagnostic on a fixed internal 50-task subset with mini-SWE-agent v2: 2 of 50 resolved (4.0%).
* [One to More, More to One](../papers/2609.23377.md) - used only to profile benchmark composition with SWE Labeler: 87.0% bug fixes and 86.2% single-file changes, vs. 47.3% bug fixes and 59.2% cross-module changes in SWE-bench Pro.
* [Raven](../papers/2609.33439.md) - Raven-Code leads by 0.6 points with DeepSeek-V4-Flash and 1.2 with Claude Opus 4.8 (3 and 6 of 500 tasks), with network access allowed during generation; separately, the reused HarnessBank results improve held-out Pass@1 by 5.1 points on a 26-task test split, which does not pass that paper's paired-gain criterion.
* [Mid-Harness](../papers/2609.39982.md) - transfer check on the 50-task Verified Mini subset with TMAX-9B: per-step action verification moves Pass@1 from 46.67% to 48.67% and Pass@3 from 54.00% to 62.00% (distilled verifier).
* [MiMo-V2.6](../papers/2610.11959.md) - evaluates the released 9B model (avg@3): Qwen3.5-9B 60.0, MiMo-V2.6-Distill-Qwen-9B 61.1 after SFT and 66.2 after single-harness RL; across seven harnesses the mean is 53.1, 62.3, and 65.7 after multi-harness RL, with gains on the three held-out harnesses.
* [Self-HPO](../papers/2610.22791.md) - primary benchmark (mean of three runs): Qwen3.5-35B-A3B rises from 61.0% to 69.5% with Self-HPO and 71.6% with an Opus 4.8 proposer, against 67.5% for RL alone and 65.2% for self-proposed harness search alone.
* [The Last Mile to the Real World (HEELO)](../papers/2611.07461.md) - near ceiling for Dev-Primitives (97.0% with GPT-5.6 Sol against 96.2% for mini-SWE-agent); a 100-task sample tests per-task Harness Primitives (80.5% Pass@1 against 79.0% for Codex).
* [RepoFactory](../papers/2611.21152.md) - transfer check for repository-generation SFT: Qwen3.5-35B-A3B goes from 65.8 to 72.2 under a Claude Code harness.
* [Maco-RL](../papers/2611.34703.md) - all 500 tasks with an adapted SWE-Agent, one attempt: 67.4 to 68.6 for Qwen3.5-27B (interval includes zero) and 70.2 to 79.0 for Qwen3.8-27B; reports an agent using `git show` to retrieve a task's fix.
* [Spec2Repo](../papers/2612.13254.md) - cites an audit of SWE-bench Verified in which 35.5% of examined problems had tests enforcing implementation details and 18.8% had tests checking unstated behavior.
* [Nanolize](../papers/2612.10354.md) - does not evaluate on it; cites a token-consumption analysis (Bai et al., 2026) finding that repeated file inspection accounts for substantial input-token use on SWE-bench Verified, as motivation for shrinking repositories.
* [TokenEconomizer](../papers/2610.22732.md) - draws 199 of its 277 SWE-Bench stream tasks and all 60 cost-profiling tasks from the Verified split, run in base-commit order within six repositories.
