---
type: Topic
title: World models as agent environments
description: Papers that use a learned model (language, image, or video) to stand in for or render an agent's environment, and the split between what the model simulates and what stays in executable state.
tags:
- world-models
- agent-environments
- environment-simulation
timestamp: 2026-12-17T00:00:00Z
---

# Scope

This topic tracks papers where a learned generative model plays the environment for an agent: a language model that predicts the next observation, an image generator that draws the next screenshot, or a video model that renders the next frames. The organizing question is what the model is trusted with. At one end the model *is* the environment, holding state only in its generated history; at the other end executable code holds the state and rules and the model only renders or fills in gaps. Environment design in general belongs in [Agent environments](agent-environments.md); evaluating world models themselves, without agents acting in them, is out of scope.

# Papers

* [CompoWorld](../papers/2609.33665.md) - executable typed services, with a type-constrained LLM world model only for the 7.1% of tools that coding agents cannot implement reliably.
* [AutoGUIWorld](../papers/2610.01215.md) - a pretrained image generator renders each next GUI screenshot from the intended effect of a planned action; no explicit state, quality checked by a VLM judge on before/after pairs.
* [From Traces to Agentic Worlds (Trace2Env)](../papers/2610.06100.md) - a language world model run as an agent over a worldbook rebuilt from traces, with explicit episode state and a validation gate on every state change; judged by whether simulated action sequences still succeed in the real environment.
* [AgentGarten](../papers/2610.12374.md) - engine code holds state and rules; a real-time video model renders first-person frames from exported depth or normals, so rendering errors cannot enter the state.
* [Memento 3](../papers/2610.11794.md) - a boundary case: the world model is LLM-written code compiled from a natural-language rulebook, learned online from the real environment and used only for planning, with every accepted version required to reproduce all recorded transitions exactly.
* [TwinLab-Bench](../papers/2611.26248.md) - a coding agent stands in for a real laboratory, answering each experiment from that lab's raw records or deterministic calculators fitted to them, with noise, state, budget and scarce materials enforced by code; it deviates from the record on 2% of replayed requests against 41% for a language model given only the task description.
* [CoWISE](../papers/2612.18226.md) - a world model that advises the agent before each real action and is rewarded by task outcome, with no term for matching the real observation.
* [Just-in-Time Worlds (JiT-World)](../papers/2612.22951.md) - coding agents build the world as 3D boxes chunk by chunk ahead of the user and write programs for LLM-driven NPCs; the engine keeps all state and a streaming video model renders from projected 2D boxes, so off-screen changes appear when the camera returns.
* [AuraWorld](../papers/2612.26709.md) - agents write a Three.js world from one image, then review the video model's renderings against the program's state and train a LoRA adapter for that world on the verified pairs, planning later rounds around its failures; control fidelity on one world rises from 81.30 to 95.95 over two rounds.

# Synthesis

The four papers place the line between learned simulation and explicit state at different points. AutoGUIWorld trusts the model with everything and keeps no state, which removes deployment cost but also the ability to verify a task against state. CompoWorld trusts code with almost everything and uses a model only where code fails. Trace2Env and AgentGarten sit in between from opposite directions: Trace2Env lets a language model decide each transition but forces it to write explicit state effects that a harness validates and commits, while AgentGarten keeps all state in code and lets the model decide only appearance.

The evaluation criteria differ accordingly. Trace2Env argues that success inside a simulator is the wrong measure: a direct-prompting simulator lets ALFWorld tasks "succeed" 97% of the time, yet only 3% of those action sequences work in the real environment, against 85% for its state-tracked simulator. AgentGarten has no such check, because its state is the real engine state; its open question is instead whether rendering quality affects what agents learn, which it does not measure. AutoGUIWorld and CompoWorld measure downstream training value on real benchmarks. No paper here yet compares two of these designs on the same tasks.

