/**
 * The prerequisite rows' words and the two "ready" rules (design §6 S1 and S4;
 * the mockup os-ui/mockups/step3/workspace.html, as the Human Owner accepted
 * it on 2026-12-02), in one place: the desktop client's doctor computes with
 * them and the Settings rows show them. Pure, so `node --test` runs it.
 */
import type { CheckState, DoctorCheck, NewWorkspaceBlocker } from "./desktop";

export const WORDS = {
  checkAgain: "Check again",
  gitRow: "needed for projects, runs, and new workspaces: version 2.45 or later",
  agentLater: "Checked once a workspace is open.",
  identLabel: "Git name and email",
  identNotSet: "not set",
  identNeedsGit: "needs Git",
  identCommands: ['git config --global user.name "Your Name"', 'git config --global user.email "you@example.com"'],
  identCopy: "Copy the two lines",
  copied: "Copied.",
} as const;

/** The chip's word for each state. */
export const STATE_WORD: Record<CheckState, string> = {
  ok: "ok",
  warn: "check",
  missing: "missing",
  error: "error",
  later: WORDS.agentLater,
  notset: WORDS.identNotSet,
  needsgit: WORDS.identNeedsGit,
};

/** The oldest Git the app accepts: the Code tab's Changes and new workspaces need it (project_git.py's MIN_GIT). */
export const GIT_FLOOR: readonly [number, number] = [2, 45];
/** The oldest system Python New workspace runs on without uv; opening a workspace needs only 3.11. */
export const NEW_WORKSPACE_PYTHON: readonly [number, number] = [3, 12];

/** "2.47.1" at least `floor`; null (no version) is not. */
export function atLeast(version: string | null, floor: readonly [number, number]): boolean {
  if (version === null) return false;
  const [major = 0, minor = 0] = version.split(".").map(Number);
  return major > floor[0] || (major === floor[0] && minor >= floor[1]);
}

/**
 * The header's "ready". With a workspace open: the folder, Python, Git, and at
 * least one agent ok. Before one is open: uv or Python, and Git, ok, since
 * nothing else can be checked yet.
 */
export function isReady(checks: readonly DoctorCheck[], workspaceOpen: boolean): boolean {
  const ok = (id: DoctorCheck["id"]) => checks.some((c) => c.id === id && c.state === "ok");
  if (workspaceOpen) return ok("workspace") && ok("python") && ok("git") && (ok("claude") || ok("codex"));
  return (ok("uv") || ok("python")) && ok("git");
}

/** What the doctor knows that New workspace needs. */
export interface NewWorkspaceFacts {
  /** uv was found: it finds the template's pinned Python (fetching it at Create if need be). */
  uv: boolean;
  /** Without uv, the system Python's version, or null when there is none. */
  pythonVersion: string | null;
  /** Git was found by the app's rule. */
  git: boolean;
  /** Its version, or null when it would not say (then its row is an error, and New workspace is not offered). */
  gitVersion: string | null;
  /** The app's template for new workspaces is whole and its pin a version. */
  template: boolean;
}

/** The first thing that keeps New workspace from being offered, in the mockup's order, or null. */
export function newWorkspaceBlocker(facts: NewWorkspaceFacts): NewWorkspaceBlocker | null {
  if (!facts.uv && facts.pythonVersion === null) return "no-python";
  if (!facts.git) return "no-git";
  if (facts.gitVersion === null) return "git-unreadable";
  if (!atLeast(facts.gitVersion, GIT_FLOOR)) return "git-too-old";
  if (!facts.uv && !atLeast(facts.pythonVersion, NEW_WORKSPACE_PYTHON)) return "old-python";
  if (!facts.template) return "no-template";
  return null;
}
