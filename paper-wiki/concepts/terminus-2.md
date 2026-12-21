---
type: Tool
title: Terminus 2
description: The general-purpose terminal-agent harness from the Harbor framework, widely used as the plain baseline harness on Terminal-Bench and as the starting point that harness-optimization papers modify.
aliases:
- Terminus-2
tags:
- agent-harness-engineering
- terminal-agents
- coding-agents
timestamp: 2026-12-21T00:00:00Z
---

# Definition

Terminus 2 is a general-purpose harness for terminal tasks distributed with Harbor, a framework for evaluating agents and models in container environments. The model issues shell commands, reads their output, and decides how to proceed and when to finish, with relatively little built-in workflow control (no persistent state machine, no external verifier loop). Because it is simple and standard on [Terminal-Bench](terminal-bench.md), papers use it in three roles: as the fixed baseline harness when comparing models, as the starting harness that an optimizer patches, and as a small, readable code base to study harness modification. Terminus-KIRA, a hand-tuned harness from KRAFTON AI and Ludo Robotics, is a common reference point next to it.

# Papers

* [LLM-as-a-Verifier](../papers/2607.05391.md) - generalization check in its Appendix B.1 on Terminal-Bench, using Terminus-2 with GPT-5.3-Codex (and Terminus-Kira with Claude Opus 4.6) as the trajectory sources.
* [Harness Handbook](../papers/2607.13285.md) - one of two modification-target repositories (a Python terminal agent with 6 source files and 103 internal-function nodes); Handbook assistance raises plan-quality win rate from 26.7% to 45.6% on Terminus-2 requests.
* [AutoSaddler](../papers/2608.23041.md) - the base harness optimized on Terminal-Bench 2.0: Pass@1 40.0% to 50.0%, above the hand-tuned Terminus KIRA (47.5%).
* [Recuris](../papers/2608.24876.md) - the agent used for its Terminal-Bench 2.1 test-time adaptation mode (87 tasks).
* [RRSI](../papers/2609.24972.md) - the starting harness H₀ for the coding domain, which RRSI and four other methods (Meta-Harness, AHE, TTHE, HarnessX) evolve on Terminal-Bench 2.1 under the same budget.
* [Mid-Harness](../papers/2609.39982.md) - the second harness in its transfer runs (Qwen3.5-9B, Nemotron3.5 Lightning, Nemotron3 Ultra), showing per-step action verification works without changing the harness loop.
* [ActiveSaddler](../papers/2610.00906.md) - the base harness optimized on Terminal-Bench 2.0 with gpt-5.5: 64.2 unoptimized, 80.0 ± 2.5 after optimization, against 69.2 for Terminus-KIRA.
* [Recursive Self-Rewrite](../papers/2610.02826.md) - the general target harness: harness-assisted successes from StateM and a Terminus 2 continuation variant (RSRT) are rewritten into fresh Terminus 2 trajectories for SFT, and the trained model runs under Terminus 2 alone (Terminal-Bench 2 pass@3 74.2% against 57.0% for the base model).
* [From Traces to Agentic Worlds (Trace2Env)](../papers/2610.06100.md) - a gpt-5.6-sol Terminus-2 agent, run on Terminal-Bench 2.0 through Harbor, produced the 20 construction trajectories from which the Terminal worldbook is built; Terminus 2's tmux-keystroke actions and terminal-screen observations define the action and observation interface the simulator reproduces.
* [TerminalHorizon](../papers/2610.13166.md) - the harness for collecting DeepSeek-V4-Pro-0813 teacher trajectories in 1,535 synthesized environments and for all Terminal-Bench evaluation (with a JSON parser, and summarization triggered below 131,072 tokens of remaining context), and the base of its 12-hour research harness for the RSI-Exam cases.
* [AgentSWE](../papers/2610.13361.md) - the starter agent of its Terminal-Bench Optimization task, which coding agents are commissioned to improve; the unchanged starter's held-out score ranges from 2.5 to 35.0 across five evaluations, which the paper reports as evaluation noise.
* [Self-Improvement Memory](../papers/2611.18856.md) - Terminus-2 seeds the coding domain and the ten-pair study: ten independent TB2.1 source runs, each continued on TB4 with and without SIM (mean 21.70 vs 19.33).
* [RSI-Compass](../papers/2612.18769.md) - a variant called Recovering Terminus 2, running GLM 5.3 Flash, is the starting harness that agents improve on two biomedical analysis tasks (seed scores 73.33 and 47.61).
* [CAMEL Framework](../papers/2612.18082.md) - compared harness on Terminal-Bench 2.0 with Claude Sonnet 4.5 (42.8% against 46.5% for the CAMEL agent).
* [ArtRL](../papers/2612.21970.md) - the training harness for all RL runs; the trained policy is then tested in four other harnesses.
* [Recursive Task Evolution](../papers/2612.10994.md) - the evaluation scaffold in Harbor for the base model, RST-27B, and RTE-27B on Terminal-Bench 2.1.
* [TwinEnv-Bench](../papers/2612.28863.md) - an external scaffold check: under Terminus-2, Hy4 Flash and DeepSeek V4.1 Flash score 19.7 and 24.0 points below the paper's bare loop as strict OS probing collapses, while GPT-6.1 Sol is within noise.

# Notes

Scores labeled "Terminus 2" are not comparable across papers unless the Terminal-Bench version (2.0, 2.1, Lite), task split, model, and attempt count match; ActiveSaddler's 64.2 and AutoSaddler's 40.0 baselines are both Terminus 2 on a 40-task Terminal-Bench 2.0 test split, but with different frozen models (gpt-5.5 against AutoSaddler's default Claude Opus 4.6), so the harness name alone does not fix the baseline.
