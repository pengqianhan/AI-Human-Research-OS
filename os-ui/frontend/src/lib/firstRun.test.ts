import assert from "node:assert/strict";
import { describe, test } from "node:test";
import type { CheckState, CreateFailure, CreateOutcome, DoctorCheck, DoctorReport, FolderFacts, NewWorkspaceBlocker, NewWorkspaceRun, RunFacts } from "./desktop.ts";
import { blockerLine, canChange, canCreate, createRequest, folderLines, followedRun, formAtOpen, formFromRun, gitLine, noProjectsLine, opensByItself, outcomeLines, welcomeButtons, willBeWritten } from "./firstRun.ts";
import { progressLine, WORDS } from "./newWorkspace.ts";

const HELP = { uv: "https://uv.example/install", git: "https://git.example/downloads" };

/** A check's report before a workspace is open, with the rows' states given and New workspace's blocker. */
function report(blocker: NewWorkspaceBlocker | null, states: Partial<Record<DoctorCheck["id"], CheckState>> = {}, gitVersion: string | null = "2.47.1"): DoctorReport {
  const row = (id: DoctorCheck["id"], help: string | null): DoctorCheck => ({
    id,
    label: id,
    state: states[id] ?? "ok",
    required: id === "python" || id === "git",
    version: null,
    detail: "",
    help,
  });
  return {
    at: "2026-12-02T00:00:00Z",
    ready: blocker === null,
    checks: [row("uv", HELP.uv), row("python", HELP.uv), row("git", HELP.git), row("ident", null), row("claude", null), row("codex", null)],
    newWorkspace: { ready: blocker === null, blocker, gitVersion },
  };
}

const facts = (more: Partial<FolderFacts> = {}): FolderFacts => ({
  path: "/home/someone/Research/new",
  kind: "missing",
  empty: null,
  parentMissing: false,
  enclosingRepository: null,
  rule: null,
  refusal: null,
  ...more,
});

const failure = (reason: string, more: Partial<CreateFailure> = {}): CreateFailure => ({
  ok: false,
  reason,
  step: null,
  started: true,
  fields: {},
  left: null,
  buildFolderMayRemain: false,
  gitVersion: null,
  platform: "linux",
  made: null,
  problem: null,
  ...more,
});

describe("S1 and S2: what keeps New workspace from being offered", () => {
  test("each blocker has its own sentence and the link to what installs it", () => {
    assert.deepEqual(blockerLine(report("no-python", { python: "missing", uv: "warn" })), { text: "uv not found and no Python 3.11+ on PATH", help: HELP.uv });
    assert.deepEqual(blockerLine(report("no-git", { git: "missing" })), { text: "Git is needed for projects and runs. Install it, then Check again.", help: HELP.git });
    assert.deepEqual(blockerLine(report("git-too-old", { git: "error" }, "2.39.5")), {
      text: "Git 2.39.5 is too old: SuperResearch OS needs Git 2.45 or later. Install a newer Git, then Check again.",
      help: HELP.git,
    });
    assert.deepEqual(blockerLine(report("old-python", { uv: "warn" })), { text: "New workspace needs uv, or Python 3.12 or later.", help: HELP.uv });
    assert.deepEqual(blockerLine(report("no-template")), { text: "SuperResearch OS's files for new workspaces are missing. Reinstall the app.", help: null });
  });

  test("a Git that will not say its version: the Git row's own detail and its link, no sentence of its own", () => {
    const r = report("git-unreadable", { git: "error" }, null);
    r.checks = r.checks.map((c) => (c.id === "git" ? { ...c, detail: "needed for projects, runs, and new workspaces: version 2.45 or later" } : c));
    assert.deepEqual(blockerLine(r), { text: "needed for projects, runs, and new workspaces: version 2.45 or later", help: HELP.git });
    assert.equal(welcomeButtons(r).newDisabled, true);
    assert.equal(welcomeButtons(r).openDisabled, false);
    assert.equal(canCreate({ folder: facts(), report: r, creating: false }), false);
  });

  test("nothing is said before the check answers, or when nothing blocks", () => {
    assert.equal(blockerLine(null), null);
    assert.equal(blockerLine(report(null)), null);
  });
});

