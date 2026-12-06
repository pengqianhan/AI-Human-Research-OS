/**
 * The desktop client's bridge (os-ui/client/src/preload). The client's preload
 * script puts it on `window.osDesktop`; in a browser it is absent, so every
 * caller must treat `desktop` as possibly null.
 */

/**
 * A prerequisite's state. Step 3 adds three (design §6 S1, S4): `later`, an
 * agent before a workspace is open (checked once one is); `notset`, a Git name
 * or email missing; `needsgit`, the name and email unread for want of Git.
 */
export type CheckState = "ok" | "warn" | "missing" | "error" | "later" | "notset" | "needsgit";

export interface DoctorCheck {
  id: "workspace" | "uv" | "python" | "git" | "claude" | "codex" | "ident";
  label: string;
  state: CheckState;
  required: boolean;
  version: string | null;
  detail: string;
  help: string | null;
  /** A program's path, shown under the detail (Git's). */
  path?: string | null;
}

/**
 * Why New workspace cannot be offered, first in the mockup's order, or null when it can. `git-unreadable`: a Git
 * whose version cannot be read, as its Settings row shows it (an error).
 */
export type NewWorkspaceBlocker = "no-python" | "no-git" | "git-unreadable" | "git-too-old" | "old-python" | "no-template";

export interface DoctorReport {
  at: string;
  /**
   * Ready to work: with a workspace open, the folder, Python, Git, and at
   * least one logged-in agent; before one is open, uv or Python, and Git
   * (design §6 S4, S1).
   */
  ready: boolean;
  checks: DoctorCheck[];
  /**
   * Ready to make a new workspace (step 3): uv or Python 3.12; a Git, found by the app's own rule, that says its
   * version and is not below 2.45; and the app's template.
   */
  newWorkspace: { ready: boolean; blocker: NewWorkspaceBlocker | null; gitVersion: string | null };
}

export interface SnapshotEvent {
  state: "running" | "ok" | "error";
  at: string;
  error: string | null;
  durationMs: number | null;
}

export interface DesktopInfo {
  appVersion: string;
  versions: { electron: string; chrome: string; node: string };
  platform: string;
  arch: string;
  /** The open Research OS folder, or null when none is chosen yet. */
  workspace: string | null;
  /** Why the saved or requested folder is not usable, if it is not. */
  workspaceProblem: string | null;
  python: string;
  /** Where the environment for child processes came from: the login shell, or inherited. */
  envSource: string;
  snapshot: SnapshotEvent | null;
}

/** The folder chooser's answer. While a New workspace run is going it does not open: canceled, `busy`. */
export type WorkspaceChoice =
  | { ok: true; workspace: string }
  | { ok: false; canceled: true; busy?: boolean }
  | { ok: false; canceled: false; error: string };

/** A menu item's command to the renderer: Help → System and Prerequisites, and File → New Workspace…. */
export type DesktopCommand = "open-system" | "new-workspace";

/**
 * New workspace (os-build/step3-split-and-git.md §6 S2): what the main process
 * found at the folder its own chooser returned. Facts only: the command
 * (os-ui/workspace-template/new_workspace.py) decides, and this look is advice.
 */
export interface FolderFacts {
  /** The path the chooser returned. The renderer shows it and never sends it back. */
  path: string;
  /** What is at the path now: nothing yet, a folder, a file, a link, or anything else. */
  kind: "missing" | "folder" | "file" | "link" | "other";
  /** For a folder: whether it holds nothing, hidden files counted. Null for any other kind, or when it cannot be listed. */
  empty: boolean | null;
  /** The folder that would hold it does not exist, or is not a folder. */
  parentMissing: boolean;
  /** The nearest folder at or above the one that would hold it with a `.git` entry (looked at; no Git runs), else null. */
  enclosingRepository: string | null;
  /**
   * The rule's answer about this place, for a folder another program can
   * write (the design's F; the Human Owner chose C on 2026-12-02: a warning,
   * never a refusal), or null when it sees nothing.
   */
  rule: FolderRule | null;
  /**
   * What Create would refuse here before starting anything, or null: the command's own code (`no-parent`,
   * `not-a-folder`, `not-empty`), or the app's `bad-place` for a place those words would misname (the volume's
   * root, a folder that would hold it but cannot be looked at, a link at the chosen name).
   */
  refusal: string | null;
}

/** The rule's answer about the chosen place. */
export interface FolderRule {
  /**
   * The kind of place: `inside-workspace` (a folder above holds the three
   * workspace markers) or `temporary-folder` (it lies in the system's
   * temporary folder, TMPDIR, /tmp, or /var/tmp).
   */
  code: string;
  /** The workspace, or the temporary folder, by real path. */
  path: string | null;
  /** Whether Create is refused. Always false: C warns only. */
  blocks: boolean;
}

/** The chooser's answer. While a run is going the chooser does not open: `busy`, and the chosen folder stays. */
export type FolderChoice = { canceled: true; busy?: boolean } | { canceled: false; folder: FolderFacts };

/** What Create carries from the renderer: whether to add the example. The folder is the one the main process's chooser returned. */
export interface CreateRequest {
  example: boolean;
}

