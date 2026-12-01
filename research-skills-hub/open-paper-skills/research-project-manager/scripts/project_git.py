"""Guarded Git for research-project-manager: which Git, a project's empty repository, and one read.

    locate(workspace)                         -> (command, "") or (None, reason)
    init_project(command, folder, projects)   -> "" or reason
    tracked_count(command, workspace, rel)    -> (count, "") or (None, reason)
    make_empty_repository(folder)             -> "" or what was in the way

Every Git command here runs under the guards below, named beside the line that
enforces them. No Git runs `init`: the project's empty repository is written by
Python (make_empty_repository) as a guarded `git init` writes it, so that no Git
reads a .git someone else may have planted where it is made (see "The empty
repository"). Git is still found and held to MIN_GIT first. Nothing commits,
runs `git add`, or writes a name or an email. Git's stderr is kept,
capped, for the caller's `log` only; what the user reads is a fixed text.

The twin of os-harness/git_state.py (which Git, the environment, the guard
arguments, the deadline, fixed reasons). The skill is installed by link or
copy into other folders, so it cannot import the harness: the two are
reimplementations of one design, and a change to either is made to both.
git_state.py has the same rules for which Git (item 2: on macOS the
developer folder's Git, never the /usr/bin/git shim, and the probe run with
Git's environment), the environment (item 7: the program-choosing variables
and xcrun_* dropped), and the runner (item 8: the deadline held against a
held pipe, the group killed after its leader exits); item 2's PATH
concession and item 8's group-kill concession hold for both.

The security review of os-build/step3-split-and-git.md §5.6, one line per item.
Every claim was made by removing that guard alone on a scratch copy of this
skill and running both test files (rounds 2 and 3 of the review); a test named
is one that failed then. "Pinned by the argv test only" means only a test that
compares the command line or the environment to a list failed. "Second
layer" means no test failed; the reason it stays is given. "Outcome check"
names a test that shows nothing hostile happened without exercising a guard.
"No longer reached" marks a guard of the Git init, which no Git runs now: the
empty repository is Python's (make_empty_repository). Its own rules, each
removed alone, fail a named EmptyRepositoryTest case (shown when the init moved
to Python), except where two layers hold: a .git file or link (the exclusive
mkdir, then the open that follows no link), and a link at a file's name
(O_EXCL refuses it before O_NOFOLLOW, which no test can fail on alone); and the
Windows-only steps (symlinks written false, .git hidden), which only a Windows
row's EmptyRepositoryTest shows, by comparing with Git for Windows.
 1. Which repository. Nothing is written on a path inside the workspace but the
    final rename: the empty repository is written by Python in a private folder
    beside the workspace, and the .git is moved into the project folder. No Git
    is given a path for it. What that closes and what it does not is item 10's claim.
    The project folder is pinned by a no-follow descriptor chain
    (InitTest.test_a_linked_folder_is_refused) and must be the folder the caller
    checked (PinnedInitTest.test_the_folder_checked_is_the_folder_inited; adopt
    passes it: test_a_folder_replaced_after_adopts_checks_is_not_inited). A .git
    in any case, listed once (test_a_listing_that_changes_between_reads_is_read_
    once), is refused just before the rename (RaceTest.test_a_git_link_file_or_
    folder_placed_during_the_init); the same check before the init is a second
    layer (the later one refuses the same; this one spares the write).
    The private folder goes beside the workspace only (PrivatePlaceTest.test_
    the_private_folder_is_made_beside_the_workspace); when the workspace's
    parent cannot hold it, nothing is made anywhere and nothing is written
    (test_no_private_folder_when_beside_cannot_hold_it), and a TMPDIR, TEMP, or
    TMP naming a folder inside the workspace, however spelled, changes nothing
    (test_a_tmpdir_inside_the_workspace_changes_nothing). The parent is taken
    only when it is not the root nor below it by identity, and the path Git is
    given names it (test_the_parent_is_taken_only_as_the_rule_says), and when it
    is on the project's file system (test_no_private_folder_on_the_projects_
    file_system); the walk up that decides "below the root" counts as inside
    when it has not reached the top within WITHIN_DEPTH folders (test_a_walk_
    up_too_deep_to_finish_counts_as_inside); the dry run's answer,
    private_base, takes the same rule and "writable from here" (test_the_dry_
    run_answer_follows_the_same_rule). The private folder is opened following
    no link right after it is made (test_the_private_folder_swapped_for_a_link_
    after_it_is_made_is_refused). A private folder whose `w` cannot be made is
    removed and its descriptor closed (test_a_private_folder_whose_w_cannot_
    be_made_is_removed); `w` is opened relative to it, following no link,
    before the write, and the write, the check, and the rename go through that
    descriptor; by path, `w`'s kind is looked at before the write and again
    after it (test_w_swapped_for_a_link_before_or_after_the_write), and a link
    swapped in after a look is followed: before the write it takes the whole
    write into the link's target, which the look after refuses (private-changed)
    but does not take back (conceded, as below); a rename
    refused with EXDEV is the
    no-private-folder outcome
    (test_a_rename_across_mounts_is_the_no_private_folder_outcome). Second layer
    there: the identity check before the private folder is removed (it keeps
    cleanup from deleting a folder put in its place).
    The .git counts as this call's from before the rename (test_an_interrupt_
    as_the_rename_completes_takes_the_git_back_out); the .git placed must be the
    one made (test_a_git_that_is_not_the_one_moved_in_is_left_alone), the name
    must still be the pinned folder (RaceTest.test_the_project_folder_swapped_
    for_a_link), and cleanup removes only the .git it moved in (test_cleanup_
    removes_only_the_git_it_moved_in), also on an interrupt (test_an_interrupt_
    after_the_move_takes_the_git_back_out, test_an_interrupt_right_after_the_
    rename_takes_the_git_back_out).
    The clean-init check where the .git lands decides (test_what_lands_is_
    checked_again_where_it_landed); the same check in the private folder is a
    second layer, an early exit. Its rules, each alone (CleanInitTest.test_
    anything_else_is_refused; RaceTest.test_a_config_or_a_repository_planted_
    after_git_is_refused): entries by name and by kind, none missing; HEAD
    exactly the ref to main; files of one name; config of one [core] section,
    Git's line shape, allowed keys and values, no key twice, and the required
    keys. (RaceTest's plant now goes into what Python wrote, after the write.)
    Each file is opened without blocking and confirmed by fstat to be
    the one the walk looked at (CleanInitTest.test_a_fifo_swapped_in_during_
    the_walk_does_not_block: a FIFO with no writer put in its place would hold
    the check). Second layers there: the size rule (the read itself stops one
    byte past the cap, and a file over it fails HEAD's exact match or the
    config rules anyway), the final-newline and ASCII rules (a value cut short,
    or a byte outside ASCII, fails the value rule anyway), the read's
    O_NOFOLLOW (a link swapped in opens another file, which the fstat refuses,
    or the file looked at), and the check that what lands is the .git moved in
    (the identity check right after the rename refuses it first). The init's
    --object-format=sha1, --ref-format=files, --git-dir, and --work-tree: no
    longer reached (a core.worktree line in what was written is refused by the
    check: test_a_work_tree_elsewhere_writes_core_worktree_and_is_refused). The path form's
    real-path rule (test_the_path_form_refuses_a_linked_spelling); its device
    check on the private folder's place is a second layer (another device makes
    the rename fail with EXDEV, the same no-private-folder outcome); and
    remove_folder's identity check (test_remove_folder_removes_only_the_folder_
    it_was_told). Windows has no directory descriptors, so there the same
    steps run by path with the checks before and after: the swap is not closed
    on Windows, and nothing here has run on Windows.
 2. Which Git: absolute PATH entries (WhichGitTest.test_only_absolute_entries_
    outside_the_workspace), outside the workspace (and HostileCliTest.test_
    planted_git), not the macOS stub (test_the_macos_stub_is_not_git), the
    floor (FakeGitTest.test_git_older_than_the_floor), the stub probe run with
    Git's environment (RunnerTest.test_the_stub_probe_runs_with_gits_
    environment) and within the lookup's deadline (RunnerTest.test_the_probe_
    is_bounded_by_the_deadline); second layer, the probe's output cap (an
    answer longer than SMALL_CAP is not one path, and the one-line rule, or the
    resolve of a path that long, refuses it anyway). On macOS the shim /usr/bin/git, which runs what an xcrun cache
    in the temporary folder names, is never run: the Git run is the real path of
    <xcode-select -p>/usr/bin/git, taken only as developer_git says (WhichGitTest.
    test_the_shim_is_never_run_the_developer_folders_git_is; RunnerTest.test_a_
    poisoned_xcrun_cache_does_not_choose_the_git). PATH itself is trusted:
    the shim is known by its path and real path, so a PATH entry that spells
    /usr/bin in another case on a case-folding volume, or holds a copy of the
    shim, is not recognised as it (conceded; whoever sets PATH can name any
    program as git). Likewise conceded: the rule that the Git found lies
    outside the workspace compares resolved paths as strings, so on a
    case-folding volume a PATH entry spelling a folder inside the workspace in
    another case is not recognised as inside, and an entry in a folder the
    expected writer can write (a temporary folder) is accepted like any other.
 3. Configuration. The empty repository reads no config and no environment:
    HostileCliTest.test_the_repository_takes_nothing_from_a_hostile_setting (an
    outcome check of the write, under every hostile setting at once, each shown
    live by its control on a plain init). The init's --template=,
    --initial-branch=main, and -c core.hooksPath=/dev/null: no longer reached.
    GIT_CONFIG_GLOBAL=/dev/null: its tests were the init's (hostile-HOME tests,
    replaced by that one), and it still matters for --version: without it, a
    global config naming trace2.eventTarget makes --version write that file
    (shown on Apple Git 2.54 and Git 2.55 by the review); held by
    os-ui/workspace-template/tests/test_git.py's OutcomeTest.test_a_hostile_
    home_and_environment_change_nothing. For ls-files it is not re-derived.
    -c core.fsmonitor=false: TrackedTest.test_hostile_workspace_config.
    GIT_CONFIG_NOSYSTEM=1: pinned by the argv test only (no test can plant a
    system config without writing outside its folder); it stays as the second
    wall the design asks for. GIT_ATTR_NOSYSTEM=1 is held by the pin only
    (CommandTest.test_environment): ls-files
    --cached reads no attributes, but new_workspace.py's `git archive` of the
    example does, and a system attributes file could change what it gives
    (refused as example-converted) or name a filter. -c core.attributesFile=
    /dev/null: test_example.ArchiveRuleTest.test_the_sources_attributes_file_
    is_not_read (the source's own config naming one makes the archive drop a
    file). Signing: not applicable, nothing here commits.
 4. What gets committed: not applicable; nothing is committed or added, so no
    file, link, size, or .env is staged. Every HostileCliTest asserts no commit.
 5. Identity: the empty repository holds none, whatever a config names: an
    outcome check, HostileCliTest.test_the_repository_takes_nothing_from_a_
    hostile_setting (byte for byte). The check after the write refuses any
    section but [core] (CleanInitTest, as in 1).
 6. Concurrency: by instruction only. SKILL.md tells the root agent to check
    the Write Lease (`H sessions --json`) before adopt; this file reads no
    harness session.
 7. Environment. The GIT_* drop, for --version and ls-files:
    HostileCliTest.test_env_git_trace. DEVELOPER_DIR, SDKROOT,
    TOOLCHAINS, xcrun_* in any case, DYLD_*, LD_*: RunnerTest.test_variables_
    that_choose_the_program_are_dropped, and on macOS, test_developer_dir_does_
    not_choose_the_git. GIT_GRAFT_FILE and GIT_ALLOC_LIMIT: held by the pin
    only (CommandTest.test_environment); ls-files --cached reads no grafts and
    allocates little; kept as the twin has them. -c core.autocrlf=false and -c core.longpaths=true: pinned
    by the argv test only; line endings and Windows long paths do not apply to
    a read of the index.
 8. Bounds. One deadline per Git operation (FakeGitTest.test_the_deadline_
    bounds_the_lookup, TrackedTest.test_a_config_that_hangs_...); the init runs
    no Git and has none (FakeGitTest.test_the_init_runs_no_git); its own
    process group, killed at the deadline (RunnerTest.test_a_git_past_the_
    deadline_is_killed_with_its_group) and even after its leader exits
    (test_a_child_left_holding_the_pipe_is_killed_with_the_group); a pipe held
    open by a child out of reach does not hold the call (test_a_grandchild_
    holding_the_pipe_does_not_hold_the_call). Conceded: the group kill after the
    leader has been reaped can, if the group is empty by then and its id reused
    within the grace, signal an unrelated group of the same user; a wait that
    does not reap (os.waitid with WNOWAIT) is not in Python 3.12 on macOS.
    Conceded too: a process that Git's child started in a session of its own
    is not in the group and outlives the operation (which still ends within
    the deadline and the grace); under the guards Git starts no program, so
    only a Git named by the trusted PATH could start one.
    SMALL_CAP, STDERR_CAP, TOKEN_CAP:
    FakeGitTest.test_the_version_output_is_capped, test_stderr_is_capped,
    test_entry_cap; an ls-files entry cut without its NUL is refused
    (test_entry_cap). --no-lazy-fetch, --no-replace-objects, --no-optional-locks,
    --literal-pathspecs, and -c protocol.allow=never: pinned by
    the argv test only (nothing ls-files --cached does fetches, reads a
    replaced object, writes an index, or reads a pattern; a project name cannot
    hold pathspec magic); kept as the twin has them.
 9. Twin: new and adopt run every Git command through this file, and only
    --version and ls-files; none is given a project's or a private folder's
    path, nor an existing project's .git. RecordingGitTest.
10. Threat model. The project folder (an agent may write its .gitattributes or
    .git, or swap the folder during the init), the user's HOME, and the
    environment are hostile inputs; PATH is trusted. The workspace's
    .git/config is the user's own repository, read once with the same guards
    (TrackedTest.test_hostile_workspace_config); a hostile one can make the
    read fail or time out, which refuses adopt, but cannot run a program
    through it. The .git is taken only as a clean guarded init writes it (entries,
    HEAD, config keys and values; see "What a clean guarded init writes"), read
    once where it lands; a writer in the workspace can change it a moment after
    that check, as it can any file of the project.
    The writer to expect: a project agent that can write the workspace and the
    temporary folders (os-harness's workspace mode starts Codex with its sandbox
    set to "workspace-write", adapter_codex.py; Codex's configuration reference
    lists $TMPDIR and /tmp as writable roots of that mode unless excluded, and
    the adapter excludes neither). That writer can write the xcrun cache in the
    temporary folder, which picks the program the macOS /usr/bin/git shim runs,
    so the shim is never run (item 2). The claim:
    - closed by construction against that writer, because the repository is
      written only in a folder that writer cannot write: the private folder,
      made beside the workspace in the folder that holds it, and nowhere else.
      No Git runs an init, so none reads a .git planted there. The premise is
      that the folder holding the workspace is not one that writer can write.
    - Conceded: a workspace kept directly in a folder that writer can write (a
      temporary folder) is not covered. There it could make Git write an empty
      repository into another folder (299 of 300 races with the racer watching
      that folder, round 3, against the Git init). Against the write by
      descriptors the second review ran it: `w` swapped for a link once it
      appeared, 20 of 20 tries on each of two Gits; the init passed with a
      correct .git, the victim stayed empty, and the write followed `w`'s
      descriptor into the folder the racer had renamed `w` to, from where the
      .git was renamed into the project. By path
      (Windows) a link it swaps in for `w` before the write takes the whole
      write into the link's target, refused afterwards and left there
      (PrivatePlaceTest.test_w_swapped_for_a_link_before_the_write_by_path).
      It can change the new .git after the check. A hook named in a .git it planted there no longer
      runs: no Git runs the init.
    - Such a writer can still read the private folder. A descriptor it opened
      there gave it, after the rename, only what its path rights already gave,
      and no earlier: run on macOS under a sandbox-exec profile that denies
      writes outside a workspace and a temporary folder (every write into the
      private folder refused; 300 timed runs, each write after the rename
      caught by the check where the .git lands; another workspace's agent
      refused throughout). Not run under Codex's own sandbox or on Linux,
      where Codex confines with Landlock.
    - A writer in the workspace can make an init fail (a .git put there first,
      an entry in the way of the write, or a write into the new one before the
      check); it cannot make one pass.
    - A process with the user's full file access (a `full`-mode agent, any
      unconfined program) needs no race and is out of scope.
    Conceded: whoever can rewrite the workspace's .git/index can
    hide tracked files from adopt's read (they own the workspace repository
    already); a workspace that sits inside another Git repository is not
    detected (the ignore line and the tracked check concern the workspace root
    only); `new`'s template copy follows links in the template, as before.
"""

