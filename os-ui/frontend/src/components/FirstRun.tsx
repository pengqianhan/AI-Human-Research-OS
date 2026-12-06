import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent as ReactKeyboardEvent, ReactNode } from "react";
import { desktop } from "../lib/desktop";
import type { DoctorReport, FolderFacts, NewWorkspaceRun } from "../lib/desktop";
import { blockerLine, canChange, canCreate, createRequest, folderLines, followedRun, formAtOpen, formFromRun, gitLine, outcomeLines, welcomeButtons, willBeWritten } from "../lib/firstRun";
import type { BlockLine, FormFromRun } from "../lib/firstRun";
import { progressLine, WORDS } from "../lib/newWorkspace";
import { PrerequisiteGrid, usePrerequisites } from "./DesktopStatus";

/**
 * The first-run screens of the desktop client (design §6; the mockup
 * os-ui/mockups/step3/workspace.html, as the Human Owner chose on 2026-11-26
 * and 2026-12-02): the Welcome page (S1), and New workspace (S2) as the page
 * after it (S1 with S2, A) and as the File menu's dialog over an open
 * workspace. Which button is offered and which sentence shows is
 * src/lib/firstRun.ts; the words are src/lib/newWorkspace.ts.
 *
 * Nothing here sends a path or opens a workspace: the folder is the one the
 * main process's chooser returned, Create sends `{ example }` alone, and the
 * main process opens what it made, so the window reloads into it.
 */

/** The sentence beside the buttons, with its install link. */
function Why({ line }: { line: BlockLine | null }) {
  if (line === null) return null;
  return (
    <span data-testid="blocker" className="min-w-0 flex-[1_1_220px] text-[13px] text-ink2">
      {line.text}
      {line.help && (
        <a href={line.help} target="_blank" rel="noreferrer" className="ml-1 text-accent underline">
          {WORDS.howToInstall}
        </a>
      )}
    </span>
  );
}

/** A page title the screen focuses when it shows (the mockup's `[data-focus]`). */
function Title({ id, children }: { id?: string; children: ReactNode }) {
  const ref = useRef<HTMLHeadingElement | null>(null);
  useEffect(() => ref.current?.focus(), []);
  return (
    <h1 ref={ref} id={id} tabIndex={-1} className="m-0 font-serif text-[24px] font-medium leading-tight text-ink focus:outline-none">
      {children}
    </h1>
  );
}

/**
 * "Open a workspace…": the app's folder picker, with its trust question for a folder not opened before. Disabled while
 * a New workspace run is going, as the main process refuses it then (its answer, canceled and busy, shows nothing).
 */
function OpenButton({ disabled }: { disabled: boolean }) {
  const [error, setError] = useState<string | null>(null);
  return (
    <span className="inline-flex flex-col gap-1">
      <button
        type="button"
        className="btn"
        disabled={disabled}
        onClick={() => {
          setError(null);
          void desktop?.chooseWorkspace().then((r) => {
            if (!r.ok && !r.canceled) setError(r.error);
          });
        }}
      >
        {WORDS.openButton}
      </button>
      {error && <span className="text-[12px] text-danger">{error}</span>}
    </span>
  );
}

/**
 * S1: the Welcome page's card contents. `problem` is the saved folder's, when it is not usable; `runGoing`, a New
 * workspace run is going (Open a workspace… is disabled then).
 */
export function WelcomeStep({
  problem,
  report,
  checking,
  onRecheck,
  onNew,
  runGoing = false,
}: {
  problem: string | null;
  report: DoctorReport | null;
  checking: boolean;
  onRecheck: () => void;
  onNew: () => void;
  runGoing?: boolean;
}) {
  const buttons = welcomeButtons(report, runGoing);
  return (
    <>
      <Title>{WORDS.s1Title}</Title>
      <p className="prose-serif mt-2">{WORDS.s1Sentence}</p>
      {problem && <p className="mt-2 text-[13px] text-danger">{problem}</p>}
      <div className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-2.5">
        <button type="button" className="btn btn-primary" disabled={buttons.newDisabled} onClick={onNew}>
          {WORDS.newButton}
        </button>
        <OpenButton disabled={buttons.openDisabled} />
        <Why line={blockerLine(report)} />
      </div>
      <div className="mt-6">
        <PrerequisiteGrid report={report} checking={checking} onRecheck={onRecheck} />
      </div>
    </>
  );
}

