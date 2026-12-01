/**
 * The words of New workspace (os-build/step3-split-and-git.md §6 S2), in one
 * place so that a change of words is a one-file edit. They are the words of
 * the mockup os-ui/mockups/step3/workspace.html (its `W` and `N` tables),
 * which the Human Owner accepted as drawn on 2026-12-02. No screen shows
 * them yet.
 *
 * `failureLines` maps an outcome of Create to its sentences: every reason code
 * new_workspace.py can give on the route the app uses (a build, with or
 * without the example, from the installer's folder), and the app's own codes.
 * A code is mapped to a sentence only where that sentence is true of it; the
 * codes no sentence of the mockup fits yet are in NEEDS_WORDS and give none.
 * Pure, so `node --test` runs it.
 */
import type { CreateFailure, FolderRule } from "./desktop";

/** The mockup's words, as they stand. */
export const WORDS = {
  // W (design §6)
  noGit: "Git is needed for projects and runs. Install it, then Check again.",
  notEmpty: "This folder is not empty. Choose an empty or new folder.",
  noWrite: "SuperResearch OS cannot write to this folder: <reason>.",
  copyingFiles: "Copying files…",
  makingExample: "Making the example's repository…",
  readingWorkspace: "Reading the workspace…",
  // N (new, proposed with the mockup's PR 8 revision)
  chooserTitle: "Choose a folder for the new workspace",
  chooserButton: "Choose",
  oldGit: "Git <v> is too old: SuperResearch OS needs Git 2.45 or later. Install a newer Git, then Check again.",
  noTemplate: "SuperResearch OS's files for new workspaces are missing. Reinstall the app.",
  oldPy: "New workspace needs uv, or Python 3.12 or later.",
  wait: "Starting Python… The first time, this can take a minute while uv fetches Python 3.12.",
  noParent: "The folder that should hold the new workspace no longer exists. Choose the folder again.",
  notAFolder: "There is a file with this name, not a folder. Choose an empty or new folder.",
  insideSource: "This folder is inside SuperResearch OS's own files. Choose a folder elsewhere.",
  gitFailed: "Git did not answer, so the workspace was not made. Nothing was written to the folder.",
  changed: "The new workspace's repository did not come out as expected, so nothing was written to the folder. Choose a folder that only you use.",
  changedMac: "On a Mac, a drive formatted as FAT or exFAT cannot hold a new workspace.",
  render: "SuperResearch OS could not make the new workspace's paper wiki page. Nothing was written to the folder.",
  damaged: "SuperResearch OS's files for new workspaces are damaged. Nothing was written to the folder. Reinstall the app.",
  interrupted: "Making the workspace was stopped. Nothing was written to the folder.",
  noEvent: "The program that makes the workspace did not start. Nothing was written to the folder.",
  unknown: "The workspace could not be made. Nothing was written to the folder.",
  left: "A folder named <name> was left beside the one you chose; you can delete it.",
  // F, C (chosen by the Human Owner on 2026-12-02): a warning under Folder; Create stays enabled
  warnTemporary: "This folder is in a temporary folder, where other programs can write. A folder only you use is safer.",
  warnWorkspace: "This folder is inside the workspace at <path>, where its agents can write. A folder only you use is safer.",
} as const;

/** The warning for the chosen folder's place (F's rule, C), or none. */
export function ruleLines(rule: FolderRule | null): string[] {
  if (rule === null) return [];
  if (rule.code === "inside-workspace" && rule.path) return [WORDS.warnWorkspace.replace("<path>", rule.path)];
  if (rule.code === "temporary-folder") return [WORDS.warnTemporary];
  return [];
}

type Lines = (failure: CreateFailure) => string[];
const say = (text: string): Lines => () => [text];

