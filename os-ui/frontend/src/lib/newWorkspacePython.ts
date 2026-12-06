/**
 * Which Python New workspace runs, by what is on the machine (fix round 2 of PR 8, part 4c): for each combination of
 * uv (absent, present), uv's own Python of the pin (there, not there), a Python 3.12 or later on PATH (there, not
 * there), and the network (up, down), what the Settings Python row shows before a workspace is open, what `ready` and
 * New workspace's `blocker` say (computed here with the doctor's own rules, isReady and newWorkspaceBlocker, Git and
 * the template present), and what Create does and answers (os-ui/client/src/main/newWorkspace.ts). The client README's
 * table, under "New workspace", is this function's rows; a test holds the two equal. uv's answers are matched on its
 * words with uv's colour removed (a person's FORCE_COLOR or CLICOLOR_FORCE colours them even into a pipe).
 * Two rows follow the sixteen: on Windows uv's find also looks in the registry (PEP 514; uv's own help for
 * `uv python`: "On Windows, the registry is also searched for Python executables"), reasoned from that documentation
 * and not run; and the person's own UV_PYTHON_PREFERENCE=only-system or UV_NO_MANAGED_PYTHON, which the app passes on
 * as it is.
 */
import type { DoctorCheck, NewWorkspaceBlocker } from "./desktop";
import { WORDS } from "./newWorkspace.ts";
import { isReady, newWorkspaceBlocker } from "./prerequisites.ts";

export interface PythonSituation {
  uv: boolean;
  /** uv has a Python of the pin of its own (one it installed, in its install folder). */
  managed: boolean;
  /** A Python 3.12 or later on PATH, as python3 or python. */
  pathPython: boolean;
  network: boolean;
}

export type Evidence =
  | "run"
  | "test with the fake uv"
  | "reasoned"
  | "reasoned from uv's documentation, not run"
  | "reasoned from uv's help and the fake uv, not run";

export interface PythonOutcome {
  /** The Python row before a workspace is open: its state and its detail. */
  row: string;
  ready: boolean;
  blocker: NewWorkspaceBlocker | null;
  create: string;
  evidence: Evidence;
}

/** Every combination, uv first, in the table's order. */
export function situations(): PythonSituation[] {
  const all: PythonSituation[] = [];
  for (const uv of [true, false]) {
    for (const managed of [true, false]) {
      for (const pathPython of [true, false]) {
        for (const network of [true, false]) all.push({ uv, managed, pathPython, network });
      }
    }
  }
  return all;
}

/**
 * What shows each row: "run" where a real uv on this Mac showed it, offline (with uv's own Python: the real-build test
 * and the end-to-end cases, whole; with none of its own and a Python on PATH: a scratch run of the find, whose answer
 * is the file the app then starts, as the fake uv's tests show); "test with the fake uv" where the unit tests' fake uv
 * (or its absence) did; "reasoned" where the row only repeats another, the network or uv's Python not being used there.
 */
function evidence(s: PythonSituation): Evidence {
  if (s.uv && (s.managed || s.pathPython)) return s.network ? "reasoned" : "run";
  if (s.uv) return "test with the fake uv";
  return !s.managed && !s.network ? "test with the fake uv" : "reasoned";
}

