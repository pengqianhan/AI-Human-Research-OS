---
type: Tool
title: CAMEL
description: An open-source multi-agent LLM framework from CAMEL-AI.org, begun with the 2023 role-playing paper, now built around ChatAgent and the Workforce engine, with toolkits, MCP export, RL environments, and data generation.
resource: https://github.com/camel-ai/camel
tags:
- multi-agent-systems
- agent-frameworks
- llm-agents
timestamp: 2026-12-15T00:00:00Z
---

# Definition

CAMEL began as a role-playing method in which a user agent and an assistant agent cooperate on a task, and grew into a general open-source framework (Apache-2.0). Its two entry points are ChatAgent, a single agent configured by system message, model, tools, and memory, and Workforce, which decomposes a task into a tree of subtasks, assigns them to workers (single agents or role-playing pairs) through asynchronous channels, retries or reassigns failures, and aggregates results. Around these sit browser, terminal, and code-execution toolkits, retrieval, two-way Model Context Protocol support, Gym-style environments for RL, and synthetic data pipelines. Ecosystem projects include OASIS (large-scale social simulation), OWL (optimized Workforce learning), and the Eigent desktop app.

# Papers

* [CAMEL Framework](../papers/2612.18082.md) - the framework's own description, with systems built on it for 10 benchmarks and 18 applications; few results isolate what orchestration adds.
* [Very Large-Scale Multi-Agent Simulation in AgentScope](../papers/2407.17789.md) - lists CAMEL among multi-agent platforms it says are limited in agent count and efficiency for simulation; the CAMEL paper later reports a million-request scheduling test against an OASIS baseline.
* [WideSeek-R1](../papers/2602.04634.md) - contrasts hand-crafted-workflow frameworks such as CAMEL, and OWL's turn-taking hierarchy, with its own jointly trained parallel lead-subagent design.

# Notes

Most papers in this wiki cite CAMEL only as the 2023 role-playing work in related-work lists. The 2026 framework paper is a different, much broader artifact, so check which one a citation means.

# Related

* [AgentScope](agentscope.md) - another open-source multi-agent platform with a comparable model, memory, and tool stack and a million-agent simulation claim.
* [Model Context Protocol (MCP)](model-context-protocol.md) - CAMEL can consume MCP tools and export toolkits and whole agents as MCP servers.
