---
type: Benchmark
title: ALFWorld
description: Text-based household-task environment aligned with the ALFRED embodied benchmark, in which an agent issues text commands to find, move, clean, heat, cool, or examine objects; a common long-horizon testbed for LLM agents, skill optimization, and context management.
resource: https://arxiv.org/abs/2010.03768
tags:
- benchmarks
- embodied-text-environments
- long-horizon-agents
timestamp: 2026-12-14T00:00:00Z
---

# Definition

ALFWorld (Shridhar et al., arXiv:2010.03768, ICLR 2021) aligns text-game versions of household tasks with the ALFRED embodied environment. The agent receives a natural-language goal and a textual observation, issues one admissible text command per step, and succeeds when the environment confirms the goal conditions. Task types include pick-and-place, clean, heat, and cool (then place), and examine in light; the valid_unseen split (134 tasks) tests unseen rooms. Its state changes across steps (an object cleaned, an appliance opened) make it a standard test of whether an agent tracks the current world over a long episode.

# Papers

* [SkillOpt](../papers/2605.23904.md) - one of six benchmarks on which its skill-optimization recipe is evaluated across seven target models.
* [SkillOpt-Lite](../papers/2607.03451.md) - one of six benchmarks; with GPT-5.4-nano it reaches 81.3%, 9.5 points above SkillOpt.
* [EnvHarness](../papers/2608.19880.md) - one of five existing environments it wraps with plug-in components that reshape initial state, rules, or task composition while keeping the original verifier.
* [PoS](../papers/2610.01415.md) - execution benchmark (valid_unseen, 134 tasks, 50 actions); explicit, validated belief states reach 88.81% with Qwen3.7-Plus against 72.39% for LongHorizon-Harness, with the gain concentrated in Transform tasks.
* [RASO](../papers/2609.38024.md) - one of four skill-optimization benchmarks (39 / 18 train / validation games, the 134 out-of-distribution evaluation games); retrieval-grounded skill optimization reaches 74.13 with GPT-5.6-Luna and 51.00 with Qwen-3.5-9B, the latter 7.47 points above the best retrieval-free optimizer.
* [EviSkill](../papers/2610.05030.md) - one of three skill-evolution environments (96 train and 48 validation tasks across six families, the 134 valid_unseen test tasks); EviSkill is best with all six action backbones, for example 96.27 with GPT-5.5 and 91.04 with Qwen3.5-9B, and its cross-epoch ablation is run here.
* [From Traces to Agentic Worlds (Trace2Env)](../papers/2610.06100.md) - ALFWorld is the environment being *simulated*: a worldbook built from 40 successful trajectories (836 turns) lets a language world model stand in for ALFWorld on 100 held-out Word2World tasks, and 85% of the task agent's simulated action sequences succeed when replayed in real ALFWorld, against 3% with a directly prompted simulator.
* [WikiTrace](../papers/2611.14320.md) - two of eight suites (valid-seen 101 games, valid-unseen 134) for evidence-linked memory: 98.7 and 98.8 against 94.4 and 94.3 without memory; only 10 tasks are eligible for Gain, and it is the source of the wrong-rule example.
* [SteerDistill](../papers/2611.13410.md) - success rate 79.75 for the 4-bit Qwen3-8B student against 79.92 for BF16; local verification accepts a correction when the resulting world state matches the reference or both runs succeed.
* [Actor, Judge, or Teacher?](../papers/2611.17167.md) - main environment, with task types split by subgoal dependency (Clean, Heat, Cool need the state change before placement): six decision models act far worse on dependent tasks, and a policy taught by JEV's hindsight progress scores reaches 82.9% overall and 86.8% on dependent tasks.
* [MIRIX-2.0](../papers/2611.12068.md) - held-out procedural-memory test after learning from 39 training tasks: 76.4 ± 6.2% with GPT-6 Luna against 73.6% for AWM and 69.4% without memory; Clean and Heat improve while Pick, Look, and Pick Two fall below no memory.
* [The Resolution Hypothesis](../papers/2611.23068.md) - variance grid benchmark needing about 19 runs per method to detect a 3.4 pp margin; no grader shortcut found.
* [AnyS1](../papers/2611.23751.md) - 134 unseen tasks run through six compiled programs; delegating every enumerable step to the 4B model without a gate drops success from 96.3% to 40.3%, while the gated versions hold 95.5%.
* [CoWISE](../papers/2612.18226.md) - 93.07% (7B) and 92.70% (9B) on 274 test tasks; the agent alone does as well at 7B and loses only 0.4 points when irrelevant descriptions are added.

# Notes

The papers use different splits, budgets, and models and change different things (skills, the environment, or the decision context), so their ALFWorld numbers are not comparable. PoS's ablation shows the largest effect of belief consistency validation on this benchmark (−14.93 points without it), in line with ALFWorld's dependence on tracking state changes such as whether an object has been cleaned or a receptacle opened.
