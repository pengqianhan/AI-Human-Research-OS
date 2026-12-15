---
type: Benchmark
title: SWE-bench Pro
description: An enterprise-software-engineering benchmark evaluating coding agents on repository-level tasks across multiple real codebases.
resource: https://arxiv.org/abs/2608.23041
tags:
- benchmarks
- software-engineering
- coding-agents
- agent-harness-engineering
timestamp: 2026-12-15T00:00:00Z
---

# Definition

SWE-bench Pro evaluates coding agents on enterprise-style, repository-level software-engineering tasks spanning multiple real codebases, distinct from SWE-bench Verified's GitHub-issue-resolution framing. As used in this wiki, it spans at least three repositories (Ansible, Flipt, Element-web) with tasks scored against a SWE-agent-framework baseline.

# Papers

* [MemoHarness](../papers/2607.14159.md) - uses SWE-Bench Pro as a secondary cross-dataset transfer target: a harness trained on Terminal-Bench transfers to SWE-Bench Pro with a +0.059 gain, one of the selective-transfer results in the paper's cross-dataset study.
* [AutoSaddler](../papers/2608.23041.md) - uses SWE-Bench Pro as one of three primary training/evaluation benchmarks (96 Ansible + 85 Flipt + 56 Element-web tasks), automatically optimizing a SWE-agent base harness from 37.3% to 46.9% Pass@1, ahead of both GEPA (42.5%) and Meta-Harness (35.3%).
* [One to More, More to One](../papers/2609.23377.md) - primary benchmark as the audited 618-of-731-task subset Pro-618 (excluding 113 tasks flagged by a public determinacy audit plus one OpenAI-documented prompt-test mismatch), split by repository domain into Pro-A/B/C = 221/201/196 for per-category see-saw analysis; final MOPD student reaches 58.04% (base 52.64%).
* [TraceDance](../papers/2609.33295.md) - cited, not run: GPT-5.6-Sol's higher reported SWE-bench Pro score than DeepSeek-V4-Pro and GLM-5.2 is contrasted with its failure to outperform either model on TraceDance's behavior benchmarks (27.2% vs. 29.3% and 28.6%, within one rank group), as evidence that task completion and in-execution behavior rank models differently.
* [Raven](../papers/2609.33439.md) - Raven-Code resolves 15 more of the 731 tasks than Claude Code with the same Qwen3.8-27B backbone, with patches generated without network access and graded by the official grader in the authors' internal AgentEval containers.
* [MiMo-V2.6](../papers/2610.11959.md) - released 9B model (avg@3): 32.0 base, 44.6 after distillation SFT, 47.6 after RL; the seven-harness mean is 27.5, 44.4, and 46.5 after multi-harness RL.
* [Doc2Harness](../papers/2610.20344.md) - cited, not run: an example of software-engineering benchmarks that judge output with the task's unit tests, a criterion the paper argues does not transfer to harnesses, where one feature can be built many ways and the harness cannot finish a downstream task alone.
* [Self-HPO](../papers/2610.22791.md) - out-of-distribution benchmark on the public set (642 tasks) after Python-only training: 58.3% to 65.2% (Self-HPO) and 66.0% (Opus 4.8 proposer), while SFT on Opus 4.8 trajectories falls to 49.1%.
* [RepoFactory](../papers/2611.21152.md) - transfer check for repository-generation SFT: Qwen3.5-35B-A3B goes from 42.4 to 47.6 under a Claude Code harness.
* [ArtRL](../papers/2612.21970.md) - held-out transfer test for terminal-trained policies: 57.2% at 9B against 54.1% for fixed-task RL and 40.3% for the base model.

# Notes

The two papers use SWE-Bench Pro differently and are not directly comparable: MemoHarness measures how well a harness *trained elsewhere* (on Terminal-Bench) transfers to SWE-Bench Pro, while AutoSaddler trains and evaluates a dedicated harness directly on SWE-Bench Pro's own training split. AutoSaddler's 46.9% Pass@1 is not a transfer number and should not be read as directly beating MemoHarness's +0.059 transfer delta, since the two report different quantities (absolute accuracy of a dedicated harness vs. a transfer gain over an untrained-on-this-benchmark base).
