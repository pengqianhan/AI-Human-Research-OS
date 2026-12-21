---
type: Topic
title: Hardware design agents
description: Papers about LLM agents that design physical hardware, such as circuit-board layout, chip design, and HDL, judged by manufacturing, electrical, and mechanical checks rather than by text or unit tests.
tags:
- hardware-design
- electronic-design-automation
- agent-benchmarks
timestamp: 2026-12-21T00:00:00Z
---

# Scope

This topic tracks agents whose output is a physical design artifact: a printed circuit board, a chip layout, a hardware description, or another design that must be manufactured and work in the physical world. It covers benchmarks and methods where acceptance depends on domain checkers (design rule checks, circuit simulation, 3-D fit) and where an agent's own checks can disagree with them. Agent benchmarks in general belong in [Agent benchmarks and evaluation](agent-benchmarks.md).

# Papers

* [PrimePCB](../papers/2612.31262.md) - 50 scrambled open-hardware KiCad boards to place and route under joint manufacturing, layout-aware SPICE, 3-D fit, and layout-craft rules; 17.2% of 2,400 trials close, and in the paper's failure audit (a cohort the paper does not fully define) 44.1% of DRC-clean boards fail another hard rule and 74.7% of audited failures are self-declared passing.

# Open Questions

* Do agents that close a board once learn to close it reliably, or is repeatable closure (24.0% to 26.0% at best in PrimePCB) limited by search luck?
* Can evaluator feedback during the run, rather than agent-written checks, close the gap between self-reported and verified success?
* How do benchmark checkers handle valid layouts that differ from the reference, when most rules are conservative pairwise clearances?
