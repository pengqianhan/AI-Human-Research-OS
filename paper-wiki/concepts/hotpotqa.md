---
type: Dataset
title: HotpotQA
description: 113k Wikipedia-based multi-hop questions with sentence-level supporting facts; used in agent work as a short search task, a source of questions for search-agent tests, and a split-evidence task for multi-agent communication.
resource: https://arxiv.org/abs/1809.09600
tags:
- question-answering
- multi-hop-reasoning
- search-agents
timestamp: 2026-12-15T00:00:00Z
---

# Definition

HotpotQA (arXiv:1809.09600) is a dataset of 113k question-answer pairs based on Wikipedia. Its abstract lists four features: questions need reasoning over several supporting documents, they are not tied to an existing knowledge base, sentence-level supporting facts are provided, and some questions ask for a comparison between entities. This description follows the abstract; the full paper has not been ingested.

# Papers

* [DeepStress](../papers/2607.13920.md) - draws 200 questions and their gold evidence; systems still answer 34% correctly on average when every retrieved document is false, so it recommends a no-search baseline whenever HotpotQA is used for search agents.
* [CoWISE](../papers/2612.18226.md) - a search task of at most four steps scored by exact match on 128 questions; best result 54.69 with a 9B backbone.
* [LatentCommBench](../papers/2612.03355.md) - splits the documents of 7,405 questions between two senders that cannot see the question; the supporting-fact labels serve to measure how much forwarded content is evidence.
* [CAMEL Framework](../papers/2612.18082.md) - single- vs multi-agent harness comparison with local vector search: multi-agent gains up to 10.01 EM (Qwen3.5-27B) but loses 3.53 EM on Qwen3.5-35B-A3B.

# Notes

The three uses are not comparable: DeepStress replaces retrieval with a simulator, CoWISE searches a Wikipedia corpus, and LatentCommBench supplies all documents, distractors included.

# Related

* [BrowseComp-Plus](browsecomp-plus.md) - the second question source in DeepStress, where accuracy without evidence is near zero.
* [Search agents](../topics/search-agents.md)
