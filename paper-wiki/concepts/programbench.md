---
type: Benchmark
title: ProgramBench
description: A benchmark of 200 program-reproduction tasks in which a coding agent must rebuild a program's observable behavior from an execute-only reference binary and its documentation, without source code or network access.
resource: https://arxiv.org/abs/2605.03546
tags:
- benchmarks
- coding-agents
- program-reproduction
timestamp: 2026-12-24T00:00:00Z
---

# Definition

ProgramBench (Yang et al., 2026, "ProgramBench: Can Language Models Rebuild Programs from Scratch?") asks an agent to reproduce a program from scratch. The agent receives a reference executable and usage documentation, may run the reference to discover its behavior, and must deliver source code and a build script whose executable matches the reference on black-box behavioral tests. As described by ProgramGym, it has 200 tasks and three metrics: Tests Passed (macro-average of per-task test pass rates), Almost Resolved (tasks with at least 95% of tests passing), and Resolved (all tests passing without a cheating flag). The task differs from issue resolution, which starts from an existing codebase, and from repository generation, which starts from a requirements document: here the agent has to find the requirements and choose the design itself.

# Papers

* [ProgramGym](../papers/2610.13395.md) - primary evaluation and source of the task definition for its 1,648 training environments: Qwen3.8-27B goes from 34.87% to 42.84% Tests Passed after fine-tuning and to 55.71% under the Program-Agent workflow, with Resolved at 0.00-0.50% in every row.
* [RecreationWorld](../papers/2609.22000.md) - one of five out-of-distribution transfer benchmarks: two models fine-tuned on recreation trajectories both finish above their first evaluated checkpoint, under a common Claude Code scaffold with one trial per task per checkpoint.
* [MiMo-V2.6](../papers/2610.11959.md) - listed in its evaluation table at 26.5 for MiMo-V2.6-Pro, against 37.0 for a frontier model in the same table.
* [Doc2Harness](../papers/2610.20344.md) - cited, not run: repository-level generation judged by end-to-end tests generated from a reference executable through fuzzing; Doc2Harness's deliverable, a harness merged from twelve harnesses' documentation, has no reference implementation to test against.
* [Accelerate Bench](../papers/2611.20882.md) - borrows ProgramBench's behavioral specification to define optimization tasks by the computation to preserve and the workload to speed up, with no reference patch.
* [Spec2Repo](../papers/2612.13254.md) - names ProgramBench among benchmarks that check a submission against a reference program's behavior instead of a specification.
* [SMAT](../papers/2612.34628.md) - main evaluation, on the five programs with the lowest pass rates of the 200: 73.05% average hidden-test pass rate after three hours against 64.14% for a fixed 32-agent team.
* [ProgramBench Pro](../papers/2612.33947.md) - an independent extension from another author group: the same black-box rebuilding idea for graphical and terminal applications, scored by complete usage scenarios instead of command-line output.
* [Decentralized Agent Swarms](../papers/2612.31265.md) - the 32 programs with the lowest leaderboard scores at a two-hour adjusted horizon: eight Agensh agents reach 42.8 with GPT-6-Luna and 40.7 with GLM-5.3-Flash, against 31.7 and 30.5 for one agent.
* [WebsiteBench](../papers/2612.39766.md) - cited as the closest prior setting: ProgramBench supplies an executable and documentation, WebsiteBench only a restricted browser.

# Notes

Numbers across these papers are not comparable. ProgramGym runs Claude Code or its own five-round workflow under an 8-hour limit and copies flagship rows from ProgramBench's release-time results under mini-SWE-agent (highest Tests Passed 55.10% for Claude Opus 4.7 at xhigh effort, 0.00% Resolved for every flagship model); its footnote says later flagship results are kept at programbench.com. RecreationWorld reports movement across training checkpoints rather than a single score. The MiMo-V2.6 note does not record which ProgramBench metric its table uses.

This page's definition follows ProgramGym's description and its reference entry (arXiv:2605.03546); the ProgramBench paper itself has not been added to the wiki.