Memento 3 sits outside the line the other papers draw. Its model does not replace the environment for training or evaluation; the agent keeps acting in the real one and uses the model to plan between real actions. It still answers this topic's question about what the model is trusted with, and more strictly than the others: the executable is trusted only after cell-exact replay of the full interaction record, a criterion close to Trace2Env's replay transfer, applied online and to a model the agent wrote itself.

[TwinLab-Bench](../papers/2611.26248.md) is the first paper here whose environment stands in for physical measurements, not software or games. Like CompoWorld and AgentGarten it keeps the state that matters out of the model: recorded values and deterministic calculators hold the numbers, and the language model only finds the basis, runs the calculator, and formats the reading. Its pilot puts a number on why the split matters: a language model playing the lab from the task description deviates from the record on 41% of requests, and still 14% when given the raw materials, while the agent backed by records and calculators deviates on 2%.

Like Memento 3, [CoWISE](../papers/2612.18226.md) uses a model to advise an agent that still acts in the real environment, but it applies the opposite test. Memento 3 trusts its model only after exact replay of past interactions; CoWISE never checks its trained predictions against reality and keeps whatever helps the agent succeed. That is reasonable for advice, where a partial but relevant statement can be better than a complete one. It would not be enough for the simulators in this topic, whose states must hold up when an agent trains inside them (reader comparison).

[JiT-World](../papers/2612.22951.md) takes [AgentGarten](../papers/2610.12374.md)'s split, engine state with a video model as renderer, and moves the proxy from depth or normals to 2D boxes. Boxes say only where an entity is and how large, leaving shape and motion to the video model, which makes them about 9x faster for an agent to write than coarse meshes (1.52 s against 14.09 s per chunk) and learnable from boxes tracked in ordinary videos. The price is that the state no longer fixes appearance: what an entity looks like comes from text and retrieved history, so state-to-pixel fidelity is a new thing to measure, and the paper shows it only qualitatively (reader note). Like AgentGarten it is a world built for people to explore rather than one in which agents are trained, but its NPCs are themselves LLM agents acting on engine state.

[AuraWorld](../papers/2612.26709.md) keeps AgentGarten's and JiT-World's split, program state with a video renderer, and adds the step neither takes: the agents that write the world also watch its rendered videos and retrain the renderer for that world on the outputs they accept. The renderer stops being a fixed component, and the state-to-pixel fidelity that JiT-World showed only qualitatively becomes a measured score (Control Fidelity against the proxy, Revisit Consistency on return). The evidence is narrower than the framing: the adapter is trained on the world it is tested in, so the gain is per-world specialization, and the model that runs production review is also one of the three judges (reader note).

# Open Questions

* Is replay transfer (Trace2Env's W2R and consistency ratio) the right general criterion for a simulated environment, and can it be applied when no real environment is available to replay in?
* Does training an agent inside a learned simulator improve it in the real environment, and how does that depend on where state is kept?
* How much does the observation renderer matter for agent learning when state is exact, for example AgentGarten's neural frames against plain engine graphics on the same worlds?
* When a model must simulate behavior never seen in traces or code, how should uncertainty be exposed to the acting agent rather than hidden behind a confident observation?
* Memento 3 accepts a learned code model only when it replays the interaction record exactly. Could the same gate be applied to the trace-built or coding-agent-built environments in this topic (Trace2Env, CompoWorld) before agents train in them, and what replaces it when observations are too rich to match exactly?
* TwinLab-Bench confines extrapolation to nearby settings with a written basis and shows that swapping one plausible extrapolation for another rarely changes outcomes. How far from recorded conditions can a record-backed twin answer before its readings stop being informative, and can that boundary be detected automatically per request?
* When the proxy between state and renderer is as coarse as a 2D box, how often does the rendered view contradict the stored state (wrong object, wrong position after an off-screen move), and how should that be measured?
* AuraWorld trains a renderer adapter per world from agent-reviewed outputs. Does an agent acting in such a world learn differently than in one rendered by a shared model, and does any of the adaptation carry to worlds the adapter never saw?
