# Projects

This workspace's research projects, one folder and one bullet each.

* [nanochat_cpu](nanochat_cpu/index.md) - Reproduce OpenResearch's default nanochat demo at a CPU-sized scale: an end-to-end tokenizer, pretraining, SFT, and chat baseline plus its learning-rate and vocabulary probes.

# Templates

* [AI Research Template](templates/index.md) - The project template a new project is copied from.

# Managing projects

Agents manage this folder through the `research-project-manager` skill
(`new`, `adopt`, `status`, `validate`, `set`, `sync`, `archive`). A project's
`PROJECT_MEMORY.md` Snapshot is the source of its state; its row in
[memory/MEMORY.md](../memory/MEMORY.md) is a projection written by `sync`.
