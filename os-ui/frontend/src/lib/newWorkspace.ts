/**
 * The words of the Welcome page, New workspace, and Home's no-projects line
 * (os-build/step3-split-and-git.md §6 S1, S2, S6), in one place so that a
 * change of words is a one-file edit. They are the words of the mockup
 * os-ui/mockups/step3/workspace.html (its `W`, `T`, and `N` tables), which the
 * Human Owner accepted as drawn on 2026-12-02. The screens are
 * src/components/FirstRun.tsx and src/pages/HomePage.tsx; which sentence
 * shows, and what disables a button, is firstRun.ts.
 *
 * `failureLines` maps an outcome of Create to its sentences: every reason code
 * new_workspace.py can give on the route the app uses (a build, with or
 * without the example, from the installer's folder), and the app's own codes.
 * A code is mapped to a sentence only where that sentence is true of it; the
 * codes no page shows are in SILENT and give none. Pure, so `node --test`
 * runs it.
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
  // S1, the Welcome page (W; the app's name as the rename row has it)
  s1Title: "Start with a workspace",
  s1Sentence: "SuperResearch OS has no model of its own: it starts your own Claude Code or Codex, on your own plan.",
  newButton: "New workspace…",
  openButton: "Open a workspace…",
  // S2, New workspace (W)
  newHeading: "New workspace",
  folderLabel: "Folder",
  choose: "Choose…",
  example: "Add the example project nanochat_cpu (a three-minute training run; it downloads about 0.4 GB when you run it)",
  listLabel: "Will be written",
  list: "agent scripts, five skills, empty memory, ideas, inbox and paper wiki, the project template, and the example as its own Git repository",
  listNoExample: "agent scripts, five skills, empty memory, ideas, inbox and paper wiki, and the project template",
  gitLine: "The workspace and the example are Git repositories. Nothing is committed under your name.",
  gitLineNoExample: "The workspace is a Git repository. Nothing is committed under your name.",
  noIdent: "Your Git name and email are not set; you will need them to commit your own work (see Git name and email below).",
  nested: "This folder is inside the Git repository at <path>; the new workspace will be a repository inside it.",
  create: "Create",
  cancel: "Cancel",
  showLog: "Show log",
  // S6, Home with no projects (W)
  s6: "No projects yet. Ask the root agent to start one, for example: Start a project called …",
  // The built app's words the mockup shows on S1 and S2 (doctor.ts and python.ts; DesktopStatus.tsx)
  noPython: "uv not found and no Python 3.11+ on PATH",
  howToInstall: "How to install",
  // N (new, proposed with the mockup's PR 8 revision)
  noFolderYet: "No folder chosen yet.",
  chooserTitle: "Choose a folder for the new workspace",
  chooserButton: "Choose",
  oldGit: "Git <v> is too old: SuperResearch OS needs Git 2.45 or later. Install a newer Git, then Check again.",
  noTemplate: "SuperResearch OS's files for new workspaces are missing. Reinstall the app.",
  oldPy: "New workspace needs uv, or Python 3.12 or later.",
  // With uv, the version is the template's pin; without uv, only the first sentence holds.
  wait: "Starting Python… The first time, this can take a minute while uv fetches Python <v>.",
  waitNoUv: "Starting Python…",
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
  // Drafts of the directing agent's after the first attack, put to the Human Owner and not yet answered
  unconfirmed: "A workspace was made at <path>, but the program that made it ended with an error, so SuperResearch OS did not open it. Look at the folder before you open it.",
  unexpectedTarget: "A workspace was made at <path>, which is not the folder you chose, so SuperResearch OS did not open it.",
  endedEarly: "Making the workspace stopped before it finished. Look at the folder you chose before you try again.",
  mayRemain: "A folder whose name starts with .new-workspace- may be left beside the one you chose; you can delete it.",
  badPlace: "A new workspace cannot be made in this place. Choose another folder.",
  // The directing agent's draft for a fetch that failed (fix round 2), not yet answered; <pin> is the pin's number
  noFetch: "uv could not fetch Python <pin>. Check your internet connection, then try again.",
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
  // The app's own look refuses a place the command's words would misname: the volume's root, a folder that
  // would hold it but cannot be looked at, a link at the chosen name. no-git, git-too-old, not-empty,
  // not-a-folder, no-parent: the command's own codes, from the app's look before starting.
  ["bad-place", say(WORDS.badPlace)],
  // A Git whose version cannot be read: the Settings row's own detail, which the outcome carries.
  ["git-unreadable", (f) => [f.problem ?? WORDS.unknown]],
  // uv could not fetch the pinned Python: nothing was started or written.
  ["fetch-failed", (f) => [WORDS.noFetch.replace("<pin>", f.fields.pin || "?")]],
  // After starting. A run that ended with no last word: before its first step it did not start; after one,
  // it may have left something, and the person looks first. A run the app stopped: the same, by whether it began.
  ["did-not-start", (f) => [f.step === null ? WORDS.noEvent : WORDS.endedEarly]],
  ["stopped", (f) => [f.started ? WORDS.endedEarly : WORDS.noEvent]],
  ["output-too-long", say(WORDS.unknown)],
  // A workspace was made but not opened.
  ["unconfirmed", (f) => [WORDS.unconfirmed.replace("<path>", f.made ?? "?")]],
  ["unexpected-target", (f) => [WORDS.unexpectedTarget.replace("<path>", f.made ?? "?")]],
  ["not-opened", (f) => (f.problem ? [f.problem] : [])],
  // A workspace made while the app quits: it stays where it was made, and no page is left to say so.
  ["made-while-quitting", () => []],
]);

/** The app's codes that give no sentence, on purpose: no page shows them. */
export const SILENT: ReadonlySet<string> = new Set(["busy", "no-folder", "made-while-quitting"]);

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
  // The folder left behind, by its name when the command named it; else, when the program was ended without
  // its own cleanup (a kill, or any stop on Windows), that one may be there.
  if (failure.left) lines = [...lines, WORDS.left.replace("<name>", basename(failure.left))];
  else if (failure.buildFolderMayRemain) lines = [...lines, WORDS.mayRemain];
  return lines;
}

const EXAMPLE_STEPS = new Set(["example-commit", "example-checkout"]);
const FILE_STEPS = new Set(["copy-files", "write-stubs", "make-links", "render-viz", "move-into-place"]);

/**
 * The progress line, in the command's own order (new_workspace.py, STEPS and
 * EXAMPLE_STEPS): before its first event, the wait (with uv, naming the pinned
 * version it may fetch; without uv, only "Starting Python…"); the steps up to
 * `git-init` show the line that follows them; the example's two steps, the
 * example's line; the rest, the files'; once it is made, the app's reading.
 * `python` is what the `started` progress carried.
 */
export function progressLine(step: string | null, example: boolean, opening = false, python: { uv: boolean; pin: string | null } = { uv: false, pin: null }): string {
  if (opening) return WORDS.readingWorkspace;
  if (step === null) return python.uv && python.pin ? WORDS.wait.replace("<v>", python.pin) : WORDS.waitNoUv;
  if (EXAMPLE_STEPS.has(step)) return WORDS.makingExample;
  if (FILE_STEPS.has(step)) return WORDS.copyingFiles;
  return example ? WORDS.makingExample : WORDS.copyingFiles;
}
