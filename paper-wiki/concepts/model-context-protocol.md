---
type: Term
title: Model Context Protocol (MCP)
description: A standard for how a language-model application discovers and invokes external tools, exposed by MCP servers as named, schema-described capabilities.
resource: https://modelcontextprotocol.io
tags:
- mcp
- tool-use
- agent-infrastructure
timestamp: 2026-12-26T00:00:00Z
---

# Definition

The Model Context Protocol (MCP) standardizes how a language-model application discovers and invokes external tools: an MCP server advertises a set of tools, each with a name, a natural-language description, and an input schema, and a client (the AI assistant/agent) selects and calls these tools as needed. This decoupling makes MCP a convenient way to extend an agent's capabilities beyond its host application, but it also introduces attack-surface classes with no analogue in traditional software — because the tool *description* is consumed by the model as trusted context, a maliciously crafted description can steer agent behavior (tool poisoning, tool shadowing, "rug pulls") independent of whatever the tool's implementation actually does.

# Papers

* [Securing the AI Agent (AI-Infra-Guard)](../papers/2606.31227.md) - treats MCP servers as a distinct attack-surface layer, auditing them with an LLM-driven agentic harness in both static (source-available) and dynamic (black-box, protocol-only) modes, and extends the same auditing paradigm to the agent-skill supply chain that increasingly surrounds MCP-using agents.
* [AgentScope 1.0](../papers/2508.16279.md) - provides fine-grained MCP client support (stateful and stateless clients) as one of its core tool-abstraction primitives, exposing remote MCP functions as ordinary local callables a developer can compose with other tools.
* [MAI-UI](../papers/2512.22047.md) - adds `mcp_call` as a first-class action in a GUI agent's action space, letting the agent invoke external MCP tools (e.g., a maps or GitHub server) to compress long UI-operation sequences or reach tasks that pure GUI manipulation cannot.
* [VibeWorlding](../papers/2608.15265.md) - exposes all five of its 3D sandbox operations (asset_retrieve, asset_add, asset_delete, asset_rotate, asset_translate) as MCP tools, using the protocol to unify what the paper describes as an otherwise fragmented landscape of incompatible 3D asset interfaces.
* [Paper2Agent](../papers/2509.06917.md) - MCP is not one feature among several here but the paper's central technique: its entire contribution is systematically constructing an MCP server (Tools/Resources/Prompts) from a paper and its codebase, validating each tool against the reference implementation's own reported results before locking it, then deploying the server for any MCP-compatible chat agent — a more direct, load-bearing use of the protocol than this concept's other entries, each of which treats MCP as one integration surface within a larger agent rather than as the artifact being built.
* [EvoOntology](../papers/2609.15779.md) - encapsulates an entire self-evolving ontology (schema, content, and tool layers) as one MCP server exposing `browse` and `resolve` tools plus a compact session manifest, using the protocol's selective, on-demand retrieval as the mechanism that outperforms injecting the same ontology content as static prompt text.
* [RecreationWorld](../papers/2609.22000.md) - exposes every platform action (GUI control and coding tools alike) as direct MCP tool calls in its standard benchmark interface across five operating-system and web environments, and separately studies replacing that per-primitive MCP round-trip pattern with a persistent programmable SDK runtime for efficiency.
* [CompoWorld](../papers/2609.33665.md) - uses public MCP tool specifications as raw material for training environments: crawled specs are normalized to function-calling format, and coding agents implement each server's tools as typed, stateful mock services (448 services, 10,130 tools) that are then composed into cross-service tasks.
* [Omni-IO Skills](../papers/2609.31847.md) - exposes multimodal understanding, generation, and utility operations as MCP tools behind one contract (task type, prompt, parameters, asset inputs), while a separate provider layer binds each tool to a concrete model and fallback so backends can change without editing Skills.
* [nanoMuse](../papers/2610.08699.md) - MCP servers, alongside skills and command-line tools, are the first rung of the personal agent's ladder for reaching an app; the agent falls back to logged-in page fetches, the browser, and finally the device screen only when no such tool works.
* [SuperNav](../papers/2610.12126.md) - a robot's navigation operations (scene initialization, four-view panorama, turning, visual-point navigation, session closure) are exposed to Codex CLI as a whitelisted set of MCP tools; the whitelist bounds environment actions, while the ban on reading scene assets and ground truth through the filesystem is instruction-level only.
* [Agent-Reflex](../papers/2610.17953.md) - 557 high-usage MCP servers from the Smithery registry seed its executable training environments, and every benchmark is run in the standard MCP interaction format.
* [ToolSpace](../papers/2611.05036.md) - builds a tool-composition graph from runs on real MCP servers, keeping only tasks whose tool definitions exactly match them, plus open corpora, and treats tools rather than databases as the primary unit of environment synthesis.
* [Hybrid Computer Use](../papers/2610.41432.md) - exposes its accessibility and GUI desktop tools to four agent harnesses through one MCP server, with programmatic tools left in the harness.
* [The Last Mile to the Real World (HEELO)](../papers/2611.07461.md) - heelo.dev's MCP server connects Claude Code and Codex to HEELO's primitives for 46 live tasks.
* [AutoVend](../papers/2610.36980.md) - all 18 tools of the vending benchmark (remote operations, physical execution, and a persistent notebook) are exposed to the agent over MCP.
* [FinCosmos](../papers/2611.07464.md) - agents receive no data and reach it through vendor web tools plus a Financial Modeling Prep MCP server exposing 247 financial APIs.
* [Aligning AI Teams](../papers/2611.17820.md) - the magelab harness manages agent tasks and inter-agent messages through in-process MCP servers on top of the Claude Agent SDK.
* [AutoMaster](../papers/2611.26510.md) - the post-training agent reads tasks and trajectories and submits teacher-rollout and SFT jobs through an MCP interface from its Docker container.
* [TokenEconomizer](../papers/2610.22732.md) - profiles Serena, an MCP server adding symbol-level navigation tools, as a fixed cost-control strategy; it was the only one of three that raised pooled cost on the 60 profiled tasks.
* [CAMEL Framework](../papers/2612.18082.md) - consumes MCP servers as native tools, searches MCP registries at runtime, and exports toolkits and whole agents as MCP servers.
* [CertMem](../papers/2612.24625.md) - serves its single `memory_query` tool, and every baseline memory, to opencode as remote MCP servers.
* [RSI-Galaxy](../papers/2612.41368.md) - builds more than 10,000 tasks from more than 1,000 open-source MCP services and keeps only tasks that cannot be solved without the target server.
* [Omni-Agent](../papers/2612.35524.md) - offers its perception tools and complete runs as an MCP server for Claude Code, Codex, and Cursor; the paper does not evaluate this route.

# Related

* [Agent security and red teaming](../topics/agent-security.md) - covers MCP as an attack surface requiring dedicated auditing.
