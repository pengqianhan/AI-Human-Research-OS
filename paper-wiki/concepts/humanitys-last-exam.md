---
type: Benchmark
title: Humanity's Last Exam
description: A 2,500-question, expert-written, multimodal closed-ended academic benchmark (multiple-choice and short-answer) built to stay hard for frontier LLMs; search and deep-research agents usually report its text-only subset.
resource: https://arxiv.org/abs/2501.14249
tags:
- benchmarks
- knowledge-reasoning
- deep-research
timestamp: 2026-12-15T00:00:00Z
---

# Definition

Humanity's Last Exam (HLE; Phan et al., 2025) is a closed-ended academic benchmark written by subject-matter experts worldwide to remain difficult after popular benchmarks such as MMLU saturated. It has 2,500 multiple-choice and short-answer questions across dozens of subjects, including mathematics, the humanities, and the natural sciences. Each question has an unambiguous, automatically gradable answer that cannot be found quickly by internet search. Part of the set is multimodal, so agent papers often report a text-only subset, sometimes graded by an LLM judge.

# Papers

* [AREX-2](../papers/2609.38288.md) - 52.6 on the text-only subset with no new search training data, above AREX (122B) at 52.4 and Iris-mini at 52.3 in its comparison table; several frontier rows in the same table use the full set.
* [Iris](../papers/2609.04304.md) - one of four headline benchmarks (text-only subset, official judge prompt): Iris-mini 52.3 and Iris-pro 56.4.
* [Raven](../papers/2609.33439.md) - text-only exact-match HLE is one of four sources in its pooled DeepResearch Mixed set; Raven-Research reaches 60.0% on its HLE questions with DeepSeek-V4-Flash, against at most 43.3% for the other harnesses.
* [Apodex 1.1](../papers/2608.23283.md) - one of its general-reasoning and deep-search benchmarks, where Apodex 1.1 scores below Claude Opus 5.
* [ASI-Bench](../papers/2608.17271.md) - cited as a knowledge-only benchmark with no execution or research autonomy, to motivate a benchmark that grades end-to-end research under withdrawn guidance.
* [HyperBrowseComp](../papers/2610.03574.md) - cited, not run: an example of a benchmark built to keep discriminative power as models improve, but one that tests closed-ended expertise rather than sustained open-web search.
* [OpenVLHarness](../papers/2610.26860.md) - HLE-VL, the 330-question multimodal subset judged by GPT-4o: the harness lifts Qwen3-VL-8B from 6.36 to 10.30 and GPT-6 Astra from 49.09 to 56.06; on Qwen2.5-VL-7B the trained AdaReasoner (10.00) scores above it (7.27).
* [Axion 1.0](../papers/2611.03233.md) - full HLE at 52.2 (35B) and 59.0 (122B) with sites such as Hugging Face blocked, and 59.1 and 64.8 without the blocks, each the best of three runs; stage comparisons use a 130-question text-only subset, where the models go from 47.7 to 70.0 and from 40.8 to 74.6.
* [FrontierPhysics](../papers/2611.06910.md) - cited as expert-level closed-ended questions, part of the shift toward research-level evaluation.
* [ArtRL](../papers/2612.21970.md) - held-out test with a Python shell: 25.2% pass@3 at 9B against 20.9% for fixed-task RL.

# Notes

Scores are comparable only under the same subset and grading. Papers mix the full multimodal set with the text-only subset (AREX-2's table marks full-set rows), and Raven samples HLE questions into a pooled set rather than running the benchmark whole. Agent results also depend on the search tools and turn budget allowed.

# Related

* [Search agents](../topics/search-agents.md) - most papers in this wiki that report HLE do so as a deep-research or search-agent benchmark, with web tools enabled.
* [BrowseComp](browsecomp.md) - usually reported alongside HLE in the same deep-research tables.