describe("S1: the two buttons", () => {
  test("New workspace… is disabled by every blocker, and until the check answers", () => {
    for (const blocker of ["no-python", "no-git", "git-unreadable", "git-too-old", "old-python", "no-template"] as const) {
      assert.equal(welcomeButtons(report(blocker)).newDisabled, true, blocker);
    }
    assert.equal(welcomeButtons(null).newDisabled, true, "not checked yet");
    assert.equal(welcomeButtons(report(null)).newDisabled, false);
  });

  test("Open a workspace… is disabled only when the Python row is missing", () => {
    assert.equal(welcomeButtons(report("no-python", { python: "missing", uv: "warn" })).openDisabled, true);
    for (const [blocker, states] of [
      ["no-git", { git: "missing" }],
      ["git-too-old", { git: "error" }],
      ["old-python", { uv: "warn" }],
      ["no-template", {}],
      [null, {}],
    ] as const) {
      assert.equal(welcomeButtons(report(blocker, states)).openDisabled, false, String(blocker));
    }
    assert.equal(welcomeButtons(null).openDisabled, false, "not checked yet: Open stays offered");
  });

  test("while a New workspace run is going, Open a workspace… is disabled whatever the check says (the main process refuses it then)", () => {
    for (const r of [null, report(null), report("no-git", { git: "missing" })]) {
      assert.equal(welcomeButtons(r, true).openDisabled, true);
      assert.equal(welcomeButtons(r, false).openDisabled, false);
    }
  });
});

describe("S2: Create, Choose…, and the folder's sentences", () => {
  const ready = report(null);

  test("Create needs a chosen folder, the check's answer, no blocker, no refusal, and no run going", () => {
    assert.equal(canCreate({ folder: facts(), report: ready, creating: false }), true);
    assert.equal(canCreate({ folder: null, report: ready, creating: false }), false, "no folder chosen");
    assert.equal(canCreate({ folder: facts(), report: null, creating: false }), false, "not checked yet");
    assert.equal(canCreate({ folder: facts(), report: report("no-git", { git: "missing" }), creating: false }), false, "a blocker");
    for (const refusal of ["not-empty", "not-a-folder", "no-parent", "bad-place"]) {
      assert.equal(canCreate({ folder: facts({ refusal }), report: ready, creating: false }), false, refusal);
    }
    assert.equal(canCreate({ folder: facts(), report: ready, creating: true }), false, "a run is going");
  });

  test("F's warning never disables Create, in either kind of place", () => {
    for (const rule of [
      { code: "temporary-folder", path: "/tmp", blocks: false },
      { code: "inside-workspace", path: "/home/someone/Research/old", blocks: false },
    ]) {
      assert.equal(canCreate({ folder: facts({ rule }), report: ready, creating: false }), true, rule.code);
    }
  });

  test("Choose…, the box, and Cancel are not offered while a run is going", () => {
    assert.equal(canChange({ folder: facts(), report: ready, creating: true }), false);
    assert.equal(canChange({ folder: null, report: ready, creating: false }), true);
  });

  test("what Create would refuse is said at once, in the refusal's own words", () => {
    const said = (refusal: string) => folderLines(facts({ refusal }));
    assert.deepEqual(said("not-empty"), [{ text: "This folder is not empty. Choose an empty or new folder.", tone: "danger" }]);
    assert.deepEqual(said("not-a-folder"), [{ text: "There is a file with this name, not a folder. Choose an empty or new folder.", tone: "danger" }]);
    assert.deepEqual(said("no-parent"), [{ text: "The folder that should hold the new workspace no longer exists. Choose the folder again.", tone: "danger" }]);
    assert.deepEqual(said("bad-place"), [{ text: "A new workspace cannot be made in this place. Choose another folder.", tone: "danger" }]);
  });

  test("the Git repository it lies in, and F's warning, are said as warnings", () => {
    assert.deepEqual(folderLines(facts({ enclosingRepository: "/home/someone/Research" })), [
      { text: "This folder is inside the Git repository at /home/someone/Research; the new workspace will be a repository inside it.", tone: "warn" },
    ]);
    assert.deepEqual(folderLines(facts({ rule: { code: "temporary-folder", path: "/tmp", blocks: false } })), [
      { text: "This folder is in a temporary folder, where other programs can write. A folder only you use is safer.", tone: "warn" },
    ]);
    assert.deepEqual(folderLines(facts({ rule: { code: "inside-workspace", path: "/home/someone/Research/old", blocks: false } })), [
      { text: "This folder is inside the workspace at /home/someone/Research/old, where its agents can write. A folder only you use is safer.", tone: "warn" },
    ]);
    assert.deepEqual(folderLines(facts()), [], "a clean folder: nothing");
    assert.deepEqual(folderLines(null), [], "no folder: nothing");
  });
});

