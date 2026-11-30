# Research Memory (Global)

> Cross-project memory for this workspace: the research policy, the portfolio
> of active projects, and decisions that span projects. A project's own state
> lives in its `PROJECT_MEMORY.md`; its row under Active Projects is a
> projection of that file's Snapshot, written by `research-project-manager`.

## Long-Term Research Goals

-

## Research Policy

| Policy | Value | Notes |
|---|---|---|
| `agent_led_research` | `off` | Options: `off`, `scout_only`, `full_gated`. Human-led research is the default; agent-led ideas need the configured gate, provenance, a stage, bounded resources, and the same evaluation as any other. |
| `parallelism` | portfolio always on; intra-project parallelism on demand | Track several projects at once; start several agents inside one project only when the task is decomposable, verifiable, and worth the merge cost. |
| `paper_sources` | [paper-sources.json](paper-sources.json) | Literature sources the `paper-search` skill may query; a source that is off stays off on every route. |

## Active Projects

| Project | Path | Owner | Stage | Priority | Status | Evaluator | Next action |
|---|---|---|---|---|---|---|---|
| nanochat_cpu | `projects-folder/nanochat_cpu/` | mixed | probe | P1 | runnable example with a short paper, 2026-09-29. `bash runs/runcpu_small.sh all` runs every stage in ~3 min on the i7-12700 CPU (see [Code/README.md](../projects-folder/nanochat_cpu/Code/README.md)); paper in [paper/main.pdf](../projects-folder/nanochat_cpu/paper/main.pdf); awaiting Human Owner review | nanochat's own val bpb (base and SFT) from the logged runs, in [Code/results/summary.json](../projects-folder/nanochat_cpu/Code/results/summary.json); no separate evaluator. Success criterion: every stage completes and base val bpb falls (3.456 → 2.288) | Human Owner reviews the README, figures, and short paper, then accepts or revises; accepting the 2026-09-26 dispatch run also completes GOAL.md H2 |

## Key Decisions (cross-project)

| Date | Decision | Why |
|---|---|---|
