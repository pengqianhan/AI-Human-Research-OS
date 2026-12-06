/**
 * The bridge between the sandboxed renderer and the main process: eleven
 * calls and this launch's endpoint token on `window.osDesktop`, no Node
 * objects. The renderer detects the client by this object's presence
 * (os-ui/frontend/src/lib/mode.ts). New workspace's calls send no path: Create
 * carries `{ example }` alone, the main process uses the folder its own
 * chooser returned, and the run's record is asked for with no arguments.
 */
import { contextBridge, ipcRenderer } from "electron";
import type { IpcRendererEvent } from "electron";
import type { CreateProgress, CreateRequest, DesktopBridge, DesktopCommand, SnapshotEvent } from "../../../frontend/src/lib/desktop.ts";
import { CHANNELS } from "../shared/channels.ts";

function subscribe<T>(channel: string, callback: (value: T) => void): () => void {
  const listener = (_event: IpcRendererEvent, value: T) => callback(value);
  ipcRenderer.on(channel, listener);
  return () => {
    ipcRenderer.removeListener(channel, listener);
  };
}

/** This launch's endpoint token, passed by the main process as an extra argument. */
const token = process.argv.find((arg) => arg.startsWith("--os-desktop-token="))?.slice("--os-desktop-token=".length) ?? "";

const bridge: DesktopBridge = {
  token,
  info: () => ipcRenderer.invoke(CHANNELS.info),
  chooseWorkspace: () => ipcRenderer.invoke(CHANNELS.chooseWorkspace),
  regenerate: () => ipcRenderer.invoke(CHANNELS.regenerate),
  doctor: () => ipcRenderer.invoke(CHANNELS.doctor),
  onSnapshot: (callback) => subscribe<SnapshotEvent>(CHANNELS.snapshot, callback),
  onCommand: (callback) => subscribe<DesktopCommand>(CHANNELS.command, callback),
  chooseNewWorkspaceFolder: () => ipcRenderer.invoke(CHANNELS.chooseNewWorkspaceFolder),
  // Only the box's value crosses, whatever the caller passed.
  createWorkspace: (request: CreateRequest) => ipcRenderer.invoke(CHANNELS.createWorkspace, { example: request?.example }),
  onCreateProgress: (callback) => subscribe<CreateProgress>(CHANNELS.createProgress, callback),
  showLog: () => ipcRenderer.invoke(CHANNELS.showLog),
  // No arguments cross, whatever the caller passed.
  newWorkspaceRun: () => ipcRenderer.invoke(CHANNELS.newWorkspaceRun),
};

contextBridge.exposeInMainWorld("osDesktop", bridge);
