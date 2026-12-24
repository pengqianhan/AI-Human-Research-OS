---
type: Benchmark
title: LoCoMo
description: A very-long-term conversational memory benchmark of multi-session dialogues (averaging 35 sessions, 300 turns, ~9K tokens) spanning single-hop, multi-hop, open-domain, and temporal reasoning categories.
resource: https://arxiv.org/abs/2402.17753
tags:
- agent-memory
- long-term-memory
- benchmark
timestamp: 2026-12-24T00:00:00Z
---

# Definition

LoCoMo (Maharana et al., ACL 2024, "Evaluating Very Long-Term Conversational Memory of LLM Agents") is a benchmark of long-form, multi-session dialogues designed to test very long-term conversational memory. Individual dialogues extend to an average of 35 sessions, 300 turns, and roughly 9,000 tokens, with questions spanning four reasoning categories — single-hop, multi-hop, open-domain, and temporal — emphasizing conversational continuity and reasoning depth over disjoint sessions rather than single-session recall.

# Papers

* [Memanto](../papers/2604.22085.md) - reports 87.1% overall accuracy (Stage 5 of a five-stage ablation) alongside its LongMemEval result, using LoCoMo as a shorter-dialogue complementary benchmark; the paper's per-category breakdown shows Multi-Hop as its weakest category (70.8%) against a strongest Open Domain category (92.4%), and it reports the benchmark's own label-quality limitation (an estimated 6-7% of questions have ambiguous or unverifiable ground truth).
* [Jev-Mem](../papers/2609.23986.md) - sole evaluation benchmark: 0.777 overall LLM-judge accuracy with a gpt-4o-mini answer model vs. MAGMA 0.700. Its §4.2 prose and Table 1 disagree slightly on several per-category values, including Temporal.
* [Seeing, Maintaining, and Learning](../papers/2610.19366.md) - listed among image-memory benchmarks in its 82-benchmark landscape, with the caveat that LoCoMo's conversations include shared images but the original QA and summarization experiments replace them with captions; images are used directly only in dialogue generation.
* [EvoMemState](../papers/2611.03743.md) - LoCoMo (adversarial questions included) and LoCoMo-Refined as recall benchmarks: judge scores at most 46.4 on LoCoMo, where SimpleMem leads on token F1 and relation traversal adds only 0.3 points.
* [MIRIX-2.0](../papers/2611.12068.md) - main conversational benchmark on 1,540 non-adversarial questions with a gpt-4o-mini majority-of-3 judge: flat memory 85.7%, graph 88.4%, graph plus AutoDream 91.4%, against 91.0% for the authors' rerun of HyperMem (92.7% as HyperMem reports it).
* [MemoraX W1](../papers/2612.37536.md) - all 1,986 questions with the official overall score (F1 for categories 1 to 4, a binary rule for category 5): 65.65 and 65.54 for the two trained writers, 48.05 for the untrained model in the same harness, and 63.64 for EverMemOS; LoCoMo-Refined is reported separately (82.05 best).
