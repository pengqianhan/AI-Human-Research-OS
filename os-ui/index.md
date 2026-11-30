# SuperResearch OS UI

SuperResearch OS interface: the read-only browser view, the desktop client, and its plugins.

* [README.md](README.md) - Purpose, launch commands, architecture, and follow-up queue.
* [DESIGN.md](DESIGN.md) - Settled interaction and visual design decisions.
* [frontend/](frontend/README.md) - Vite, React, and TypeScript implementation.
* [generator/](generator/README.md) - Read-only repository state generator.
* [client/](client/README.md) - Electron desktop client for macOS, Windows, and Linux.
* [workspace-template/](workspace-template/README.md) - What a new workspace gets, `new_workspace.py` that makes one (the command-line twin of the app's New workspace), and the check CI runs on it.
* [mockups/step1/](mockups/step1/c-document.html) - The clickable layout mockup the Human Owner chose for step 1 of the desktop repositioning.
* [mockups/step3/](mockups/step3/workspace.html) - The clickable mockup of step 3's screens (Welcome, New workspace, run commits), with alternatives and failure states to choose from.
* [mockups/step3/rename.html](mockups/step3/rename.html) - The mockup for renaming the app to SuperResearch OS, on one page without script: the wordmark, new or redrawn logo files, where the name shows in the app, and the sentences that could go either way.
* [PLUGINS.md](PLUGINS.md) - Working design for the plugin registry, the manifest, the Code and Paper view plugins, and step 2's Skeleton, Assets, and Idea views (all three built).
