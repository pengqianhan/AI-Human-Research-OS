---
type: Topic
title: Coding agents
description: Papers about LLM agents that change real software, including the platforms they run in and benchmarks that test what they deliver beyond a single stated patch.
tags:
- coding-agents
- software-engineering
- agent-benchmarks
timestamp: 2026-12-26T00:00:00Z
---

# Scope

This topic tracks agents whose job is to change software: fixing, extending, or speeding up real repositories and applications. It covers coding-agent platforms and scaffolds, and benchmarks that move past "one issue, one patch" toward what software work needs around the code: recovering requirements from people and records, optimizing a whole application, or working in scientific code. Benchmarks whose main subject is agents in general belong in [Agent benchmarks and evaluation](agent-benchmarks.md); papers about the harness around any agent belong in [Agent harness engineering](agent-harness-engineering.md). A paper belongs here when the coding agent and the software it changes are the object of study.

# Papers

* [OpenHands](../papers/2407.16741.md) - an open platform for coding agents: event-stream protocol, sandboxed bash, IPython, and browser runtime, agent skills, and delegation, kept competitive across software, web, and assistance benchmarks with one system prompt.
* [SWE-bench Science](../papers/2608.19799.md) - 119 repository-level tasks in scientific software, where the best agent scores under 50% pass@1 and added scientific guidance does not uniformly help.
* [SWE-CoWork](../papers/2611.20218.md) - 101 assignments in which the agent must recover requirements from 26 simulated colleagues and versioned records; leaders pass about 63% of F2P tests but finish under 8% of assignments, and full specifications raise F2P without raising complete delivery.
* [Accelerate Bench](../papers/2611.20882.md) - 32 workload-defined CPU optimization tasks from scientific applications; nearly all programs are correct, speedup size separates 16 agents (Score@1 25.5% to 67.4%), and gains depend on build, runtime, and other code changes.
* [RepoFactory](../papers/2611.21152.md) - 10,159 full-repository generation environments built from real Python projects and evolved with static proxies for coupling and scope; fine-tuning Qwen3.5-35B-A3B on teacher trajectories raises NL2Repo-Bench from 23.8 to 46.4.
* [Maco-RL](../papers/2611.34703.md) - trains one 27B policy with RL on issue-resolution and multi-file feature-development tasks alongside terminal and office tasks (SWE-bench Verified 70.2 to 79.0 for Qwen3.8-27B), and documents agents fetching fixes with `git show` or copying target code from build directories and package caches until those leaks were removed.
* [OpenGame](../papers/2604.18394.md) - an agentic coding framework for multi-file web games that reuses template families and a verified debugging protocol, scored by build health, visual usability, and intent alignment.
* [Spec2Repo](../papers/2612.13254.md) - agents build a library from a behavioral specification and an empty workspace; 79.2% of runs submit with their own tests passing, yet those runs deliver no more capabilities than average, because the tests share the implementation's reading of the specification.
* [Nanolize](../papers/2612.10354.md) - a controller, author, test-designer and deterministic-verifier pipeline that rewrites repositories from a behavioral specification; on nine Python repositories it cuts code tokens by 45.3% on average with 715/715 frozen checks passing, against 38.5% and 703/722 for single-agent Goal mode (both on Claude Fable 5.2).
* [TokenEconomizer](../papers/2610.22732.md) - black-box cost controller for Claude Code, Codex, and Copilot CLI over chronological task streams; lowers cost in all 30 repository-setting cells on 277 SWE-Bench tasks (5.2-40.1%) with Pass@1 up in 4 of 5 settings.
* [AutoCV-Bench](../papers/2612.29408.md) - compares a single OpenHands agent with a planner directing a fixed Claude Code implementer on computer vision engineering; delegation cuts cost by 59%.
* [Recursive Task Evolution](../papers/2612.10994.md) - trains a 27B terminal coding agent on tasks built from its own errors, reaching 62.64% pass@1 and 76.40% pass@4 on Terminal-Bench 2.1.
* [SMAT](../papers/2612.34628.md) - self-managing agent teams that rebuild large programs and find hidden bugs; the lead over pooled independent runs is largest on FFmpeg (48.67% against 18.68%).
* [ProgramBench Pro](../papers/2612.33947.md) - rebuild 37 mature web, desktop, and terminal applications in eight hours from black-box access; the best configuration passes 69.1% of usage scenarios, and agents that pass all their own tests can still score below 30.
* [WebsiteBench](../papers/2612.39766.md) - agents rebuild full websites in 16 hours without seeing the source; they pass up to 71.2% of page-response tests but at most 21.8% of browser workflow tests, and most stop long before the time limit.
* [3DGameAgentBench](../papers/2612.41291.md) - multi-turn game building where users add, change, and withdraw rules; in 72 of 76 runs a changed rule held when introduced, and all 72 kept it to delivery.