from __future__ import annotations

import os
import errno
import re
import secrets
import shutil
import signal
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple

# The harness's floor (git_state.MIN_GIT): --no-lazy-fetch is 2.45, and a project
# made here must be one the harness can read. --initial-branch is 2.28.
MIN_GIT = (2, 45)
DEADLINE = 10.0  # seconds for one operation (lookup, init, or read), every command in it included
KILL_GRACE = 1.0  # seconds to reap a Git killed at the deadline, and again for its pipes
SMALL_CAP = 4 * 1024  # bytes of stdout from --version and init
TOKEN_CAP = 8 * 1024  # bytes in one ls-files entry; a longer one fails the read
STDERR_CAP = 16 * 1024  # bytes of Git's stderr kept for `log`
BRANCH = "main"  # the initial branch, since the user's init.defaultBranch is not read
DEV_NULL = "/dev/null"  # literally, on every platform, as the twin's DEV_NULL
NO_WINDOW = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
VERSION = re.compile(r"^git version (\d+)\.(\d+)")

# The fixed reasons, and what the user reads for each.
REASONS = {
    "git-not-found": "no Git was found in an absolute PATH entry outside the workspace "
                     "(the macOS Command Line Tools stub does not count)",
    "git-too-old": f"the Git found is older than {MIN_GIT[0]}.{MIN_GIT[1]}",
    "timed-out": f"Git did not finish within {DEADLINE:g} seconds",
    "failed": "Git failed",
    "not-project-folder": "the folder is not a real folder directly under projects-folder/ (it, or a folder above it, is a link)",
    "git-exists": "the folder already has a .git",
    "git-file-or-link": ".git is a file or a link, which points at a repository elsewhere",
    "refused": ".git holds a commondir file, which names another repository's config",
    "no-private-folder": "the folder that holds the workspace is not writable from here, or is on another file system",
    "moved": "the project folder was moved or replaced while Git ran",
    "moved-git-left": "the project folder was moved while Git ran, and the .git this run moved into it could not be removed",
    "not-moved-in": "the new .git could not be moved into the project folder (a .git appeared there, or the folder refused it)",
    "replaced": "the .git now in the project folder is not the one this run made",
    "not-clean": "the new .git holds what a clean init does not write",
    "private-changed": "the private folder the init ran in was changed while Git ran",
    "not-clean-git-left": "the new .git holds what a clean init does not write, and it could not be removed",
}
LEAVES_GIT = frozenset({"moved-git-left", "replaced", "not-clean-git-left"})  # after these, a .git is still there

Log = Callable[[str], None]
Probe = Callable[[List[str], float], Optional[str]]  # what xcode-select -p printed, or None when it failed
SHIM = "/usr/bin/git"  # macOS: a shim that runs the program its xcrun cache names; never executed here


