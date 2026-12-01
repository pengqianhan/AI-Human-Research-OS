import { useCallback, useEffect, useRef, useState } from "react";
import { desktop } from "../lib/desktop";
import type { CheckState, DesktopInfo, DoctorCheck, DoctorReport, SnapshotEvent } from "../lib/desktop";
import { STATE_WORD, WORDS } from "../lib/prerequisites";
import { Chip } from "./Chip";
import type { ChipTone } from "./Chip";
import { Disclosure } from "./Disclosure";

const TONE: Record<CheckState, ChipTone> = { ok: "ok", warn: "warn", missing: "signal", error: "signal", later: "mute", notset: "warn", needsgit: "mute" };

/** The desktop client's facts, refreshed on each snapshot event. Null outside the client. */
export function useDesktopInfo(): [DesktopInfo | null, () => void] {
  const [info, setInfo] = useState<DesktopInfo | null>(null);
  const refresh = useCallback(() => {
    void desktop?.info().then(setInfo);
  }, []);
  useEffect(() => {
    refresh();
    return desktop?.onSnapshot(() => refresh());
  }, [refresh]);
  return [info, refresh];
}

/** The prerequisites check, run once on mount and again on request. */
export function usePrerequisites(): [DoctorReport | null, boolean, () => void] {
  const [report, setReport] = useState<DoctorReport | null>(null);
  const [checking, setChecking] = useState(false);
  const run = useCallback(() => {
    if (desktop === null) return;
    setChecking(true);
    void desktop
      .doctor()
      .then(setReport)
      .finally(() => setChecking(false));
  }, []);
  useEffect(run, [run]);
  return [report, checking, run];
}

export function ChooseFolderButton({ label = "Choose folder…" }: { label?: string }) {
  const [error, setError] = useState<string | null>(null);
  return (
    <span className="inline-flex flex-col gap-1">
      <button
        type="button"
        onClick={() => {
          setError(null);
          void desktop?.chooseWorkspace().then((r) => {
            if (!r.ok && !r.canceled) setError(r.error);
          });
        }}
        className="btn btn-primary"
      >
        {label}
      </button>
      {error && <span className="text-[12px] text-danger">{error}</span>}
    </span>
  );
}

/** One tile per prerequisite: a coloured chip and a version; the detail and install link on click. */
export function PrerequisiteGrid({ report, checking, onRecheck }: { report: DoctorReport | null; checking: boolean; onRecheck: () => void }) {
  return (
    <section>
      <div className="mb-2 flex items-center gap-2">
        <h3 className="label">Prerequisites</h3>
        {report && (
          <Chip tone={report.ready ? "ok" : "warn"} dot>
            {report.ready ? "ready" : "not ready"}
          </Chip>
        )}
        <button
          type="button"
          onClick={onRecheck}
          disabled={checking}
          className="btn btn-sm ml-auto"
        >
          {checking ? "checking…" : WORDS.checkAgain}
        </button>
      </div>
      {report === null ? (
        <p className="text-[13px] text-muted">{checking ? "checking…" : "not checked"}</p>
      ) : (
        <ul className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          {report.checks.map((c) => (
            <li key={c.id} data-check={c.id} data-state={c.state} className="card-flat px-3.5 py-2.5">
              <Disclosure
                summary={
                  <span className="flex min-w-0 flex-1 flex-wrap items-center gap-x-2 gap-y-1">
                    <span className="truncate text-[13.5px] font-medium text-ink">{c.label}</span>
                    {!c.required && <span className="text-[11px] text-muted">optional</span>}
                    {c.state === "later" ? (
                      // The neutral sentence sits in a grey chip under the name, as the mockup draws it.
                      <span className="basis-full">
                        <Chip tone={TONE.later} dot>
                          {STATE_WORD.later}
                        </Chip>
                      </span>
                    ) : (
                      <span className="ml-auto flex items-center gap-2">
                        {c.version && <span className="font-mono-heading text-[11px] text-ink2">{c.version}</span>}
                        <Chip tone={TONE[c.state]} dot>
                          {STATE_WORD[c.state]}
                        </Chip>
                      </span>
                    )}
                  </span>
                }
              >
                <CheckDetail check={c} />
                {c.help && c.state !== "ok" && (
                  <a href={c.help} target="_blank" rel="noreferrer" className="mt-1 inline-block text-[12.5px] text-accent underline">
                    How to install
                  </a>
                )}
              </Disclosure>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** A tile's detail: Git's row text and path, the name and email or the two lines that set them, or the probe's own line. */
function CheckDetail({ check }: { check: DoctorCheck }) {
  if (check.id === "ident" && check.state === "notset") return <IdentityLines />;
  const sans = check.id === "git" || check.id === "ident";
  return (
    <>
      {check.detail !== "" && (
        <p className={"break-words text-ink2 " + (sans ? "whitespace-pre-line text-[12.5px]" : "font-mono-heading text-[11.5px]")}>{check.detail}</p>
      )}
      {check.path && <p className="break-words font-mono-heading text-[11.5px] text-ink2">{check.path}</p>}
    </>
  );
}

/** The two lines that set a Git name and email, and the button that copies them. The app never runs them. */
function IdentityLines() {
  const [said, setSaid] = useState("");
  const timer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(timer.current), []);
  async function copy() {
    try {
      // The app's one copy path, as its other copy buttons use it; the client allows it (clipboard-sanitized-write).
      await navigator.clipboard.writeText(WORDS.identCommands.join("\n"));
      setSaid(WORDS.copied);
    } catch {
      setSaid("Copying is not available here."); // today's words for it (AgentChat.tsx)
    }
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setSaid(""), 1600);
  }
  return (
    <>
      <pre className="cmd-block mt-1 overflow-x-auto whitespace-pre-wrap px-3 py-2 text-[11.5px]">{WORDS.identCommands.join("\n")}</pre>
      <button type="button" onClick={() => void copy()} className="btn btn-sm mt-1.5">
        {WORDS.identCopy}
      </button>
      <span role="status" className="sr-only">
        {said}
      </span>
    </>
  );
}

export function SnapshotLine({ snapshot }: { snapshot: SnapshotEvent | null }) {
  if (snapshot === null) return <Chip tone="mute">no run yet</Chip>;
  if (snapshot.state === "running") return <Chip tone="signal" dot>regenerating</Chip>;
  if (snapshot.state === "ok") {
    const seconds = snapshot.durationMs === null ? "" : ` · ${(snapshot.durationMs / 1000).toFixed(1)} s`;
    return (
      <Chip tone="ok" dot title={snapshot.at}>
        {new Date(snapshot.at).toLocaleTimeString()}
        {seconds}
      </Chip>
    );
  }
  return (
    <Disclosure summary={<Chip tone="signal" dot>failed</Chip>}>
      <pre className="cmd-block max-h-48 overflow-auto whitespace-pre-wrap px-3 py-2 text-[11px]">
        {snapshot.error}
      </pre>
    </Disclosure>
  );
}
