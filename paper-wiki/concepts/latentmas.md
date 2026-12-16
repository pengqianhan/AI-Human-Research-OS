---
type: Method
title: LatentMAS
description: A training-free multi-agent framework in which LLM agents reason in last-layer hidden states and pass them, through a shared latent working memory of key-value caches, to the next agent instead of writing text; used in this wiki as a latent-communication baseline.
resource: https://arxiv.org/abs/2511.20639
tags:
- multi-agent-systems
- latent-communication
- kv-cache
timestamp: 2026-12-16T00:00:00Z
---

# Definition

LatentMAS (Zou et al., "Latent Collaboration in Multi-Agent Systems", arXiv:2511.20639) lets LLM agents collaborate without text. Each agent generates "latent thoughts" autoregressively from its last-layer hidden embeddings, and a shared latent working memory carries each agent's internal representations to the next agent without re-encoding. The original paper reports, across nine math, science, commonsense, and code benchmarks, up to 14.6% higher accuracy than single agents and text-based multi-agent baselines, 70.8 to 83.7% fewer output tokens, and 4 to 4.3x faster inference. It needs no training but does need access to model internals, so it runs only on open models.

# Papers

* [LatentCommBench](../papers/2612.03355.md) - evaluated without training; masking earlier agents' latent states raises its macro accuracy from 36.46 to 72.01, one of the findings that latent states can hurt.
* [More Agents, More Echo](../papers/2612.24280.md) - one of the latent protocols in its orchestrator-worker study; adding the fingerprint back-channel raises it only 3.2 and 4.6 points, the smallest gains of any protocol there.
* [The Last Mile to the Real World](../papers/2611.07461.md) - cited among latent communication methods and used as a baseline in its multi-agent companion study.

# Notes

The two wiki papers that test LatentMAS under conditions it was not designed for both find it weak: LatentCommBench finds most receivers ignore message content, and the echo paper finds its blind accuracy (40.8 and 40.2) barely changes when only missing facts are relayed. Both are third-party settings, unlike the original paper's benchmarks.

# Related

* [Multi-agent systems](../topics/multi-agent-systems.md) - the topic where latent communication between agents is discussed.
