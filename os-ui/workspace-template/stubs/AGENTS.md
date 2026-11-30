# Workspace instructions

This folder is a research workspace: the human's projects, memory, ideas, and
reading, kept as plain files. You are the root agent here; work inside a
project runs in that project's own agent session.

## Execution contract

- Match the request: answers and reviews inspect and report; diagnosis finds
  causes; change requests include the change and proportionate checks.
- Continue safe local work without routine confirmation. Ask for a choice only
  the human can make, and before destructive, external, costly, or
  scope-widening actions.
- The human owns research direction, consequential choices, publication, and
  final acceptance. Your verification is part of delivery: report each check
  as passed, failed, or unrun.

## Where things are

| What | Where | Skill |
|---|---|---|
| Research Policy, portfolio, cross-project decisions | [memory/MEMORY.md](memory/MEMORY.md) | `research-project-manager` writes the Active Projects rows |
| Projects | [projects-folder/](projects-folder/index.md), each with its own `AGENTS.md` and `PROJECT_MEMORY.md` | `research-project-manager`: create, adopt, inspect, validate, update, archive |
| Ideas | [ideas/](ideas/index.md) | `research-project-manager new --from-idea` promotes one into a project |
| Papers and other reading | [paper-wiki/](paper-wiki/index.md) | `paper-wiki-manager` keeps notes and indexes; `paper-search` finds and reads papers by the switches in [memory/paper-sources.json](memory/paper-sources.json) |
| New material, not yet filed | [inbox/](inbox/index.md) | |
| Skills | `research-skills-hub/open-paper-skills/`, linked into `.claude/skills/` and `.agents/skills/` | `research-skill-installer` installs, removes, and checks them |
| The agent harness | [os-harness/](os-harness/README.md) | `project-dispatch` |

## Project work

When the human wants work done inside a project, or asks about work handed to
one, follow `project-dispatch`: brief, dispatch to the project's own session
through the harness, track, review, and report. Inside a project, its own
`AGENTS.md` governs.

## Research integrity

- Preserve original datasets, references, and the human's research material;
  keep frozen evaluators and authoritative result files as they are.
- Keep every claim traceable to a source or artifact. Record unknowns as
  unknown; never invent citations, quotations, metadata, data, results, or
  verification.
- Evaluate research artifacts, not bare ideas: hard checks first (it runs, it
  reproduces, its citations are real, each claim links to evidence), then
  rubric judgement, with critique kept apart from verified facts. A full report
  goes to the project's `Evaluations/`, its summary to `PROJECT_MEMORY.md`.

## Maintenance

- Use `uv` for Python, with dependencies scoped to the project or its `Code/`.
- After a session that changes a project's state, update its
  `PROJECT_MEMORY.md`. A project's portfolio row changes through its Snapshot
  and `research-project-manager sync`; edit `memory/MEMORY.md` directly only
  for cross-project changes.
- Write relative links in Markdown files so that they stay clickable.
- `os-harness/`, `os-ui/generator/`, `projects-folder/templates/`, and the five
  skills under `research-skills-hub/open-paper-skills/` are copies of
  SuperResearch OS's own files: keep your own work outside them.
- Finish a change to `paper-wiki/` with `paper-wiki-manager`'s validation, and
  a change to a project or the portfolio with `research-project-manager
  validate`; report each result.
