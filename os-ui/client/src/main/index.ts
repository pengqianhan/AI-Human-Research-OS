/**
 * SuperResearch OS desktop client: the Electron main process. It owns the window,
 * the app:// protocol (renderer files, workspace files, each bundled plugin's
 * origin, and the shared os-ui endpoints from the plugin registry), the
 * snapshot generator, agent-turn notifications, and the
 * prerequisites check. Everything with logic lives in the sibling modules;
 * this file wires them to Electron.
 */
import { app, BrowserWindow, dialog, ipcMain, Menu, Notification, protocol, screen, session, shell } from "electron";
import type { IpcMainInvokeEvent } from "electron";
import { randomBytes } from "node:crypto";
import { existsSync, mkdirSync } from "node:fs";
import { homedir } from "node:os";
import { join, resolve } from "node:path";
import { BUNDLED_IDS } from "../../../frontend/plugins/bundled.ts";
import { TRUNK_MOUNTS } from "../../../frontend/server/api.ts";
import { BUNDLED_HANDLERS } from "../../../frontend/server/pluginHandlers.ts";
import { processRunner } from "../../../frontend/server/process.ts";
import { loadPlugins } from "../../../frontend/server/registry.ts";
import type { Registry } from "../../../frontend/server/registry.ts";
import type { ApiContext } from "../../../frontend/server/types.ts";
import type { DesktopInfo, SnapshotEvent } from "../../../frontend/src/lib/desktop.ts";
import { CHANNELS } from "../shared/channels.ts";
import { desktopHandlers, findGit, rememberGit } from "./codeView.ts";
import { runDoctor } from "./doctor.ts";
import { Generator, GENERATOR_TIMEOUT_MS } from "./generator.ts";
import { InputPoller } from "./inputs.ts";
import { createLog } from "./log.ts";
import { menuTemplate } from "./menu.ts";
import { describeTurn, TurnWatcher } from "./notifier.ts";
import type { TurnEnd } from "./notifier.ts";
import { allowedNavigation, createHandler, HOME_URL, ORIGIN, pluginSites, SCHEME, topFrameOnly, workspaceRegistry } from "./protocol.ts";
import { choosePython, runnerProbe, which } from "./python.ts";
import type { Probe, PythonChoice } from "./python.ts";
import { loadSettings, rememberWorkspace, saveSettings } from "./settings.ts";
import type { Settings } from "./settings.ts";
import { resolveEnv } from "./shellEnv.ts";
import type { ResolvedEnv } from "./shellEnv.ts";
import { canonical, describeProblem, initialWorkspace, missingMarkers, openRoutes, workspaceArgument } from "./workspace.ts";
import { MIN_SIZE, restoreBounds } from "./windowState.ts";
import { NewWorkspace, readTemplate, templateFolder } from "./newWorkspace.ts";
import { WORDS as NEW_WORKSPACE_WORDS } from "../../../frontend/src/lib/newWorkspace.ts";

const APP_ID = "io.github.pengqianhan.superresearchos";
const DOCS_URL = "https://github.com/pengqianhan/AI-Human-Research-OS/blob/main/os-ui/client/README.md";
/**
 * This launch's token for the token-gated endpoints, as on the dev server. The
 * preload hands it to the top frame only; a plugin's frame (Paper Wiki's) is
 * another origin and never sees it.
 */
const TOKEN = randomBytes(16).toString("hex");
const NOTIFY_POLL_MS = 3000;
const INPUT_POLL_MS = 4000;
const FOCUS_REFRESH_MS = 30_000;
/** A safety net for inputs the poller does not list (global skill folders, deep hub skills). */
const PERIODIC_REFRESH_MS = 5 * 60_000;

if (process.env.OS_CLIENT_USER_DATA) app.setPath("userData", resolve(process.env.OS_CLIENT_USER_DATA));

// Must happen before `ready`: app:// behaves like https for fetch, storage, and iframes.
protocol.registerSchemesAsPrivileged([
  { scheme: SCHEME, privileges: { standard: true, secure: true, supportFetchAPI: true, stream: true, codeCache: true } },
]);

interface OpenWorkspace {
  dir: string;
  python: PythonChoice;
  registry: Registry;
  generator: Generator;
  inputs: InputPoller;
  turns: TurnWatcher;
  timers: NodeJS.Timeout[];
}

