# Open Paper Skills

Original or repo-maintained academic skills for Open Paper and the AI-Human
Research OS. Skills here are treated as local canonical copies and can be
edited directly in this repository.

This README is the original-skills split from
`/Users/pengqianhan/Documents/GitHub/Opensource/open-paper-skills/README.md`
at source commit `8f854bd`.

## Skills

| Skill | Description | Source |
| --- | --- | --- |
| [research-bible](research-bible/SKILL.md) | Turn research-practice principles into concrete ML/AI research plans, experiment loops, logs, and debugging habits. | Original, Pengqian Han |
| [drawio-paper](drawio-paper/SKILL.md) | Generate publication-quality academic diagrams and statistical plots using a PaperBanana-inspired pipeline. | Original; uses PaperBananaBench as an external reference dataset |
| [explain-anything-html](explain-anything-html/SKILL.md) | Produce a rich, self-contained interactive HTML explanation (background, intuition, walkthrough, quiz) of a paper, blog post, or hard concept. | Adapted from `explain-diff-html`, based on [Geoffrey Litt's original skill](https://gist.github.com/geoffreylitt/a29df1b5f9865506e8952488eac3d524) |
| [filetree-simple](filetree-simple/SKILL.md) | Generate and lint a compact top-level FILETREE.md navigation map from directory-owned entrypoints. | Repo-local support skill; inspired by nekocode/filetree-skill |
| [karpathy-coding-rules](karpathy-coding-rules/SKILL.md) | Apply a concise coding-discipline checklist before coding tasks: read first, plan narrowly, keep diffs small, verify behavior, and communicate clearly. | Original skill, Pengqian Han; uses Andrej Karpathy's *CLAUDE.md* notes as attributed reference material |
| [human-cognition-cache](human-cognition-cache/README.md) | Scaffold tasks beyond current understanding with a project-local cognition map, decision routing, and artifact-grounded teaching. | Original, Pengqian Han |
| [paper-wiki-manager](paper-wiki-manager/SKILL.md) | Maintain an OKF paper wiki with paper, topic, and concept pages, project links, graph visualization, and validation. | Original, Pengqian Han; supersedes `paper-library-manager` |
| [research-skill-installer](research-skill-installer/SKILL.md) | Install, inspect, update, disable, enable, or remove Research-skills-hub skills across every registered target (repo, global, per-project). | Repo-local support skill |
| [task-file-builder](task-file-builder/SKILL.md) | Draft context-rich `task.md` briefs for fresh Claude Code sessions. | Original, Pengqian Han |
| [uv-env](uv-env/SKILL.md) | Set up and manage uv-based Python environments for research projects. | Repo-local support skill |
| [discover-academic-skills](discover-academic-skills/SKILL.md) | Discover and strictly filter research/academic skills from skills.sh, scoring survivors with reasons for human-gated intake. | Original, Pengqian Han |
| [codex-paper-figure-skill](codex-paper-figure-skill/SKILL.md) | Turn paper text or figure concepts into editable draw.io academic figures, using an image-generation pass for composition reference. | [Original, Pengqian Han](https://github.com/pengqianhan/codex-paper-figure-skill) |
| [map-then-territory](map-then-territory/SKILL.md) | Map scattered ideas into a human-approved route of verifiable states, then drive agents through the territory edge by edge. | Original, Pengqian Han |
| [writing-great-prompt](writing-great-prompt/SKILL.md) | Turn an intent into a lean, copy-ready prompt contract with destination, evidence, authority, and completion bar. | Original, Pengqian Han |
| [sell-research-honestly](sell-research-honestly/SKILL.md) | Audit evidence and turn research into persuasive, audience-specific value communication without overclaiming. | Adapted from the user-provided article *AI-PhD.SKILL 4：人人都是销售* |
| [okf-repo-organizer](okf-repo-organizer/SKILL.md) | Organize a repository, folder, or knowledge corpus into generic Open Knowledge Format (OKF) bundles, with a bundled conformance validator. | Original, Pengqian Han |
| [session-handoff](session-handoff/SKILL.md) | Maintain or resume a repository-root `HANDOFF.md` that transfers a cross-session task arc to a cold session. | Repo-local support skill |
| [skill-organizer](skill-organizer/SKILL.md) | Register a newly added hub skill into its collection's `index.md` and `README.md`. | Repo-local support skill |
| [explain-paper-html](explain-paper-html/SKILL.md) | Build an evidence-traceable interactive HTML lesson from an academic paper, verified in a browser before hand-off. | Original, Pengqian Han |
| [research-project-manager](research-project-manager/SKILL.md) | Create, validate, update, sync, and archive Research Projects under `projects-folder/` against one template contract. | Original, Pengqian Han |
| [project-dispatch](project-dispatch/SKILL.md) | Act as the root agent: brief, dispatch, track, and review project work run through `os-harness`. | Original, Pengqian Han |
| [paper-search](paper-search/SKILL.md) | Search seven literature sources in one command with one result shape, and read one paper's full text through the human's read order, honouring per-source on/off switches. | Adapted from [alphaXiv OpenResearch](https://github.com/alphaXiv/OpenResearch) (MIT), adding Hugging Face Papers, the [Papers with Code MCP server](https://github.com/huggingface/pwc-cli#mcp-server), and arXiv after [science-skills' `literature_search_arxiv`](https://github.com/google-deepmind/science-skills) (Apache-2.0) |

## Installation

Use [research-skill-installer](research-skill-installer/SKILL.md) for commands,
target selection, and verification. Install destinations come from its target
table; symlink or copy form comes from the collection's `SOURCE.md`. See
[Managing skills](../MANAGING-SKILLS.md) for the lifecycle and source policy.

## Prerequisites

- `research-bible`, `explain-anything-html`, `human-cognition-cache`,
  `karpathy-coding-rules`, `sell-research-honestly`, `session-handoff`,
  `skill-organizer`, and `task-file-builder`: no additional local setup
  required.
- `paper-wiki-manager`: runs bundled scripts with `uv` or Python 3.11+, and
  fetches papers through `paper-search`.
- `filetree-simple`: Python 3.9+ standard library; Git is not required.
- `research-project-manager`: Python 3.11+ standard library (`tomllib`); run
  its script with `uv run` as `verify.sh` does. `new` and `adopt` use Git 2.45
  or later when it is on `PATH` to make each project its own repository.
- `project-dispatch`: `uv`, which runs `os-harness/harness.py` with Python 3.12,
  plus a logged-in `claude` or `codex` CLI for the project agents.
- `explain-paper-html`: Python 3.9+ standard library for
  `scripts/verify_explanation.py`, Node for its inline-JavaScript syntax check,
  and browser automation (or a headless browser) for the required browser and
  behavior matrices.
- `okf-repo-organizer`: runs its bundled validator with `uv run` (installs the
  declared PEP 723 dependency automatically), or Python 3.11+ with PyYAML.
- `paper-search`: run its script with `uv run`, which installs the declared
  `truststore` dependency (certificate checks by the OS); Python 3.11+
  standard library otherwise. Optional per-user keys (`OPENALEX_API_KEY`,
  `NCBI_API_KEY`, `HF_TOKEN`) go in the repository's gitignored `.env`; copy
  [`.env.example`](../../.env.example).
- `uv-env`: requires or installs the `uv` Python package manager.
- `research-skill-installer`: no additional local setup required.
- `map-then-territory`: no local setup, but requires the `grilling`,
  `human-cognition-cache`, and `writing-great-prompt` skills to be installed.
- `writing-great-prompt`: no additional local setup required.
- `discover-academic-skills`: Node/npx for `npx skills find`, and an
  authenticated `gh` for the license gate and repo metadata.
- `drawio-paper`: requires Python with `matplotlib`, `numpy`, and `pillow` for
  plots. Before first use, download the PaperBananaBench reference dataset as
  described in [drawio-paper/SKILL.md](drawio-paper/SKILL.md).
- `codex-paper-figure-skill`: no additional local setup required; relies on
  Codex's built-in `image_gen` and `Browser` tools. The draw.io desktop CLI is
  optional, needed only to export `.png`/`.svg`/`.pdf` previews.

## research-bible

Turns research-practice notes into operational workflows for ML/AI research.

Use it for:

- Choosing research problems from desired outcomes, falsifiable bets, and
  plausible attacks.
- Designing tight experiment loops with forecasts, cheap first runs,
  reproducible configs, and small-case validation.
- Debugging with data inspection, single-batch overfit checks, failure-pile
  analysis, strong baselines, and ablations.
- Keeping research honest with structured logs and contrary-evidence capture.

Example requests:

```text
/research-bible help me choose between these research directions
/research-bible design an experiment loop for this model idea
/research-bible turn my failed evals into a debugging plan
/research-bible make a research log template for this project
```

## drawio-paper

Generates publication-quality academic paper diagrams and statistical plots
using a PaperBanana-inspired multi-stage pipeline.

Use it for:

- Framework, architecture, method, module, and pipeline diagrams.
- Bar charts, line charts, scatter plots, heatmaps, radar charts, box plots,
  and other academic result plots.
- Turning methodology text, figure captions, or tabular data into polished
  paper-ready visualizations.

Setup summary:

```bash
curl -L -o .claude/skills/drawio-paper/PaperBananaBench.zip \
  https://huggingface.co/datasets/dwzhu/PaperBananaBench/resolve/main/PaperBananaBench.zip
python .claude/skills/drawio-paper/scripts/extract_bench.py
pip install matplotlib numpy pillow
```

Example requests:

```text
/drawio-paper create a framework overview diagram from the methodology section
/drawio-paper generate a bar chart comparing model performance from results.csv
/drawio-paper pipeline diagram for the training workflow described in Section 3
```

## explain-anything-html

Produces a single self-contained HTML file that deeply explains a paper, blog
post, article, documentation, or hard concept. The output is one long,
responsive page with a table of contents and four sections: **Background**
(deep for beginners, then narrow), **Intuition** (core idea with toy examples
and HTML diagrams), **Walkthrough** (methods, arguments, results), and an
interactive multiple-choice **Quiz**.

The file is written outside the code repo with a `YYYY-MM-DD-` filename prefix
so explanations stay time-sorted and out of version control (e.g.
`/tmp/2026-01-12-explanation-<slug>.html`).

Example requests:

```text
/explain-anything-html explain this paper: https://arxiv.org/abs/2401.12345
help me understand this blog post
break down the intuition behind diffusion models
```

## karpathy-coding-rules

Applies a compact coding-discipline checklist before coding work so agents read
the relevant files first, state assumptions, keep diffs small, avoid premature
dependencies or abstractions, verify behavior, and report uncertainty precisely.

The skill packaging, trigger design, and operating workflow are original to this
repository. The bundled reference notes preserve attribution to Andrej
Karpathy's *CLAUDE.md* field notes.

Example requests:

```text
/karpathy-coding-rules
add input validation to the signup endpoint
fix this null pointer crash in the parser
refactor the auth middleware to support API keys
```

## research-skill-installer

Installs skills from `research-skills-hub/` into every target in
`assets/targets.toml` — the repository's `.agents/skills/` and `.claude/skills/`,
the global agent directories, and each Research Project's. An install is a
symlink back to the hub or a copy, decided by the collection's `SOURCE.md`; see
[ADR 0002](../docs/adr/0002-skill-install-form-and-targets.md).

Example commands:

```bash
python research-skills-hub/open-paper-skills/research-skill-installer/scripts/install_research_skill.py targets
python research-skills-hub/open-paper-skills/research-skill-installer/scripts/install_research_skill.py status
python research-skills-hub/open-paper-skills/research-skill-installer/scripts/install_research_skill.py install research-bible
python research-skills-hub/open-paper-skills/research-skill-installer/scripts/install_research_skill.py install research-bible --target project-claude
python research-skills-hub/open-paper-skills/research-skill-installer/scripts/install_research_skill.py disable research-bible --target repo-claude
```

## task-file-builder

Drafts a focused `task.md` brief for starting a clean Claude Code session with
enough context to execute well.

Use it to capture:

- Objective.
- Acceptance criteria.
- Relevant files.
- Constraints.
- Background and known context.
- Open questions for the next session.

Example requests:

```text
/task-file-builder help me draft a task for refactoring the paper search pipeline
/task-file-builder turn this bug report into a task.md
/task-file-builder prepare a brief for a fresh Claude Code session
```

## paper-wiki-manager

Maintains an OKF paper wiki (default root `paper-wiki/`): one Markdown page
per paper, topic pages for research themes, and concept pages for named
methods, datasets, benchmarks, metrics, terms, and tools — all bidirectionally
linked, with optional links from papers to the repo projects that use them, a
generated `viz.html` knowledge graph, and an executable validator. Supersedes
`paper-library-manager`.

Example requests:

```text
/paper-wiki-manager add https://arxiv.org/abs/2606.13662 to the paper wiki
/paper-wiki-manager create a concept page for MLE-Bench Lite and link the papers that use it
/paper-wiki-manager mark 2604.03964 as read and refresh its topic links
/paper-wiki-manager validate the paper wiki and regenerate viz.html
```

## discover-academic-skills

Scouts the skills.sh registry (and candidates you paste from social media) for
research/academic skills, runs them through deterministic hard gates and a strict
academic-relevance gate, scores the survivors with a four-part rubric, and hands
back a ranked report with reasons. It only reports — accepting a skill stays a
manual, human-gated step. Uses the unauthenticated `skills` CLI, so no skills.sh
token is needed.

Prerequisites: Node/npx and an authenticated `gh`.

Example requests:

```text
/discover-academic-skills find new academic skills worth adding
/discover-academic-skills scout skills.sh for literature-review tools
/discover-academic-skills score this one I saw on X: owner/repo@skill
```

## codex-paper-figure-skill

Turns paper text, a methods/results section, or a figure concept into a
publication-style **editable** diagram. First generates a raster reference
image with Codex's `image_gen` tool to explore composition and visual style,
then recreates the figure as native draw.io `.drawio` mxGraphModel XML so every
label, shape, connector, and icon stays editable. Can pull icons via Codex's
built-in `Browser` plugin (defaulting to Flaticon) when licensing and
attribution are clear. Self-contained — it embeds its own draw.io generation
rules rather than depending on another skill.

Example requests:

```text
/codex-paper-figure-skill turn this methods paragraph into a mechanism figure
/codex-paper-figure-skill create a model architecture diagram from this section
/codex-paper-figure-skill draft a graphical abstract for this paper's workflow
/codex-paper-figure-skill build a multi-panel figure comparing these two conditions
```

## human-cognition-cache

Maintains and uses a project-local, git-trackable map of the human's cognition.
The map scaffolds work beyond the human's current understanding: the agent owns
technical investigation and reversible implementation, the human retains
consequential decisions, and verified artifacts become the basis for targeted
teaching and evidence-backed cognitive growth. See the skill's
[README](human-cognition-cache/README.md) for the design and GPT-2 example.

Example requests:

```text
/human-cognition-cache initialize the cache in this repo
/human-cognition-cache help me complete this task beyond my current knowledge
/human-cognition-cache decide what you should handle and what I must decide
/human-cognition-cache explain this artifact at the level I need to maintain it
/human-cognition-cache update my cognition map using evidence from this task
```

## map-then-territory

Turns a human's destination and scattered ideas into a directed route map. The
agent surveys the unfamiliar territory and proposes missing waypoints and
edges; the human owns intent, directional choices, and verification. Approved
edges become provenance-annotated launch prompts, with dual (agent + human)
verification, tiered deviation handling, and a trust-calibration ledger.
Requires the `grilling`, `human-cognition-cache`, and `writing-great-prompt`
skills.

Example requests:

```text
/map-then-territory I want to build a Research OS but only have these scattered ideas — survey the territory and map them with me
/map-then-territory draw a route map for projects-folder/MyProject
/map-then-territory the map is approved — assemble launch prompts for the ready edges
/map-then-territory write this session's results and deviations back into the map bundle
/map-then-territory I ran the acceptance check — record my verdict and update the calibration ledger
```

## writing-great-prompt

Turns an intent into a **prompt contract**: a lean, copy-ready task that
defines the destination, evidence, authority, and completion bar while leaving
the agent freedom to choose an efficient route. Used by `map-then-territory`
to assemble per-edge launch prompts.

Example requests:

```text
/writing-great-prompt draft an implementation prompt for this feature
/writing-great-prompt turn this plan into a copy-ready phased agent task
/writing-great-prompt upgrade this prompt so it works across model providers
```

## sell-research-honestly

Audits a research value case before producing the strongest defensible message
for one audience and one desired action. It supports advisor pitches,
collaboration invitations, reviewer-facing claim defense, talk narratives, and
research-community PR.

Example requests:

```text
/sell-research-honestly help me pitch this early idea to my advisor for a two-week validation
/sell-research-honestly draft a scoped invitation for this potential collaborator
/sell-research-honestly audit this abstract for overclaiming and prepare a community PR brief
```

## okf-repo-organizer

Converts a repository, folder, or knowledge corpus into generic Open Knowledge
Format bundles: chooses bundle boundaries, adds OKF `index`/`log`/`concept`
frontmatter, migrates idea/project/doc folders into OKF-style structure, and
validates generic OKF conformance. Generated and dependency folders such as
`.git/`, `node_modules/`, and `.venv/` are skipped unless you ask for them.
The bundled validator applies the generic rules in
[okf-repo-organizer/references/SPEC.md](okf-repo-organizer/references/SPEC.md)
rather than the stricter enrichment-agent document validator.

Run the validator on each changed bundle root:

```bash
uv run research-skills-hub/open-paper-skills/okf-repo-organizer/scripts/validate_okf_bundle.py /absolute/path/to/bundle-root
```

Example requests:

```text
/okf-repo-organizer normalize this repo into OKF bundles
/okf-repo-organizer migrate ideas/idea_example into an OKF bundle
/okf-repo-organizer validate OKF conformance for this folder
```

## session-handoff

Maintains one compact repository-root `HANDOFF.md` that transfers control to a
cold session without requiring the prior conversation. Treats the file as a
snapshot where repository evidence always wins, and keeps each fact in its
authoritative layer: Git for commits and diffs, memory files for durable
knowledge, project memory for project-local state, and `HANDOFF.md` only for
the current task arc — active work, settled decisions, deviations, and
intentional omissions. Structural repair follows
[session-handoff/references/format.md](session-handoff/references/format.md).

This skill does not run automatically at session start; repository startup
instructions must direct agents to read `HANDOFF.md`.

Example requests:

```text
/session-handoff record this task arc before I stop for the day
/session-handoff prepare the next-session handoff for this work
/session-handoff resume the arc in HANDOFF.md and verify its claims
```

## skill-organizer

Registers a skill folder that has been dropped into a Research-skills-hub
collection by updating that collection's `index.md` bullet list and its
`README.md` table row, Prerequisites line, and usage section. Handles
`collected-skills/` (external skills — source URL required, license when known)
and `open-paper-skills/` (repo-authored — Original or Adapted provenance, no
external URL). It does not install the skill into `.agents/skills/` or
`.claude/skills/`; installation stays a separate explicit step.

Example requests:

```text
/skill-organizer I added a new skill to collected-skills — register it
/skill-organizer update the open-paper-skills index and README for this skill
/skill-organizer register this skill, source is https://github.com/owner/repo
```

## explain-paper-html

Builds a teaching **lesson** from an academic paper or PDF: one self-contained,
responsive HTML file per paper whose every technical claim, equation, and
reported number is traced back to a page or section of the source. The lesson
follows a background → intuition → mechanism → evidence → boundaries path and
ends in five feedback-bearing multiple-choice questions. For a series of papers
it states what each earlier paper established and links the pages together.

Unlike `explain-anything-html`, which explains any source, this one is
paper-specific and gates hand-off on verification: an evidence ledger, the
bundled static verifier, and an exercised browser matrix.

Verify every output before hand-off:

```bash
python research-skills-hub/open-paper-skills/explain-paper-html/scripts/verify_explanation.py /absolute/path/to/explanation.html
```

Example requests:

```text
/explain-paper-html turn https://arxiv.org/abs/2401.12345 into an interactive lesson
/explain-paper-html explain this PDF in Chinese, keeping English technical terms
/explain-paper-html build connected lessons for these three papers as a series
/explain-paper-html match the visual style of this reference page
```

## research-project-manager

Creates, adopts, validates, updates, syncs, and archives Research Projects under
`projects-folder/`. A project's `PROJECT_MEMORY.md` Snapshot is the source of
its state; its row in the Active Projects table of `memory/MEMORY.md` is a
projection written by `sync`. `validate` is what `./verify.sh` runs for
projects; the contract lives in `assets/project-contract.toml`. `new` and
`adopt` make each project its own Git repository, with no commit, and ignore
it in the workspace's `.gitignore`.

Example commands:

```bash
python research-skills-hub/open-paper-skills/research-project-manager/scripts/manage_research_project.py status
python research-skills-hub/open-paper-skills/research-project-manager/scripts/manage_research_project.py validate
python research-skills-hub/open-paper-skills/research-project-manager/scripts/manage_research_project.py new my_project --from-idea ideas/my-idea.md --stage probe
python research-skills-hub/open-paper-skills/research-project-manager/scripts/manage_research_project.py set my_project --stage develop
python research-skills-hub/open-paper-skills/research-project-manager/scripts/manage_research_project.py sync
python research-skills-hub/open-paper-skills/research-project-manager/scripts/manage_research_project.py adopt my_project --dry-run
```

## project-dispatch

Makes the agent at the repository root the human's single point of contact: it
briefs a Research Task, dispatches it to a Claude Code or Codex session inside
the project through `os-harness` (in the background, on the human's own
subscription), reports progress on request, verifies the result itself, and
leaves acceptance to the Human Owner.

Example requests:

```text
Have nanochat_cpu rerun its matrix learning-rate probe with three seeds.
How is the nanochat_cpu run going?
Review the finished run and tell me whether it meets the brief.
Stop the running nanochat_cpu session.
```

## paper-search

Searches alphaXiv, OpenAlex, bioRxiv, PubMed, Hugging Face Papers, the Papers
with Code MCP server, and arXiv in parallel and returns one merged,
deduplicated JSON result list. `fetch` reads one paper's full text from the
first source in the human's read order (default Hugging Face, alphaXiv, arXiv)
that returns a complete text, and returns the record of a DOI or PubMed id. A
source the human switched off in `memory/paper-sources.json` (the **Papers**
button in os-ui's agent windows) refuses to run.

Example requests:

```text
Find recent papers on KV cache compression, with code if possible.
What prior work exists on LLM-guided circle packing?
Search only alphaXiv and Hugging Face for sparse autoencoder feature splitting.
Read the full text of arXiv 2609.37725.
Turn off PubMed and bioRxiv for paper search.
Read papers from alphaXiv first, then Hugging Face.
```

## License

Original content in this collection follows the repository-level
[MIT License](../../LICENSE), unless a skill states otherwise. External
services, datasets, and bundled reference material used by a skill keep their
own terms.