def _quiet(line: str) -> None:
    """The default log: Git's stderr is never printed."""


def chooses_the_program(key: str) -> bool:
    """A variable that decides which program runs as `git` behind a path find_git accepted, or one that
    xcrun reads: DEVELOPER_DIR, SDKROOT, and TOOLCHAINS (which xcode-select and xcrun follow), xcrun_* in
    any case (xcrun_db names the cache that maps a tool to a program; no xcrun the Git run here might start
    is steered), and DYLD_* (macOS) and LD_* (Linux), which make the dynamic loader load code into it.
    PATH itself is trusted: find_git takes the first absolute entry outside the workspace, as review item 2
    allows."""
    key = key.upper()
    return key in ("DEVELOPER_DIR", "SDKROOT", "TOOLCHAINS") or key.startswith(("XCRUN_", "DYLD_", "LD_"))


def git_env(inherited: Optional[Mapping[str, str]] = None) -> Dict[str, str]:
    """The environment every git command here gets (the twin's git_env)."""
    source = os.environ if inherited is None else inherited
    env = {key: value for key, value in source.items()
           if not key.upper().startswith("GIT_")  # every GIT_* dropped
           and not chooses_the_program(key)}  # nor what picks the program behind an accepted git path
    env["GIT_CONFIG_NOSYSTEM"] = "1"  # no system config
    env["GIT_CONFIG_GLOBAL"] = DEV_NULL  # no global config: no init.templateDir, init.defaultBranch, hooks, or user
    env["GIT_ATTR_NOSYSTEM"] = "1"  # no system attributes
    env["GIT_GRAFT_FILE"] = DEV_NULL  # no info/grafts
    env["GIT_ALLOC_LIMIT"] = "256m"  # no single heap allocation over 256 MiB
    return env


def guard_args(git_dir: Path, work_tree: Path) -> List[str]:
    """Before the subcommand, on every git call that names a repository."""
    return [
        f"--git-dir={git_dir}",  # no discovery: only this .git, never a repository above it
        f"--work-tree={work_tree}",  # and core.worktree is overridden
        "--no-lazy-fetch",  # a partial clone's missing object fails instead of starting a fetch
        "--no-replace-objects",
        "--no-optional-locks",  # no index refresh written
        "--literal-pathspecs",  # a path is a path
        "-c",
        "protocol.allow=never",  # every transport refused
        "-c",
        "core.fsmonitor=false",  # no fsmonitor hook or daemon (reading an index would start one)
        "-c",
        f"core.hooksPath={DEV_NULL}",  # no hook found in the hooks folder (a hook named in a config is not stopped)
        "-c",
        f"core.attributesFile={DEV_NULL}",  # no global attributes file
        "-c",
        "core.autocrlf=false",  # line-ending conversion off
        "-c",
        "core.longpaths=true",  # Git for Windows reads paths over 260 characters (ignored elsewhere)
    ]


def init_command(git: Sequence[str], folder: Path) -> List[str]:
    """The guarded `git init` whose result make_empty_repository writes. Nothing here runs it: it is the command
    the tests run with a real Git to hold the two equal."""
    return [
        *git,
        *guard_args(folder / ".git", folder),
        "init",
        "--quiet",
        "--template=",  # empty: no template copied, so no hooks from init.templateDir or GIT_TEMPLATE_DIR
        "--object-format=sha1",  # pinned (2.45 has both): the accepted set stays the same when Git's defaults change
        "--ref-format=files",
        f"--initial-branch={BRANCH}",
    ]


def ls_files_command(git: Sequence[str], workspace: Path, rel: str) -> List[str]:
    """The one read: what the workspace's index holds under `rel` (no trailing slash, so a gitlink matches)."""
    return [*git, *guard_args(workspace / ".git", workspace), "ls-files", "-z", "--cached", "--", rel]


# --- Which Git ---------------------------------------------------------------


def is_executable(path: str) -> bool:
    try:
        return os.path.isfile(path) and (os.name == "nt" or os.access(path, os.X_OK))
    except OSError:
        return False


def real_path(path: str) -> Optional[str]:
    try:
        return str(Path(path).resolve(strict=True))
    except (OSError, RuntimeError):
        return None


def xcode_select(command: List[str], timeout: float) -> Optional[str]:
    """What `xcode-select -p` prints (the developer folder), or None when it fails or prints more than a
    path could be; tests replace it. It reads a link owned by root, and runs with Git's environment, so
    DEVELOPER_DIR, which it would print instead, is dropped."""
    try:
        done = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              timeout=timeout, env=git_env())
    except (OSError, subprocess.TimeoutExpired):
        return None
    if done.returncode != 0 or len(done.stdout) > SMALL_CAP:
        return None
    return done.stdout.decode("utf-8", "replace")


def developer_git(answer: Optional[str], exists: Callable[[str], bool], real: Callable[[str], Optional[str]],
                  within: Callable[[str], bool]) -> Optional[str]:
    """The Git to run in place of the shim: `<developer folder>/usr/bin/git`, for the folder `xcode-select -p`
    printed, as its real path. Accepted only when the answer is one line holding an absolute path, and the
    Git under it is a regular executable file whose real path is outside the workspace and is not the shim
    itself; None (git-not-found) for anything else."""
    if answer is None:
        return None
    lines = answer[:-1].split("\n") if answer.endswith("\n") else answer.split("\n")
    if len(lines) != 1 or not lines[0].startswith("/") or "\0" in lines[0] or "\r" in lines[0]:
        return None
    candidate = lines[0].rstrip("/") + "/usr/bin/git"
    resolved = real(candidate)
    if resolved is None or resolved == SHIM or not exists(resolved) or within(candidate):
        return None
    return resolved


def find_git(
    env: Optional[Mapping[str, str]] = None,
    outside: Sequence[str] = (),
    platform: str = sys.platform,
    exists: Callable[[str], bool] = is_executable,
    real: Callable[[str], Optional[str]] = real_path,
    probe: Probe = xcode_select,
    timeout: float = DEADLINE,
) -> Optional[str]:
    """The git to run (the twin's find_git): absolute PATH entries only; on Windows
    only git.com or git.exe; never one whose real path lies in a folder of
    `outside`. On macOS the shim /usr/bin/git (by real path) is never run: the
    Git run in its place is the developer folder's (developer_git), and without
    one (the Command Line Tools stub) there is none."""
    source = os.environ if env is None else env
    windows = platform == "win32"
    key = next((k for k in source if (k.upper() == "PATH" if windows else k == "PATH")), None)
    entries = (source.get(key) or "").split(";" if windows else ":") if key else []
    if windows:
        entries = [e[1:-1] if len(e) > 1 and e.startswith('"') and e.endswith('"') else e for e in entries]
        absolute = re.compile(r"^(?:[A-Za-z]:[\\/]|\\\\[^\\])")
        entries = [e for e in entries if absolute.match(e)]  # absolute PATH entries only
    else:
        entries = [e for e in entries if e.startswith("/")]  # absolute PATH entries only

    def fold(path: str) -> str:
        return path.lower() if windows else path

    sep = "\\" if windows else "/"
    roots = [fold(real(root) or root) for root in outside]

    def within(path: str) -> bool:
        resolved = real(path)
        if resolved is None:
            return True  # a path that cannot be resolved counts as inside, so it is not used
        resolved = fold(resolved)
        return any(resolved == r or resolved.startswith(r.rstrip("\\/") + sep) for r in roots)

    names = ["git.com", "git.exe"] if windows else ["git"]
    found = None
    for entry in entries:
        for name in names:
            candidate = entry.rstrip("\\/") + sep + name
            if exists(candidate) and not within(candidate):  # not inside the workspace
                found = candidate
                break
        if found:
            break
    if found is None:
        return None
    if platform == "darwin" and (found == SHIM or real(found) == SHIM):  # it runs what a writable cache names
        return developer_git(probe(["/usr/bin/xcode-select", "-p"], timeout), exists, real, within)
    return found


# --- Running a command within the deadline ------------------------------------


