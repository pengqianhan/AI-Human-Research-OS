#!/usr/bin/env bash
#
# verify.sh — read-only consistency check for this Research OS.
#
# Agent-neutral: Claude Code, Codex, or a human all run the same command.
# It REPORTS drift; it never fixes anything and never edits files. A non-zero
# exit is 1 for failed checks or 2 when the runtime prevents complete checking.
#
# Run before finishing a change that touches paper-wiki/, an installed skill,
# a project under projects-folder/, or an indexed doc:  ./verify.sh
#
# This is repo-local glue, not part of any skill. The skills it calls
# (paper-wiki-manager's validator, filetree-simple's lint) are independently
# usable on their own; only this OS repo needs the install-integrity check below.

set -u
cd "$(dirname "$0")"

PYTHON_VERSION_FILE=".python-version"
PYTHON_VERSION=""
runtime_problem=""
if ! command -v uv >/dev/null 2>&1; then
  runtime_problem="uv is required (https://docs.astral.sh/uv/)"
elif [ ! -f "$PYTHON_VERSION_FILE" ]; then
  runtime_problem="missing $PYTHON_VERSION_FILE"
else
  IFS= read -r PYTHON_VERSION < "$PYTHON_VERSION_FILE"
  if [ -z "$PYTHON_VERSION" ]; then
    runtime_problem="$PYTHON_VERSION_FILE must name a Python version"
  fi
fi

# Use the pinned, already-installed interpreter without project sync, downloads,
# or the persistent user cache, which may be inaccessible in an agent sandbox.
PYTHON=(uv run --no-project --no-cache --offline --no-python-downloads --python "$PYTHON_VERSION" -- python)

# Canonical (hub) copy of the hub-sourced skill; agent-neutral.
PWM_HUB="research-skills-hub/open-paper-skills/paper-wiki-manager"
FILETREE_HUB="research-skills-hub/open-paper-skills/filetree-simple"
FILETREE="$FILETREE_HUB/scripts/filetree.py"
RPM_HUB="research-skills-hub/open-paper-skills/research-project-manager"

fail=0
check() {
  local name="$1"; shift
  local out rc
  out="$("$@" 2>&1)"; rc=$?
  if [ "$rc" -eq 0 ]; then
    printf '  OK    %s\n' "$name"
  else
    printf '  FAIL  %s\n' "$name"
    printf '%s\n' "$out" | sed 's/^/          /'
    fail=1
  fi
}

echo "verify: read-only consistency check"

# Probe Python once so a launcher failure is not reported as invalid documents.
runtime_error=0
if [ -z "$runtime_problem" ]; then
  runtime_output="$("${PYTHON[@]}" -c 'import sys; print(sys.executable)' 2>&1)"; rc=$?
  if [ "$rc" -ne 0 ]; then
    runtime_problem="Python $PYTHON_VERSION startup failed (exit $rc):
$runtime_output"
  fi
fi

if [ -n "$runtime_problem" ]; then
  runtime_error=1
  echo "  ERROR runtime"
  printf '%s\n' "$runtime_problem" | sed 's/^/          /'
  echo "  SKIP  paper-wiki validation (runtime unavailable)"
  echo "  SKIP  FILETREE lint (runtime unavailable)"
  echo "  SKIP  project contract (runtime unavailable)"
else
  echo "  OK    Python runtime ($PYTHON_VERSION)"

  # 1. Paper-wiki bundle: frontmatter, links, bidirectional paper<->topic/concept,
  #    required indexes, and viz.html graph freshness (catches a forgotten
  #    generate_viz.py run).
  check "paper-wiki validation" \
    "${PYTHON[@]}" "$PWM_HUB/scripts/validate_paper_wiki.py" paper-wiki

  # 2. FILETREE.md drift.
  check "FILETREE lint" \
    "${PYTHON[@]}" "$FILETREE" lint

  # 3. Project contract (research-project-manager): every project under
  #    projects-folder/ has the template's files and Snapshot fields, its
  #    Active Projects row is the projection of that Snapshot, and idea links
  #    resolve both ways. Warnings are printed only on failure.
  #    A project is its own Git repository, ignored by this one, so a CI
  #    checkout does not hold its folder: in CI only, a registered project
  #    whose folder is absent and whose line is in .gitignore is a warning.
  #    On a person's machine a missing folder stays an error.
  RPM_VALIDATE=(validate)
  if [ "${CI:-}" = "true" ]; then
    RPM_VALIDATE+=(--absent-ok)
  fi
  check "project contract" \
    "${PYTHON[@]}" "$RPM_HUB/scripts/manage_research_project.py" "${RPM_VALIDATE[@]}"
