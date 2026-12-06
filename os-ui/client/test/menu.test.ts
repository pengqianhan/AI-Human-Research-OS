import assert from "node:assert/strict";
import { test } from "node:test";
import type { MenuItemConstructorOptions } from "electron";
import { menuTemplate } from "../src/main/menu.ts";
import type { MenuActions } from "../src/main/menu.ts";

function actions(log: string[]): MenuActions {
  const record = (name: string) => (arg?: unknown) => log.push(arg === undefined ? name : `${name}:${String(arg)}`);
  return {
    newWorkspace: record("new"),
    openWorkspace: record("open"),
    openRecent: record("recent"),
    revealWorkspace: record("reveal"),
    regenerate: record("regenerate"),
    showSystem: record("system"),
    setNotifications: record("notify"),
    showLog: record("log"),
    openDocs: record("docs"),
  };
}

const find = (items: MenuItemConstructorOptions[], label: string): MenuItemConstructorOptions | undefined => {
  for (const item of items) {
    if (item.label === label) return item;
    if (Array.isArray(item.submenu)) {
      const hit = find(item.submenu, label);
      if (hit) return hit;
    }
  }
  return undefined;
};

const click = (item: MenuItemConstructorOptions | undefined, checked?: boolean) =>
  (item!.click as unknown as (i: { checked?: boolean }) => void)({ checked });

test("macOS gets an app menu; others get Quit and About under File and Help", () => {
  const base = { appName: "SuperResearch OS", recent: [], hasWorkspace: true, notifications: true, actions: actions([]) };
  const mac = menuTemplate({ ...base, platform: "darwin" });
  assert.equal(mac[0]!.label, "SuperResearch OS");
  const win = menuTemplate({ ...base, platform: "win32" });
  assert.equal(win[0]!.label, "File");
  assert.ok((win[0]!.submenu as MenuItemConstructorOptions[]).some((i) => i.role === "quit"));
  assert.equal(find(win, "Reveal Folder in Explorer")?.enabled, true);
  assert.ok(find(menuTemplate({ ...base, platform: "linux" }), "Reveal Folder in File Manager"));
  assert.ok(find(mac, "Reveal Folder in Finder"));
});

test("items call their actions", () => {
  const log: string[] = [];
  const items = menuTemplate({ platform: "linux", appName: "SuperResearch OS", recent: ["/a", "/b"], hasWorkspace: true, notifications: false, actions: actions(log) });
  click(find(items, "New Workspace…"));
  click(find(items, "Open Workspace…"));
  click(find(items, "/b"));
  click(find(items, "Regenerate Snapshot"));
  click(find(items, "System and Prerequisites"));
  click(find(items, "Notify When Agent Turns End"), true);
  assert.deepEqual(log, ["new", "open", "recent:/b", "regenerate", "system", "notify:true"]);
  assert.equal(find(items, "Notify When Agent Turns End")?.checked, false);
});

test("the File menu's open item reads Open Workspace…, as the Welcome page names it (design §6 S3, B)", () => {
  const items = menuTemplate({ platform: "darwin", appName: "SuperResearch OS", recent: [], hasWorkspace: false, notifications: true, actions: actions([]) });
  const file = items.find((item) => item.label === "File")!.submenu as MenuItemConstructorOptions[];
  assert.equal(file[1]!.label, "Open Workspace…");
  assert.equal(file[1]!.accelerator, "CmdOrCtrl+O");
  assert.equal(find(items, "Open Research OS Folder…"), undefined);
});

test("the File menu begins with New Workspace… and its shortcut, with or without a workspace open (design §6 S3)", () => {
  for (const hasWorkspace of [false, true]) {
    const log: string[] = [];
    const items = menuTemplate({ platform: "darwin", appName: "SuperResearch OS", recent: [], hasWorkspace, notifications: true, actions: actions(log) });
    const file = items.find((item) => item.label === "File")!.submenu as MenuItemConstructorOptions[];
    assert.equal(file[0]!.label, "New Workspace…");
    assert.equal(file[0]!.accelerator, "CmdOrCtrl+N");
    assert.notEqual(file[0]!.enabled, false);
    click(file[0]);
    assert.deepEqual(log, ["new"]);
  }
});

test("while a New workspace run is going, Open Workspace… and every Open Recent item are disabled; New Workspace… is not; all are enabled again after", () => {
  for (const running of [true, false]) {
    const items = menuTemplate({ platform: "darwin", appName: "x", recent: ["/a", "/b"], hasWorkspace: true, notifications: true, running, actions: actions([]) });
    assert.equal(find(items, "Open Workspace…")?.enabled, !running, `Open Workspace…, running: ${running}`);
    assert.equal(find(items, "/a")?.enabled, !running, `/a, running: ${running}`);
    assert.equal(find(items, "/b")?.enabled, !running, `/b, running: ${running}`);
    assert.notEqual(find(items, "New Workspace…")?.enabled, false, "New Workspace… shows the run");
  }
  const before = menuTemplate({ platform: "darwin", appName: "x", recent: ["/a"], hasWorkspace: true, notifications: true, actions: actions([]) });
  assert.equal(find(before, "Open Workspace…")?.enabled, true, "no run given: enabled");
});

test("without a folder, folder actions are disabled and Open Recent says it is empty", () => {
  const items = menuTemplate({ platform: "linux", appName: "x", recent: [], hasWorkspace: false, notifications: true, actions: actions([]) });
  assert.equal(find(items, "Regenerate Snapshot")?.enabled, false);
  assert.equal(find(items, "Reveal Folder in File Manager")?.enabled, false);
  assert.equal(find(items, "No Recent Folders")?.enabled, false);
});
