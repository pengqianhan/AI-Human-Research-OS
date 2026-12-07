---
type: Topic
title: Game-playing agents
description: Papers about models and agents that play games — video games through game controls, or board, card, social-deduction, and sandbox games through text or tool interfaces — and the datasets and benchmarks that compare their planning, strategy, and action execution.
tags:
- game-agents
- benchmarks
- long-horizon-planning
- vision-language-action
timestamp: 2026-11-18T00:00:00Z
---

# Scope

This topic tracks agents that play video games from pixels (and optionally language instructions) by emitting game controls such as keystrokes, mouse movements, or gamepad inputs. It covers dedicated game agents (vision-language-action or action-head policies trained on gameplay trajectories), general-purpose VLMs and LLM agents evaluated on games, and the gameplay datasets and benchmarks used to compare them. Games are treated as a controllable testbed for the split between *planning* (decomposing long-horizon goals) and *acting* (precise low-level control) that also appears in [GUI and computer-use agents](gui-computer-use-agents.md). Embodied robot control and navigation belong to [Embodied navigation](embodied-navigation.md) rather than here.

It also covers games played through text or high-level tool interfaces, where perception and control are removed on purpose: head-to-head strategy games (chess, poker, social deduction) used as outcome-grounded LLM evaluations, and game worlds used as sandboxes for multi-agent coordination.

# Papers

* [GameHorizon Suite](../papers/2609.25001.md) - a 5,000-hour, 21-title AAA gameplay dataset with directly recorded keyboard-mouse actions and an automatically annotated three-horizon instruction pyramid, plus a 5,000-question offline benchmark and a stepwise-reset Minecraft online track; across 47 models, future-action planning and goal decomposition are the bottleneck, dedicated game VLAs are near chance on unseen AAA games, and offline tiers match online rankings.
* [Game Arena](../papers/2609.31473.md) - Kaggle's open arena ranking frontier LLMs by head-to-head play through a bare text harness in Chess, heads-up no-limit poker, and 8-player Werewolf, at large scale (900,000 poker hands, 31,472 Werewolf games) with duplicate poker and role-decomposed ratings; rankings are tiered within each game but reorder across games.
* [AgentWorld](../papers/2609.31590.md) - uses an open-source MMORPG as a cooperative multi-agent testbed but wraps all low-level control in 13 high-level API tools, so scores isolate planning and coordination rather than action execution.
* [GTAGym](../papers/2611.13028.md) - rebuilds sub-tasks of 75 GTA V missions in a web 3D environment with engine-state success checks (150 tasks, eleven categories); the best model reaches 70.9% against 89.8% for human players, with aerial navigation, interception, and evasion near zero for most models, and scores collapse on dynamic tasks when the game is not paused during inference.
* [Do LLM Agents Still Need to Be Told How to Self-Improve?](../papers/2611.23219.md) - blind play of turn-based games with undisclosed rules as a testbed for self-organized learning, with PuzzleScript, ARC-AGI-3, and MazeBench as held-out benchmarks.
* [Lumine 2](../papers/2612.02332.md) - an open generalist agent that plays raw pixels to keyboard and mouse and reports completing full AAA storylines in real time on one consumer GPU.

# Synthesis

The three papers sit at different points on the planning-versus-acting axis this topic uses. GameHorizon keeps both and finds planning is the bottleneck even when control is available. AgentWorld removes control through 13 high-level tools; with coordination left as the main difficulty, the best model still solves only 52.0% of tasks. Game Arena removes perception and control entirely through a bare text harness, yet control-like failures return as rule-following errors: weaker models often need more than ten illegal-move retries per chess game, mostly late in the game. Two cautions carry across. Game Arena's rankings reorder across Chess, poker, and Werewolf, so a single game or game genre should not be read as a general strategic or game-playing score. And both evaluation papers measure default API configurations rather than matched reasoning budgets, which matters given this topic's open question on the latency cost of thinking.

[GTAGym](../papers/2611.13028.md) adds a control-side view to this topic. Its models read the scene and plan the route well enough to finish on-foot and indoor tasks, and fail where an action must be timed against a moving vehicle or target: Calibration and Regulation account for 63.2% of annotated first errors. Its pause ablation gives the topic's latency question a number: with the simulation running during inference, GPT-6.1-Sol falls from 62.1% to 39.8% and to zero on following, interception, and evasion. Its online track is a reconstruction of mission objectives, so it measures control under a GTA-like interface, not play of the commercial game.

# Open Questions

* Can a harness-independent offline benchmark (multiple-choice recognition of actions and plans) stand in for online play on the *same* games, not only on a different game where state is accessible?
* How should gameplay instructions generated by a VLM be validated so that benchmarks built from them do not favour the annotator's own model family?
* Do multi-horizon language instructions help when used as *training* signal for action-generating policies, not only as extra evaluation-time input?
* How should the latency cost of reasoning ("thinking") be traded against its planning benefit in real-time play, and at what model size does thinking stop hurting action accuracy?
* Why does GUI-agent post-training reduce transfer to games while coding-agent models transfer well, and does this reflect action-space mismatch or loss of general planning ability?
* Game Arena finds model rankings reorder across Chess, poker, and Werewolf — which underlying capabilities (search, belief updating, opponent modelling, legality tracking) explain the reordering, and can a consolidated cross-game rating be built without hiding it?