fi

# 4. Installed-skill integrity (ADR 0002). The hub is canonical. Every install
#    is either a symlink back to it or a copy, and which one is not a free
#    choice: a collection whose SOURCE.md declares `Install form: copy` must
#    be copied, everything else linked.
#    A plain `diff -rq` cannot be used against a symlinked install — it follows
#    the link and compares the hub with itself, so it passes unconditionally.
verify_installs() {
  local rc=0 target entry name src coll form
  # `.disabled/` holds installs that are turned off. They are still installs,
  # so they are checked too — the glob would otherwise skip the dot-directory
  # and let a disabled install drift or dangle unnoticed.
  for target in .claude/skills .agents/skills .claude/skills/.disabled .agents/skills/.disabled; do
    [ -d "$target" ] || continue
    for path in "$target"/*; do
      [ -e "$path" ] || [ -L "$path" ] || continue
      entry="$(basename "$path")"
      name="$entry"
      # Dangling links are checked first and unconditionally: when the hub
      # source disappears the name lookup below finds nothing, so deferring
      # this would let the exact failure ADR 0002 warns about pass silently.
      if [ -L "$path" ] && [ ! -e "$path" ]; then
        echo "$path is a dangling symlink (target $(readlink "$path") is missing)"; rc=1; continue
      fi
      src="$(find research-skills-hub -maxdepth 3 -type d -name "$name" | head -1)"
      if [ -z "$src" ]; then
        continue  # orphan install with no hub source; tracked in HANDOFF, not an error
      fi
      coll="$(printf '%s' "$src" | cut -d/ -f2)"
      form=copy
      grep -q 'Install form.*`copy`' "research-skills-hub/$coll/SOURCE.md" 2>/dev/null || form=symlink

      if [ -L "$path" ]; then
        [ "$form" = symlink ] || { echo "$path is a symlink but $coll declares Install form: copy"; rc=1; continue; }
        [ "$(cd "$(dirname "$path")" && cd "$(readlink "$entry")" && pwd)" = "$(cd "$src" && pwd)" ] \
          || { echo "$path resolves outside its hub source $src"; rc=1; }
      else
        [ "$form" = copy ] || { echo "$path is a copy but $coll should be symlinked"; rc=1; continue; }
        diff -rq "$src" "$path" >/dev/null 2>&1 || { echo "$path has drifted from $src"; rc=1; }
      fi
    done
  done
  return "$rc"
}
check "installed skills: link/copy form and integrity" verify_installs

# 5. Brand copies. os-ui serves its tab icons from tracked copies of the
#    docs/brand originals; a changed original must be copied again.
verify_brand_copies() {
  local rc=0 f
  for f in favicon.svg favicon-256.png; do
    if ! cmp -s "docs/brand/$f" "os-ui/frontend/public/$f"; then
      echo "os-ui/frontend/public/$f differs from docs/brand/$f; copy it again"
      rc=1
    fi
  done
  return "$rc"
}
check "brand copies in os-ui" verify_brand_copies

if [ "$runtime_error" -ne 0 ]; then
  echo "verify: INCOMPLETE — resolve the runtime error and rerun"
  exit 2
elif [ "$fail" -eq 0 ]; then
  echo "verify: all checks passed"
else
  echo "verify: FAILED — fix the items above (this script does not auto-fix)"
fi
exit "$fail"