describe("S2: what will be written, and the Git line", () => {
  test("the list and the Git line follow the example's box", () => {
    assert.equal(willBeWritten(true), WORDS.list);
    assert.equal(willBeWritten(false), WORDS.listNoExample);
    assert.deepEqual(gitLine(true, report(null)), { text: "The workspace and the example are Git repositories. Nothing is committed under your name.", warn: false });
    assert.deepEqual(gitLine(false, report(null)), { text: "The workspace is a Git repository. Nothing is committed under your name.", warn: false });
  });

  test("with no Git name and email the identity sentence takes the Git line's place", () => {
    const line = gitLine(true, report(null, { ident: "notset" }));
    assert.deepEqual(line, { text: "Your Git name and email are not set; you will need them to commit your own work (see Git name and email below).", warn: true });
  });

  test("Create carries the box's value and nothing else", () => {
    assert.deepEqual(createRequest(true), { example: true });
    assert.deepEqual(createRequest(false), { example: false });
  });
});

describe("S2: Create's answer", () => {
  test("success shows nothing more (the window reloads); the silent codes show nothing", () => {
    assert.equal(outcomeLines({ ok: true, workspace: "/w", example: null }), null);
    for (const reason of ["busy", "no-folder", "made-while-quitting"]) assert.equal(outcomeLines(failure(reason)), null, reason);
  });

  test("a failure shows its sentences, the folder left behind last", () => {
    assert.deepEqual(outcomeLines(failure("cannot-write", { fields: { os_reason: "Permission denied" }, left: "/p/.new-workspace-0a1b" })), [
      "SuperResearch OS cannot write to this folder: Permission denied.",
      "A folder named .new-workspace-0a1b was left beside the one you chose; you can delete it.",
    ]);
  });
});

