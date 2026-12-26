---
type: Method
title: Meta-Harness
description: End-to-end outer-loop optimization of an agent's executable harness code, in which an agentic proposer reads the source, scores, and execution traces of earlier candidates to propose improved harnesses; the most common reference baseline for automated harness evolution in this wiki.
resource: https://arxiv.org/abs/2603.28052
tags:
- agent-harness-engineering
- harness-evolution
timestamp: 2026-12-26T00:00:00Z
---

# Definition

Meta-Harness (Lee, Nair, Zhang, Lee, Khattab, and Finn, arXiv:2603.28052, COLM 2026) formulates harness engineering as an outer-loop optimization problem over executable harness code with a frozen backbone model. An agentic proposer has access to the source code, evaluation scores, and execution traces of previously tried harnesses, and uses that accumulated history to propose new candidates. The candidates are kept or discarded by their score on an evolution set. Later papers use it as the canonical "evolve the harness, not the weights" baseline, and as the reference point when asking whether evolved harnesses transfer beyond the tasks they were searched on.

# Papers

* [MemoHarness](../papers/2607.14159.md) - names Meta-Harness as its closest conceptual predecessor for treating harness code as the optimization object, then adds a dual-layer experience bank and per-case test-time adaptation.
* [AutoSaddler](../papers/2608.23041.md) - compares against Meta-Harness on GAIA2 and Terminal-Bench 2.0 and uses it as the reference for its efficiency claim of needing about 10× fewer traces to reach peak dev accuracy.
* [SoL-Pi](../papers/2609.20519.md) - cites Meta-Harness as a direct automated-harness-optimization peer (search over executable harness programs with held-out transfer and a performance/context-cost Pareto frontier) and builds its search/validation separation in response to the generalization concern such methods raise.
* [RRSI](../papers/2609.24972.md) - runs Meta-Harness as a same-budget baseline. It is the strongest evolve-set method on Harvey LAB (93.0 vs. H₀ 89.4) but adds only +0.9 to the out-of-distribution average, which is RRSI's central evidence that unregularized evolution overfits.
* [ScienceBuddy](../papers/2609.17523.md) - cites Meta-Harness as prior harness search, but narrows each proposal to one bounded, schema-checked edit and nests the search inside an outer RL loop on the task model.
* [Mid-Harness](../papers/2609.39982.md) - cites Meta-Harness as automated harness optimization and takes the opposite approach: the harness code stays fixed and compute goes into sampling and verifying each action at the model-call boundary.
* [ActiveSaddler](../papers/2610.00906.md) - same-budget baseline with gpt-5.5: 54.2% on GAIA2 and 66.7% on Terminal-Bench 2.0, against 59.8% and 80.0% for AutoSaddler with ActiveSaddler's adaptive curriculum.
* [Context Language Models](../papers/2609.37725.md) - cites Meta-Harness as the offline, agent-optimized alternative to hand-engineered context-management harnesses, then moves the optimized object out of harness code: the context policy becomes model behavior that a GEPA-style skill-evolution loop or RL can improve, with the paper arguing a harness is "reusable procedures for managing context" that can be rewritten as skills and eventually absorbed into weights.
* [Harness²](../papers/2610.14224.md) - offline baseline searched on the training halves of WorkBuddy-Bench and JobBench and on LAB's 24-task dev set, then deployed unchanged; one label-free Harness² step beats it in eleven of twelve benchmark-configuration cells (the exception is LAB with Gemini 3.5 Flash under Codex, 76.5 against 75.6), and the paper reports Meta-Harness using more compute than Harness² at k = 5.
* [Self-evolving Agent Harness](../papers/2610.18813.md) - placed among whole-agent and repository-level search, where changes to shared context, scheduling, or recovery can alter unchanged components, and listed under Pareto selection (cost-performance frontiers) in its mapping of harness optimizers to evolutionary-search structures.
* [Self-HPO](../papers/2610.22791.md) - harness-only baseline with Opus 4.8 as proposer and the same search budget: 69.1% on SWE-bench Verified and 63.5% on average over three SWE-bench variants. HPO, which adds RL updates between searches with the same proposer, reaches 71.6% and 66.3%, and Meta-Harness itself beats SFT on Opus 4.8's trajectories by 8.9 points on average.
* [Harness-S](../papers/2611.04277.md) - frozen-policy harness-search baseline adapted to a common framework: 48.09 AppWorld Pass@3 at 4B, against 56.87 for Harness-S's frozen-policy sibling pool with per-task routing.
* [The Last Mile to the Real World (HEELO)](../papers/2611.07461.md) - a harness-optimizer baseline for per-task Harness Primitives, representing methods that select one harness for all tasks.
* [Self-Improvement Memory](../papers/2611.18856.md) - follows Meta-Harness's problem formulation and uses its online text-classification environment; continues optimization across benchmarks and models with a memory for the optimizer.
* [The Resolution Hypothesis](../papers/2611.23068.md) - a harness-code method in the variance grid; under repaired evaluations its large ALFWorld gains trace to one setting (the initial agent keeps only two history steps).
* [Freehand](../papers/2612.02442.md) - argues that a harness which decides less does better on frontier models, the opposite of adding search-optimized components.
* [Nanolize](../papers/2612.10354.md) - cited in related work among harness-optimization approaches to agent cost; not run as a baseline.
* [RSI-Exam 1.0](../papers/2612.12838.md) - cites Meta-Harness as harness optimization around a model, one of the self-improvement methods it says are usually evaluated on different tasks and metrics and could share its fixed-budget hidden re-execution test.
* [BOXBOX](../papers/2611.09218.md) - cited as offline executable-harness optimization; BOXBOX's starting harness (Terminus-KIRA) follows Meta-Harness's choice, and the paper argues that harnesses fitted offline do not carry over to long, open-ended tasks.
* [Robota-RSI](../papers/2612.13193.md) - cites Meta-Harness for cross-model reuse of harness programs.
* [RSIBench](../papers/2612.41450.md) - cited with AHE and Self-Harness as optimizing harness components from execution evidence; not run as a baseline.

# Notes

Across these papers Meta-Harness serves two roles: a strong in-distribution optimizer, and the foil for generalization critiques. Whether its evolve-set gains transfer depends heavily on the evaluation split. The numbers above come from each citing paper's own reruns under their own budgets, not from the original Meta-Harness paper, which this wiki has not yet ingested.
