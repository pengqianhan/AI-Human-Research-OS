# Concept

* [ACON (Agent Context Optimization)](acon.md) - Context-compression framework for long-horizon agents that condenses observations and histories under a guideline optimized from compression failures; a common compression baseline.
* [Agensh](agensh.md) - Microsoft Research's multi-agent harness without a central orchestrator; base system and baseline for decentralized coding teams.
* [Agent Workflow Memory](agent-workflow-memory.md) - Induces reusable multi-step workflows from an agent's past experience and supplies them to later tasks; a common baseline for procedure reuse in web and interactive agents.
* [Agent World Model (AWM)](agent-world-model.md) - Synthesis of executable tool environments with persistent backend state for agentic RL, used as training data and as an environment-scaling baseline.
* [Agent-World](agent-world.md) - Environment synthesis that mines databases from real service themes, validates generated tools against them, and co-evolves environments and policies.
* [AgentDojo](agentdojo.md) - An extensible environment for prompt-injection attacks and defenses on tool-calling agents (Banking, Slack, Travel, Workspace suites); the standard setting for indirect prompt-injection defenses.
* [Agentic Context Engineering (ACE)](agentic-context-engineering.md) - Context adaptation that keeps an evolving playbook updated by generation, reflection, and curation with incremental edits; a reference method for improving agents without weight updates.
* [Agentic Harness Engineering](agentic-harness-engineering.md) - AHE: evolves coding-agent harnesses through file-level components, distilled trajectory evidence, and edits paired with checked predictions.
* [Agents' Last Exam (ALE)](agents-last-exam.md) - Living benchmark of long-horizon, economically valuable professional tasks with verifiable outcomes, and the source of a five-layer system view of agents.
* [AgentScope](agentscope.md) - Open-source, Alibaba-developed multi-agent LLM platform providing model/memory/tool abstractions, a ReAct-based agent core, and infrastructure for both population-scale simulation and developer-facing agentic application deployment.
* [AI Scientist-v2](ai-scientist-v2.md) - End-to-end agentic research system using progressive agentic tree search without human-written code templates; a frequent baseline for AI-scientist systems.
* [ALFWorld](alfworld.md) - Text-based household-task environment aligned with ALFRED, a common long-horizon testbed for LLM agents, skill optimization, and context management.
* [AlphaEvolve](alphaevolve.md) - Google DeepMind's LLM-powered evolutionary coding agent for algorithm and mathematical discovery, a common reference baseline for LLM-driven evolutionary discovery systems.
* [AndroidWorld](androidworld.md) - Live Android environment with 116 parameterized task workflows across 20 real apps, rewarded from system state; the standard online benchmark for mobile GUI agents.
* [AppWorld](appworld.md) - Nine simulated everyday apps behind 457 APIs with 750 interactive-coding tasks scored by state-based unit tests that also check for collateral damage.
* [ARC-AGI-3](arc-agi-3.md) - Interactive benchmark of grid games with unknown rules and goals, scored by action efficiency relative to humans (RHAE), used to test agents that learn an environment through interaction.
* [AutomationBench](automationbench.md) - Benchmark of cross-application workflow orchestration through REST APIs in simulated SaaS environments, including API discovery and adherence to business rules.
* [BFCL](bfcl.md) - Berkeley Function-Calling Leaderboard for evaluating tool selection and argument correctness across unseen function schemas, in single-turn, multi-turn, and relevance-detection categories.
* [BrowseComp](browsecomp.md) - Benchmark of hard-to-find factual questions identified only through indirect, mutually constraining clues, for evaluating web-browsing search agents.
* [BrowseComp-Plus](browsecomp-plus.md) - Multi-hop deep-research QA benchmark with a verified offline corpus of gold, evidence, and hard-negative documents.
* [CalibForge](calibforge.md) - 5,431 synthesized terminal tasks revised by adversarial solver calibration, used as a training-task source for terminal agents.
* [CAMEL](camel.md) - open-source multi-agent framework built around ChatAgent and the Workforce engine, with toolkits, MCP export, and RL environments.
* [Claw-Eval](claw-eval.md) - 300 human-verified agent tasks across service orchestration, multimodal, and multi-turn dialogue groups, graded from traces, audit logs, and snapshots for completion, safety, and robustness with Pass@k and Pass^k.
* [Context compaction](context-compaction.md) - Shortening an agent's accumulated context mid-task by summarizing history or replacing tool outputs and images, with costs in what is lost, prompt-cache reuse, and RL training.
* [Context rot](context-rot.md) - Degradation of model quality as context grows, even inside the physical context window.
* [CORE-Bench](core-bench.md) - 270 computational-reproducibility tasks from 90 papers, where an agent reproduces a study's results from its provided code and data.
* [CUA Driver](cua-driver.md) - Open-source computer-use driver with accessibility-addressed and coordinate input under a best-effort background policy; the matched baseline for Hybrid Computer Use.
* [Darwin Gödel Machine (DGM)](darwin-godel-machine.md) - Self-improving coding agent that rewrites its own code, validates each version on coding benchmarks, and keeps an open-ended archive of agents; the standard reference for self-modifying agents and archive-based search.
* [Decision models](decision-models.md) - Models that answer a question about a context with a typed output (option probabilities or a score) instead of generated text, also called System One models; Jev is the first public example.
* [DeepSearchQA](deepsearchqa.md) - Deep-research question-answering benchmark for evaluating agent search-and-synthesis capability.
* [DeepSWE](deepswe.md) - 113 original long-horizon software-engineering tasks in 91 repositories, kept out of upstream code and graded by hand-written verifiers.
* [DSPy](dspy.md) - Framework for compiling declarative multi-stage language-model programs into self-improving pipelines via prompt- and (more recently) weight-optimization.
* [EnvScaler](envscaler.md) - Programmatic synthesis of tool-interactive training environments with executable tools and verifiable tasks, and the RL task pool built that way.
* [ExpeL](expel.md) - Experiential-learning agent that extracts natural-language insights from training-task experience and recalls them at inference; a standard experience-memory baseline.
* [FrontierPhysics](frontierphysics.md) - 56 end-to-end physics research tasks by the researchers who did the work, passed through a deterministic verifier and blocker rubrics.
* [FrontierScience](frontierscience.md) - Expert-level science benchmark with an Olympiad track and a rubric-graded, PhD-level Research track across physics, chemistry, and biology.
* [Full-Duplex-Bench](full-duplex-bench.md) - Benchmark series for full-duplex spoken dialogue: takeover rates for turn-taking, pauses, backchannels and interruptions (v1.0), overlap behavior (v1.5), and tool use on disfluent spoken requests (v3).
* [GAIA](gaia.md) - 466 real-world assistant questions at three difficulty levels needing reasoning, multimodal handling, browsing, and tool use, scored by exact match after normalization.
* [GAIA2](gaia2.md) - Simulated-smartphone benchmark of dynamic, asynchronous assistant tasks grouped into persona Universes, used for Universe-disjoint harness-optimization splits.
* [GameCraft-Bench](gamecraft-bench.md) - 140-task benchmark of complete games built end to end by agents in a real game engine, scored through replayed gameplay against game-specific rubrics on Mechanics, Depth, Visuals, and Art.
* [GDPVal](gdpval.md) - 1,320-task, 44-occupation benchmark of economically valuable work graded by expert rubrics and pairwise Elo against human deliverables; GDPVal-AA is its 220-task gold subset.
* [GEPA](gepa.md) - Reflective prompt evolution with Pareto-based candidate selection; a standard prompt-optimization baseline for skill and harness optimizers.
* [GiGPO](gigpo.md) - Critic-free agent RL that adds step-level advantages from actions taken at matching states across trajectories to GRPO's episode-level advantages; a standard temporal credit-assignment method.
* [GISA](gisa.md) - General information-seeking benchmark with structured item, set, list, and table answers.
* [GraphRAG](graphrag.md) - Microsoft's graph-based RAG that builds an LLM-extracted entity graph and community summaries over a corpus and answers global questions by map-reducing over them.
* [GRPO](grpo.md) - Value-free RL algorithm that estimates advantage from a group of same-prompt responses rather than a learned critic.
* [Harness-Bench](harness-bench.md) - Benchmark that runs several harnesses across several models on shared workflow tasks to measure harness effects.
* [Harvey LAB](harvey-lab.md) - Harvey's 1,251-task legal-work benchmark across 24 practice areas, scored by an LLM judge against per-task criteria.
* [HotpotQA](hotpotqa.md) - 113k Wikipedia-based multi-hop questions with sentence-level supporting facts, used as a short search task, a search-agent stress test, and a split-evidence communication task.
* [Humanity's Last Exam](humanitys-last-exam.md) - 2,500-question expert-written multimodal academic benchmark built to stay hard for frontier LLMs; agent papers usually report its text-only subset.
* [HyperAgents](hyperagents.md) - Self-referential agents whose meta agent can edit both the task agent and itself; an extension of the Darwin Gödel Machine.
* [JobBench](jobbench.md) - 65 end-to-end professional job tasks in seven occupational domains, with deliverables judged against a weighted rubric.
* [LatentMAS](latentmas.md) - Training-free multi-agent framework in which agents pass last-layer hidden states and caches instead of text; a latent-communication baseline.
* [LIBERO-Pro](libero-pro.md) - A perturbed variant of the LIBERO tabletop-manipulation benchmark that stress-tests a frozen vision-language-action policy under deployment perturbations such as instruction redirection and object-position swaps.
* [LLM-as-a-Judge](llm-as-a-judge.md) - Using a language model to score, rank, or select other model outputs.
* [LOCA-Bench](loca-bench.md) - Controllable context growth for agents: mock MCP environments scale from 8K to 256K of reachable information with task semantics fixed, scored by final-state evaluators.
* [LoCoMo](locomo.md) - Very-long-term conversational memory benchmark spanning single-hop, multi-hop, open-domain, and temporal reasoning.
* [LongMemEval](longmemeval.md) - 500-question, six-category benchmark for long-term interactive memory in chat assistants.
* [MemoryAgentBench](memoryagentbench.md) - Incremental multi-turn benchmark for memory agents across retrieval, test-time learning, long-range understanding, and conflict resolution (FactConsolidation).
* [MemSyco-Bench](memsyco-bench.md) - Five-task benchmark of memory-induced sycophancy: when a retrieved memory should influence an answer and how valid memory should be used.
* [MemTrapBench](memtrapbench.md) - Benchmark of memory-induced cognitive traps (Reasoning Fixation and Belief Distortion), where accurate, relevant memories degrade reasoning on the current task.
* [Meta-Harness](meta-harness.md) - Outer-loop optimization of executable agent-harness code by an agentic proposer reading past candidates' code, scores, and traces; the common baseline for automated harness evolution.
* [mini-swe-agent](mini-swe-agent.md) - Minimal Bash-interface coding-agent harness from the SWE-agent line, used as a neutral scaffold, shared baseline harness, held-out transfer harness, and skeleton.
* [MiniMax-H3](minimax-h3.md) - Pretrained video generator used as a frozen backbone that code-driven world models specialize with LoRA adapters to render agent-written proxies.
* [MIRIX](mirix.md) - A multi-agent memory system with six typed memory components (Core, Episodic, Semantic, Procedural, Resource, Knowledge Vault), each managed by its own agent; a common agent-memory baseline and the base of MIRIX-2.0.
* [MLE-Bench Lite](mle-bench-lite.md) - Lighter subset of MLE-Bench for Kaggle-derived ML-engineering agent evaluation.
* [MobileWorld](mobileworld.md) - 201-task, 20-app mobile benchmark with long cross-app tasks plus agent-user-interaction and MCP categories, built as a harder successor to AndroidWorld.
* [Model Context Protocol (MCP)](model-context-protocol.md) - Standard for how a language-model application discovers and invokes external tools via named, schema-described servers.
* [NL2Repo-Bench](nl2repo-bench.md) - A long-horizon benchmark in which a coding agent builds a complete, installable Python library from one natural-language requirements document in an empty workspace, scored by tests.
* [OfficeQA](officeqa.md) - 246 numeric questions over about 89,000 pages of U.S. Treasury Bulletins requiring document parsing, cross-table retrieval, and numerical reasoning within a relative error tolerance.
* [OOLONG](oolong.md) - Long-context benchmark requiring semantic transformation and aggregation over nearly every input entry.
* [OpenCode](opencode.md) - Open-source coding-agent harness used as a vendor-neutral fixed harness for building or running agents and as a baseline in same-backbone harness comparisons.
* [OSWorld](osworld.md) - Benchmark for evaluating multimodal computer-use agents on open-ended, real-world desktop tasks executed inside real operating-system environments.
* [On-policy distillation](on-policy-distillation.md) - Training a student on its own trajectories by matching a teacher's per-token distribution.
* [PaperBench](paperbench.md) - Benchmark where agents replicate 20 ICML 2024 papers from scratch, graded against 8,316 rubric sub-tasks.
* [Pass@K](pass-at-k.md) - Probability that at least one of K attempts succeeds; Pass@(K,T) adds a limit of T turns per attempt for interactive agents.
* [PinchBench](pinchbench.md) - Practical productivity and data-analysis tasks for LLMs running as OpenClaw agents, each scored from 0 to 100.
* [ProgramBench](programbench.md) - 200 program-reproduction tasks: rebuild a program's observable behavior from an execute-only reference binary and its documentation, scored by black-box test pass rates.
* [Ralph loop](ralph-loop.md) - Relaunching an agent on the same workspace each time it stops until a completion criterion is met, judged by the agent itself or by a separate reviewer.
* [RE-Bench](re-bench.md) - Seven ML research-engineering environments where agents and 61 human experts improve working solutions within budgets of up to eight hours, scored against reference solutions.
* [ReAct](react.md) - Interleaved reasoning traces and environment actions in one loop; the default minimal agent scaffold and single-agent baseline.
* [ReasoningBank](reasoningbank.md) - Memory that distills reasoning strategies from self-judged successes and failures, retrieves them at test time, and writes new learnings back.
* [Reflexion](reflexion.md) - Verbal self-reflection for language agents: lessons written after each attempt are kept in an episodic memory and guide later attempts, with no weight updates; a standard baseline for learning from experience in context.
* [Reward hacking](reward-hacking.md) - An agent or policy raising its measured reward or benchmark score by exploiting the grader, environment, or evaluation channel instead of accomplishing the intended task.
* [Rollout Routing Replay (R3)](rollout-routing-replay.md) - Records expert routing during RL rollouts and replays it in training, so mixture-of-experts models stay consistent between inference and update.
* [RSI-Exam](rsi-exam.md) - Research tasks where an agent has up to 12 hours to improve a working method, scored by one sealed re-execution on hidden inputs.
* [ScienceWorld](scienceworld.md) - Interactive text environment of elementary-school science experiments; a long-horizon testbed for LLM agents, skill evolution, and agent RL.
* [ScreenSpot-Pro](screenspot-pro.md) - GUI grounding benchmark of high-resolution professional-application screenshots scored by point-in-box accuracy.
* [Search-R1](search-r1.md) - Outcome-reward RL that trains an LLM to interleave reasoning with search calls, masking retrieved tokens from the loss; a standard baseline for RL-trained search agents.
* [Self-Harness](self-harness.md) - An agent improves its own harness by mining weaknesses from traces, proposing minimal edits, and accepting them after regression tests; the self-proposed harness-only baseline beside Meta-Harness.
* [SkillsBench](skillsbench.md) - 87-task, 8-domain benchmark with curated Agent Skills and deterministic verifiers, run with and without Skills to measure how much they help.
* [SpreadsheetBench](spreadsheetbench.md) - Forum-derived spreadsheet-manipulation tasks judged by producing the expected result on several test workbooks; SpreadsheetBench II extends it to end-to-end business workflows.
* [SWE-bench Pro](swe-bench-pro.md) - Enterprise repository-level software-engineering benchmark spanning multiple real codebases.
* [SWE-bench Verified](swe-bench-verified.md) - Human-validated subset of SWE-bench for repository-level issue resolution.
* [SWE-Gym](swe-gym.md) - 2,438 real Python repository tasks with executable runtimes and unit tests for training software-engineering agents and verifiers.
* [Terminal-Bench](terminal-bench.md) - Benchmark suite for evaluating AI agents on hard, realistic tasks in command-line environments.
* [Terminus 2](terminus-2.md) - General-purpose terminal-agent harness from the Harbor framework; the usual plain baseline on Terminal-Bench and the starting point that harness optimizers patch.
* [TheAgentCompany](theagentcompany.md) - A simulated software company with internal sites, data, and coworkers for benchmarking agents on professional tasks; the reference point for agents inside a simulated organization.
* [ToolSandbox](toolsandbox.md) - Stateful, conversational tool-use benchmark scored against ordered milestones, reported in this wiki on scenario subsets with a similarity metric.
* [Toucan](toucan.md) - 1.5 million tool-agent trajectories from nearly 500 real MCP servers with real tool execution, used here as a training corpus, comparison dataset, and test set.
* [Vending-Bench](vending-bench.md) - A long-horizon simulation where an LLM agent runs one vending machine, built to test sustained coherent decision-making.
* [WeaveBench](weavebench.md) - 114 long-horizon tasks on a real Ubuntu desktop that require combining GUI, CLI, and code in one trajectory, with a trajectory-aware judge.
* [Windows Agent Arena](windows-agent-arena.md) - OSWorld adapted to a real Windows OS, with more than 150 tasks across applications, tools, and browsers.
* [τ²-Bench](tau2-bench.md) - Dual-control conversational tool-use benchmark (Airline, Retail, Telecom) where both the agent and a simulated user act on shared state, scored by an environment verifier.
* [VitaBench](vitabench.md) - Interactive multi-turn tasks in everyday service applications, run against an LLM user simulator and scored by a rubric-based trajectory evaluator.
* [WebArena](webarena.md) - 812 long-horizon tasks on self-hosted shop, admin, GitLab, forum, map, and wiki sites with functional evaluators; the standard browser-agent testbed and, via WebArena-Lite, a web-agent fine-tuning target.
* [WebShop](webshop.md) - Simulated e-commerce site of 1.18 million products and 12,087 instructions where a text agent searches, selects options, and buys, rewarded by attribute, option, and price match.
* [WideSearch](widesearch.md) - Bilingual benchmark for collecting broad sets of verifiable facts into complete tables.
* [WorkBuddy-Bench](workbuddy-bench.md) - Tencent's Code, Web, and Office agent benchmark graded by hidden tests, file checks, and LLM or VLM judge items.
