/**
 * The rules of the Welcome page (S1) and New workspace (S2, as a page and as
 * the File menu's dialog), as the mockup os-ui/mockups/step3/workspace.html
 * draws them: what disables each button, and which sentence shows. The words
 * are newWorkspace.ts's; the screens are src/components/FirstRun.tsx. Pure, so
 * `node --test` runs it in the required job.
 *
 * The screens send no path and open nothing themselves: the folder is the one
 * the main process's chooser returned, Create carries `{ example }` alone, and
 * only the main process opens what it made (the window then reloads into it).
 */
import type { CreateFailure, CreateOutcome, CreateRequest, DoctorReport, FolderFacts, NewWorkspaceRun } from "./desktop";
import { failureLines, ruleLines, SILENT, WORDS } from "./newWorkspace.ts";

/** A sentence with its install link (a row's own `help`), or none. */
export interface BlockLine {
  text: string;
  help: string | null;
}

/** A sentence about the chosen folder: `danger` when Create would refuse it, `warn` when it only says something. */
export interface FolderLine {
  text: string;
  tone: "danger" | "warn";
}

const rowHelp = (report: DoctorReport, id: DoctorReport["checks"][number]["id"]): string | null =>
  report.checks.find((c) => c.id === id)?.help ?? null;

/**
 * What keeps New workspace from being offered, as S1 and S2 say it beside the
 * buttons (the mockup's `blockHtml`): the doctor's blocker, its sentence, and
 * the link to what installs it. None before the check has answered, or when
 * nothing blocks.
 */
export function blockerLine(report: DoctorReport | null): BlockLine | null {
  const blocker = report?.newWorkspace.blocker ?? null;
  if (report === null || blocker === null) return null;
  switch (blocker) {
    case "no-python":
      return { text: WORDS.noPython, help: rowHelp(report, "python") };
    case "no-git":
      return { text: WORDS.noGit, help: rowHelp(report, "git") };
    case "git-unreadable":
      // The Git row's own detail, as the row words it (an error there): no sentence of its own.
      return { text: report.checks.find((c) => c.id === "git")?.detail ?? "", help: rowHelp(report, "git") };
    case "git-too-old":
      return { text: WORDS.oldGit.replace("<v>", report.newWorkspace.gitVersion ?? "?"), help: rowHelp(report, "git") };
    case "old-python":
      return { text: WORDS.oldPy, help: rowHelp(report, "uv") };
    case "no-template":
      return { text: WORDS.noTemplate, help: null };
  }
}

/**
 * S1's two buttons. New workspace… needs the check's answer and no blocker;
 * Open a workspace… is disabled only when the Python row is `missing` (a
 * workspace opens on Python 3.11, so an old Python, an old Git, or a missing
 * template leaves it enabled), or while a New workspace run is going
 * (`runGoing`), when the main process refuses it.
 */
export function welcomeButtons(report: DoctorReport | null, runGoing = false): { newDisabled: boolean; openDisabled: boolean } {
  return {
    newDisabled: report === null || report.newWorkspace.blocker !== null,
    openDisabled: runGoing || (report !== null && report.checks.some((c) => c.id === "python" && c.state === "missing")),
  };
}

/** What S2's form knows when it decides. */
export interface FormState {
  /** The chooser's facts for the chosen folder, or null before one is chosen. */
  folder: FolderFacts | null;
  /** The check's report, or null before it answers. */
  report: DoctorReport | null;
  /** A run is going (from Create until its outcome, or the window's reload). */
  creating: boolean;
}

/**
 * Create: a folder chosen, the check answered with nothing blocking New
 * workspace, nothing the look at the folder refuses, and no run going. F's
 * warning (`facts.rule`, C) is never part of it.
 */
export function canCreate(form: FormState): boolean {
  return (
    form.folder !== null &&
    form.report !== null &&
    form.report.newWorkspace.blocker === null &&
    form.folder.refusal === null &&
    !form.creating
  );
}

/** Choose…, the example's box, and Cancel: not while a run is going. */
export function canChange(form: FormState): boolean {
  return !form.creating;
}

const unstarted = (reason: string): CreateFailure => ({
  ok: false,
  reason,
  step: null,
  started: false,
  fields: {},
  left: null,
  buildFolderMayRemain: false,
  gitVersion: null,
  platform: "",
  made: null,
  problem: null,
});

/**
 * The chosen folder's sentences, as soon as it is chosen (the mockup's
 * `folderMsgHtml`): what Create would refuse there, in the refusal's own words;
 * the Git repository it lies in; and F's warning. Only the first is `danger`.
 */