const settingsFile = join(app.getPath("userData"), "settings.json");
const logFile = join(app.getPath("userData"), "logs", "main.log");
const log = createLog(logFile);
const rendererDir = join(__dirname, "renderer");

/**
 * The bundled plugins, loaded once at startup from the manifests build.mjs
 * copies into out/plugins/ (inside the asar archive when packaged): their
 * origins are framed and navigated to before any workspace is open. Each
 * workspace opened gets a registry of their endpoints. A plugin that did not
 * load is logged at start, and its compiled-in handlers are left out, so it
 * costs its own pages and endpoints rather than every workspace.
 */
const bundled = loadPlugins(join(__dirname, "plugins"), BUNDLED_IDS, "bundled", { trunk: TRUNK_MOUNTS, plugins: [] });
const sites = pluginSites(bundled.plugins);
const pluginHosts = [...sites.keys()];
const pluginHandlers = Object.fromEntries(Object.entries(BUNDLED_HANDLERS).filter(([key]) => sites.has(key.split("/")[0]!)));

let settings: Settings = loadSettings(settingsFile);
let resolvedEnv: ResolvedEnv = { env: process.env, source: "inherited", problem: null };
let childEnv: NodeJS.ProcessEnv = process.env;
let current: OpenWorkspace | null = null;
/** Bumped by each openWorkspace call, so only the latest request takes effect. */
let openSeq = 0;
let workspaceProblem: string | null = null;
let win: BrowserWindow | null = null;

/**
 * New workspace (newWorkspace.ts): the installed template, run by the Python
 * uv finds (or a system Python) from a start folder under userData, into the
 * folder the chooser below returned; a workspace it made opens without the
 * trust question. Its screens are the frontend's components/FirstRun.tsx.
 */
const template = templateFolder(app.isPackaged, process.resourcesPath, __dirname);
const newWorkspace = new NewWorkspace({
  platform: process.platform,
  template,
  userData: app.getPath("userData"),
  env: () => childEnv,
  chooseFolder: async () => {
    const options: Electron.OpenDialogOptions = {
      title: NEW_WORKSPACE_WORDS.chooserTitle,
      buttonLabel: NEW_WORKSPACE_WORDS.chooserButton,
      properties: ["openDirectory", "createDirectory", "promptToCreate"],
    };
    const picked = win !== null ? await dialog.showOpenDialog(win, options) : await dialog.showOpenDialog(options);
    return picked.canceled ? null : (picked.filePaths[0] ?? null);
  },
  open: (dir) => switchWorkspace(dir),
  log,
  // A run's start and end: the menu's Open items are disabled while it is going.
  changed: () => buildMenu(),
});

/**
 * Every other way of opening a workspace (workspace.ts, openRoutes): the folder picker behind File → Open Workspace…
 * and the bridge's chooseWorkspace, an Open Recent item, and a second launch's folder. Each is refused while a New
 * workspace run is going, so nothing opens another workspace, or reloads the window into one, during a run.
 */
const routes = openRoutes({
  going: () => newWorkspace.going,
  pickFolder: async () => {
    const options: Electron.OpenDialogOptions = {
      title: "Open a Research OS folder",
      buttonLabel: "Open",
      properties: ["openDirectory"],
    };
    const picked = win !== null ? await dialog.showOpenDialog(win, options) : await dialog.showOpenDialog(options);
    const dir = picked.filePaths[0];
    return picked.canceled || dir === undefined ? null : dir;
  },
  trust: (dir) => trustFolder(dir),
  switchTo: (dir) => switchWorkspace(dir),
  log,
});

function persist(): void {
  try {
    saveSettings(settingsFile, settings);
  } catch (error) {
    log(`settings not saved: ${String(error)}`);
  }
}

function sendToRenderer(channel: string, payload: unknown): void {
  if (win !== null && !win.isDestroyed()) win.webContents.send(channel, payload);
}

function closeWorkspace(): void {
  if (current === null) return;
  for (const timer of current.timers) clearInterval(timer);
  current.inputs.stop();
  current = null;
}

/** A short command for probing tools; never rejects. */
function probe(cwd: string): Probe {
  return runnerProbe(processRunner(childEnv), cwd);
}