/** The command's reason codes on the build route, each to its sentences. */
export const BUILD_ROUTE: ReadonlyMap<string, Lines> = new Map<string, Lines>([
  // Refused, at the target; nothing written.
  ["no-parent", say(WORDS.noParent)],
  ["not-a-folder", say(WORDS.notAFolder)],
  ["not-empty", say(WORDS.notEmpty)],
  ["target-inside-source", say(WORDS.insideSource)],
  // At any step, git-init included (Python writes the empty repository).
  ["cannot-write", (f) => [WORDS.noWrite.replace("<reason>", f.fields.os_reason || f.fields.errno || "?")]],
  ["no-git", say(WORDS.noGit)],
  // Reached only when the app's own check passed with another Git, so the
  // version the sentence names is not known: the plain sentence, which is true.
  ["git-too-old", say(WORDS.unknown)],
  // `git --version` only, on this route.
  ["git-failed", say(WORDS.gitFailed)],
  ["git-timed-out", say(WORDS.gitFailed)],
  ["git-not-clean", (f) => (f.platform === "darwin" ? [WORDS.changed, WORDS.changedMac] : [WORDS.changed])],
  ["example-not-clean", (f) => (f.platform === "darwin" ? [WORDS.changed, WORDS.changedMac] : [WORDS.changed])],
  ["render-failed", say(WORDS.render)],
  ["interrupted", say(WORDS.interrupted)],
  // The app's own files for new workspaces.
  ["bad-source", say(WORDS.damaged)],
  ["bad-manifest", say(WORDS.damaged)],
  ["unknown-example", say(WORDS.damaged)],
  ["example-source", say(WORDS.damaged)],
  ["example-tree", say(WORDS.damaged)],
  ["example-bundle", say(WORDS.damaged)],
  ["example-commit", say(WORDS.damaged)],
  // A source with a repository only, which the installer's folder is not: kept for a development checkout.
  ["example-converted", say(WORDS.damaged)],
  // A fault of the command's own: not known to be the files'.
  ["internal", say(WORDS.unknown)],
]);

/** Codes the command gives only to its other two commands (the bundle and the refresh), never to a build. */
export const OTHER_ROUTES: ReadonlySet<string> = new Set([
  "out-exists",
  "out-in-git",
  "out-not-a-file",
  "no-workspace",
  "target-in-git",
  "source-inside-target",
  "not-a-workspace",
  "refresh-blocked",
]);

/** The app's own codes (os-ui/client/src/main/newWorkspace.ts), for what it refuses before starting and what it sees after. */
export const APP_CODES: ReadonlyMap<string, Lines> = new Map<string, Lines>([
  // Before starting. `busy` and `no-folder` are never shown: Create is not offered then.
  ["busy", () => []],
  ["no-folder", () => []],
  ["no-template", say(WORDS.noTemplate)],
  ["no-python", say(WORDS.oldPy)],
  // no-git, git-too-old, not-empty, not-a-folder, no-parent: the command's own codes, from the app's look before starting.
  // After starting.
  ["did-not-start", say(WORDS.noEvent)],
  ["stopped", say(WORDS.interrupted)],
  ["output-too-long", say(WORDS.unknown)],
  // A workspace was made but not opened: no sentence of the mockup is true of these yet.
  ["unconfirmed", () => []],
  ["unexpected-target", () => []],
  ["not-opened", (f) => (f.problem ? [f.problem] : [])],
]);

/** The app's codes no proposed sentence fits yet (each says "Nothing was written", and these made a workspace). */
export const NEEDS_WORDS: ReadonlySet<string> = new Set(["unconfirmed", "unexpected-target"]);

const basename = (path: string): string => path.split(/[\\/]/).filter(Boolean).pop() ?? path;

/** The sentences for a failed Create, the folder left behind last. */
export function failureLines(failure: CreateFailure): string[] {
  let lines: string[];
  if (!failure.started && failure.reason === "git-too-old" && failure.gitVersion) {
    lines = [WORDS.oldGit.replace("<v>", failure.gitVersion)];   // the app's own check, which knows the version
  } else {
    const map = BUILD_ROUTE.get(failure.reason) ?? APP_CODES.get(failure.reason) ?? say(WORDS.unknown);
    lines = map(failure);
  }
  if (failure.left) lines = [...lines, WORDS.left.replace("<name>", basename(failure.left))];
  return lines;
}

const EXAMPLE_STEPS = new Set(["example-commit", "example-checkout"]);
const FILE_STEPS = new Set(["copy-files", "write-stubs", "make-links", "render-viz", "move-into-place"]);

/**
 * The progress line, in the command's own order (new_workspace.py, STEPS and
 * EXAMPLE_STEPS): before its first event, the wait; the steps up to `git-init`
 * show the line that follows them; the example's two steps, the example's
 * line; the rest, the files'; once it is made, the app's reading.
 */
export function progressLine(step: string | null, example: boolean, opening = false): string {
  if (opening) return WORDS.readingWorkspace;
  if (step === null) return WORDS.wait;
  if (EXAMPLE_STEPS.has(step)) return WORDS.makingExample;
  if (FILE_STEPS.has(step)) return WORDS.copyingFiles;
  return example ? WORDS.makingExample : WORDS.copyingFiles;
}