export function pythonOutcome(s: PythonSituation, pin = "3.12"): PythonOutcome {
  const python: DoctorCheck = s.uv
    ? { id: "python", label: "Python ≥ 3.11", required: true, state: "ok", version: null, detail: `uv with Python ${pin} (.python-version)`, help: null }
    : s.pathPython
      ? { id: "python", label: "Python ≥ 3.11", required: true, state: "ok", version: `${pin}.0`, detail: "/path/to/python3 (uv not found)", help: null }
      : { id: "python", label: "Python ≥ 3.11", required: true, state: "missing", version: null, detail: "uv not found and no Python 3.11+ on PATH", help: null };
  const checks: DoctorCheck[] = [
    { id: "uv", label: "uv", required: false, state: s.uv ? "ok" : "warn", version: null, detail: "", help: null },
    python,
    { id: "git", label: "Git", required: true, state: "ok", version: "2.47.1", detail: "", help: null },
  ];
  const blocker = newWorkspaceBlocker({ uv: s.uv, pythonVersion: s.uv ? null : python.version, git: true, gitVersion: "2.47.1", template: true });
  // Without a switch (the Decisions row "macOS `/usr/bin` shim: uv"): with none of its own, uv's find runs the Pythons
  // on PATH to ask what they are, and names one of the pin; nothing is fetched then.
  const create = s.uv
    ? s.managed
      ? `find names uv's own Python ${pin}; the build runs`
      : s.pathPython
        ? `find: none of uv's own, so it runs the Pythons on PATH (on Windows, those in the registry too) to ask and names one; no fetch; the app starts it if its checks accept it; the build runs`
        : s.network
          ? `find: no Python ${pin} anywhere (uv's "No interpreter found", matched with uv's colour removed); uv python install fetches ${pin}; find names it; the build runs`
          : `fetch-failed: "${WORDS.noFetch.replace("<pin>", pin)}"`
    : s.pathPython
      ? "the app starts that Python itself (-I -B); the build runs"
      : "not offered; refused before start (no-python)";
  return { row: `${python.state} · ${python.detail}`, ready: isReady(checks, false), blocker, create, evidence: evidence(s) };
}

export const TABLE_HEADER = "| uv | uv's own Python 3.12 | Python 3.12+ on PATH | network | Python row | ready | blocker | Create | shown by |";

/** A row after the sixteen: its first four cells as written, and what follows from them. */
export interface SpecialRow {
  cells: [uv: string, managed: string, pathPython: string, network: string];
  outcome: PythonOutcome;
}

/**
 * The two rows after the sixteen. On Windows, uv with none of its own and none on PATH still names a Python of the pin
 * registered in the registry, so nothing is fetched (reasoned from uv's documentation, not run: there is no Windows
 * here). With the person's own UV_PYTHON_PREFERENCE=only-system (or UV_NO_MANAGED_PYTHON) and no system Python of the
 * pin, uv's find passes over its own, uv fetches one, and its find passes over that too: did-not-start. That row is
 * reasoned, not run: what the variables do from uv's help (`--no-managed-python`, "Disable use of uv-managed Python
 * versions [env: UV_NO_MANAGED_PYTHON=]", uv 0.12.13), and the run's course from the fake uv's test; only the find's
 * words, "No interpreter found for Python 3.12 in search path", were seen with uv 0.12.13 in a scratch run, and no
 * fetch was run.
 */
export function specialRows(pin = "3.12"): SpecialRow[] {
  const ok = { row: `ok · uv with Python ${pin} (.python-version)`, ready: true, blocker: null };
  return [
    {
      cells: ["present", "not there", `not there; a Python ${pin} in the Windows registry`, "up or down"],
      outcome: {
        ...ok,
        create: `find: none of uv's own and none on PATH, but on Windows uv also looks in the registry (PEP 514) and names the registered one; no fetch; the app starts it if its checks accept it; the build runs`,
        evidence: "reasoned from uv's documentation, not run",
      },
    },
    {
      cells: ["present", "there or not", "not there", "up"],
      outcome: {
        ...ok,
        create: `with your own UV_PYTHON_PREFERENCE=only-system (or UV_NO_MANAGED_PYTHON): find passes over uv's own and finds none on PATH; uv python install fetches ${pin}; find passes over it again; did-not-start`,
        evidence: "reasoned from uv's help and the fake uv, not run",
      },
    },
  ];
}

/** The README's table, line by line: the header, its rule, one row per combination, then the special rows. */
export function pythonTable(): string[] {
  const yes = (b: boolean, on: string, off: string) => (b ? on : off);
  const line = (cells: string[], o: PythonOutcome) => `| ${cells.join(" | ")} | ${o.row} | ${yes(o.ready, "yes", "no")} | ${o.blocker ?? "none"} | ${o.create} | ${o.evidence} |`;
  const rows = situations().map((s) =>
    line([yes(s.uv, "present", "absent"), yes(s.managed, "there", "not there"), yes(s.pathPython, "there", "not there"), yes(s.network, "up", "down")], pythonOutcome(s)),
  );
  return [TABLE_HEADER, "|---|---|---|---|---|---|---|---|---|", ...rows, ...specialRows().map((r) => line(r.cells, r.outcome))];
}
