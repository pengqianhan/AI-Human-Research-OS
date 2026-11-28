/**
 * The words of a conversation turn's commit lines (os-build/step3-split-and-git.md
 * §6 S5, alternative A, chosen by the Human Owner): under the turn's
 * "model · login" line, the commit it started on. The value is the `git`
 * field os-harness writes into the turn's `prompt` record (os-harness/README.md,
 * "Repository state"). It is read from a file, so anything but the shapes that
 * README gives shows nothing. Pure, so `node --test` runs it.
 */

/** One line: words, then the short hash (the full one is `hash`), then words. A line with no hash has only `before`. */
export interface GitLine {
  before: string;
  hash?: string;
  after: string;
}

/** How many characters of a hash the line shows ("c4d4a85"). */
export const SHORT_HASH = 7;

export const shortHash = (hash: string): string => hash.slice(0, SHORT_HASH);

/** The line as it reads on screen. */
export const lineText = (line: GitLine): string => line.before + (line.hash === undefined ? "" : shortHash(line.hash)) + line.after;

/** The reasons the design gives words for. Every other reason shows nothing. */
const REASON_WORDS: Readonly<Record<string, string>> = {
  "no-repository": "not a Git repository",
  "git-not-found": "Git not found",
};

/** A full SHA-1 or SHA-256 hash, as `git rev-parse` prints it. */
const HASH = /^(?:[0-9a-f]{40}|[0-9a-f]{64})$/;

interface State {
  head: string | null;
  changed: number;
  untracked: number;
}

const isCount = (n: unknown): n is number => typeof n === "number" && Number.isSafeInteger(n) && n >= 0;

/** The record's `git` value: a state, a reason, or null for anything else (no field, or a shape the harness does not write). */
function read(git: unknown): { state: State } | { reason: string } | null {
  if (typeof git !== "object" || git === null || Array.isArray(git)) return null;
  const g = git as Record<string, unknown>;
  if ("reason" in g) return typeof g.reason === "string" ? { reason: g.reason } : null;
  if (g.head === null) return { state: { head: null, changed: 0, untracked: 0 } };
  if (typeof g.head !== "string" || !HASH.test(g.head)) return null;
  const counts = g.counts as Record<string, unknown> | null | undefined;
  // The true numbers: each list keeps only its first 100 paths.
  if (typeof counts !== "object" || counts === null || !isCount(counts.changed) || !isCount(counts.untracked)) return null;
  return { state: { head: g.head, changed: counts.changed, untracked: counts.untracked } };
}

const number = (n: number) => n.toLocaleString("en-US");

/** "3 changed, 1 new", either part left out when it is zero; empty when both are. */
function changes(state: State): string {
  const parts: string[] = [];
  if (state.changed > 0) parts.push(`${number(state.changed)} changed`);
  if (state.untracked > 0) parts.push(`${number(state.untracked)} new`);
  return parts.join(", ");
}

/** The words for a reason the design names, or null. */
function reasonLine(reason: string): GitLine | null {
  const words = REASON_WORDS[reason];
  return words === undefined ? null : { before: words, after: "" };
}

/** The line under "model · login": the commit the turn started on, from its `prompt` record's `git`. */
export function startLine(git: unknown): GitLine | null {
  const value = read(git);
  if (value === null) return null;
  if ("reason" in value) return reasonLine(value.reason);
  const { state } = value;
  if (state.head === null) return { before: "no commit yet", after: "" };
  return { before: "on ", hash: state.head, after: ` · ${changes(state) || "clean"}` };
}

/** The `git` of the turn a record belongs to: the nearest `prompt` record at or before `index`. */
export function turnStart(events: readonly { type?: unknown; git?: unknown }[], index: number): unknown {
  for (let i = Math.min(index, events.length - 1); i >= 0; i--) {
    if (events[i]?.type === "prompt") return events[i]!.git;
  }
  return undefined;
}