/** Opens `dir`; false when a newer open superseded this one while it probed for Python. */
async function openWorkspace(dir: string): Promise<boolean> {
  const ticket = ++openSeq;
  closeWorkspace();
  workspaceProblem = null;
  const python = await choosePython({ repoRoot: dir, path: childEnv.PATH ?? "", probe: probe(dir) });
  if (ticket !== openSeq) return false;
  closeWorkspace(); // never overwrite a live workspace without stopping it
  log(`workspace ${dir}; python: ${python.detail}`);
  const run = processRunner(childEnv);
  const prefix = (): [string, ...string[]] => {
    if (python.prefix === null) throw new Error(`${python.detail}; install uv from https://docs.astral.sh/uv/`);
    return python.prefix;
  };
  const generator = new Generator(
    () =>
      run([...prefix(), join(dir, "os-ui", "generator", "generate.py")], {
        cwd: join(dir, "os-ui", "generator"),
        timeoutMs: GENERATOR_TIMEOUT_MS,
      }),
    (event: SnapshotEvent) => {
      if (event.state === "error") log(`generator failed: ${event.error}`);
      sendToRenderer(CHANNELS.snapshot, event);
    },
  );
  // The harness reads OS_HARNESS_SESSIONS from the environment it is given
  // (the login shell's included), relative to the workspace where it runs.
  const sessionsDir = resolve(dir, childEnv.OS_HARNESS_SESSIONS || join("os-harness", "sessions"));
  const ctx: ApiContext = {
    repoRoot: dir,
    python: prefix,
    run,
    sessionsDir,
    publicWikiDir: null, // the protocol serves paper-wiki/ in place
    async regenerate() {
      const event = await generator.request();
      return event.state === "ok" ? null : (event.error ?? "generator failed");
    },
  };
  // The Code view's git, found as the client finds other programs, on its first request.
  const git = rememberGit(() =>
    findGit({ env: childEnv, dir, probe: probe(dir) }).then((found) => {
      log(`code view git: ${found ?? "not found (or the Command Line Tools stub)"}`);
      return found;
    }),
  );
  const factories = desktopHandlers(pluginHandlers, { git, log });
  // Built before any poller or timer starts, and never throws: a bundling
  // drift costs the plugins' endpoints, not the workspace or the window.
  const registry = workspaceRegistry({ ctx, trunk: TRUNK_MOUNTS, plugins: bundled.plugins, factories }, (problem) =>
    log(`ERROR ${problem}`),
  );
  const inputs = new InputPoller(dir, () => void generator.request());
  inputs.start(INPUT_POLL_MS);
  const turns = new TurnWatcher(sessionsDir, notifyTurn);
  turns.prime();
  const timers = [
    setInterval(() => turns.poll(), NOTIFY_POLL_MS),
    setInterval(() => void generator.request(), PERIODIC_REFRESH_MS),
  ];
  current = { dir, python, registry, generator, inputs, turns, timers };
  void generator.request();

  settings = rememberWorkspace(settings, dir);
  persist();
  buildMenu();
  return true;
}

function notifyTurn(end: TurnEnd): void {
  log(`turn ended: ${end.session} turn ${end.turn} ${end.ok ? "ok" : "failed"}`);
  if (!settings.notifications || current === null || !Notification.isSupported()) return;
  if (win !== null && !win.isDestroyed() && win.isFocused()) return;
  const { title, body } = describeTurn(end, current.dir);
  const notification = new Notification({ title, body });
  notification.on("click", showWindow);
  notification.show();
}

/** Validate, open, and reload the window onto `dir`; the error text when it is not a workspace. */
async function switchWorkspace(raw: string): Promise<string | null> {
  const dir = canonical(raw);
  const problem = describeProblem(dir, missingMarkers(dir));
  if (problem !== null) return problem;
  if ((await openWorkspace(dir)) && win !== null && !win.isDestroyed()) win.webContents.reload();
  return null;
}

/**
 * Opening a folder runs its own scripts (the generator at once; the harness and
 * skill scripts on request) with the user's rights. A folder opened for the
 * first time is confirmed once; folders in Open Recent were confirmed before.
 */
async function trustFolder(dir: string): Promise<boolean> {
  const known = settings.recentWorkspaces.some((p) => canonical(p) === canonical(dir));
  if (known) return true;
  const options: Electron.MessageBoxOptions = {
    type: "question",
    buttons: ["Open", "Cancel"],
    defaultId: 0,
    cancelId: 1,
    message: "Open this Research OS folder?",
    detail: `${dir}\n\nThe client runs this folder's scripts (the snapshot generator now; os-harness and skill scripts when you use them). Open only folders you trust.`,
  };
  const answer = win !== null ? await dialog.showMessageBox(win, options) : await dialog.showMessageBox(options);
  return answer.response === 0;
}