/** What happens while a workspace is made, in order. */
export type CreateProgress =
  /**
   * The checks passed: the Python is being found (with uv, and fetched when uv has none of the pin), then the
   * command starts; it has said nothing yet. `uv`: uv finds the Python; `pin`: then, the template's pinned version.
   */
  | { kind: "started"; uv: boolean; pin: string | null }
  /** The command's step, one of its README's step names. */
  | { kind: "step"; step: string }
  /** A note of the command's, such as `inside-git-repository`. */
  | { kind: "note"; code: string; path: string | null }
  /** The workspace is made; the app is opening it. */
  | { kind: "opening" }
  /**
   * The run ended without opening a workspace, with its outcome: sent last, for a page that follows a run it did not
   * start (it asked for the run's record after a reload, and the run was going). A run that opens its workspace sends
   * none; a Create refused as `busy` or `no-folder` started no run and sends none.
   */
  | { kind: "ended"; outcome: CreateFailure };

/** What a run is made from, as a page words its progress: the main process's own facts, not a form's. */
export interface RunFacts {
  /** Whether the example is added. */
  example: boolean;
  /** How the Python is found, once the checks passed (as `started` carries it): uv with the pin, or a system Python. Null before. */
  python: { uv: boolean; pin: string | null } | null;
  /** The command's last step, or null before its first. */
  step: string | null;
  /** The workspace is made and being opened. */
  opening: boolean;
}

/**
 * New workspace's last run, as the main process keeps it until the next Create starts: none; going, with its facts; or
 * ended, with its outcome. `folder`: the chooser's facts for the run's folder, the one Create used. A failure is
 * answered only while that folder is still the one chosen: once another is chosen (as the form's Choose… clears the
 * failure it showed), the answer is none. `given`: whether a page had been given this outcome before this answer; an
 * answer with a failure gives it.
 */
export type NewWorkspaceRun =
  | { state: "none" }
  | { state: "going"; facts: RunFacts; folder: FolderFacts }
  | { state: "ended"; facts: RunFacts; folder: FolderFacts; outcome: CreateOutcome; given: boolean };

export interface CreateSuccess {
  ok: true;
  /**
   * The workspace the app opened: the chosen folder by the app's own string, the real path of its parent taken when
   * it was chosen joined with its name (the command's `done` target must be that folder; its string is not used).
   */
  workspace: string;
  /** The example, when it was added. */
  example: { name: string; commit: string } | null;
}

export interface CreateFailure {
  ok: false;
  /**
   * A reason code of new_workspace.py (its README, "Result contract"), or one
   * of the app's own: `busy`, `no-folder`, `no-template`, `no-python`,
   * `git-unreadable` (`problem` holds the Git row's detail), `bad-place`,
   * `did-not-start`, `fetch-failed` (`fields.pin` holds the pin), `stopped`,
   * `output-too-long`, `unconfirmed`, `unexpected-target`, `not-opened`,
   * `made-while-quitting` (os-ui/client/src/main/newWorkspace.ts).
   */
  reason: string;
  /** The command's last step before it ended, or null when it gave none. */
  step: string | null;
  /** Whether the program was started at all. */
  started: boolean;
  /** The failed event's other fields, as text (`os_reason`, `errno`, `floor`, `rule`, `entry`, …). */
  fields: Record<string, string>;
  /** A build folder the command could not remove, beside the chosen one (its `left`), or null. */
  left: string | null;
  /** The program was ended without its own cleanup (a kill, or any stop on Windows): a `.new-workspace-…` folder may be left beside the chosen one. */
  buildFolderMayRemain: boolean;
  /** The Git version the app found before starting, when that is the reason (`git-too-old`). */
  gitVersion: string | null;
  /** The main process's platform (`process.platform`). */
  platform: string;
  /** The folder where the command said it made a workspace, when the app did not open it; then that folder is not empty. */
  made: string | null;
  /** Why a made workspace did not open: the app's own text for the folder. */
  problem: string | null;
}

export type CreateOutcome = CreateSuccess | CreateFailure;

export interface DesktopBridge {
  /** This launch's token for the token-gated endpoints (/api/chat, /api/paper-sources). */
  readonly token: string;
  info(): Promise<DesktopInfo>;
  chooseWorkspace(): Promise<WorkspaceChoice>;
  regenerate(): Promise<SnapshotEvent>;
  doctor(): Promise<DoctorReport>;
  onSnapshot(callback: (event: SnapshotEvent) => void): () => void;
  onCommand(callback: (command: DesktopCommand) => void): () => void;
  /** New workspace: the main process's folder chooser, and the facts of the folder chosen. Create uses that folder. */
  chooseNewWorkspaceFolder(): Promise<FolderChoice>;
  /** New workspace: make one in the chosen folder and, when it is made, open it without the trust question. */
  createWorkspace(request: CreateRequest): Promise<CreateOutcome>;
  onCreateProgress(callback: (progress: CreateProgress) => void): () => void;
  /** New workspace's Show log: shows the app's log file as Help → Show Log File does. */
  showLog(): Promise<void>;
  /** New workspace: the main process's record of the last run (no arguments), which a page asks for when it loads. */
  newWorkspaceRun(): Promise<NewWorkspaceRun>;
}

declare global {
  interface Window {
    osDesktop?: DesktopBridge;
  }
}

export const desktop: DesktopBridge | null = typeof window !== "undefined" ? (window.osDesktop ?? null) : null;
