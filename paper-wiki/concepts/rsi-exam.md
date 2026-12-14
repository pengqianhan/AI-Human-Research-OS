---
type: Benchmark
title: RSI-Exam
description: Benchmark of research tasks in which an agent has up to 12 hours to improve a working method and a sealed verifier re-runs the submission once on hidden inputs, scored on a scale where the starter is 0, a measured reference 60, and a justified ceiling 100.
resource: https://arxiv.org/abs/2612.12838
tags:
- benchmarks
- recursive-self-improvement
- ai-research-automation
- long-horizon-agents
timestamp: 2026-12-14T00:00:00Z
---

# Definition

RSI-Exam (version 1.0, arXiv:2612.12838) is a benchmark of 80 research tasks in six domains, 35 public and 45 private. In each task an agent starts from a method that already works and has up to 12 hours to improve it, using a self-check on visible inputs. A separate verifier then executes the submitted method once on hidden inputs, so the score measures whether the improvement generalizes. Scores are reported on a common scale on which the starter scores 0, a measured reference solution 60, and a justified ceiling 100. The paper frames this as a component capability of recursive self-improvement: the model-harness system is held fixed and the artifact it improves is scored.

# Papers

* [RSI-Exam 1.0](../papers/2612.12838.md) - the benchmark paper; the best of 19 model-harness systems scores 48.7 out of 100, and every system scores lower on hidden than on visible inputs.
* [TerminalHorizon](../papers/2610.13166.md) - runs four 12-hour RSI-Exam case studies comparing a base and a fine-tuned model; which benchmark version it used was not checked.
* [RRSI](../papers/2609.24972.md) - cites RSI-Exam as one framing of recursive self-improvement in its related work.
* [RSI-Compass](../papers/2612.18769.md) - classes RSI-Exam 1.0 as a benchmark of a fixed research system, with full marks for long-horizon tasks and audited isolation and none for self-improvement.

# Related

* [RE-Bench](re-bench.md) - the earlier improve-a-working-solution benchmark that RSI-Exam cites and extends with hidden-input scoring.
* [Reward hacking](reward-hacking.md) - RSI-Exam audits every rollout for it and scores rule-breaking submissions zero.