/**
 * S2's form: the Folder shown and never typed, Choose…, the example's box,
 * what will be written, the Git line, the progress, a failure with Show log,
 * Create and Cancel, then the prerequisite rows. `context`: after Welcome
 * ("page") or the File menu's dialog ("dialog"). `run`: the record of the
 * last run its opener asked for, when the form opened by itself after a load
 * (none when a person opened it); shown from the first draw (formAtOpen).
 */
export function NewWorkspaceForm({
  context,
  report,
  checking,
  onRecheck,
  onCancel,
  onBusyChange,
  run = null,
}: {
  context: "page" | "dialog";
  report: DoctorReport | null;
  checking: boolean;
  onRecheck: () => void;
  onCancel: () => void;
  onBusyChange?: (busy: boolean) => void;
  run?: NewWorkspaceRun | null;
}) {
  // The form's first draw: the handed record, taken once (a later `run` is not read).
  const [start] = useState(() => formAtOpen(run));
  const [folder, setFolder] = useState<FolderFacts | null>(start.shown?.folder ?? null);
  const [example, setExample] = useState(start.shown?.example ?? true);
  const [creating, setCreating] = useState(start.shown?.going ?? false);
  const [step, setStep] = useState<string | null>(start.shown?.step ?? null);
  const [opening, setOpening] = useState(start.shown?.opening ?? false);
  const [python, setPython] = useState<{ uv: boolean; pin: string | null }>(start.shown?.python ?? { uv: false, pin: null });
  const [failure, setFailure] = useState<string[] | null>(start.shown?.failure ?? null);
  const running = useRef(start.shown?.going ?? false);
  /** The run going is one this page follows but did not start: its end comes as the last progress, not as an answer. */
  const following = useRef(start.shown?.going ?? false);
  /** What the form last took from a record, or showed of a run it follows: what its controls come back to. */
  const shown = useRef<FormFromRun | null>(start.shown);

  /**
   * A run going, or not, as this form shows it: its controls, and its dialog's own mark (Escape and Cancel), change in
   * one update, so there is no moment when the progress shows and the dialog would still close.
   */
  function setGoing(going: boolean) {
    setCreating(going);
    onBusyChange?.(going);
  }

  /** The outcome shown is given: the main process's record of the run says so from now on (its answer is not needed). */
  function given() {
    void desktop?.newWorkspaceRun();
  }

  /** The form as `taken` says: a run going is followed, worded from the run's facts; a failure is shown with Show log. */
  function show(taken: FormFromRun) {
    shown.current = taken;
    setFolder(taken.folder);
    setExample(taken.example);
    setPython(taken.python);
    setStep(taken.step);
    setOpening(taken.opening);
    following.current = taken.going;
    running.current = taken.going;
    setFailure(taken.failure);
    setGoing(taken.going);
  }

  /** The record, asked by a form that shows a run going it follows: the run as it says, or the controls back (followedRun). */
  function askAgain() {
    const settle = (answer: NewWorkspaceRun | null) => {
      if (!following.current || shown.current === null) return; // its end came first, as progress
      show(followedRun(shown.current, answer));
    };
    if (desktop === null) return settle(null);
    void desktop.newWorkspaceRun().then(settle, () => settle(null));
  }

  // The run's progress, as the main process sends it; only while this form's own run, or the one it follows, is going.
  useEffect(
    () =>
      desktop?.onCreateProgress((progress) => {
        if (!running.current) return;
        if (progress.kind === "started") setPython({ uv: progress.uv, pin: progress.pin });
        else if (progress.kind === "step") setStep(progress.step);
        else if (progress.kind === "opening") setOpening(true);
        else if (progress.kind === "ended" && following.current) {
          // The followed run ended without opening a workspace: its failure, as the page that started it would show it.
          following.current = false;
          running.current = false;
          const lines = outcomeLines(progress.outcome);
          setFailure(lines);
          setGoing(false);
          if (lines !== null) given();
        }
      }),
    // The listener is added once; setGoing reads the dialog's mark from the first render's props, which do not change.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [],
  );

  // When the form opens (after the listener above, so that no progress comes between): opened by a person, the last
  // run's record, a run going followed and a failure shown until the next Create; opened by itself for a run going,
  // the record once more (an end that came before the form listened is only there); for a failure handed down, nothing.
  useEffect(() => {
    if (desktop === null || !start.ask) return;
    if (start.shown !== null) return askAgain();
    let live = true;
    void desktop.newWorkspaceRun().then(
      (record) => {
        const taken = formFromRun(record);
        if (live && !running.current && taken !== null) show(taken);
      },
      () => {}, // no answer: the form stays as a person opened it, its controls on
    );
    return () => {
      live = false;
    };
    // The record is asked for once, when the form opens.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const form = { folder, report, creating };
  const lines = folderLines(folder);
  const git = gitLine(example, report);

  /** A run this page did not start is going (a Create or Choose… answered busy): show it as going, then as its record says. */
  function followRun() {
    shown.current = { folder, example, python, step, opening, going: true, failure: null };
    following.current = true;
    running.current = true;
    setFailure(null);
    setGoing(true);
    askAgain();
  }

  async function choose() {
    if (!canChange(form) || desktop === null) return;
    const choice = await desktop.chooseNewWorkspaceFolder();
    if (choice.canceled) {
      if (choice.busy) followRun();
      return; // cancelled: the folder stays as it was
    }
    setFolder(choice.folder);
    setFailure(null);
  }

  async function create() {
    if (!canCreate(form) || desktop === null) return;
    running.current = true;
    following.current = false;
    setFailure(null);
    setStep(null);
    setOpening(false);
    setPython({ uv: false, pin: null });
    setGoing(true);
    try {
      const outcome = await desktop.createWorkspace(createRequest(example));
      // Success: the main process has opened the new workspace and the window is reloading into it; the answer
      // may never arrive, and nothing more is shown here.
      if (outcome.ok) return;
      // Another run is going (one this page did not start): this page follows that one.
      if (outcome.reason === "busy") return followRun();
      running.current = false;
      const lines = outcomeLines(outcome);
      setFailure(lines);
      setGoing(false);
      if (lines !== null) given();
    } catch {
      // No answer to read (the call itself failed): the run may have begun, or made the workspace, so the page says
      // to look first, never that nothing was written.
      running.current = false;
      setFailure([WORDS.endedEarly]);
      setGoing(false);
      given();
    }
  }

  const titleId = context === "dialog" ? "new-workspace-title" : undefined;
  return (
    <>
      <Title id={titleId}>{WORDS.newHeading}</Title>
      <div className="mt-4">
        <span id={`folder-label-${context}`} className="label mb-1.5 block">
          {WORDS.folderLabel}
        </span>
        <div className="flex flex-wrap items-center gap-2.5">
          <div
            data-testid="new-workspace-folder"
            role="textbox"
            aria-readonly="true"
            aria-labelledby={`folder-label-${context}`}
            title={folder?.path ?? WORDS.noFolderYet}
            className={
              "min-w-0 flex-[1_1_260px] truncate rounded-[9px] bg-paper px-3 py-[9px] text-[13px] shadow-[inset_0_0_0_1px_var(--line2)] " +
              (folder ? "font-mono-heading text-ink" : "text-muted")
            }
          >
            {folder?.path ?? WORDS.noFolderYet}
          </div>
          <button type="button" className="btn" disabled={!canChange(form)} onClick={() => void choose()}>
            {WORDS.choose}
          </button>
        </div>
        {lines.map((line) => (
          <p
            key={line.text}
            data-tone={line.tone}
            role={line.tone === "danger" ? "alert" : "status"}
            className={"mt-1.5 text-[13px] " + (line.tone === "danger" ? "text-danger" : "text-warn")}
          >
            {line.text}
          </p>
        ))}
      </div>
      <label className="mt-4 flex cursor-pointer items-start gap-2.5 text-[14px] leading-[1.45] text-ink">
        <input
          type="checkbox"
          checked={example}
          disabled={!canChange(form)}
          onChange={(e) => setExample(e.target.checked)}
          className="mt-[3px] h-[15px] w-[15px] flex-none accent-[var(--accent)]"
        />
        <span>{WORDS.example}</span>
      </label>
      <div className="mt-3.5">
        <div className="label">{WORDS.listLabel}</div>
        <p className="mt-[3px] font-serif text-[14.5px] leading-normal text-ink2">{willBeWritten(example)}</p>
      </div>
      <p className={"mt-2.5 text-[13px] " + (git.warn ? "text-warn" : "text-ink2")}>{git.text}</p>
      {creating && (
        <p role="status" data-testid="new-workspace-progress" className="mt-3.5 flex items-center gap-2 text-[13px] text-ink2">
          <span aria-hidden="true" className="h-[13px] w-[13px] flex-none animate-spin rounded-full border-2 border-accent-soft border-t-accent" />
          {progressLine(step, example, opening, python)}
        </p>
      )}
      {failure && (
        <div role="alert" data-testid="new-workspace-failure" className="mt-3.5 flex flex-wrap items-center gap-x-2.5 gap-y-2 text-[13px] text-danger">
          <span>
            {failure.map((text, i) => (
              <span key={text}>
                {i > 0 && <br />}
                {text}
              </span>
            ))}
          </span>
          <button type="button" className="btn btn-sm" onClick={() => void desktop?.showLog()}>
            {WORDS.showLog}
          </button>
        </div>
      )}
      <div className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-2.5">
        <button type="button" className="btn btn-primary" disabled={!canCreate(form)} onClick={() => void create()}>
          {WORDS.create}
        </button>
        <button type="button" className="btn" disabled={!canChange(form)} onClick={onCancel}>
          {WORDS.cancel}
        </button>
        <Why line={blockerLine(report)} />
      </div>
      <div className="mt-6">
        <PrerequisiteGrid report={report} checking={checking} onRecheck={onRecheck} />
      </div>
    </>
  );
}

/**
 * S2 from File → New Workspace…, over the open workspace: a modal dialog with
 * the open workspace's full rows. Escape and Cancel close it, but not while a
 * run is going; Tab stays inside it. `run`: the record its opener holds when
 * it opened by itself after a load; a run going there makes it not closable
 * from its first draw.
 */
export function NewWorkspaceDialog({ onClose, run = null }: { onClose: () => void; run?: NewWorkspaceRun | null }) {
  const [report, checking, recheck] = usePrerequisites();
  const [busy, setBusy] = useState(() => formAtOpen(run).shown?.going ?? false);
  const box = useRef<HTMLDivElement | null>(null);
  const returnTo = useRef<Element | null>(null);

  useEffect(() => {
    returnTo.current = document.activeElement;
    return () => {
      const back = returnTo.current;
      if (back instanceof HTMLElement && document.contains(back)) back.focus();
    };
  }, []);

  function onKeyDown(e: ReactKeyboardEvent) {
    if (e.key === "Escape") {
      if (!busy) {
        e.stopPropagation();
        onClose();
      }
      return;
    }
    if (e.key !== "Tab" || box.current === null) return;
    const reachable = Array.from(
      box.current.querySelectorAll<HTMLElement>("button:not([disabled]), input:not([disabled]), a[href], summary, [tabindex='0']"),
    ).filter((el) => el.offsetParent !== null && (el.tagName === "SUMMARY" || el.closest("details:not([open])") === null));
    if (reachable.length === 0) return;
    const first = reachable[0]!;
    const last = reachable[reachable.length - 1]!;
    const inside = box.current.contains(document.activeElement);
    if (e.shiftKey && (document.activeElement === first || !inside)) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && (document.activeElement === last || !inside)) {
      e.preventDefault();
      first.focus();
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex overflow-auto bg-[rgba(40,30,10,0.30)] p-5" onKeyDown={onKeyDown}>
      <div
        ref={box}
        role="dialog"
        aria-modal="true"
        aria-labelledby="new-workspace-title"
        data-testid="new-workspace-dialog"
        className="card m-auto w-full max-w-[660px] px-[30px] pb-7 pt-[26px]"
      >
        <NewWorkspaceForm context="dialog" report={report} checking={checking} onRecheck={recheck} onCancel={onClose} onBusyChange={setBusy} run={run} />
      </div>
    </div>
  );
}
