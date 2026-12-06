import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, test } from "node:test";
import { pythonOutcome, pythonTable, situations, specialRows, TABLE_HEADER } from "./newWorkspacePython.ts";

/** The client README's table under "New workspace": the header line and the lines that follow it. */
function readmeTable(): string[] {
  const readme = readFileSync(new URL("../../../client/README.md", import.meta.url), "utf8").split(/\r?\n/);
  const at = readme.indexOf(TABLE_HEADER);
  assert.ok(at >= 0, "the client README has the table's header");
  const lines: string[] = [];
  for (let i = at; i < readme.length && readme[i]!.startsWith("|"); i++) lines.push(readme[i]!);
  return lines;
}

describe("New workspace: which Python runs, by what is on the machine (the client README's table)", () => {
  test("the README's table is this module's, row for row", () => {
    assert.deepEqual(readmeTable(), pythonTable());
  });

  test("sixteen combinations, each once", () => {
    const keys = situations().map((s) => JSON.stringify(s));
    assert.equal(keys.length, 16);
    assert.equal(new Set(keys).size, 16);
  });

  test("with uv the check runs nothing and says ready; Create fetches only when uv finds the pin nowhere, its own or on PATH, and a fetch that cannot reach the network is fetch-failed", () => {
    for (const s of situations().filter((x) => x.uv)) {
      const o = pythonOutcome(s);
      assert.deepEqual({ ready: o.ready, blocker: o.blocker }, { ready: true, blocker: null }, JSON.stringify(s));
      assert.equal(o.row, "ok · uv with Python 3.12 (.python-version)");
      if (s.managed) assert.match(o.create, /^find names uv's own Python 3\.12/);
      else if (s.pathPython) assert.match(o.create, /runs the Pythons on PATH \(on Windows, those in the registry too\) to ask and names one; no fetch/);
      else if (s.network) assert.match(o.create, /uv's "No interpreter found", matched with uv's colour removed\); uv python install fetches 3\.12/);
      else assert.equal(o.create, 'fetch-failed: "uv could not fetch Python 3.12. Check your internet connection, then try again."');
    }
  });

  test("after the sixteen: Windows's registry, reasoned from uv's documentation and not run; the person's own only-system, reasoned from uv's help and the fake uv and not run", () => {
    const [windows, ownPreference] = specialRows();
    assert.equal(specialRows().length, 2);
    assert.match(windows!.cells[2], /Windows registry/);
    assert.match(windows!.outcome.create, /on Windows uv also looks in the registry \(PEP 514\) and names the registered one; no fetch/);
    assert.equal(windows!.outcome.evidence, "reasoned from uv's documentation, not run");
    assert.match(ownPreference!.outcome.create, /^with your own UV_PYTHON_PREFERENCE=only-system \(or UV_NO_MANAGED_PYTHON\): find .*; uv python install fetches 3\.12; find passes over it again; did-not-start$/);
    assert.equal(ownPreference!.outcome.evidence, "reasoned from uv's help and the fake uv, not run");
    for (const row of specialRows()) assert.deepEqual({ ready: row.outcome.ready, blocker: row.outcome.blocker }, { ready: true, blocker: null });
    assert.equal(pythonTable().length, 2 + 16 + 2);
  });

  test("without uv the Python on PATH decides: there, it starts; not there, no-python, and nothing is ready", () => {
    for (const s of situations().filter((x) => !x.uv)) {
      const o = pythonOutcome(s);
      assert.equal(o.ready, s.pathPython, JSON.stringify(s));
      assert.equal(o.blocker, s.pathPython ? null : "no-python");
    }
  });
});