# Synthesis

The two 2026-11 benchmarks here make the same move from different directions: both keep correctness checkable by executable tests and find that passing individual checks is no longer what separates agents. In SWE-CoWork, the leaders pass most F2P tests yet rarely complete an assignment, and handing them the full specification raises partial delivery without adding a single completed task. In Accelerate Bench, almost every program is correct and the ranking comes from how much runtime is removed. Both locate the remaining difficulty in work around the code (tracking requirements to the end, coordinating build and runtime settings with code changes), and both report rows as model-plus-harness pairs evaluated once, so small gaps between neighbors are not resolved.

[RepoFactory](../papers/2611.21152.md) is the topic's first training-side paper. It targets the same gap the two benchmarks expose, delivering a whole working system rather than passing individual checks, by building 10,159 environments in which the agent rebuilds an entire repository from a specification. Its largest gain is on NL2Repo-Bench, whose task format matches the training environments; the gains on issue-resolution and terminal benchmarks are smaller (1.3 to 6.8 points). Like the benchmarks, it reports single runs.

Two papers added on 2026-12-22 study rebuilding whole programs from behavior and agree that breadth of exploration is a main limit. In [ProgramBench Pro](../papers/2612.33947.md), turning off subagents costs Claude Sonnet 5.5 15.0 points, and exploration of the reference is the work that shrinks most. In [SMAT](../papers/2612.34628.md), a team that can recruit when it finds a gap passes far more FFmpeg tests than pooled separate runs. ProgramBench Pro also extends the delivery gap seen in SWE-CoWork to self-checking: agents test what they built, so behaviors they never noticed are missing from both the code and the tests.

[WebsiteBench](../papers/2612.39766.md) and [ProgramBench Pro](../papers/2612.33947.md) appeared within two days and both ask agents to rebuild applications they can only use. Their scores are far apart (26.1% against 69.1% for the best system), but the applications, time limits, and pass rules differ, so the gap says little about difficulty. They agree on the pattern: agents miss behavior they never tried on the reference, and they often stop with time left (reader comparison).

# Open Questions

* Does explicit per-requirement tracking (owner, status, verification, handoff claim) close SWE-CoWork's gap between F2P and complete delivery, or does it only shift where requirements are lost?
* How much of each benchmark's ranking is the harness? Both run most models in Claude Code and OpenAI models in Codex; running the same model in both would separate the two.
* Accelerate Bench's agents rarely tune the build although replays show it can halve or double runtime. Would a harness that exposes build and runtime settings as first-class search dimensions change what agents optimize?
* RepoFactory trains only by SFT on teacher trajectories although every environment has a verifier. Would RL from those verifiers keep improving after the teacher's level (55.9 on NL2Repo for Qwen3.8-Max), and do coupling and scope predict per-environment learning gain?
* In ProgramBench Pro, 76.6% of sampled failures were behaviors never tried in the reference. Would an explicit list of input variants to probe close that gap more cheaply than adding subagents?
* In WebsiteBench a strict detector finds only 74 state-changing workflows completed on the reference sites, and 73 of them still fail in the rebuilt site. If agents were given a full written specification of each workflow, how much of the failure would remain?
