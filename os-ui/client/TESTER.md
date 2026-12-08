# SuperResearch OS: a sheet for testers

SuperResearch OS is a desktop app that opens a research folder, called a workspace, and lets you
talk to your own Claude Code or Codex about it. You are asked to install it, make a workspace with
the example project nanochat_cpu, have the agent run the example, and report what you saw.

## Before you start

- [uv](https://docs.astral.sh/uv/getting-started/installation/)
- [Git](https://git-scm.com/downloads), version 2.45 or later
- [Claude Code](https://docs.claude.com/en/docs/claude-code/setup) or
  [Codex](https://developers.openai.com/codex/cli), installed and signed in
- bash: macOS and Linux have it; on Windows it comes with Git for Windows
- A network connection (the example downloads about 0.4 GB) and about 1 GB of free disk

The app has no model of its own: the agent's work runs on **your own** Claude Code or Codex plan.

## Install and open

- **macOS** (`.dmg`): open it, drag SuperResearch OS to Applications, and open the app. The first
  time, macOS blocks it (it is not notarized): in **System Settings → Privacy & Security**, click
  **Open Anyway**. If macOS says the app is damaged, run this once in Terminal:
  `xattr -dr com.apple.quarantine "/Applications/SuperResearch OS.app"`
- **Windows** (`.exe`): run it. It is not signed, so Windows may warn you: click **More info**,
  then **Run anyway**.
- **Linux**: on Ubuntu or Debian, prefer the `.deb`: `sudo apt install ./FILE.deb` (FILE is the
  file's name). The `.AppImage` needs `sudo apt install libfuse2t64` on Ubuntu 24.04; then
  `chmod +x` it and run it.

## The steps

Steps 4 to 8 are the least tested part: they depend on your own agent, and the example has been
timed only on Windows. Where the screen differs from "you should see", please note it.

1. Open the app. You should see **Start with a workspace** and, under **Prerequisites**, a row per
   thing it needs; Claude Code and Codex read "Checked once a workspace is open." for now.
2. Click **New workspace…**, then **Choose…**. In "Choose a folder for the new workspace", make a
   new folder (in Documents, say) and choose it.
3. Leave the box "Add the example project nanochat_cpu (…)" ticked and click **Create**. You
   should see "Starting Python…", then "Making the example's repository…" and "Copying files…"
   (the first time can take a minute), then the new workspace on **Home**, with a card for
   nanochat_cpu.
4. At the top of Home is the **Root agent** box. Click **Open conversation** in it. In the text
   field ("Message Claude Code (Enter to send, Shift+Enter for a new line)"), type this and press
   Enter: `Run the nanochat_cpu example and report how it went.`
   With Codex: first pick **Codex** beside "via", and add `Use Codex for the run.` to the sentence.
5. The agent should say what it will hand to the project's own agent. If it asks whether to go
   ahead, answer `yes`. It should then start the run and tell you so in a few lines.
6. The run goes on in the background. To follow it, click **Open workspace** on the nanochat_cpu
   card, then **Conversations** above the conversation on the left: it shows "running", then "ok"
   (or "failed"). Measured once, on one Windows 11 PC, the example took 2 min 57 s, plus the
   agent's own work. If the app is in the background, a notification says "Agent turn finished".
7. Then go to **Home** and ask: `How did the nanochat_cpu run go?` It should check the run itself
   and report which files changed and whether each goal was met. If it asks whether you accept
   the result, answer as you wish.
8. See it yourself in nanochat_cpu: open the run under **Conversations**. Its last line starts
   "done ·" with the seconds it took; the line under it starts "ended on" and says what changed.
   The **Code** tab's **Files** shows `Code/` (the run should write `Code/results/`); **Changes**
   lists commits; the run is told to leave commits to you, so you should see the example's one.

## If something is in the way

- **Settings** (bottom of the list on the left, or **Help → System and Prerequisites**) marks each
  thing the app needs "ok", "check", "missing" or "error"; click a row for details and, if needed,
  **How to install**. **Check again** looks again. The first page shows the same rows.
- Without a usable Git, **New workspace…** stays disabled and the page says "Git is needed for
  projects and runs. Install it, then Check again." (for an older Git, a sentence ending
  "SuperResearch OS needs Git 2.45 or later. Install a newer Git, then Check again.").
- **Help → Show Log File** shows the app's log, `main.log`, in your file manager. It names
  folders on your computer, but holds no messages, keys, or file contents.

## What to send back

Write to the person who sent you the installer and this sheet, with:

1. The step (its number above) where something went wrong or looked different.
2. What the screen said, word for word (a screenshot helps).
3. The log file, `main.log` (**Help → Show Log File**).
4. Your system and its version (for example, Windows 11 or macOS 15).
5. How long the run took (its "done ·" line, or your clock).
