---
type: Dataset
title: CalibForge
description: 5,431 synthesized terminal tasks revised by adversarial solver calibration so that each sits in a solver-relative learnable zone; used as a training-task source for terminal agents.
resource: https://arxiv.org/abs/2608.06352
tags:
- agent-environments
- terminal-agents
- task-synthesis
timestamp: 2026-12-21T00:00:00Z
---

# Definition

CalibForge (arXiv 2608.06352, AweAI Team) is an autonomous terminal-task synthesis system and the dataset it produced. Each candidate task (environment, instruction, verifier tests) is revised using verified solver behavior: multi-solver calibration aims for disagreement within a heterogeneous solver pool, and contrastive calibration aims for strong solvers to pass where weak ones fail. Its abstract reports 5,431 calibrated tasks and models trained on them reaching 32.58% and 47.57% on Terminal-Bench 2.0. According to ArtRL, the public packages carry an environment, instruction, and verifier tests but no reference solution.

# Papers

* [ArtRL](../papers/2612.21970.md) - screens the 5,431 candidates, removing 39.2% as leaked, unfairly graded, or non-reproducible, and samples 1,235 seeds that its coding agents then rewrite online during RL.
* [AutoMaster](../papers/2611.26510.md) - samples 1,000 CalibForge tasks as the terminal training domain for its skill-shaped SFT, evaluated on Terminal-Bench 2.1.
* [Recursive Task Evolution](../papers/2612.10994.md) - compared in Table 1 as a difficulty-calibrating terminal-task synthesizer without learner-guided skill targeting or state reuse.

# Notes

ArtRL's screening suggests that raw CalibForge packages should not be used for RL without a solvability and grading audit: about two in five candidates failed its static and replay checks. The AutoMaster note records only a random sample of 1,000 tasks, with no comparable screen.

# Related

* [Terminal-Bench](terminal-bench.md) - the evaluation that CalibForge-trained agents are usually measured on.
* [Reward hacking](reward-hacking.md) - leaked oracles and weak verifiers in synthesized tasks reward attempts that skip the core work.