class _Stop(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _kill_tree(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
    else:
        try:
            os.killpg(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def _close(stream) -> None:
    try:
        stream.close()
    except (OSError, ValueError):
        pass


class _Run:
    """One git process: stdout to `sink` as it arrives, stderr capped, killed at `until`."""

    def __init__(self, command: List[str], cwd: str, env: Dict[str, str], until: float, sink: Callable[[bytes], bool]):
        self.timed_out = False
        self.stopped = False
        self.stderr = bytearray()
        self.proc = subprocess.Popen(
            command, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            start_new_session=os.name != "nt",  # its own process group, so the kill ends all of it
            creationflags=NO_WINDOW,
        )
        out = threading.Thread(target=self._read_out, args=(sink,), daemon=True)
        err = threading.Thread(target=self._read_err, daemon=True)
        out.start()
        err.start()
        try:
            self.code = self.proc.wait(timeout=max(0.0, until - time.monotonic()))  # what is left of the deadline
        except subprocess.TimeoutExpired:
            self.timed_out = True
            self._kill()
            try:
                self.code = self.proc.wait(timeout=KILL_GRACE)
            except subprocess.TimeoutExpired:
                self.code = None
        except BaseException:
            self._kill()
            raise
        grace_end = max(until, time.monotonic()) + KILL_GRACE / 2
        for thread in (out, err):
            thread.join(timeout=max(0.0, grace_end - time.monotonic()))
        if out.is_alive() or err.is_alive():  # a pipe still held open, by a child of Git: the answer is not whole
            self.timed_out = True
            self._kill(group=True)  # the leader may be gone while its group lives on
            for thread in (out, err):
                thread.join(timeout=KILL_GRACE / 4)
        # A stream is closed by its own reader when it ends: closing one its reader still blocks on would
        # block here until the child holding the pipe exits (review finding F9).

    def _kill(self, group: bool = False) -> None:
        try:
            if os.name != "nt" and group:
                os.killpg(self.proc.pid, signal.SIGKILL)  # the group outlives its leader while a member lives
            elif self.proc.poll() is None:
                _kill_tree(self.proc.pid)
        except OSError:
            pass

    def _read_out(self, sink: Callable[[bytes], bool]) -> None:
        try:
            while True:
                chunk = self.proc.stdout.read1(65536)
                if not chunk:
                    return
                if not sink(chunk):  # an output cap: stop reading and end the process
                    self.stopped = True
                    self._kill()
                    return
        except (OSError, ValueError):
            return
        finally:
            _close(self.proc.stdout)  # a reader outliving the call closes its own stream

    def _read_err(self) -> None:
        try:
            while True:
                chunk = self.proc.stderr.read1(65536)
                if not chunk:
                    return
                room = STDERR_CAP - len(self.stderr)
                if room > 0:
                    self.stderr += chunk[:room]
        except (OSError, ValueError):
            return
        finally:
            _close(self.proc.stderr)

    def stderr_text(self) -> str:
        return " ".join(self.stderr.decode("utf-8", "replace").split())[:2000]


class _Small:
    def __init__(self):
        self.data = bytearray()

    def __call__(self, chunk: bytes) -> bool:
        self.data += chunk
        return len(self.data) <= SMALL_CAP

    def text(self) -> str:
        return self.data.decode("utf-8", "replace").strip()


class _Count:
    """Counts NUL-terminated entries as they stream; keeps nothing but the count and one partial entry."""

    def __init__(self):
        self.count = 0
        self.pending = 0

    def __call__(self, chunk: bytes) -> bool:
        ends = chunk.count(b"\0")
        self.count += ends
        tail = len(chunk) - (chunk.rfind(b"\0") + 1)
        self.pending = tail if ends else self.pending + tail
        return self.pending <= TOKEN_CAP


def _run(command: List[str], cwd: Path, env: Dict[str, str], until: float, sink: Callable[[bytes], bool],
         step: str, log: Log) -> _Run:
    if time.monotonic() >= until:
        raise _Stop("timed-out")
    try:
        result = _Run(command, str(cwd), env, until, sink)
    except OSError as exc:
        log(f"git {step}: could not start: {exc}")
        raise _Stop("failed")
    if result.timed_out:
        log(f"git {step} passed the deadline")
        raise _Stop("timed-out")
    if result.stopped or result.code != 0:
        log(f"git {step}: exit {result.code}: {result.stderr_text()}")  # stderr to the log only
        raise _Stop("failed")
    return result


# --- The operations ------------------------------------------------------------


def locate(
    workspace: Path,
    env: Optional[Mapping[str, str]] = None,
    git: Optional[Sequence[str]] = None,
    deadline: float = DEADLINE,
    log: Log = _quiet,
) -> Tuple[Optional[List[str]], str]:
    """The git command prefix to run, or None and the reason none is usable. Never raises, never writes."""
    until = time.monotonic() + deadline
    base = git_env(env)
    try:
        if git is None:
            found = find_git(base, outside=(str(workspace),), timeout=deadline)
            if found is None:
                return None, "git-not-found"
            command = [found]
        else:
            command = list(git)
        out = _Small()
        _run(command + ["--version"], workspace, base, until, out, "--version", log)
        match = VERSION.match(out.text())
        if not match:
            log("git --version printed no version")
            return None, "failed"
        if (int(match.group(1)), int(match.group(2))) < MIN_GIT:
            return None, "git-too-old"
        return command, ""
    except _Stop as stop:
        return None, stop.reason
    except Exception as exc:  # any error is the fixed reason
        log(f"git lookup: {type(exc).__name__}: {exc}")
        return None, "failed"


def entry_kind(path: Path) -> str:
    """"absent", "folder" (a real directory, not a link or junction), or "other" (a file, a link, anything else)."""
    try:
        info = os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return "absent"
    reparse = getattr(info, "st_file_attributes", 0) & 0x400  # FILE_ATTRIBUTE_REPARSE_POINT: a Windows junction
    if stat.S_ISLNK(info.st_mode) or reparse or not stat.S_ISDIR(info.st_mode):
        return "other"
    return "folder"


def project_folder_ok(folder: Path, projects: Path) -> bool:
    """The folder is a real folder whose real path is exactly <projects>/<its name>, with `projects` already real."""
    return entry_kind(folder) == "folder" and folder.parent == projects and Path(os.path.realpath(folder)) == folder


def identity(info: os.stat_result) -> Tuple[int, int]:
    return info.st_dev, info.st_ino


def is_git_name(name: str) -> bool:
    """`.git` in any case: what a case-insensitive file system, and Git on it, take for `.git`."""
    return name.casefold() == ".git"


HEAD_REF = re.compile(rb"ref:\s*refs/\S+\n?")      # a symbolic ref under refs/
HEAD_OID = re.compile(rb"(?:[0-9a-f]{40}|[0-9a-f]{64})\n?")  # a full object id, SHA-1 or SHA-256
HEAD_CAP = 256  # bytes: a ref or an id with its newline is far shorter; anything longer is refused
READ_FLAGS = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)


def existing_repository_problem(git_dir: Path) -> str:
    """"" when `git_dir` is a repository folder by Git's own test, else why not.

    Git's test is is_git_directory() and validate_headref() in setup.c (v2.56.1
    lines 350-400 and 413-449; the same at v2.54.0 353-416 and v2.55.0 352-415):
    HEAD a symbolic ref under refs/ or a full hex object id, and objects/ and
    refs/ present and searchable (access X_OK; the lines are cited where it is
    checked). This is stricter where Git is loose: HEAD must be a regular
    file (Git also takes a link whose target starts with refs/), nothing may
    follow the ref or the id but one newline (Git reads only their start), and
    objects/ and refs/ must be folders, not links. A commondir or gitdir file,
    which names another repository, is refused (design §5.6 item 1). HEAD is
    opened without blocking or following a link, confirmed by fstat to be the
    regular file lstat saw (so a FIFO swapped in cannot hold adopt), and read
    once, bounded. Tests, each rule alone (round 3b's mutation table): HEAD's
    content, the pointers, and the cap, GitShapeTests.test_adopt_checks_head_
    as_git_does_and_refuses_pointers; objects/ and refs/, test_adopt_takes_a_
    git_folder_only_with_the_shape_of_a_repository, and searchable, test_adopt_
    applies_gits_access_test; the open without blocking
    and the fstat, test_a_fifo_swapped_in_for_head_does_not_block. Second
    layers: lstat's regular-file look and O_NOFOLLOW (the open following no
    link fails on a link, and the fstat refuses anything but the regular file
    that was looked at).
    """
    if entry_kind(git_dir) != "folder":
        return "not a folder"
    for pointer in ("commondir", "gitdir"):
        if os.path.lexists(git_dir / pointer):
            return pointer
    try:
        info = os.lstat(git_dir / "HEAD")
        if not stat.S_ISREG(info.st_mode):
            return "HEAD is not a regular file"
        fd = os.open(git_dir / "HEAD", READ_FLAGS)
    except OSError:
        return "HEAD missing or unreadable"
    try:
        seen = os.fstat(fd)
        if not stat.S_ISREG(seen.st_mode) or identity(seen) != identity(info):
            return "HEAD is not the regular file that was looked at"
        head = os.read(fd, HEAD_CAP + 1)
    except OSError:
        return "HEAD missing or unreadable"
    finally:
        os.close(fd)
    if len(head) > HEAD_CAP:
        return f"HEAD is over {HEAD_CAP} bytes"
    if not (HEAD_REF.fullmatch(head) or HEAD_OID.fullmatch(head)):
        return "HEAD is neither a ref under refs/ nor a full object id"
    for sub in ("objects", "refs"):
        if entry_kind(git_dir / sub) != "folder":
            return f"{sub}/ is not a folder"
        # Git's own access test: access(X_OK) on each, in is_git_directory (setup.c v2.54.0 lines 441 and 447,
        # v2.55.0 440 and 446, v2.56.1 438 and 444); a .git Git cannot search is one it skips.
        if not os.access(git_dir / sub, os.X_OK):
            return f"{sub}/ is not searchable"
    return ""


def repository_shape(git_dir: Path) -> bool:
    """Whether `git_dir` is a repository folder by Git's own test (existing_repository_problem)."""
    return existing_repository_problem(git_dir) == ""


# --- What a clean guarded init writes; nothing else is accepted ------------------
#
# The entries: from running the guarded init (init_command, formats pinned) with
# Apple Git 2.54.0 (/usr/bin/git) and Homebrew Git 2.55.0 on macOS, which wrote
# exactly these; CI's Git 2.56.1 on Linux is shown by the test that prints them.
# The config keys and their values: every repo_config_set a fresh, non-bare init
# can reach in Git's own source, setup.c create_default_files() and
# initialize_repository_version() (v2.54.0 lines 2376-2440 and 2496-2586;
# v2.55.0 2419-2486 and 2541-2632; v2.56.1 2444-2513 and 2566-2664), and
# compat/precompose_utf8.c probe_utf8_pathname_composition() (v2.54.0 line 59,
# v2.55.0 61, v2.56.1 66). Left out on purpose, so refused: core.worktree (a work
# tree elsewhere), core.sharedrepository and receive.denyNonFastforwards (--shared
# or a sharedRepository config), extensions.* (another object or ref format, or
# init.defaultSubmodulePathConfig), and core.bare = true. Pinning
# --object-format=sha1 --ref-format=files keeps this set the same when Git's
# defaults change (hash.h makes GIT_HASH_DEFAULT SHA-256 under its breaking
# changes; GIT_HASH_SHA1_LEGACY is GIT_HASH_SHA1, so an explicit sha1 writes no
# extension, setup.c v2.56.1 lines 2460-2467). Git for Windows' own patches were
# not read.
# No Git writes this any more: make_empty_repository (below, "The empty repository")
# writes exactly what that init wrote, and init_command stays only as the command the
# tests run to hold it equal (os-ui/workspace-template/tests/test_git.py,
# EmptyRepositoryTest). The check still accepts this set from any writer, and nothing else.
CLEAN_ENTRIES ={"HEAD": "file", "config": "file", "objects": "dir", "objects/info": "dir",
                 "objects/pack": "dir", "refs": "dir", "refs/heads": "dir", "refs/tags": "dir"}
CLEAN_HEAD = b"ref: refs/heads/main\n"
CLEAN_CONFIG = {
    "repositoryformatversion": ("0",),       # sha1 and files: version 0
    "filemode": ("true", "false"),           # the chmod probe
    "bare": ("false",),
    "logallrefupdates": ("true",),           # a non-bare repository
    "symlinks": ("false",),                  # a file system without links (Windows)
    "ignorecase": ("true",),                 # a case-insensitive file system
    "precomposeunicode": ("true", "false"),  # macOS's probe
}
CLEAN_REQUIRED = ("repositoryformatversion", "filemode", "bare", "logallrefupdates")
CLEAN_FILE_CAP = 4096  # bytes in HEAD or config; a clean one is under 200


def _config_problem(data: bytes) -> str:
    """"" when `data` is a config a clean init writes, else what is not."""
    try:
        text = data.decode("ascii")
    except UnicodeDecodeError:
        return "config: not ASCII"
    if not text.endswith("\n"):
        return "config: no final newline"
    lines = text[:-1].split("\n")
    if lines[0] != "[core]":
        return f"config: first line {lines[0][:40]!r}"
    seen: Dict[str, str] = {}
    for line in lines[1:]:
        match = re.fullmatch(r"\t([a-z]+) = ([a-z0-9]+)", line)
        if not match:
            return f"config: line {line[:60]!r}"
        key, value = match.groups()
        if key in seen or value not in CLEAN_CONFIG.get(key, ()):
            return f"config: {key} = {value}"
        seen[key] = value
    missing = [k for k in CLEAN_REQUIRED if k not in seen]
    return f"config: no {missing[0]}" if missing else ""


def _kind(info: os.stat_result) -> str:
    reparse = getattr(info, "st_file_attributes", 0) & 0x400
    if stat.S_ISLNK(info.st_mode) or reparse:
        return "link"
    return "dir" if stat.S_ISDIR(info.st_mode) else "file" if stat.S_ISREG(info.st_mode) else "other"


class _FdTree:
    """A folder walked through descriptors: each level opened relative to the last, following no link."""

    def __init__(self, fd: int):
        self.fd = fd

    def names(self) -> List[str]:
        return os.listdir(self.fd)

    def lstat(self, name: str) -> os.stat_result:
        return os.stat(name, dir_fd=self.fd, follow_symlinks=False)

    def child(self, name: str) -> "_FdTree":
        return _FdTree(os.open(name, O_DIR, dir_fd=self.fd))

    def read(self, name: str, info: os.stat_result) -> Optional[bytes]:
        fd = os.open(name, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0), dir_fd=self.fd)
        try:
            if identity(os.fstat(fd)) != identity(info):
                return None
            return os.read(fd, CLEAN_FILE_CAP + 1)
        finally:
            os.close(fd)

    def close(self) -> None:
        os.close(self.fd)


class _PathTree:
    """The same walk by path, where there are no directory descriptors (Windows)."""

    def __init__(self, path: Path):
        self.path = path

    def names(self) -> List[str]:
        return os.listdir(self.path)

    def lstat(self, name: str) -> os.stat_result:
        return os.lstat(self.path / name)

    def child(self, name: str) -> "_PathTree":
        return _PathTree(self.path / name)

    def read(self, name: str, info: os.stat_result) -> Optional[bytes]:
        with open(self.path / name, "rb") as handle:
            if identity(os.fstat(handle.fileno())) != identity(info):
                return None
            return handle.read(CLEAN_FILE_CAP + 1)

    def close(self) -> None:
        pass


def clean_init_problem(tree) -> str:
    """"" when the .git walked by `tree` is exactly what a clean guarded init writes, else what is not."""
    found = set()

    def walk(level, prefix: str) -> str:
        for name in sorted(level.names()):
            rel = prefix + name
            info = level.lstat(name)
            kind = _kind(info)
            if CLEAN_ENTRIES.get(rel) != kind:
                return f"entry {rel} ({kind})"
            found.add(rel)
            if kind == "dir":
                sub = level.child(name)
                try:
                    problem = walk(sub, rel + "/")
                finally:
                    sub.close()
                if problem:
                    return problem
                continue
            if info.st_nlink != 1 or info.st_size > CLEAN_FILE_CAP:
                return f"entry {rel} (links {info.st_nlink}, {info.st_size} bytes)"
            data = level.read(name, info)
            if data is None:
                return f"entry {rel} changed while read"
            if rel == "HEAD" and data != CLEAN_HEAD:
                return f"HEAD {data[:60]!r}"
            if rel == "config":
                problem = _config_problem(data)
                if problem:
                    return problem
        return ""

    try:
        problem = walk(tree, "")
    except OSError as exc:
        return f"unreadable: {exc}"
    missing = sorted(set(CLEAN_ENTRIES) - found)
    return problem or (f"entry {missing[0]} missing" if missing else "")


def clean_init_problem_at(git_dir: Path) -> str:
    """The same check for a .git named by a path (its own folder opened without following a link)."""
    if not FD_SAFE:
        return clean_init_problem(_PathTree(git_dir)) if entry_kind(git_dir) == "folder" else "not a folder"
    try:
        fd = os.open(str(git_dir), O_DIR)
    except OSError as exc:
        return f"unreadable: {exc}"
    tree = _FdTree(fd)
    try:
        return clean_init_problem(tree)
    finally:
        tree.close()


# --- The init: nothing is written on a path inside the workspace but the rename ----
#
# On POSIX, the project folder is pinned by a chain of descriptors opened without
# following a link (the workspace root, then projects-folder, then <Name>). The
# empty repository is written (make_empty_repository, below; no Git runs) only in
# a private 0700 folder outside the workspace on the project's file system (see
# "Where the private folder goes"), pinned at creation, through the descriptor of
# its `w` opened before the write; the finished .git is checked there, and moved
# into the pinned project folder by one rename through both descriptors, which
# never follows a link at the destination (a .git link or file there makes it
# fail); then it is checked again where it landed. Cleanup goes through
# the same descriptors and removes only the .git this call moved in. Windows has
# no directory descriptors: there the same steps run by path, with the checks
# before and after (`w`'s kind is looked at before the write and again after it),
# so a swap during the init is not closed there: a link swapped in for `w` after a
# look takes what is written next into its target, and the look after the write
# refuses it without taking it back. Nothing here has run on Windows but the
# empty repository's own steps (tests/test_git.py's EmptyRepositoryTest, on CI).

O_DIR = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
FD_SAFE = (os.name != "nt" and hasattr(os, "O_DIRECTORY") and hasattr(os, "O_NOFOLLOW")
           and os.rename in os.supports_dir_fd and os.stat in os.supports_dir_fd
           and os.listdir in os.supports_fd and shutil.rmtree.avoids_symlink_attacks)
PRIVATE_PREFIX = ".research-os-init-"  # the private folder's name starts so


# --- The empty repository: Python writes it, and no Git runs `init` ----------------
#
# make_empty_repository writes the .git that init_command, run by a real Git, writes, so that no Git process
# reads a .git where the init happens. Why: a process that could write that folder planted a .git holding only
# a config, and from Git 2.54 a reference-transaction hook that config named ran as the user when `git init`
# made HEAD; core.hooksPath=/dev/null did not stop it (os-ui/workspace-template/README.md tells the finding).
# Git is still found and held to MIN_GIT first (locate): a repository is of no use without it.
#
# What a guarded init wrote, run in scratch with Apple Git 2.54.0 and Git 2.55.0 on macOS under umasks 022,
# 077, and 002: the entries of CLEAN_ENTRIES, folders 0777 and files 0666 less the umask, HEAD as CLEAN_HEAD,
# and config's keys in this order: repositoryformatversion, filemode, bare, logallrefupdates, then symlinks,
# ignorecase, precomposeunicode where written. git-config(1) says init probes the file system for four keys;
# Git's own probe code (the setup.c and precompose_utf8.c functions named above) was not read. The probes here,
# each inside the new .git only:
#  - filemode: config's owner execute bit flipped and read back, then flipped back; "false" when it does not
#    stick or the flip is refused. (Shown: macOS's sandbox-exec denying a chmod of .git/config made both Gits
#    write "filemode = false" in the same place.)
#  - symlinks: a link made and seen as a link, then removed; "symlinks = false" when none can be made. (Shown
#    the same way, denying link creation: both Gits write the line between logallrefupdates and ignorecase.)
#    On Windows no link is made: "symlinks = false" is written, because Git for Windows 2.56.1 wrote it on two
#    CI rows under this guarded environment (no system or global config) although those runners can make links.
#    Why it does (it makes links only when core.symlinks is already configured true, which here it never is) is
#    from memory of its source, not read.
#  - ignorecase: "CoNfIg" names config itself (the same device and inode); absent, no line.
#  - precomposeunicode, on macOS only (git-config(1): "only used by Mac OS implementation of Git"): a file
#    made under the NFC spelling of a name and looked up under its NFD spelling.
# On Windows the new .git is also marked hidden, as Git for Windows 2.56.1 marked its own on those rows (its
# core.hideDotFiles default); best effort: an attribute that cannot be set is no refusal. kernel32's two calls
# are set up when this module loads (on Windows only; nothing is imported or loaded elsewhere), so between the
# mkdir of .git and the next step there is one GetFileAttributesW and one SetFileAttributesW, by path, and
# nothing else; the set is skipped unless what was read is a plain folder (not a reparse point: no junction or
# link swapped in). Between the get and the set a swap is still followed, by path: conceded, as Git for
# Windows' own init does the same.
# tests/test_git.py's EmptyRepositoryTest, in os-ui/workspace-template/, holds this to a real guarded init on
# every CI row that runs it (Linux, macOS, and Windows on the desktop rows), the hidden attribute included on
# Windows. Linux and Windows were not run here.
#
# Every entry is created exclusively and never through a link: .git with one mkdir (any .git there already, in
# any case, folder, file, or link, fails it), each file with O_EXCL (O_NOFOLLOW beside it is a second layer:
# O_EXCL already refuses a link at the name, and no test fails without O_NOFOLLOW), each folder opened following
# no link before anything is made in it. A .git file or link is held by two layers, the exclusive mkdir and the
# open that follows no link, so no test can fail on either alone. Where there are no directory descriptors
# (Windows) the same steps run by path, a folder's kind looked at before it is entered: a link swapped in after
# that look is followed, so what is written next lands in the link's target, and only the check afterwards
# refuses it (what was written stays there). The probes' own entries are removed here, best effort: where the
# removal is refused they stay, and the clean-init check refuses them. The answer is never the judge: every
# caller runs the clean-init check on what was written.

NOT_A_FOLDER = frozenset(code for code in (errno.ELOOP, errno.ENOTDIR, getattr(errno, "EMLINK", None)) if code)
O_NEW = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
EMPTY_FOLDERS = (("objects", ("info", "pack")), ("refs", ("heads", "tags")))
NFC_NAME, NFD_NAME = "\u00e4", "a\u0308"  # one name in two Unicode forms (NFC, NFD): the precompose probe
LINK_TARGET = "testing"  # what the symlink probe's link names; it is never followed
WINDOWS = os.name == "nt"  # Git for Windows' answers, below, are written without the probes that would differ
FILE_ATTRIBUTE_HIDDEN, FILE_ATTRIBUTE_DIRECTORY, FILE_ATTRIBUTE_REPARSE_POINT = 0x2, 0x10, 0x400
INVALID_FILE_ATTRIBUTES = 0xFFFFFFFF


class _InTheWay(Exception):
    """An entry already there, a link where a folder was made, or a probe answered by another file."""


class _FdFolder:
    """A folder of the new repository held by a descriptor: every step relative to it, following no link."""

    def __init__(self, fd: int, owned: bool):
        self.fd, self.owned = fd, owned

    def mkdir(self, name: str) -> None:
        os.mkdir(name, 0o777, dir_fd=self.fd)

    def child(self, name: str) -> "_FdFolder":
        return _FdFolder(os.open(name, O_DIR, dir_fd=self.fd), True)

    def create(self, name: str, mode: int = 0o666) -> int:
        return os.open(name, O_NEW, mode, dir_fd=self.fd)

    def lstat(self, name: str) -> os.stat_result:
        return os.stat(name, dir_fd=self.fd, follow_symlinks=False)

    def symlink(self, target: str, name: str) -> None:
        os.symlink(target, name, dir_fd=self.fd)

    def unlink(self, name: str) -> None:
        os.unlink(name, dir_fd=self.fd)

    def chmod(self, name: str, fd: int, mode: int) -> None:
        os.chmod(fd, mode)

    def close(self) -> None:
        if self.owned:
            os.close(self.fd)


class _PathFolder:
    """The same steps by path, where there are no directory descriptors (Windows)."""

    def __init__(self, path: Path):
        self.path = path

    def mkdir(self, name: str) -> None:
        os.mkdir(self.path / name, 0o777)

    def child(self, name: str) -> "_PathFolder":
        if entry_kind(self.path / name) != "folder":
            raise NotADirectoryError(errno.ENOTDIR, "not the folder made", str(self.path / name))
        return _PathFolder(self.path / name)

    def create(self, name: str, mode: int = 0o666) -> int:
        return os.open(self.path / name, O_NEW, mode)

    def lstat(self, name: str) -> os.stat_result:
        return os.lstat(self.path / name)

    def symlink(self, target: str, name: str) -> None:
        os.symlink(target, self.path / name)

    def unlink(self, name: str) -> None:
        os.unlink(self.path / name)

    def chmod(self, name: str, fd: int, mode: int) -> None:
        os.chmod(fd if os.chmod in os.supports_fd else self.path / name, mode)  # Windows: by path, read-only bit only

    def close(self) -> None:
        pass


def make_empty_repository(where) -> str:
    """The .git a guarded `git init` writes (init_command), made by Python in the folder `where`: a descriptor of
    it, or its path, opened following no link where there are descriptors. "" when made; else what was in the
    way. Any other refusal of the OS is raised as OSError. A .git begun and not finished is left for the caller
    to remove, as a failed init's was; the probes' own entries are removed here, best effort (an entry whose
    removal is refused stays, and the clean-init check refuses it)."""
    opened: Optional[int] = None
    try:
        if isinstance(where, int):
            top = _FdFolder(where, False)
        elif FD_SAFE:
            try:
                opened = os.open(str(where), O_DIR)
            except OSError as exc:
                if exc.errno in NOT_A_FOLDER:
                    return "the folder given is a link or not a folder"
                raise
            top = _FdFolder(opened, False)
        else:
            kind = entry_kind(Path(where))
            if kind == "absent":
                raise FileNotFoundError(errno.ENOENT, "no such folder", str(where))
            if kind != "folder":
                return "the folder given is a link or not a folder"
            top = _PathFolder(Path(where))
        try:
            _write_repository(top)
        except _InTheWay as way:
            return str(way)
        return ""
    finally:
        if opened is not None:
            os.close(opened)


def _write_repository(top) -> None:
    try:
        top.mkdir(".git")  # exclusive: a .git already there, in any case, folder, file, or link, fails it
    except FileExistsError:
        raise _InTheWay(".git exists")
    if WINDOWS:
        _hide(top, ".git")
    git = _enter(top, ".git", ".git")
    try:
        _write_files(git)
        for name, leaves in EMPTY_FOLDERS:
            _make(git, name, name)
            sub = _enter(git, name, name)
            try:
                for leaf in leaves:
                    _make(sub, leaf, f"{name}/{leaf}")
            finally:
                sub.close()
    finally:
        git.close()


def _make(folder, name: str, rel: str) -> None:
    try:
        folder.mkdir(name)
    except FileExistsError:
        raise _InTheWay(f"{rel} exists")


def _enter(folder, name: str, rel: str):
    try:
        return folder.child(name)  # following no link: a link swapped in after the mkdir is refused
    except OSError as exc:
        if exc.errno in NOT_A_FOLDER:
            raise _InTheWay(f"{rel} is not the folder made")
        raise


def _create(folder, name: str, mode: int = 0o666) -> int:
    try:
        return folder.create(name, mode)
    except FileExistsError:
        raise _InTheWay(f"{name} exists")
    except OSError as exc:
        if exc.errno in NOT_A_FOLDER:
            raise _InTheWay(f"{name} is a link")
        raise


def _write_all(fd: int, data: bytes) -> None:
    view = memoryview(data)
    while view:
        view = view[os.write(fd, view):]


def _attribute_calls():
    """Windows: kernel32's GetFileAttributesW and SetFileAttributesW, set up once; None anywhere else (nothing is
    imported or loaded there) and when the setup fails."""
    if not WINDOWS:
        return None
    try:
        import ctypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        get, put = kernel32.GetFileAttributesW, kernel32.SetFileAttributesW
        get.argtypes, get.restype = [ctypes.c_wchar_p], ctypes.c_uint32
        put.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32]
        return get, put
    except Exception:
        return None