export function folderLines(facts: FolderFacts | null): FolderLine[] {
  if (facts === null) return [];
  const lines: FolderLine[] = [];
  if (facts.refusal !== null) for (const text of failureLines(unstarted(facts.refusal))) lines.push({ text, tone: "danger" });
  if (facts.enclosingRepository !== null) lines.push({ text: WORDS.nested.replace("<path>", facts.enclosingRepository), tone: "warn" });
  for (const text of ruleLines(facts.rule)) lines.push({ text, tone: "warn" });
  return lines;
}

/** "Will be written", by the example's box. */
export function willBeWritten(example: boolean): string {
  return example ? WORDS.list : WORDS.listNoExample;
}

/** The line under it: the Git line by the example's box, or, when the Git name and email are not set, that sentence instead. */
export function gitLine(example: boolean, report: DoctorReport | null): { text: string; warn: boolean } {
  if (report?.checks.some((c) => c.id === "ident" && c.state === "notset")) return { text: WORDS.noIdent, warn: true };
  return { text: example ? WORDS.gitLine : WORDS.gitLineNoExample, warn: false };
}

/** Create's one argument: the box's value, and nothing else. */
export function createRequest(example: boolean): CreateRequest {
  return { example };
}

/**
 * What the form shows when Create's answer arrives. Success shows nothing new:
 * the window is reloading into the new workspace, and the answer may never
 * arrive. A failure shows its sentences and Show log, unless it is one no page
 * shows (`SILENT`).
 */
export function outcomeLines(outcome: CreateOutcome): string[] | null {
  if (outcome.ok) return null;
  if (SILENT.has(outcome.reason)) return null;
  return failureLines(outcome);
}

/**
 * Whether a page that has just loaded shows New workspace by itself (S2 on the first-run page, the dialog over an open
 * workspace), so that a person need not click to find out: a run is going, or one ended in a failure, with sentences,
 * that no page has been given yet. A made workspace that opened shows nothing.
 */
export function opensByItself(run: NewWorkspaceRun | null): boolean {
  if (run === null || run.state === "none") return false;
  if (run.state === "going") return true;
  return !run.given && outcomeLines(run.outcome) !== null;
}

/** What the form shows of a run it did not start, every part from the run's own record. */
export interface FormFromRun {
  /** The folder Create uses now, as the chooser's facts. */
  folder: FolderFacts | null;
  example: boolean;
  python: { uv: boolean; pin: string | null };
  step: string | null;
  opening: boolean;
  /** Going: the form shows its progress and follows it; else `failure` holds the outcome's sentences. */
  going: boolean;
  failure: string[] | null;
}

/**
 * The form's state from the main process's record of the last run, when the form opens (or a Create or Choose… answers
 * busy): going, worded from the run's facts and never from the form's defaults; or ended in a failure, shown with Show
 * log as the page that started it showed it. Null when there is nothing to show (no run, or a made workspace that
 * opened), and the form keeps its own state.
 */
export function formFromRun(run: NewWorkspaceRun | null): FormFromRun | null {
  if (run === null || run.state === "none") return null;
  const base = {
    folder: run.folder,
    example: run.facts.example,
    python: run.facts.python ?? { uv: false, pin: null },
    step: run.facts.step,
    opening: run.facts.opening,
  };
  if (run.state === "going") return { ...base, going: true, failure: null };
  const failure = outcomeLines(run.outcome);
  return failure === null ? null : { ...base, going: false, failure };
}

/**
 * A New workspace form at its first draw. Opened by itself after a load, it is handed the record its opener asked for
 * (one `opensByItself` accepted) and shows it from that first draw, so there is no moment before it when the form or its
 * dialog can be closed with nothing shown:
 * - a run going: its progress, its controls off, its dialog not closable; and it asks once more, now that it hears the
 *   run's progress, since an end that came before it listened is only in the record. The opener's answer was `going`,
 *   which gives nothing, so a failure in this answer is given by it and drawn from it.
 * - a failure: its sentences with Show log, and no second ask: the opener's ask gave it, and this draw shows it.
 * Opened by a person (nothing handed), it shows nothing from the record yet and asks, as it always has.
 */
export function formAtOpen(handed: NewWorkspaceRun | null): { shown: FormFromRun | null; ask: boolean } {
  const shown = formFromRun(handed);
  return { shown, ask: shown === null || shown.going };
}

/**
 * A form that shows a run going it did not start, when the record answers its ask (null: the ask failed): the run as
 * the record says, still going or ended in its failure. With no answer, none, or a made workspace, nothing is going:
 * the controls come back, the rest as `shown`; a form is never left with its controls off and nothing going.
 */
export function followedRun(shown: FormFromRun, answer: NewWorkspaceRun | null): FormFromRun {
  return formFromRun(answer) ?? { ...shown, going: false, failure: null };
}

/** Home's line when the workspace has no project and nothing unregistered (S6). */
export function noProjectsLine(): string {
  return WORDS.s6;
}