function noWorkspaceEvent(): SnapshotEvent {
  return { state: "error", at: new Date().toISOString(), error: "No Research OS folder is open.", durationMs: null };
}

function info(): DesktopInfo {
  return {
    appVersion: app.getVersion(),
    versions: { electron: process.versions.electron, chrome: process.versions.chrome, node: process.versions.node },
    platform: process.platform,
    arch: process.arch,
    workspace: current?.dir ?? null,
    workspaceProblem,
    python: current?.python.detail ?? "not chosen until a folder is open",
    envSource: resolvedEnv.source + (resolvedEnv.problem ? ` (${resolvedEnv.problem})` : ""),
    snapshot: current?.generator.last ?? null,
  };
}

/** Help → Show Log File, and New workspace's Show log: the log file shown in the file manager. */
function showLog(): void {
  shell.showItemInFolder(logFile);
}

function buildMenu(): void {
  const template = menuTemplate({
    platform: process.platform,
    appName: app.name,
    recent: settings.recentWorkspaces,
    hasWorkspace: current !== null,
    notifications: settings.notifications,
    running: newWorkspace.going,
    actions: {
      // The page decides how S2 shows: as a dialog over an open workspace, or as the page after Welcome.
      newWorkspace: () => {
        showWindow();
        sendToRenderer(CHANNELS.command, "new-workspace");
      },
      openWorkspace: () => void routes.choose().then((r) => !r.ok && !r.canceled && dialog.showErrorBox("Not a Research OS folder", r.error)),
      openRecent: (dir) =>
        void routes.open(dir, "open recent").then((error) => error !== null && dialog.showErrorBox("Not a Research OS folder", error)),
      revealWorkspace: () => current !== null && void shell.openPath(current.dir),
      regenerate: () => current !== null && void current.generator.request(),
      showSystem: () => {
        showWindow();
        sendToRenderer(CHANNELS.command, "open-system");
      },
      setNotifications: (on) => {
        settings = { ...settings, notifications: on };
        persist();
      },
      showLog,
      openDocs: () => void shell.openExternal(DOCS_URL),
    },
  });
  Menu.setApplicationMenu(Menu.buildFromTemplate(template));
}

function isExternal(url: string): boolean {
  return /^(https?:|mailto:)/i.test(url);
}

let askingToOpen = false;

/**
 * Opens a web or mail link in the default browser after the user confirms it.
 * Electron cannot tell which frame asked, and a plugin's frame runs its own
 * HTML (Paper Wiki's, note bodies), so no link leaves the app unseen; one
 * question at a time, so a page cannot flood the user.
 */
async function openOutside(url: string): Promise<void> {
  if (!isExternal(url) || askingToOpen) return;
  askingToOpen = true;
  try {
    const options: Electron.MessageBoxOptions = {
      type: "question",
      buttons: ["Open", "Cancel"],
      defaultId: 0,
      cancelId: 1,
      message: "Open this link in your browser?",
      detail: url,
    };
    const { response } = win !== null && !win.isDestroyed() ? await dialog.showMessageBox(win, options) : await dialog.showMessageBox(options);
    if (response === 0) await shell.openExternal(url);
  } finally {
    askingToOpen = false;
  }
}

function showWindow(): void {
  if (win === null || win.isDestroyed()) {
    createWindow();
    return;
  }
  if (win.isMinimized()) win.restore();
  win.show();
  win.focus();
}