ATTRIBUTE_CALLS = _attribute_calls()  # at load, so the window after the mkdir of .git holds no import and no load


def hidden_attributes(attributes: int) -> Optional[int]:
    """The attribute word that hides the new .git, or None to leave it as it is: only a plain folder is hidden,
    never a word that could not be read, a reparse point (a junction or link swapped in for .git), or a file.
    The invalid word has every bit set, the reparse-point bit among them, so the comparison with
    INVALID_FILE_ATTRIBUTES is a second layer: no test can fail on it alone."""
    if (attributes == INVALID_FILE_ATTRIBUTES or attributes & FILE_ATTRIBUTE_REPARSE_POINT
            or not attributes & FILE_ATTRIBUTE_DIRECTORY):
        return None
    return attributes | FILE_ATTRIBUTE_HIDDEN


def _hide(folder, name: str) -> None:
    """Windows: mark the new .git hidden, as Git for Windows' own init did: one get and one set by path, the set
    only for a plain folder (hidden_attributes). Best effort: no calls (any other platform), and any failure,
    leave it as it is; nothing is raised past it."""
    calls = ATTRIBUTE_CALLS
    if calls is None:
        return
    try:
        get, put = calls
        path = str(folder.path / name)
        attributes = hidden_attributes(get(path))
        if attributes is not None:
            put(path, attributes)
    except Exception:
        pass