describe("S2 after a load: the main process's record of the last run", () => {
  const going = (facts: Partial<RunFacts> = {}): NewWorkspaceRun => ({
    state: "going",
    facts: { example: false, python: { uv: true, pin: "3.12" }, step: "check-target", opening: false, ...facts },
    folder: facts_,
  });
  const ended = (outcome: CreateOutcome, given = false): NewWorkspaceRun => ({
    state: "ended",
    facts: { example: true, python: { uv: false, pin: null }, step: "copy-files", opening: false },
    folder: facts_,
    outcome,
    given,
  });
  const facts_ = facts();

  test("the form shows by itself for a run going, or one that ended in a failure no page was given; never for none, a made workspace, or a silent code", () => {
    assert.equal(opensByItself(null), false);
    assert.equal(opensByItself({ state: "none" }), false);
    assert.equal(opensByItself(going()), true);
    assert.equal(opensByItself(ended(failure("not-empty"))), true);
    assert.equal(opensByItself(ended(failure("not-empty"), true)), false, "given: it shows when the form is opened, not by itself");
    assert.equal(opensByItself(ended({ ok: true, workspace: "/w", example: null })), false, "the made workspace opened");
    assert.equal(opensByItself(ended(failure("made-while-quitting"))), false, "a code that shows nothing");
  });

  test("a run going is followed, worded from its own facts (without the example, uv with the pin, the last step), never the form's defaults", () => {
    const taken = formFromRun(going())!;
    assert.deepEqual(taken, { folder: facts_, example: false, python: { uv: true, pin: "3.12" }, step: "check-target", opening: false, going: true, failure: null });
    assert.equal(progressLine(taken.step, taken.example, taken.opening, taken.python), WORDS.copyingFiles, "no line about the example's repository");
    assert.equal(willBeWritten(taken.example).includes("the example"), false);
    const early = formFromRun(going({ step: null, python: null }))!;
    assert.deepEqual(early.python, { uv: false, pin: null }, "before it says which Python, the wait without the pin");
    assert.equal(progressLine(early.step, early.example, early.opening, early.python), WORDS.waitNoUv);
    const started = formFromRun(going({ step: null }))!;
    assert.equal(progressLine(started.step, started.example, started.opening, started.python), WORDS.wait.replace("<v>", "3.12"));
    assert.equal(formFromRun(going({ opening: true }))!.opening, true);
  });

  test("a run that ended in a failure shows its sentences, given or not, until the next Create; a made workspace or no run shows nothing", () => {
    const outcome = failure("not-empty");
    for (const given of [false, true]) {
      const taken = formFromRun(ended(outcome, given))!;
      assert.equal(taken.going, false);
      assert.deepEqual(taken.failure, outcomeLines(outcome));
      assert.equal(taken.example, true);
      assert.deepEqual(taken.folder, facts_);
    }
    assert.equal(formFromRun(ended({ ok: true, workspace: "/w", example: null })), null);
    assert.equal(formFromRun(ended(failure("busy"))), null);
    assert.equal(formFromRun({ state: "none" }), null);
    assert.equal(formFromRun(null), null);
  });

  test("every record that opens the form by itself is one the form can show from its first draw", () => {
    const records: (NewWorkspaceRun | null)[] = [
      null,
      { state: "none" },
      going(),
      going({ step: null, python: null }),
      going({ opening: true }),
      ended(failure("not-empty")),
      ended(failure("not-empty"), true),
      ended({ ok: true, workspace: "/w", example: null }),
      ended(failure("made-while-quitting")),
      ended(failure("busy")),
    ];
    for (const record of records) {
      if (opensByItself(record)) assert.notEqual(formFromRun(record), null, `${JSON.stringify(record)} opens the form but shows nothing`);
    }
  });

  test("opened by itself for a run going, the form shows it going from its first draw, controls off, and asks once more", () => {
    const run = going();
    const atOpen = formAtOpen(run);
    assert.deepEqual(atOpen.shown, formFromRun(run));
    assert.equal(atOpen.shown!.going, true, "its controls off, its dialog not closable, from the first draw");
    assert.equal(atOpen.ask, true, "an end that came before the form listened is only in the record");
  });

  test("opened by itself for a failure, the form shows it from its first draw and does not ask: the opener's ask gave it, and this draw shows it", () => {
    const outcome = failure("not-empty");
    const atOpen = formAtOpen(ended(outcome));
    assert.equal(atOpen.shown!.going, false, "its controls on");
    assert.deepEqual(atOpen.shown!.failure, outcomeLines(outcome));
    assert.equal(atOpen.ask, false, "no second ask that could find the failure given and draw something else");
  });

  test("opened by a person (nothing handed), the form shows nothing from the record yet and asks, as it always has", () => {
    assert.deepEqual(formAtOpen(null), { shown: null, ask: true });
  });

  test("a form following a run gets its controls back when the record's answer fails, says none, or the run made its workspace", () => {
    const following = formFromRun(going())!;
    for (const answer of [null, { state: "none" } as const, ended({ ok: true, workspace: "/w", example: null }), ended(failure("busy"))]) {
      const now = followedRun(following, answer);
      assert.equal(now.going, false, `${JSON.stringify(answer)}: the controls come back`);
      assert.equal(now.failure, null, `${JSON.stringify(answer)}: no failure`);
      assert.deepEqual(now.folder, following.folder, "the rest as it was shown");
      assert.equal(now.example, following.example);
    }
  });

  test("a form following a run shows it as the record's answer says: still going, or ended in its failure", () => {
    const following = formFromRun(going())!;
    const still = followedRun(following, going({ step: "copy-files" }));
    assert.equal(still.going, true);
    assert.equal(still.step, "copy-files", "the step the record has now");
    const outcome = failure("not-empty");
    const failed = followedRun(following, ended(outcome));
    assert.equal(failed.going, false);
    assert.deepEqual(failed.failure, outcomeLines(outcome));
  });
});

describe("S6: Home with no projects", () => {
  test("the line names the root agent and an example", () => {
    assert.equal(noProjectsLine(), "No projects yet. Ask the root agent to start one, for example: Start a project called …");
  });
});
