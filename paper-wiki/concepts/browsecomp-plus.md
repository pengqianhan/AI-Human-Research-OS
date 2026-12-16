---
type: Benchmark
title: BrowseComp-Plus
description: A multi-hop deep-research QA benchmark with a verified offline corpus containing gold, evidence, and hard-negative documents.
resource: https://arxiv.org/abs/2508.06600
tags:
- benchmarks
- long-context-reasoning
- multi-hop-qa
- retrieval
timestamp: 2026-12-16T00:00:00Z
---

# Definition

BrowseComp-Plus (Chen et al., 2025) evaluates deep-research agents on multi-hop questions that require piecing together evidence from several documents. Its contribution over live-web deep-research evaluation is a fixed offline corpus of 100K documents, verified to contain the gold document, the supporting evidence documents, and hard negatives for every task. Removing the live search engine makes the retrieval surface identical across systems, so differences in score reflect the agent rather than the index it happened to hit.

Evaluations typically sample a subset of tasks and provide a subset of the corpus. The RLM paper uses 150 sampled tasks with 1000 randomly chosen documents per task, guaranteed to include the gold and evidence documents — a 6–11M token input that no current model can ingest directly. Scoring is percentage of correct answers.

# Papers

* [Recursive Language Models](../papers/2512.24601.md) - uses the 1K-document configuration as its beyond-the-window regime; RLM(GPT-5) reaches 91.33 where base GPT-5 cannot fit the input at all.
* [JIT-Agent](../papers/2608.25593.md) - one of nine benchmarks in its Deep Research evaluation category; JIT-Agent-generated harnesses reach 78.0 (GLM-5.2 backbone) and 74.0 (DeepSeek-V4-Flash backbone), against a 67.5-76.9 spread for the nine other backbones/harnesses reported in the same table.
* [Context Language Models](../papers/2609.37725.md) - primary zero-shot and RL benchmark, run with search exposed as in-context skills and a 32K context limit: Qwen3.6-27B reaches 59.4%, 11.4% relative above Codex-style summarization with 21.5% fewer prefix-reuse FLOPs, against MEM1, Self-Compact, ACM, and RLM baselines on one backbone; RL on OpenResearcher lifts Qwen3.5-9B from 28.8% to 42.5% on held-out BrowseComp-Plus, and Suffix Cache Reuse matches standard SGLang here at 65% of its empirical prefix-reuse FLOPs.
* [HyperBrowseComp](../papers/2610.03574.md) - cited as the fixed-corpus alternative it deliberately does not take: HyperBrowseComp evaluates on the live web, trading BrowseComp-Plus's identical retrieval surface for realism and accepting drift over time.
* [CarryOn](../papers/2610.18784.md) - a random 100-question subset with BM25 (five 512-token snippets per call, no full-document retrieval, 60 turns), graded by Qwen3-32B: its context runtime lifts Claude Opus 4.7 from 49% to 56% at 22.9% fewer tokens; GPT-5 (52%) and o3 (50%) are regraded from the benchmark authors' released runs on the same questions.
* [SparseRead](../papers/2608.22237.md) - with FRAMES, forms the Web deep search scenario on the fixed corpus; all six models gain 5 to 14 points while using 31.0 to 43.0% fewer tokens.
* [DeepStress](../papers/2607.13920.md) - 200 of its questions, with its human-verified evidence grounding the simulator's factual documents; correctness falls to about zero when all documents are irrelevant or false, and no-search accuracy is 0.00 to 0.02, so it tests evidence use where HotpotQA does not.
* [RSI-Compass](../papers/2612.18769.md) - supplies the DualBrain-Retrieval task: agents build a retrieval harness over its 100,195 documents, tested on 100 hidden questions with a cost-adjusted score.
* [CAMEL Framework](../papers/2612.18082.md) - its multi-agent research harness raises EM by 0.85 to 8.44 points over a single ReAct agent across four Qwen models.
* [More Agents, More Echo](../papers/2612.24280.md) - builds BC-HP, a hidden-profile version: gold evidence documents are spread one per agent and passages supporting a wrong answer are shared; the fingerprint back-channel reaches 89.0% with Gemma 4 E4B against 79.1% for Reveal-All.

# Notes

Because the corpus subset size is a free parameter, BrowseComp-Plus numbers are only comparable when the document count, sample of tasks, and retriever (if any) match. The information density is constant rather than length-scaling — the answer depends on a few documents no matter how many are supplied — which makes it a test of search and filtering rather than of exhaustive aggregation.

# Related

* [OOLONG](oolong.md) — the complementary shape: aggregation over nearly every entry rather than multi-hop search for a few.
