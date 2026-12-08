# Contributing

Thanks for helping build SuperResearch OS.

## How a change lands

Every change reaches `main` through a pull request, including the
maintainer's own:

1. Fork the repository (or create a branch if you have write access) and
   commit there.
2. Open a pull request into `main`.
3. The [CI workflow](.github/workflows/ci.yml) runs its `checks` job. A pull
   request can merge only when that job passes. For a first-time
   contributor, a maintainer approves the run before it starts.
4. A maintainer reviews and merges.

## Before you open a pull request

Run the same checks locally. You need [uv](https://docs.astral.sh/uv/) and the
Python version pinned in [.python-version](.python-version), installed
beforehand (`uv python install "$(cat .python-version)"`): `verify.sh` runs
offline and fetches no Python.

```bash
./verify.sh
```

It checks that the pinned Python starts; builds a new workspace without the
example project into a new folder under the temporary folder (`$TMPDIR`, else
`/tmp`) and checks it with `os-ui/workspace-template/check_workspace.py`; and
checks that `os-ui/frontend/public/favicon.svg` and `favicon-256.png` are
copies of their originals in `docs/brand/`. Its result is evidence only where
nobody else writes that temporary folder; otherwise run it with `TMPDIR`
naming a folder only you write.

The `checks` job of [ci.yml](.github/workflows/ci.yml) runs `verify.sh`, then:

- the Python unit tests of the scripts of four skills under
  `research-skills-hub/open-paper-skills/` (paper-wiki-manager,
  research-project-manager, paper-search, research-skill-installer), and of
  `os-harness/tests`, `os-ui/generator/tests`, and
  `os-ui/workspace-template/tests`;
- a new workspace with the example project nanochat_cpu, built and checked by
  `check_workspace.py --example nanochat_cpu`;
- in `os-ui/frontend`: `npm ci`, `npm run build` (type-check and build), and
  `npm test` (the endpoint tests);
- in `os-ui/client`: `npm ci`, `npm run build`, the installer check
  (`node scripts/check-installer.ts`), the tests
  `test/checkInstaller.test.ts` and `test/workspaceTemplate.test.ts`, and
  workspaces without and with the example built from a copy of the assembled
  template outside the checkout, compared file for file with the same builds
  from the checkout.

CI runs the npm steps on Node.js 22. Copy a step from ci.yml to reproduce a
failure.

On Windows, a checkout with `core.autocrlf=true` fails the installer check,
which holds each file to the bytes Git tracks
([os-ui/client/README.md](os-ui/client/README.md), "The installer check").
Turn `core.autocrlf` off before you clone, as the desktop workflow does on
Windows, or rely on CI for that check.

## Conventions

[AGENTS.md](AGENTS.md) is the operating contract for agents and humans alike.
Keep credentials and personal data out of commits. Original content is
MIT-licensed; vendored content keeps its upstream license (see
[README](README.md#license)).
