---
type: Topic
title: Model routing and handoff in agents
description: Papers about dividing one agent task between models of different cost and capability, by routing requests or turns, handing a task from one model to another mid-trajectory, or assigning roles, and about when that saves cost without losing accuracy.
tags:
- model-routing
- model-handoff
- cost-efficiency
- long-horizon-agents
timestamp: 2026-12-23T00:00:00Z
---

# Scope

This topic tracks how agent systems split work between expensive capable models and cheaper efficient ones within long-horizon tasks: query-level routing, per-turn routing, one-time handoffs with workspace and history transfer, and role-level allocation (for example a strong model for planning or diagnosis and a small model inside components). It covers the decision signals (task progress, uncertainty, learned detectors), the transfer of state between models, and the cost accounting used to claim savings. Spending more compute on one model belongs to [Agent test-time scaling](agent-test-time-scaling.md); teams of agents with distinct roles but no cost motive belong to [Multi-agent systems](multi-agent-systems.md).

# Papers

* [AgentBaton](../papers/2610.35959.md) - one-time handoffs inside DeepSWE and Terminal-Bench tasks: capable-to-efficient handoffs after a working artifact and real feedback keep most accuracy, efficient-to-capable ones rarely save money, and a Qwen3.5-2B detector picks the handoff turn online, cutting API cost by 65.9% on average over 11 model pairs.
* [AnyS1](../papers/2611.23751.md) - step-level division of labor inside compiled skill workflows: a 4B decision model answers enumerable steps in one forward pass and a calibrated confidence gate sends the rest to the large model; adds 5 to 19 points of cost saving on top of compilation while staying within about a point of the all-large-model workflow.
* [WorkX](../papers/2612.36899.md) - per-turn routing between an on-device and a cloud model over one shared log with separate compacted views; on nine simulated conversations cloud tokens fall 42.61% and the mean score falls from 95.53 to 86.44.

# Synthesis

The three papers switch models at different grains: AgentBaton once per task, AnyS1 at single enumerable steps inside a compiled workflow, and WorkX at every user turn. They also differ in what crosses the switch. AgentBaton passes the full history in context or as a log file, while WorkX passes only the request and final reply of turns the other model ran and leaves the tool calls in a shared log.

Their quality results point the same way: what the cheap model is given matters as much as how often it is used. AgentBaton keeps most accuracy when the handoff comes after a working artifact and real feedback, and AnyS1 stays within about a point of the large model on steps with enumerable answers. WorkX sends whole turns to the device on estimated difficulty alone, and those turns score 18.52 points lower than the same turns in the cloud (reader comparison; the tasks and metrics differ). WorkX also shows that the share of work done locally is a poor guide to savings, since two conversations with the same share used 51.0% and 2.0% of baseline cloud tokens.

# Open Questions

* AgentBaton counts its locally run receiver as free. Under a cost model that charges local inference and the detector, which handoff configurations still sit on the accuracy-cost frontier?
* Readiness signs for handing off (an artifact exists, feedback was obtained, remaining work is local) come from coding tasks. Do the same signs hold for tool-agent-user, web, or GUI tasks, or does each domain need its own detector?
* Turn-level handoff and role-level allocation (a strong model only for diagnosis or coordination, as in HEELO's Dev-Primitives) are two ways to use a cheap model. Which gives the better trade-off on the same tasks, and do they combine?
* AnyS1 delegates single enumerable steps to a 4B scorer only after a skill has been compiled into typed steps, and most of its saving comes from the compilation. In an uncompiled agent loop, can decision points be located at run time cheaply enough for step-level delegation to pay, and how does it compare with AgentBaton's one-time handoff on the same tasks?
* WorkX routes on difficulty and calls the result privacy-first, but later cloud turns receive the replies of earlier local turns. What would a router look like that also limits which content may cross, and what would that cost in quality?
