---
type: Tool
title: MiniMax-H3
description: A pretrained video generation model that code-driven world models in this wiki keep frozen and specialize with LoRA adapters so it renders videos from agent-written proxies.
tags:
- video-generation
- world-models
- code-driven-world-models
timestamp: 2026-12-17T00:00:00Z
---

# Definition

MiniMax-H3 is a video generation model from MiniMax. The papers in this wiki use it as a frozen backbone and train a rank-128 LoRA adapter on it, so that it renders video following a coarse proxy produced by an agent-built program: projected 2D boxes in one paper, an RGB proxy video in the other. AuraWorld uses its Base Ref2VA variant at 192 frames and 24 fps and notes that, as a distilled generator, it loses some visual quality under LoRA fine-tuning; JiT-World trains its adapter at 832x480 and distills the result into a four-step streaming renderer. This description follows how the two papers use it; the model's own report is not in this wiki.

# Papers

* [Just-in-Time Worlds (JiT-World)](../papers/2612.22951.md) - frozen backbone of its box-conditioned streaming renderer: one rank-128 LoRA trained on about 100,000 real-video clips with tracked boxes, shared across all worlds.
* [AuraWorld](../papers/2612.26709.md) - frozen backbone with one rank-128 LoRA per world, trained over two rounds on agent-verified proxy-video pairs; also the backbone of two of its baselines (Code World Model with its own LoRA, Code Video Model unadapted).

# Notes

Both papers condition the same backbone on agent-written proxies and both compare against EdenLive, but they differ in proxy and in scope: JiT-World trains one renderer from real footage for any world, while AuraWorld trains one adapter per world from its own agents' reviewed outputs.

# Related

* [World models as agent environments](../topics/world-model-environments.md)
