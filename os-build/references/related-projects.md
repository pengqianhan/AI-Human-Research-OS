# Related Projects

External projects that are related to the Research OS or served as design
references, but are not close enough to list under "Similar Projects" in the
[README](../../README.md#similar-projects). Descriptions follow each project's
own summary; links were checked on 2026-09-29. Add a project here when it
informs the OS without being a research environment of the same kind; move it
to the README list when it is. A weekly
[keyword scan](../../.github/workflows/scan-related-projects.yml) of GitHub
proposes new entries in a pull request; prune them there before merging.

When pruning, drop loops that modify, measure, and keep changes against one
codebase metric (Karpathy-style autoresearch): they optimize code rather than
carry long-horizon research. Prefer system-level projects, with their own
infrastructure and extension points, to skill collections, which simplify as
models improve.

## Research agents and workbenches

- [OpenScience](https://github.com/synthetic-sciences/openscience): an
  open-source AI workbench for scientific research, a research agent that plans,
  gathers evidence, runs code and experiments, and writes up results as a
  desktop app, CLI, or browser workspace.
- [Microsoft ResearchStudio](https://github.com/microsoft/ResearchStudio): a
  collection of Claude Code and Codex skills covering the research lifecycle,
  from an under-specified direction to a published paper, plus posters and
  videos. Its idea suite is vendored in
  [collected-skills/ResearchStudio-Idea](../../research-skills-hub/collected-skills/ResearchStudio-Idea/README.md).
- AutoR (`https://github.com/AutoX-AI-Labs/AutoR`): autonomous research
  workflow and artifact design. The upstream returned 404 on 2026-09-29, and
  [AutoR/](AutoR/) here is a submodule pointer without content.
- [autolab](https://github.com/autolabhq/autolab): a benchmark for evaluating AI
  agents on frontier, ultra-long-horizon auto-research tasks.
- [AutoScholarLoop](https://github.com/damonwan1/AutoScholarLoop): A multi-agent
  AUTO Research loop for idea discovery, experiment execution, evidence-grounded
  paper writing, quality audit, and live Web observation from AI group, CNIC,
  CAS.
- [AutoResearchClaw](https://github.com/aiming-lab/AutoResearchClaw): Fully
  autonomous & self-evolving research from idea to paper. Chat an Idea. Get a
  Paper.
- [AutoResearch](https://github.com/EvoMap/AutoResearch): AI/ML research agents
  from idea to paper-ready evidence. An EvoMap open-source project.
- [NanoResearch](https://github.com/OpenRaiser/NanoResearch): NanoResearch: The
  Autonomous AI Research Assistant.
- [Arbor](https://github.com/RUC-NLPIR/Arbor): A generalist autonomous research
  agent — runs experiments, researches, and iteratively optimizes, autonomously.
- [Principia](https://github.com/pzqpzq/Principia): Principia extracts reusable
  principles, composes those principles into traceable research ideas, and helps
  researchers inspect why an idea may be worth testing.
- [Anti-Autoresearch](https://github.com/wanshuiyin/Anti-Autoresearch): Don't
  trust an autoresearch paper at face value. Reviewer-side integrity forensics
  (self-consistency + fabrication), deterministic verdict.
- [XScientist](https://github.com/smileformylove/XScientist): Turn ideas into
  autonomous research with Git-like evidence histories—inspectable,
  reproducible, and reversible.
- [agi](https://github.com/hyperspaceai/agi): The first distributed AGI system.
  Thousands of autonomous AI agents collaboratively train models, share
  experiments via P2P gossip, and push breakthroughs here. Fully peer-to-peer.
  Join from your browser or CLI.
- [aideml](https://github.com/WecoAI/aideml): AIDE: an LLM agent for machine
  learning engineering - the research Weco grew out of. Referenced in OpenAI
  MLE-bench.
- [luxas](https://github.com/Muuuun/luxas): An autonomous research colleague —
  from a question to a compiled manuscript, while you sleep.
- [CORAL](https://github.com/Human-Agent-Society/CORAL): Open-source
  autoresearch powered by autonomous coding agents. Run Claude Code, OpenCode,
  and Codex with grading, shared knowledge, and multi-agent evolution. Accepted
  at COLM 2026.
- [FOREST](https://github.com/mikamikasuki/FOREST): FOREST is a research agent
  for long-horizon science, where evidence gets lost, errors compound, and goals
  drift.
- [wisp-science](https://github.com/xuzhougeng/wisp-science): Open-source,
  local-first desktop AI research workbench for scientific computing with
  Python/R, MCP bioinformatics tools, SSH/WSL/GPU runtimes, and OpenAI/Anthropic
  models.
- [scholaraio](https://github.com/ZimoLiao/scholaraio): Scholar All-In-One: A
  research infrastructure for AI agents.
- [ResearchClawBench](https://github.com/InternScience/ResearchClawBench):
  ResearchClawBench: Evaluating AI Agents for Automated Research from
  Re-Discovery to New-Discovery.
- [Polaris](https://github.com/ZJU-REAL/Polaris): Toward Autonomous Scientific
  Discovery.
- [Agon](https://github.com/AutoResearch-Factory/Agon): Claude Code plugin for
  autonomous AI research — multi-agent loops take a bare topic all the way to
  running experiments, with no human-written experimental code.
- [station](https://github.com/dualverse-ai/station): The Station is an
  open-world multi-agent environment where AI agents pursue autonomous
  scientific discovery and build a shared literature.
- [EAR (EffectiveAutoResearch)](https://github.com/liyingze07-svg/EffectiveAutoResearch-EAR-):
  An open research workbench for idea discovery, autonomous mathematics, and
  evidence-grounded rebuttals.
- [PaperBanana](https://github.com/dwzhu-pku/PaperBanana): a reference-driven
  multi-agent framework for automated academic illustration generation. The
  hub's
  [drawio-paper](../../research-skills-hub/open-paper-skills/drawio-paper/SKILL.md)
  skill follows its pipeline and uses its PaperBananaBench references.
- [claude-scholar](https://github.com/Galaxy-Dawn/claude-scholar):
  Semi-automated research assistant for academic research and software
  development. Supports Claude Code, Codex CLI, Kimi Code CLI, and OpenCode
  across ideation, coding, experiments, writing, and publication.
- [loopx](https://github.com/loopx-project/loopx): Turn long-horizon goals into
  verifiable results. A local-first semantic control plane and research
  workbench for long-running agent teams, across sessions and runtimes.
- [Research-Assistant-Agent](https://github.com/zzp1221/Research-Assistant-Agent):
  Multi-agent research execution system: paper reproduction, benchmark
  evaluation, AutoResearch and claim-evidence graphs.
- [PRAXIST](https://github.com/sapientinc/PRAXIST): Autonomous research system
  for measurable, computer-executable research.
- [DeepAnalyze](https://github.com/ruc-datalab/DeepAnalyze): DeepAnalyze is the
  first agentic LLM for autonomous data science. 你的AI数据分析师，自动分析大量数据，一键生成专业分析报告！.
- [hyperresearch](https://github.com/jordan-gibbs/hyperresearch): Convert Claude
  Code or Codex into the most intelligent Deep Research Agent. Collect, search,
  and synthesize web research into a persistent, searchable wiki that builds on
  itself. Hosted API + MCP: hyperresearch.ai.
- [SoL-Pi](https://github.com/NVlabs/SoL-Pi): SoL-Pi: Scaling Auto-Research
  Loops for Efficient Agent Harnesses.
- [ToolUniverse](https://github.com/mims-harvard/ToolUniverse): Democratizing AI
  scientists with ToolUniverse.
- [claude-code-my-workflow](https://github.com/pedrohcgs/claude-code-my-workflow):
  A ready-to-fork Claude Code template for academic research — papers, data
  analysis (R, Stata, Python), slides and teaching — with multi-agent review,
  enforced quality gates and replication protocols.
- [autokernel](https://github.com/RightNow-AI/autokernel): Autoresearch for GPU
  kernels. Give it any PyTorch model, go to sleep, wake up to optimized Triton
  kernels.
- [Roadmap-Docs](https://github.com/rashakil-ds/Roadmap-Docs): Best Data
  Science, Data Analytics, AI, and SDE roadmaps. This repository is continually
  updated based on the top job postings on LinkedIn and Indeed in the data
  science and AI domain.
- [feynman](https://github.com/Companion-Inc/feynman): The open source AI
  research agent.
- [DeepScientist](https://github.com/ResearAI/DeepScientist): Now, Stronger AI
  Pushes Frontiers, Stronger Our Shared Future.
- [AutoSci](https://github.com/PKU-DAIR/AutoSci): Karpathy's LLM-Wiki vision,
  fully realized — wiki-centric full-lifecycle AI research platform powered by
  Claude Code.
- [AI-Scientist-v3](https://github.com/SakanaAI/AI-Scientist-v3): The Agentic
  Scientist: Orchestrating Coding Agents for Automated Scientific
  (Co-)Discovery.
- [Agent-Native-Research-Artifact](https://github.com/ARA-Labs/Agent-Native-Research-Artifact):
  Research Artifact Protocol for Rigorous and Trustworthy AI Scientists.
- [Kosmos](https://github.com/jimmc414/Kosmos): Kosmos: An AI Scientist for
  Autonomous Discovery - An implementation and adaptation to be driven by Claude
  Code or API - Based on the Kosmos AI Paper - https://arxiv.org/abs/2511.02824.
- [dsh-Mimir-Academic-research](https://github.com/1692775560/dsh-Mimir-Academic-research):
  Mimir — 一站式科研工作台插件：LaTeX 论文边写边编译、arXiv 文献管理、实验追踪、指标图表、GPU 服务器 SSH
  任务编排，管理科研全周期。An open-source research workbench plugin for the whole research
  cycle.
- [MiroThinker](https://github.com/MiroMindAI/MiroThinker): MiroThinker is a
  deep research agent optimized for complex research and prediction tasks. Our
  latest models, MiroThinker-1.7, achieves 74.0 and 75.3 on the BrowseComp and
  BrowseComp Zh, respectively.
- [PaperSearch](https://github.com/dr-dumpling/PaperSearch): An agent-friendly
  tool to search papers, check journal metrics, download full texts via open
  access or school login (eduGAIN, OpenAthens).
- [NextTransformer](https://github.com/Interactive-Active-AI/NextTransformer):
  sunrise: A comprehensive, cutting-edge open-source framework for
  next-generation Transformers/LLM, with compute-matched benchmarking and a
  platform for autonomous architecture research.
- [AI-Scientist-v2](https://github.com/SakanaAI/AI-Scientist-v2): The AI
  Scientist-v2: Workshop-Level Automated Scientific Discovery via Agentic Tree
  Search.
- [AI-Scientist](https://github.com/SakanaAI/AI-Scientist): The AI Scientist:
  Towards Fully Automated Open-Ended Scientific Discovery.
- [gameautoresearch.github.io](https://github.com/gameautoresearch/gameautoresearch.github.io):
  Game Autoresearch Bench measures how well AI agents train game-playing
  policies under a compute budget.

## Agent runtimes and operating systems

- [wanman](https://github.com/chekusu/wanman): an agent-matrix runtime in which
  a local supervisor runs a network of Claude Code or Codex CLI agents in
  company-like roles (CEO, dev, devops, marketing) while the human observes;
  hosted edition at [wanman.ai](https://wanman.ai/). The desktop shell of
  [os-ui](../../os-ui/README.md) was inspired by wanman.ai, and running agents
  as CLI subprocesses on the user's own login parallels
  [os-harness](../../os-harness/README.md).
- [Apache Maka](https://github.com/apache/maka) (formerly `jackwener/maka-agent`):
  an agent workspace that keeps a complete record of everything it did.
- [eve](https://github.com/vercel/eve): an open framework for building agents.
- [duoduo](https://github.com/openduo/duoduo): an autonomous agent runtime.
- [rome](https://github.com/rome-os/rome): a compounding agent OS for recursive
  agents.
- [EvoScientist](https://github.com/EvoScientist/EvoScientist): EvoScientist is an out-of-the-box, self-evolving AI research buddy that adopts a human-on-the-loop paradigm—autonomously exploring, refining scientific judgment, and co-evolving alongside human researchers.
- [PhyAgentOS-core](https://github.com/PhyAgentOS/PhyAgentOS-core): PhyAgentOS
  is a Recursive Self-Improving (RSI) physical agent operating system that
  enables agents to recursively self-improve through agentic workflows.
- [Octopus-SI-OS](https://github.com/miuuyy/Octopus-SI-OS): A self-evolving
  agentic OS. A new architecture for agent execution, built on operating-system
  principles, with the harness as a path toward superintelligence.

## Layers above coding agents

Surveyed on 2026-11-21 for the repositioning recorded in
[ADR-0006](../../docs/adr/0006-desktop-workspace-trunk-and-plugins.md). Each
drives coding agents the user already has, or hosts them behind plugins; none
is a research environment. OpenResearch, the closest reference, is in the
README list.

- [ohmygame](https://github.com/WhiteTowerAI/ohmygame): The open-source studio
  for making games with AI. Your own one-person game studio. Everything you
  need to make games with AI, in one app. Game canvas. Bring your own key.
  Reference for the project workspace layout, the Agents settings page, and
  the plugin manifest.
- [deepseek-harness](https://github.com/deepseek-ai/deepseek-harness): DeepSeek
  Harness: Everything is a Plugin. Reference for the trunk-and-plugins idea;
  its plugin format is not adopted.
- [orca](https://github.com/stablyai/orca): Orca lets you run a fleet of bots
  with your own subscription (e.g. Claude Code, Grok, Agy, Codex). Available on
  desktop, mobile and remote runtime.
- [paperclip](https://github.com/paperclipai/paperclip): The open-source app
  everyone uses to manage agents at work.
- [t3code](https://github.com/pingdotgg/t3code): The best way to control Claude
  Code, Codex and more from any computer or phone.
- [multica](https://github.com/multica-ai/multica): Make humans and AI agents
  work as one team — open-source and self-hostable.
- [herdr](https://github.com/herdrdev/herdr): the runtime your coding agents
  live on.
- [vibe-kanban](https://github.com/BloopAI/vibe-kanban): Get 10X more out of
  Claude Code, Codex or any coding agent.
- [happy](https://github.com/slopus/happy): Orchestrate Claude, Codex and Grok
  in one app. Open-source (MIT), reuses the subscriptions you already pay for.
- [claude-squad](https://github.com/smtg-ai/claude-squad): Manage multiple AI
  terminal agents like Claude Code, Codex, OpenCode, and Amp.
- [ClawTeam](https://github.com/HKUDS/ClawTeam): "ClawTeam: Agent Swarm
  Intelligence" (One Command → Full Automation). Drives agents through tmux; no
  commits since 2026-05-09 when surveyed.
- [Alma](https://alma.now/): a closed-source desktop app the Human Owner named
  as a reference. Only its release repository,
  [alma-releases](https://github.com/yetone/alma-releases), is public; its
  source was not inspected.

## Self-improving systems (RSI)

- [autocontext](https://github.com/greyhaven-ai/autocontext): a recursive
  self-improving harness designed to help your agents (and future iterations of
  those agents) succeed on any task.
- [ScienceBuddy](https://github.com/Gen-Verse/ScienceBuddy): ScienceBuddy:
  Recursive-in-Recursive Self-Improvement for Interactive Scientific Agents.
- [agno](https://github.com/agno-agi/agno): The self-improving platform for
  agents.
- [letta](https://github.com/letta-ai/letta): Platform for stateful agents: AI
  with advanced memory that can learn and self-improve over time.
- [prime-agent](https://github.com/PrimeIntellect-ai/prime-agent): A
  self-improving RLM agent for coding workflows and long-running autonomous
  tasks.
- [EverOS](https://github.com/EverMind-AI/EverOS): One portable memory layer for
  every AI agent: local-first, Markdown-native, user-owned, and self-evolving
  across apps, tools, and workflows.
- [hive](https://github.com/aden-hive/hive): Multi-Agent Harness for Production
  AI.
- [PraisonAI](https://github.com/MervinPraison/PraisonAI): PraisonAI — Hire a
  24/7 AI Workforce. Stop writing boilerplate and start shipping autonomous
  self-improving agents that research, plan, code, and execute tasks.
- [evolver](https://github.com/EvoMap/evolver): The GEP-powered self-evolving
  engine for AI agents. Auditable evolution with Genes, Capsules, and Events.
- [reef](https://github.com/Human-Agent-Society/reef): Infrastructure for
  continually self‑improving agents.
- [Raven](https://github.com/EverMind-AI/Raven): The Harness of Harnesses •
  built for RSI: a trusted, persistent, self-evolving multi-agent ecosystem for
  all-domain collaboration.
- [KiroCrew](https://github.com/kirodotdev/KiroCrew): A persistent workspace for
  development work that self-improves and continues beyond one session.
- [letta-code](https://github.com/letta-ai/letta-code): Agents that self-improve
  with experience.
- [EvoAgentX](https://github.com/ANative-Lab/EvoAgentX): EvoAgentX: Building a
  Self-Evolving Ecosystem of AI Agents.
- [agent-beacon](https://github.com/Asymptote-Labs/agent-beacon): The
  cross-harness, self-improving memory layer for AI agents. Join our community:
  https://discord.com/invite/zdNChS2fBu.
- [penguin-harness](https://github.com/Prism-Shadow/penguin-harness): Unified
  and Stable RSI Platform.
- [Formal-Verification-RSI](https://github.com/sahibzada-allahyar/Formal-Verification-RSI):
  Formal verification for AI: a Lean 4 + Dafny proof checker that catches fake
  AI proofs (reward hacking), and verified recursive self-improvement (RSI) for
  coding agents. AI for math, physics and software engineering.
- [NeoHorse](https://github.com/TokenRhythm/NeoHorse): NeoHorse-1: Towards
  Recursive Self-Improvement via Agentic Post-Training with Routing Harness.
- [powercontext](https://github.com/oceanbase/powercontext): Agent memory:
  long-term memory & agent memory handoff. Claude Code & Codex.
- [Dream-RSI](https://github.com/zhengkid/Dream-RSI): The offical repo for
  "Dream-RSI: Recursive Self-Improvement through Evolving Worlds".
- [EvoOntology](https://github.com/ruc-datalab/EvoOntology): EvoOntology: A
  Self-Evolving Ontology Layer for Data Agents EvoOntology插件为Claude Code/Codex
  建立&进化本体层.
- [zylos-core](https://github.com/zylos-ai/zylos-core): Give your AI a life —
  open-source agent infrastructure for team collaboration.
- [RSI-Anything](https://github.com/Gen-Verse/RSI-Anything): RSI-Anything:
  Unlocking Recursive Self-Improvement with World Models.
- [opencrabs](https://github.com/opencrabs/opencrabs): The all-in-one AI agent.
  Build mobile apps, frontend, backend, manages files, deep research, schedule
  tasks and events. Self-improving, self-healing, fully autonomous. TUI, CLI and
  Daemon.
- [metabot](https://github.com/xvirobotics/metabot): 构建受监督的、自我进化的 Agent 组织的基础设施.
- [a-evolve](https://github.com/A-EVO-Lab/a-evolve): The official repository of
  "Position: Agentic Evolution is the Path to Evolving LLMs".
- [RSIAgent](https://github.com/AetherLabsAI/RSIAgent): A training-free
  multi-agent framework for recursive self-improvement in new environments
  through broad-then-deep autonomous exploration and reusable memory.
- [Recursive-Self-Improving-Loopers](https://github.com/eelbaz/Recursive-Self-Improving-Loopers):
  Recursive Self Improving Loopers: Autonomous Multi-Generation Recursive
  Self-Improvement (SelfWrite) & Banach Fixed-Point Alignment for Looped MoE
  Transformers.
- [gear](https://github.com/rsi-gear/gear): Toolkits for Recursive
  Self-improvement (RSI). A modular framework for recursive harness evolution.
- [hermit](https://github.com/Infini-AI-Lab/hermit): A framework for continual
  learning and recursive self-improvement through harness adapter evolution.
- [OpenRSI](https://github.com/FrontisAI/OpenRSI): Executable, measurable, and
  reproducible AI4AI toward recursive self-improvement. Home of OpenMLE and
  Frontis-MA1.

## Skills and lists

- [science-skills](https://github.com/JimLiu/science-skills): the Claude
  Science asset bundle, vendored as
  [research-skills-hub/claude-science-skills](../../research-skills-hub/claude-science-skills/index.md).
- [awesome-AI-for-research](https://github.com/pengqianhan/awesome-AI-for-research):
  the Human Owner's field map of AI systems, infrastructure, benchmarks, and
  papers for scientific discovery; [awesome-AI-for-research/](awesome-AI-for-research/)
  here is a submodule pointer to it.
- [Auto-Research-Skills](https://github.com/brycewang-stanford/Auto-Research-Skills):
  A curated hub of autonomous-research skills & agents — from idea to paper, on
  autopilot.
- [de-anthropocentric-research-engine](https://github.com/yogsoth-ai/de-anthropocentric-research-engine):
  A 267-skill research graph in pure markdown — 51 research operations built
  from 216 single-purpose steps, composed in any order with explicit
  backtracking. One npx install, no runtime, no MCP bindings.
- [skills](https://github.com/dzhng/skills): Reusable AI agent skills for
  software factories: explore ideas, write specs, implement, review, and run
  autonomous research. Works with Claude Code, Codex, and other skill-compatible
  agents.
- [scientific-agent-skills](https://github.com/K-Dense-AI/scientific-agent-skills):
  Turn any AI agent into an AI Scientist. The #1 Agent Skills library for
  science, used by 250,000+ scientists worldwide.
- [open-science](https://github.com/ai4s-research/open-science): Open Science
  Desktop — local-first, model-agnostic AI research workbench for macOS, Windows
  & Linux. Open-source Claude Science desktop alternative built on Tauri + MCP +
  agent skills.
- [Aut_Sci_Write](https://github.com/ShZhao27208/Aut_Sci_Write): Academic
  research skills suite for AI Agent — literature search/download
  (WoS+Elsevier+Springer), PDF extraction, figure cropping, review writing,
  Zotero sync, and PPT/Html generation.
- [academic-research-skills](https://github.com/Imbad0202/academic-research-skills):
  Academic Research Skills for Claude Code: research → write → review → revise →
  finalize. Its Codex-native sibling is
  [ARS-Codex](https://github.com/Imbad0202/academic-research-skills-codex).
- [Auto-claude-code-research-in-sleep](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep):
  ARIS (Auto-Research-In-Sleep) — Lightweight Markdown-only skills for
  autonomous ML research: cross-model review loops, idea discovery, and
  experiment automation.
- [AI-Research-SKILLs](https://github.com/Orchestra-Research/AI-Research-SKILLs):
  Comprehensive open-source library of AI research and engineering skills for
  any AI model. Package the skills and your claude code/codex/gemini agent will
  be an AI research agent with full horsepower. The hub's
  [ml-paper-writing](../../research-skills-hub/collected-skills/ml-paper-writing/SKILL.md)
  is vendored from it.
- [open-science](https://github.com/aipoch/open-science): The open-source AI
  research workbench for scientific research and agent workflows. Local-first,
  model-agnostic desktop app with extensible skills, MCP tools and connectors,
  Python/R execution and traceable artifacts for…
- [science-skills](https://github.com/google-deepmind/science-skills): GDM
  Science Skills to speed up agentic scientific workflows with better grounding
  and higher token efficiency. Integrate insights from AlphaGenome, AFDB,
  UniProt and 30+ other databases and tools.
- [paper-search-mcp](https://github.com/openags/paper-search-mcp): MCP, CLI,
  Skills for searching and downloading academic papers from multiple sources
  like arXiv, PubMed, bioRxiv, etc.
- [medical-research-skills](https://github.com/aipoch/medical-research-skills):
  Hundreds of agent skills for medical research, including protocol design, data
  analysis, evidence insights, and academic writing.
- [PaperSpine](https://github.com/WUBING2023/PaperSpine): Open-source AI for
  Science Skill for research agents. Review literature, run analyses, make
  scientific figures, and deliver editable papers from chat.
- [infiAgent](https://github.com/polyuiislab/infiAgent): Build your own Cowork,
  AI Scientist and other SoTA Agents just by editing config files. Support
  anthropic skills. An infinite-horizon agent framework designed for
  long-running, complex tasks.
- [Free-Research-Crew](https://github.com/brycewang-stanford/Free-Research-Crew):
  Free-Research-Crew (免费助研团): a crew of RA agents that co-writes CS &
  social-science papers with real experiments and data modeling, built on a
  curated hub of 6,000+ research skills.
- [ScienceClaw](https://github.com/beita6969/ScienceClaw): Verifiable
  program-level self-evolution for AI-for-Science agents: Skills and typed
  Operators grow from replay-verified executions.
- [research-skills](https://github.com/luwill/research-skills): Some commonly
  used research experiences and processes are encapsulated into Agent skills.
- [ai-research-skills](https://github.com/WenyuChiou/ai-research-skills):
  Universal SKILL.md catalog for research workflows: literature review, research
  design, project memory, manuscript writing, and cross-agent delegation for
  Claude Code, Codex, Gemini, Cursor, OpenClaw, and generic AI…
- [infiAgent](https://github.com/polyuiislab-org/infiAgent): Build your own
  Cowork, AI Scientist and other SoTA Agents just by editing config files.
  Support anthropic skills. An infinite-horizon agent framework designed for
  long-running, complex tasks.
- [youtube-research-skills](https://github.com/TubeLabHQ/youtube-research-skills):
  AI agent skills for YouTube research. Outlier videos, niche finding &
  validation, competitor research, comment mining, title formulas, thumbnail
  concepts, script breakdowns, monetization gaps & sponsor prospecting.
- [labrat](https://github.com/fcakyon/labrat): PhD Research Skills for AI
  Agents: paper reproduction, experiment design, paper review, result comparison
  and more.

## Articles

- [How to Make Codebases AI Agents Love](https://www.aihero.dev/how-to-make-codebases-ai-agents-love):
  how deep modules and codebase architecture make AI coding more effective.