def _unlink_quietly(folder, name: str) -> None:
    """Remove a probe's entry; when that fails, the clean-init check refuses what is left."""
    try:
        folder.unlink(name)
    except OSError:
        pass


def _write_files(git) -> None:
    """config, its keys decided by the probes, then HEAD."""
    fd = _create(git, "config")
    try:
        filemode = _filemode_probe(git, fd)
        symlinks = False if WINDOWS else _symlink_probe(git)  # Windows: Git for Windows' answer, no probe (above)
        ignorecase = _ignorecase_probe(git, fd)
        precompose = _precompose_probe(git) if sys.platform == "darwin" else None
        text = ("[core]\n\trepositoryformatversion = 0\n\tfilemode = " + filemode
                + "\n\tbare = false\n\tlogallrefupdates = true\n")
        if not symlinks:
            text += "\tsymlinks = false\n"
        if ignorecase:
            text += "\tignorecase = true\n"
        if precompose is not None:
            text += "\tprecomposeunicode = " + precompose + "\n"
        _write_all(fd, text.encode("ascii"))
    finally:
        os.close(fd)
    fd = _create(git, "HEAD")
    try:
        _write_all(fd, CLEAN_HEAD)
    finally:
        os.close(fd)


def _filemode_probe(git, fd: int) -> str:
    first = os.fstat(fd)
    try:
        git.chmod("config", fd, stat.S_IMODE(first.st_mode) ^ stat.S_IXUSR)
        kept = os.fstat(fd).st_mode != first.st_mode
        if kept:
            git.chmod("config", fd, stat.S_IMODE(first.st_mode))
    except OSError:
        return "false"
    return "true" if kept else "false"


