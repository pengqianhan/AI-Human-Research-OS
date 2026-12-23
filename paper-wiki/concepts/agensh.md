---
type: Tool
title: Agensh
description: Microsoft Research's self-organized multi-agent harness without a central orchestrator, in which workers claim tasks, share findings, and merge through a shared workspace, messages, and shared context; used as a base system and as a baseline for decentralized coding teams.
resource: https://arxiv.org/abs/2609.26781
tags:
- multi-agent-systems
- agent-harness
- decentralized-coordination
- coding-agents
timestamp: 2026-12-23T00:00:00Z
---

# Definition

Agensh ("Agensh: Scaling Organizational Intelligence to 1,024 Agents", arXiv:2609.26781, Microsoft Research) is a multi-agent harness with no central orchestrator. Its abstract describes concurrent workers that keep gathering context, assign themselves sub-tasks, act, share findings, verify, and merge asynchronously. Three components support this: a shared workspace for proposed, ongoing, and completed work; a message interface; and a shared context for reusable findings and intentions. On the five hardest ProgramBench tasks with GPT-5.6-sol (high), the abstract reports a rise in mean test-pass rate from 19.31% with 1 agent to 28.78% with 128.

# Papers

* [SMAT](../papers/2612.34628.md) - built on the Agensh harness, and compared with fixed Agensh teams of 4, 16, and 32 agents; self-managed teams score 8.91 points above the 32-agent team on five ProgramBench programs at 43.2% lower cost.
* [Decentralized Agent Swarms](../papers/2612.31265.md) - main harness for its two frontier models; it leads on two-hour ProgramBench, while the lighter SimSwarm rebuild matches or beats it on most other settings, and Qwen3.5-9B scores near zero with it on repository tasks.

# Notes

The Agensh paper itself has no note in this wiki; the definition above rests on its abstract. Decentralized Agent Swarms adds implementation detail: each worker has its own container and private branch, and merges are optimistic pull requests that retry when the main branch moves.

# Related

* [Multi-agent systems](../topics/multi-agent-systems.md)
* [ProgramBench](programbench.md) - the benchmark its abstract reports scaling on.
