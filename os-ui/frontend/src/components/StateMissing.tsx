import { useEffect, useState } from "react";
import { DESKTOP } from "../lib/mode";
import { desktop } from "../lib/desktop";
import type { NewWorkspaceRun } from "../lib/desktop";
import { ChooseFolderButton, PrerequisiteGrid, SnapshotLine, useDesktopInfo, usePrerequisites } from "./DesktopStatus";
import { NewWorkspaceForm, WelcomeStep } from "./FirstRun";
import { opensByItself } from "../lib/firstRun";

/**
 * Full-page empty state shown when /state.json is missing (404) or the
 * fetch fails outright. The frontend never fabricates portfolio/store/etc.
 * data — if there's nothing to read, it says so and tells the human exactly
 * which command regenerates the file.
 */
export function StateMissing() {
  if (DESKTOP) return <DesktopWelcome />;
  return (
    <div className="flex min-h-screen items-center justify-center px-6">
      <div className="card max-w-[560px] p-8 text-center">
        <p className="eyebrow justify-center !text-signal">
          state.json not found
        </p>
        <p className="prose-serif mt-3">
          Run the generator first, then refresh this page.
        </p>
        <pre className="cmd-block mt-4 overflow-x-auto px-4 py-3 text-left text-[12.5px]">
          cd os-ui/generator &amp;&amp; uv run python generate.py
        </pre>
        <p className="mt-4 text-[12.5px] text-muted">
          This page retries every 5 seconds; once generation succeeds, it updates automatically.
        </p>
      </div>
    </div>
  );
}

/**
 * The desktop client before a snapshot exists. With no folder open: the
 * Welcome page (design §6 S1), and New workspace (S2) as the page after it,
 * which File → New Workspace… also opens. With a folder whose snapshot is not
 * ready yet: the folder, the last generator run, and the prerequisites, with
 * the two actions that fix them.
 */
function DesktopWelcome() {
  const [info] = useDesktopInfo();
  const [report, checking, recheck] = usePrerequisites();
  const [step, setStep] = useState<"welcome" | "new">("welcome");
  /** The run's record New workspace is handed when it shows by itself after a load; null when a person opens it. */
  const [handedRun, setHandedRun] = useState<NewWorkspaceRun | null>(null);
  const [runGoing, setRunGoing] = useState(false);
  const noFolder = info !== null && info.workspace === null;
  /** New workspace as a person opens it (Welcome's button, File → New Workspace…): the form asks for itself. */
  const openNew = () => {
    setHandedRun(null);
    setStep("new");
  };

  useEffect(
    () =>
      desktop?.onCommand((command) => {
        if (command === "new-workspace") openNew();
      }),
    [],
  );
  // After a load, New workspace shows by itself when a run is going, or ended in a failure no page has been given,
  // handed this answer, which it shows from its first draw (the one ask that gives a failure is the one drawn); and
  // Welcome's Open a workspace… is disabled while a run is going. Every answer is acted on.
  useEffect(() => {
    if (desktop === null) return;
    void desktop.newWorkspaceRun().then((run) => {
      setRunGoing(run.state === "going");
      if (!opensByItself(run)) return;
      setHandedRun(run);
      setStep("new");
    });
    return desktop.onCreateProgress((progress) => setRunGoing(progress.kind !== "ended"));
  }, []);

  if (step === "new" || noFolder) {
    return (
      <div className="flex min-h-screen items-center justify-center px-6 py-10">
        <section aria-label="Welcome" data-testid="desktop-welcome" className="card w-full max-w-[680px] px-8 pb-8 pt-[30px]">
          {step === "new" ? (
            <NewWorkspaceForm
              context="page"
              report={report}
              checking={checking}
              onRecheck={recheck}
              onCancel={() => {
                setHandedRun(null);
                setStep("welcome");
              }}
              run={handedRun}
            />
          ) : (
            <WelcomeStep problem={info?.workspaceProblem ?? null} report={report} checking={checking} onRecheck={recheck} onNew={openNew} runGoing={runGoing} />
          )}
        </section>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen items-center justify-center px-6 py-10">
      <div data-testid="desktop-welcome" className="card w-full max-w-[680px] p-8">
        <p className="font-serif text-[24px] font-medium leading-tight text-ink">Preparing the snapshot</p>
        <p className="prose-serif mt-2">The app appears once the generator has read this folder.</p>
        {info?.workspaceProblem && <p className="mt-2 text-[13px] text-danger">{info.workspaceProblem}</p>}

        <div className="mt-4 flex flex-wrap items-center gap-3">
          {info?.workspace && (
            <code className="font-mono-heading min-w-0 flex-1 truncate text-[12px] text-ink" title={info.workspace}>
              {info.workspace}
            </code>
          )}
          {info?.workspace && <SnapshotLine snapshot={info.snapshot} />}
          {info?.workspace && (
            <button
              type="button"
              onClick={() => void desktop?.regenerate()}
              className="btn"
            >
              Regenerate
            </button>
          )}
          <ChooseFolderButton label="Change folder…" />
        </div>

        <div className="mt-6">
          <PrerequisiteGrid report={report} checking={checking} onRecheck={recheck} />
        </div>
      </div>
    </div>
  );
}
