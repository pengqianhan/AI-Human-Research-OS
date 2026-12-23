---
type: Benchmark
title: Harness-Bench
description: Benchmark that runs several agent harnesses across several models on shared sandboxed workflow tasks, to measure how much of an agent's performance comes from the harness and not the model.
resource: https://arxiv.org/abs/2605.27922
tags:
- benchmarks
- agent-harness-engineering
- harness-effects
- desktop-workflows
timestamp: 2026-12-23T00:00:00Z
---

# Definition

Harness-Bench ("Harness-Bench: Measuring Harness Effects across Models in Realistic Agent Workflows", arXiv:2605.27922) compares harness configurations over multiple model backends under the same task environments, budgets, and evaluation protocol, while keeping each harness's native behavior. Its abstract describes 106 sandboxed offline tasks and 5,194 trajectories, and concludes that capability should be reported for a model-harness pair, not for the model alone.

# Papers

* [WorkX](../papers/2612.36899.md) - cloud-only comparison with Codex on a 300-task suite using GPT-5.6 Sol (high): 71.61 against 68.71, with 10.54% fewer tokens per task.
* [Doc2Harness](../papers/2610.20344.md) - cited for the argument that ability belongs to a model-harness configuration.
* [Recursive Self-Rewrite](../papers/2610.02826.md) - cited among controlled studies of harness effects.

# Notes

Task counts differ between sources: 106 in the abstract of the benchmark paper, 300 in WorkX, which does not explain the difference. Check the version before comparing scores.

# Related

* [Agent harness engineering](../topics/agent-harness-engineering.md)
* [WorkBuddy-Bench](workbuddy-bench.md) - the other suite WorkX reports.
