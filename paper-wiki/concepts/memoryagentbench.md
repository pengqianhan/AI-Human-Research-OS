---
type: Benchmark
title: MemoryAgentBench
description: A benchmark for LLM agents with memory that feeds information incrementally over multi-turn interaction and tests four competencies (accurate retrieval, test-time learning, long-range understanding, conflict resolution); its FactConsolidation subset is the standard conflict-resolution test in this wiki.
resource: https://arxiv.org/abs/2507.05257
tags:
- agent-memory
- benchmarks
- conflict-resolution
timestamp: 2026-12-16T00:00:00Z
---

# Definition

MemoryAgentBench (Hu, Wang and McAuley, "Evaluating Memory in LLM Agents via Incremental Multi-Turn Interactions", ICLR 2026, arXiv:2507.05257) evaluates "memory agents" on four competencies: accurate retrieval, test-time learning, long-range understanding, and conflict resolution. It reformulates existing datasets and adds new ones so that information arrives in chunks over many turns rather than as one static long context, and compares context-based agents, retrieval-augmented generation, and agents with external memory modules and tools. Its abstract reports that no evaluated method masters all four competencies. FactConsolidation, the conflict-resolution part, turns MQuAKE counterfactual edits into numbered fact streams in which the newer fact holds; according to CertMem, all methods originally evaluated there stay below 28% on its multi-hop questions.

# Papers

* [CertMem](../papers/2612.24625.md) - uses FactConsolidation at 32K, 64K, and 262K tokens and MemoryAgentBench's long-context protocol for its full-context baseline, and builds the partially ordered FC-PO from the same contexts; 129 of its GPT-6 Luna failures on FactConsolidation are labels the context does not support.
* [MIRIX-2.0](../papers/2611.12068.md) - evaluates on SHDocQA, MHDocQA, and DetectiveQA taken from MemoryAgentBench.
* [Memanto](../papers/2604.22085.md) - cites it as evidence that conflict resolution is unsolved, without benchmarking its own conflict handling on it.
* [Jev-Mem](../papers/2609.23986.md) - lists it among agent-memory benchmarks in related work.

# Notes

FactConsolidation orders conflicts totally by serial number, so it tests whether a memory follows the latest fact, not whether it can tell when the evidence leaves the order open; CertMem's FC-PO variant adds that case. CertMem also rescored all methods against the answer each context supports (48 of 600 labels differ), which left its comparison unchanged.

# Related

* [Agent memory](../topics/agent-memory.md) - the topic whose systems are evaluated on it.
* [LongMemEval](longmemeval.md) - companion memory benchmark focused on long conversational histories, including knowledge updates and abstention.
* [LoCoMo](locomo.md) - long-conversation memory benchmark often reported alongside it.