def _symlink_probe(git) -> bool:
    name = "t" + secrets.token_hex(3)
    try:
        git.symlink(LINK_TARGET, name)
    except FileExistsError:
        raise _InTheWay(f"{name} exists")
    except (OSError, NotImplementedError):
        return False  # no link can be made here: "symlinks = false"
    try:
        if not stat.S_ISLNK(git.lstat(name).st_mode):
            raise _InTheWay(f"{name} is not the link made")
    finally:
        _unlink_quietly(git, name)
    return True


def _ignorecase_probe(git, fd: int) -> bool:
    try:
        other = git.lstat("CoNfIg")
    except FileNotFoundError:
        return False
    if identity(other) != identity(os.fstat(fd)):
        raise _InTheWay("CoNfIg is another file than config")
    return True


def _precompose_probe(git) -> str:
    fd = _create(git, NFC_NAME, 0o600)
    try:
        try:
            made = os.fstat(fd)
        finally:
            os.close(fd)
        try:
            seen = git.lstat(NFD_NAME)
        except FileNotFoundError:
            return "false"
        if identity(seen) != identity(made):
            raise _InTheWay("the precompose probe's other spelling is another file")
        return "true"
    finally:
        _unlink_quietly(git, NFC_NAME)


class _Pinned:
    """The project folder held by descriptors, each opened relative to the last without following a link."""

    def __init__(self, folder: Path, projects: Path):
        self._fds: List[int] = []
        try:
            self.root = self._open(str(projects.parent), None)
            self.parent = self._open(projects.name, self.root)
            self.fd = self._open(folder.name, self.parent)
        except OSError:
            self.close()
            raise
        self.name = folder.name
        self.ident = identity(os.fstat(self.fd))
        self.root_ident = identity(os.fstat(self.root))

    def _open(self, name: str, dir_fd: Optional[int]) -> int:
        fd = os.open(name, O_DIR, dir_fd=dir_fd)
        self._fds.append(fd)
        return fd

    def names(self) -> List[str]:
        return os.listdir(self.fd)

    def git_ident(self) -> Optional[Tuple[int, int]]:
        try:
            info = os.stat(".git", dir_fd=self.fd, follow_symlinks=False)
        except FileNotFoundError:
            return None
        return identity(info) if stat.S_ISDIR(info.st_mode) else (-1, -1)

    def move_in(self, src: int) -> None:
        """One rename of `.git` from the private `w`, held by descriptor `src`, into the pinned folder."""
        os.rename(".git", ".git", src_dir_fd=src, dst_dir_fd=self.fd)

    def remove_git(self) -> None:
        shutil.rmtree(".git", dir_fd=self.fd)

    def landed_problem(self, ours: Tuple[int, int]) -> str:
        """The clean-init check of the .git in the pinned folder, read through its descriptor."""
        try:
            fd = os.open(".git", O_DIR, dir_fd=self.fd)
        except OSError as exc:
            return f"unreadable: {exc}"
        tree = _FdTree(fd)
        try:
            if identity(os.fstat(fd)) != ours:
                return "not the .git moved in"
            return clean_init_problem(tree)
        finally:
            tree.close()

    def still_named(self) -> bool:
        try:
            return identity(os.stat(self.name, dir_fd=self.parent, follow_symlinks=False)) == self.ident
        except OSError:
            return False

    def remove_self(self) -> None:
        shutil.rmtree(self.name, dir_fd=self.parent)

    def close(self) -> None:
        while self._fds:
            os.close(self._fds.pop())


class _ByPath:
    """The same steps by path, where there are no directory descriptors (Windows): not closed against a swap."""

    def __init__(self, folder: Path, projects: Path):
        if not project_folder_ok(folder, projects):
            raise NotADirectoryError(str(folder))
        self.folder, self.name = folder, folder.name
        self.ident = identity(os.lstat(folder))
        self.root_ident = identity(os.lstat(projects.parent))

    def names(self) -> List[str]:
        return os.listdir(self.folder)

    def git_ident(self) -> Optional[Tuple[int, int]]:
        kind = entry_kind(self.folder / ".git")
        return None if kind == "absent" else identity(os.lstat(self.folder / ".git")) if kind == "folder" else (-1, -1)

    def move_in(self, src: Path) -> None:
        os.rename(src / ".git", self.folder / ".git")

    def remove_git(self) -> None:
        shutil.rmtree(self.folder / ".git")

    def landed_problem(self, ours: Tuple[int, int]) -> str:
        if self.git_ident() != ours:
            return "not the .git moved in"
        return clean_init_problem(_PathTree(self.folder / ".git"))

    def still_named(self) -> bool:
        try:
            return project_folder_ok(self.folder, self.folder.parent) and identity(os.lstat(self.folder)) == self.ident
        except OSError:
            return False

    def remove_self(self) -> None:
        shutil.rmtree(self.folder)

    def close(self) -> None:
        pass


def pin(folder: Path, projects: Path):
    """The project folder, pinned (or by path where there are no directory descriptors); OSError when it is not one."""
    if folder.parent != projects:
        raise NotADirectoryError(str(folder))
    return _Pinned(folder, projects) if FD_SAFE else _ByPath(folder, projects)


def pinned_names(folder: Path, projects: Path) -> List[str]:
    """The folder's entries, read through the pinned folder; empty when it cannot be pinned."""
    try:
        place = pin(folder, projects)
    except OSError:
        return []
    try:
        return place.names()
    finally:
        place.close()


def remove_folder(folder: Path, projects: Path, expect: Tuple[int, int]) -> bool:
    """Remove `folder`, a copy the caller just made, through projects-folder's descriptor and only while
    the name is still the folder whose (device, inode) is `expect`; never by following a path."""
    try:
        place = pin(folder, projects)
    except OSError:
        return False
    try:
        if place.ident != expect or not place.still_named():
            return False
        place.remove_self()
        return True
    except OSError:
        return False
    finally:
        place.close()


# --- Where the private folder goes ----------------------------------------------
#
# Beside the workspace only: in the folder that `..` of the pinned workspace
# root reaches. No other folder is tried, and none is ever taken from TMPDIR,
# TEMP, TMP, or any other name. That folder is accepted when it is not the root
# itself (the top of a tree, where `..` is the folder), no folder above it is the
# root (a workspace mounted below itself, where `..` leads back inside it), it is
# on the project's device, and the path Git is given names it by device and
# inode. Anything else is no-private-folder: the project gets the note, and
# `adopt` is run from a shell that can write that folder.


WITHIN_DEPTH = 4096  # folders walked up before giving up; a walk that has not reached the top by then counts as inside


def _within(fd: int, root: Tuple[int, int]) -> bool:
    """Whether the folder held by `fd`, or any folder above it, is `root` by (device, inode)."""
    current = os.dup(fd)
    try:
        for _ in range(WITHIN_DEPTH):
            info = os.fstat(current)
            if identity(info) == root:
                return True
            up = os.open("..", O_DIR, dir_fd=current)
            if identity(os.fstat(up)) == identity(info):  # the top of the tree
                os.close(up)
                return False
            os.close(current)
            current = up
        return True  # too deep to tell: counted as inside
    finally:
        os.close(current)


def _beside(root_fd: int) -> int:
    """The folder `..` of the pinned workspace root reaches, opened without following a link."""
    return os.open("..", O_DIR, dir_fd=root_fd)


def _base_fit(fd: int, path: Path, device: int, root: Tuple[int, int]) -> bool:
    """The rule above: the folder held by `fd` is not the root and no folder above it is (by identity), it
    is on the project's device, and `path` names it."""
    info = os.fstat(fd)
    if info.st_dev != device or _within(fd, root):
        return False
    try:
        return identity(os.stat(path)) == identity(info)
    except OSError:
        return False


def _open_base(root_fd: int, path: Path, device: int, root: Tuple[int, int], log: Log) -> Optional[int]:
    """The workspace's parent, open, when the rule above accepts it (`path` is the path Git will be given
    for it); None otherwise."""
    try:
        fd = _beside(root_fd)
    except OSError as exc:
        log(f"private folder: the workspace's parent cannot be opened: {exc}")
        return None
    try:
        if _base_fit(fd, path, device, root):
            return fd
        log("private folder: the workspace's parent is the workspace or below it, on another file system, "
            "or not the folder its path names")
    except OSError as exc:
        log(f"private folder: {exc}")
    except BaseException:
        os.close(fd)
        raise
    os.close(fd)
    return None


def _rmdir_quietly(name, dir_fd: Optional[int]) -> None:
    """Remove an empty folder this call just made; an error here never hides the one being raised."""
    try:
        os.rmdir(name, dir_fd=dir_fd)
    except OSError:
        pass