function createWindow(): void {
  const bounds = restoreBounds(
    settings.window,
    screen.getAllDisplays().map((d) => d.workArea),
  );
  const icon = join(__dirname, "icon.png");
  const w = new BrowserWindow({
    ...bounds,
    minWidth: MIN_SIZE.width,
    minHeight: MIN_SIZE.height,
    show: false,
    title: "SuperResearch OS",
    backgroundColor: "#f3eee5", // the layout's page background, --bg in os-ui/frontend/src/index.css
    ...(process.platform === "linux" && existsSync(icon) ? { icon } : {}),
    webPreferences: {
      preload: join(__dirname, "preload.cjs"),
      additionalArguments: [`--os-desktop-token=${TOKEN}`],
      contextIsolation: true,
      sandbox: true,
      nodeIntegration: false,
      webSecurity: true,
      spellcheck: false,
    },
  });
  win = w;
  if (settings.window?.maximized) w.maximize();
  w.on("page-title-updated", (event) => event.preventDefault()); // keep "SuperResearch OS"
  w.once("ready-to-show", () => w.show());

  const contents = w.webContents;
  contents.setWindowOpenHandler(({ url }) => {
    void openOutside(url);
    return { action: "deny" };
  });
  // The window stays on the app's origin and frames on the loaded plugins',
  // each on the one the app gave it; any other navigation is cancelled, and a
  // web link may open in the browser instead.
  const guard = (event: Electron.Event<Electron.WebContentsWillFrameNavigateEventParams | Electron.WebContentsWillRedirectEventParams>) => {
    const from = { frame: event.frame?.url ?? "", initiator: event.initiator?.url ?? null };
    if (allowedNavigation(event.url, event.isMainFrame, pluginHosts, from)) return;
    event.preventDefault();
    void openOutside(event.url);
  };
  contents.on("will-frame-navigate", guard);
  contents.on("will-redirect", guard);
  contents.on("render-process-gone", (_event, details) => log(`renderer gone: ${details.reason}`));

  w.on("focus", () => {
    const last = current?.generator.last;
    if (current !== null && (last === null || last === undefined || Date.now() - Date.parse(last.at) > FOCUS_REFRESH_MS)) {
      void current.generator.request();
    }
  });
  w.on("close", () => {
    settings = { ...settings, window: { ...w.getNormalBounds(), maximized: w.isMaximized() } };
    persist();
  });
  w.on("closed", () => {
    if (win === w) win = null;
  });
  void w.loadURL(HOME_URL);
}

/** IPC is answered only for the app's own top frame (the preload exists only there). */
function trusted(event: IpcMainInvokeEvent): boolean {
  const frame = event.senderFrame;
  return frame !== null && frame.parent === null && frame.url.startsWith(`${ORIGIN}/`);
}

function registerIpc(): void {
  // Every call with no arguments: the app's top frame only (protocol.ts, topFrameOnly), and nothing it sends is read.
  const handle = <T>(channel: string, fn: () => T | Promise<T>) => ipcMain.handle(channel, topFrameOnly(fn));
  handle(CHANNELS.info, info);
  handle(CHANNELS.chooseWorkspace, routes.choose);
  handle(CHANNELS.regenerate, () => (current === null ? noWorkspaceEvent() : current.generator.request()));
  handle(CHANNELS.doctor, async () => {
    const cwd = current?.dir ?? app.getPath("home");
    const path = childEnv.PATH ?? "";
    // Before a workspace is open, the Python row answers for what New workspace runs: the template's pin.
    const pinned = readTemplate(template);
    const userData = app.getPath("userData");
    mkdirSync(userData, { recursive: true });
    return runDoctor({
      workspace: current?.dir ?? null,
      workspaceProblem,
      python: current?.python ?? (await choosePython({ repoRoot: template, path, probe: probe(cwd), version: pinned?.pin ?? null })),
      uvPath: which("uv", path),
      // The Code view's rule: absolute PATH entries, outside the workspace, never the macOS shim.
      gitPath: await findGit({ env: childEnv, dir: current?.dir, probe: probe(cwd) }),
      exec: processRunner(childEnv),
      template: pinned !== null,
      // The name and email are read in a new empty folder made inside the app's own folder, Git's ceiling (doctor.ts).
      identityCwd: userData,
    });
  });
  // New workspace: the chooser's path stays in this process; Create takes { example } alone (checked again there).
  handle(CHANNELS.chooseNewWorkspaceFolder, () => newWorkspace.choose());
  ipcMain.handle(CHANNELS.createWorkspace, (event, request: unknown) => {
    if (!trusted(event)) throw new Error("untrusted sender");
    return newWorkspace.create(request, (progress) => sendToRenderer(CHANNELS.createProgress, progress));
  });
  // New workspace's Show log: the same action as Help → Show Log File, and nothing from the renderer reaches it.
  handle(CHANNELS.showLog, showLog);
  // New workspace's record of its last run, for a page that has just loaded: no arguments are read.
  handle(CHANNELS.newWorkspaceRun, () => newWorkspace.runRecord());
}

