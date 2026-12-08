#!/usr/bin/env bash
#
# verify.sh — consistency check for the SuperResearch OS source (product edition).
#
# Agent-neutral: Claude Code, Codex, or a human all run the same command.
# It REPORTS drift and never fixes anything. It reads no workspace at the
# repository root, which holds none: the workspace it checks is a new one,
# built by os-ui/workspace-template/check_workspace.py into a new folder under
# the temporary folder ($TMPDIR, else /tmp), which this script makes and
# removes when it exits and on HUP, INT, QUIT, or TERM; KILL, or a signal it
# does not trap, can leave it. It writes nowhere else.
#
# Precondition: check_workspace.py's result is evidence only for a folder
# nobody else writes (its own doc says so), and that folder is under the
# temporary folder. Where another program or agent can write it, run this
# script with TMPDIR naming a folder only you write.
#
# A non-zero exit is 1 for failed checks or 2 when the runtime prevents
# complete checking.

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

# The new workspace's folder, made below and removed as the header says.
scratch=""
cleanup() {
  if [ -n "$scratch" ]; then
    rm -rf "$scratch"
  fi
}
trap cleanup EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 131' QUIT
trap 'exit 143' TERM

# A check's output is shown when it fails; when it passes, only its lines that
# begin SKIP or REPORT (check_workspace.py's skipped checks and reports).
fail=0
check() {
  local name="$1"; shift
  local out rc
  out="$("$@" 2>&1)"; rc=$?
  if [ "$rc" -eq 0 ]; then
    printf '  OK    %s\n' "$name"
    printf '%s\n' "$out" | sed -n -E 's/^(SKIP|REPORT)/          &/p'
  else
    printf '  FAIL  %s\n' "$name"
    printf '%s\n' "$out" | sed 's/^/          /'
    fail=1
  fi
}

echo "verify: consistency check (product edition)"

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
  echo "  SKIP  a new workspace builds and works (runtime unavailable)"
else
  echo "  OK    Python runtime ($PYTHON_VERSION)"

  # 1. A new workspace, without the example: built by new_workspace.py and
  #    checked by check_workspace.py, started with -I -B as its README says.
  #    Among its checks: the generator, the project contract (validate), the
  #    paper-wiki validation, and the five skills installed in both agents'
  #    folders, each on that workspace (os-ui/workspace-template/README.md,
  #    "Check a workspace"). CI checks the build with the example separately.
  if scratch="$(mktemp -d "${TMPDIR:-/tmp}/verify-new-workspace.XXXXXX")"; then
    check "a new workspace builds and works (check_workspace.py)" \
      "${PYTHON[@]}" -I -B os-ui/workspace-template/check_workspace.py "$scratch/check"
  else
    echo "  FAIL  a new workspace builds and works: no folder could be made under ${TMPDIR:-/tmp}"
    scratch=""
    fail=1
  fi
fi

# 2. Brand copies. os-ui serves its tab icons from tracked copies of the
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