class _Private:
    """The private folder, pinned at creation: Git is given its path; everything else goes through its descriptor."""

    def __init__(self, base_fd: int, base_path: Path):
        self.base_fd = base_fd
        self.name = PRIVATE_PREFIX + secrets.token_hex(8)
        os.mkdir(self.name, 0o700, dir_fd=base_fd)
        try:
            self.fd = os.open(self.name, O_DIR, dir_fd=base_fd)
        except BaseException:
            _rmdir_quietly(self.name, base_fd)
            raise
        try:
            self.ident = identity(os.fstat(self.fd))
            os.mkdir("w", 0o700, dir_fd=self.fd)
        except BaseException:  # the folder made and `w` not: neither the folder nor its descriptor is left
            os.close(self.fd)
            _rmdir_quietly(self.name, base_fd)
            raise
        self.path = base_path / self.name

    def open_work(self) -> int:
        """`w`, opened relative to the pinned folder without following a link."""
        return os.open("w", O_DIR, dir_fd=self.fd)

    def remove(self, log: Log) -> None:
        try:
            if identity(os.stat(self.name, dir_fd=self.base_fd, follow_symlinks=False)) == self.ident:
                shutil.rmtree(self.name, dir_fd=self.base_fd)
            else:
                log(f"private folder: {self.name} is not the folder made; left as it is")
        except OSError as exc:
            log(f"private folder: could not remove {self.name}: {exc}")
        finally:
            os.close(self.fd)
            os.close(self.base_fd)


class _PrivateByPath:
    """The same by path, where there are no directory descriptors (Windows)."""

    def __init__(self, base_path: Path):
        self.path = base_path / (PRIVATE_PREFIX + secrets.token_hex(8))
        self.path.mkdir(mode=0o700)
        try:
            (self.path / "w").mkdir(mode=0o700)
        except BaseException:  # as above: the folder made and `w` not, so the folder goes
            _rmdir_quietly(self.path, None)
            raise

    def open_work(self) -> Path:
        if entry_kind(self.path / "w") != "folder":
            raise NotADirectoryError(str(self.path / "w"))
        return self.path / "w"

    def remove(self, log: Log) -> None:
        if entry_kind(self.path) == "folder":
            shutil.rmtree(self.path, ignore_errors=True)


def make_private(place, workspace: Path, log: Log = _quiet):
    """The private folder for one init, beside the workspace; None when the workspace's parent cannot hold it."""
    device, path = place.ident[0], workspace.parent
    if not FD_SAFE:
        try:
            if os.stat(path).st_dev == device:
                return _PrivateByPath(path)
            log("private folder: the workspace's parent is on another file system")
        except OSError as exc:
            log(f"private folder: {exc}")
        return None
    fd = _open_base(place.root, path, device, place.root_ident, log)
    if fd is None:
        return None
    try:
        return _Private(fd, path)  # it holds `fd` from here
    except OSError as exc:
        log(f"private folder: {exc}")
    except BaseException:
        os.close(fd)
        raise
    os.close(fd)
    return None


def private_base(device: int, workspace: Path) -> Optional[Path]:
    """Where the private folder would go, by make_private's rule and without writing anything: the
    workspace's parent when that rule accepts it and it is writable from here; None otherwise."""
    workspace = Path(os.path.realpath(workspace))
    path = workspace.parent
    if not FD_SAFE:
        try:
            fits = os.stat(path).st_dev == device
        except OSError:
            fits = False
        return path if fits and os.access(path, os.W_OK | os.X_OK) else None
    try:
        root_fd = os.open(str(workspace), O_DIR)
    except OSError:
        return None
    try:
        fd = _open_base(root_fd, path, device, identity(os.fstat(root_fd)), _quiet)
        if fd is None:
            return None
        os.close(fd)
        return path if os.access(path, os.W_OK | os.X_OK) else None
    finally:
        os.close(root_fd)


def _take_out(place, ours: Tuple[int, int], log: Log) -> bool:
    """Remove the .git this call moved in, through the pinned folder, only while it is still the same folder."""
    try:
        if place.git_ident() != ours:
            log("cleanup: the .git in the project folder is not the one this call moved in; left as it is")
            return False
        place.remove_git()
        return place.git_ident() is None
    except OSError as exc:
        log(f"cleanup: could not remove the .git this call moved in: {exc}")
        return False


def init_project(
    git: Sequence[str],
    folder: Path,
    projects: Path,
    env: Optional[Mapping[str, str]] = None,
    deadline: float = DEADLINE,
    log: Log = _quiet,
    expect: Optional[Tuple[int, int]] = None,
) -> str:
    """The project's empty repository, with no commit: "" when done, else one of REASONS.

    `projects` is the workspace's real projects-folder/; `expect` is the
    folder's (device, inode) when the caller checked it. Runs only when the
    folder has no `.git` in any case; never re-initialises. After a reason in
    LEAVES_GIT a .git is still in the folder; after any other, none this call made.
    The .git is written by make_empty_repository, and no Git runs: `git`, `env`,
    and `deadline` are not used. They stay for the callers, which find Git and
    hold it to the floor with locate() first.
    """
    try:
        place = pin(folder, projects)
    except OSError:
        return "not-project-folder"
    try:
        return _init_pinned(place, git, projects.parent, env, time.monotonic() + deadline, log, expect)
    finally:
        place.close()


def _git_entry(place) -> str:
    """"" when the folder holds no `.git` in any case, else the reason that refuses the init."""
    if not any(is_git_name(n) for n in place.names()):
        return ""
    return "git-file-or-link" if place.git_ident() == (-1, -1) else "git-exists"


def _init_pinned(place, git, workspace: Path, env, until: float, log: Log, expect) -> str:
    if expect is not None and place.ident != expect:
        return "moved"
    entry = _git_entry(place)  # read once: a listing that changes between two reads must not pass
    if entry:
        return entry
    private = make_private(place, workspace, log)
    if private is None:
        return "no-private-folder"
    placed: Optional[Tuple[int, int]] = None  # the moved .git's identity, while this call may still take it out
    src = None
    try:
        work = private.path / "w"
        try:
            src = private.open_work()  # relative to the pinned private folder, following no link
        except OSError as exc:
            log(f"private folder: w is no longer the folder made: {exc}")
            return "private-changed"
        problem = make_empty_repository(src)  # through w's descriptor (by path where there are none); no Git runs
        if problem:
            log(f"empty repository: {problem}, in the private folder")
            return "not-clean"
        if not FD_SAFE:
            try:
                src = private.open_work()  # by path, w is looked at again after the write, where the one look stood
            except OSError as exc:
                log(f"private folder: w is no longer the folder made: {exc}")
                return "private-changed"
        made = work / ".git"
        problem = clean_init_problem_at(made) if not FD_SAFE else _clean_below(src)  # an early exit
        if problem:
            log(f"git init: not what a clean init writes, in the private folder: {problem}")
            return "not-clean"
        ours = identity(os.stat(".git", dir_fd=src, follow_symlinks=False)) if FD_SAFE else identity(os.lstat(made))
        entry = _git_entry(place)  # again, just before the rename, read once
        if entry:
            return entry
        placed = ours  # before the rename: an interrupt right after it takes it back out (_take_out checks it)
        try:
            place.move_in(src)  # one rename; a .git link or file at the destination makes it fail
        except OSError as exc:
            placed = None
            log(f"rename into the project folder: {exc}")
            return "no-private-folder" if exc.errno == errno.EXDEV else "not-moved-in"
        if place.git_ident() != ours:
            placed = None
            return "replaced"  # nothing removed: it is not provably this call's
        if not place.still_named():
            gone = _take_out(place, placed, log)
            placed = None
            return "moved" if gone else "moved-git-left"
        problem = place.landed_problem(ours)  # read where it landed, through the pinned folder: this decides
        if problem:
            log(f"git init: not what a clean init writes, in the project folder: {problem}")
            gone = _take_out(place, placed, log)
            placed = None
            return "not-clean" if gone else "not-clean-git-left"
        placed = None
        return ""
    except BaseException as exc:
        if placed is not None:
            _take_out(place, placed, log)
        if not isinstance(exc, Exception):
            raise  # KeyboardInterrupt and the like: cleaned up, then propagated
        log(f"git init: {type(exc).__name__}: {exc}")
        return "failed"
    finally:
        if isinstance(src, int):
            os.close(src)
        private.remove(log)


def _clean_below(work_fd: int) -> str:
    """The clean-init check of `.git` inside the private `w`, read through descriptors."""
    try:
        fd = os.open(".git", O_DIR, dir_fd=work_fd)
    except OSError as exc:
        return f"unreadable: {exc}"
    tree = _FdTree(fd)
    try:
        return clean_init_problem(tree)
    finally:
        tree.close()


def tracked_count(
    git: Sequence[str],
    workspace: Path,
    rel: str,
    env: Optional[Mapping[str, str]] = None,
    deadline: float = DEADLINE,
    log: Log = _quiet,
) -> Tuple[Optional[int], str]:
    """How many index entries the workspace repository holds under `rel`, or None and a reason. Never writes."""
    git_dir = workspace / ".git"
    kind = entry_kind(git_dir)
    if kind != "folder":
        return None, "git-file-or-link"
    if os.path.lexists(git_dir / "commondir"):
        return None, "refused"  # another repository's config would be read
    until = time.monotonic() + deadline
    counter = _Count()
    try:
        _run(ls_files_command(git, workspace, rel), workspace, git_env(env), until, counter, "ls-files", log)
        if counter.pending:
            log("git ls-files: a cut entry")
            return None, "failed"
        return counter.count, ""
    except _Stop as stop:
        return None, stop.reason
    except Exception as exc:
        log(f"git ls-files: {type(exc).__name__}: {exc}")
        return None, "failed"