async function start(): Promise<void> {
  if (process.platform === "win32") app.setAppUserModelId(APP_ID);
  app.setAboutPanelOptions({
    applicationName: "SuperResearch OS",
    applicationVersion: app.getVersion(),
    copyright: "MIT License",
    website: "https://github.com/pengqianhan/AI-Human-Research-OS",
  });

  resolvedEnv = await resolveEnv({ platform: process.platform, env: process.env, home: homedir(), execPath: process.execPath });
  childEnv = resolvedEnv.env;
  log(`start ${app.getVersion()} on ${process.platform}-${process.arch}; environment from ${resolvedEnv.source}${resolvedEnv.problem ? ` (${resolvedEnv.problem})` : ""}`);
  for (const problem of bundled.problems) log(`ERROR plugin: ${problem}`);
  const lost = BUNDLED_IDS.filter((id) => !sites.has(id));
  if (lost.length > 0) {
    log(`ERROR bundled plugins not loaded: ${lost.join(", ")}; their pages and endpoints are unavailable (rebuild the app: npm run build)`);
  }
  log(`plugins: ${pluginHosts.join(", ") || "none"}`);

  const handler = createHandler(() => ({
    renderer: rendererDir,
    workspace: current?.dir ?? null,
    sites,
    registry: current?.registry ?? null,
    token: TOKEN,
  }));
  protocol.handle(SCHEME, handler);
  // Deny every web permission except writing text to the clipboard (the copy
  // buttons). Native notifications come from this process and need none.
  session.defaultSession.setPermissionRequestHandler((_contents, permission, callback) =>
    callback(permission === "clipboard-sanitized-write"),
  );
  session.defaultSession.setPermissionCheckHandler((_contents, permission) => permission === "clipboard-sanitized-write");
  // No download ever starts: a frame sent to a file it cannot show (the read
  // channel's application/octet-stream) would otherwise save it, or ask where.
  // Every session the app creates, now and later, cancels it.
  const refuseDownloads = (s: Electron.Session) =>
    s.on("will-download", (event, item) => {
      event.preventDefault();
      log(`download refused: ${item.getURL().slice(0, 300)}`);
    });
  refuseDownloads(session.defaultSession);
  app.on("session-created", refuseDownloads);
  registerIpc();

  const initial = initialWorkspace({
    argv: process.argv,
    env: process.env,
    saved: settings.workspace,
    appPath: app.isPackaged ? null : app.getAppPath(),
    cwd: process.cwd(),
  });
  if (initial.dir !== null) {
    await openWorkspace(initial.dir);
  } else {
    workspaceProblem = initial.problem;
    if (initial.problem) log(initial.problem);
    buildMenu();
  }
  createWindow();
}

// A second launch hands its own --workspace through the lock: the argv the
// first instance receives is rebuilt by Chromium, switches first.
const requestedWorkspace = workspaceArgument(process.argv);
if (!app.requestSingleInstanceLock({ workspace: requestedWorkspace === null ? null : resolve(process.cwd(), requestedWorkspace) })) {
  app.quit();
} else {
  // Nothing reacts to a second launch or a Dock click until startup is done,
  // or a window would load before the protocol exists and linger hidden.
  const started = app.whenReady().then(start);
  app.on("second-instance", (_event, _argv, _cwd, data) => {
    void started.then(() => {
      const requested = (data as { workspace?: string | null } | undefined)?.workspace ?? null;
      if (requested !== null) {
        void routes.open(requested, "second launch").then((error) => error !== null && dialog.showErrorBox("Not a Research OS folder", error));
      }
      showWindow();
    });
  });
  // Quit with the last window on every platform, macOS included: the pollers
  // and the notifier never run without a window (no background agent).
  app.on("window-all-closed", () => app.quit());
  app.on("activate", () => {
    void started.then(() => {
      if (BrowserWindow.getAllWindows().length === 0) createWindow();
    });
  });
  // A New workspace run is waited for, then stopped so that it removes its build folder, and every quit meanwhile is
  // held; the open workspace closes only when the quit goes on, and a workspace made meanwhile is not opened
  // (newWorkspace.ts, holdQuit).
  app.on("before-quit", (event) => {
    if (newWorkspace.holdQuit(() => app.quit())) {
      event.preventDefault();
      return;
    }
    closeWorkspace();
  });
}
