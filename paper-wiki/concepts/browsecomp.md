---
type: Benchmark
title: BrowseComp
description: A benchmark of hard-to-find factual questions, each built around a long-tail entity identified only through multiple indirect, mutually constraining clues, for evaluating web-browsing search agents.
resource: https://arxiv.org/abs/2504.12516
tags:
- benchmarks
- web-agents
- search-agents
timestamp: 2026-12-18T00:00:00Z
---

# Definition

BrowseComp (Wei et al., 2025) is a benchmark of short-answer questions deliberately constructed to resist easy lookup: each question identifies its target long-tail entity only through several indirect, mutually constraining clues, so a browsing or search agent must combine evidence gathered across multiple sources rather than resolve the answer from a single search. It has a Chinese-language counterpart, BrowseComp-ZH, evaluated under the same protocol on Chinese-language sources. BrowseComp is distinct from BrowseComp-Plus, a separate, longer-document deep-research variant already tracked in this wiki — the two should not be conflated when comparing reported scores.

# Papers

* [Iris](../papers/2609.04304.md) - primary headline benchmark (with BrowseComp-ZH); Iris-mini/Iris-pro report 82.2/88.6 on BrowseComp and 84.8/85.1 on BrowseComp-ZH, the paper's strongest reported open-source results in each parameter range.
* [ZGCM-1](../papers/2609.13356.md) - a from-scratch 7B model reporting 19.43 with a 64-step ReAct harness. Its comparisons (e.g., Claude 4 Sonnet 12.20, Qwen3-235B-A22B 2.30) are taken from other reports rather than same-harness reruns.
* [Raven](../papers/2609.33439.md) - one of four sources pooled in DeepResearch Mixed; with DeepSeek-V4-Flash, Raven-Research answers 69.3% of its BrowseComp questions against at most 62.4% for MiroFlow and DeepSeek-Harness on the same backbone and search tools, with one LLM-judged attempt per question.
* [AREX-2](../papers/2609.38288.md) - 84.0 with no new search training data; under a recursive research process with no correctness feedback, accuracy rises from 64.8 at 47 turns to 84.0 at 143 turns, more than 12 points ahead of AREX (122B) at about 140 turns.
* [HyperBrowseComp](../papers/2610.03574.md) - extends BrowseComp's single-short-answer design to 423 questions authored natively in 13 languages, most needing non-text evidence, and adds a no-internet filter because BrowseComp-style trivia is drifting into parametric knowledge; best accuracy 31.68%.
* [AgentSWE](../papers/2610.13361.md) - one of five Optimization targets (50 development and 100 held-out questions, a search ReAct starter) and the only one where coding agents reliably improve the starter: four of five builders end above it and three gains pass a sign test (for example 4 to 35 and 18 to 46), one after the builder found its own first candidate had dropped an Authorization header.
* [Mosaic](../papers/2610.22174.md) - the only evaluation benchmark (1,266 questions, LLM-judged by deepseek-v4-flash), chosen because it forces multi-session trajectories; Qwen3.5-4B rises from 24.80 untrained to 38.86 with Mosaic under compaction and to 32.46 under subagent forking.
* [OpenVLHarness](../papers/2610.26860.md) - BrowseComp-VL, WebWatcher's vision-language extension (399 questions), is one of six search benchmarks: with text search, image search, and webpage tools, GPT-6 Astra goes from 46.12 to 63.91 and Qwen3-VL-8B from 21.05 to 32.33.
* [VisSearch-Bench](../papers/2611.04894.md) - the text-only open-web reference in its benchmark comparison table; VisSearch-Bench adds images, set answers, and partial credit.
* [AutoMaster](../papers/2611.26510.md) - the Lite-185 subset released by Traverse is the Search benchmark; gains over successful-trajectory SFT are +2.88 (4B, bootstrap interval includes zero) and +4.68 (9B) points.
* [CAMEL Framework](../papers/2612.18082.md) - Eigent-Search with GPT-4.1-mini reaches 3.2%; other backbones were not run because of search API cost.
* [REMORY](../papers/2610.11287.md) - full 1,266 tasks in Codex CLI, one run each: residual memory at compaction lifts Qwen3.8-27B from 74.0 to 77.0 and GLM-5.3-Flash from 84.9 to 89.0, and halves Qwen's tool errors.

# Related

* [BrowseComp-Plus](browsecomp-plus.md) - a separate, longer-document deep-research variant of the BrowseComp family already tracked in this wiki; several other wiki papers (Recursive Language Models, JIT-Agent) report on this "-Plus" variant rather than plain BrowseComp.
