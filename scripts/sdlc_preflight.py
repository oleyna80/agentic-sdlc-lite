#!/usr/bin/env python3
"""Mechanical SDLC preflight for artifacts, diff scope and report names.

Thin, read-only existing-stage helper (not an independent gate) using native
Git plumbing plus explicit validated Python orchestration. Modes:
working tree (default), Git index (--index) and commit/range (--head).

Bounded supported-plain-repository contract (not universal proof): POSIX host
with validated non-directory character-device /dev/null and an existing
validated scratch base (literal first non-empty TMPDIR/TEMP/TMP or /tmp; no
tempfile.gettempdir()/auto-probing); plain local Git repos, linked worktrees
and subdirectory invocation with supported config/state. Unsupported config
or state (includes, worktreeConfig/extensions, core.worktree, core.bare,
partial-clone/promisor, split/shared index for worktree/index modes, sparse,
untracked-cache, fsmonitor, external filters/diff/fsmonitor, local hooksPath,
non-versioned attributes, unsafe conversion/mode/ignore overrides, populated
submodule worktree state, unsafe prerequisites/scratch) fails closed. No
writes are made to the target repository: revision/commit/range/artifact/
object commands use an inaccessible index-isolated path; target worktree/index
commands use a mandatory temporary index copy outside the repository. Before
worktree content checks only that temporary copy's timestamp is set to a fixed
old value so Git treats entries as racily clean and rehashes working-tree
content instead of trusting copied-index stat metadata (same-size/same-second
edits are detected; metadata-only changes remain clean; target index untouched).
All temporary data is created only after full boundary validation and cleaned
on all paths. Every Git invocation uses sanitized GIT_* environment, controlled
GIT_NO_LAZY_FETCH=1, global --no-replace-objects --no-lazy-fetch and
phase-specific hook-disabling core.hooksPath (/dev/null bootstrap validation;
empty isolated scratch hooks directory post-bootstrap); no repository hook,
external filter/diff, fsmonitor or submodule program executes. Populated
submodule worktree state fails closed before worktree path/whitespace diffs
(commit/range and --index retain changed-gitlink detection via
--ignore-submodules=none); unpopulated gitlink worktree state is supported.
Index mode requires a merged non-split index (unmerged-index checks fail
deterministically); split/shared-index worktree/index requests are refused
before index access, while ordinary commit/range/artifact/object checks remain
available under isolated-index resolution. Explicit colon-leading revision
forms are rejected before Git; composite/error index-dependent expressions
fail deterministically under the inaccessible isolated index in normal and
split-index repositories (ordinary commit/tree/blob/OID/short-OID/tag-to-
commit/commit-path revisions remain supported). Attribute sources are target-
specific: commit/range uses --attr-source=<head>; index uses staged index
attributes from the temporary copy in an isolated empty worktree; worktree
uses working-tree regular readable .gitattributes files only and fails
deterministically when an indexed .gitattributes path is missing, symlinked,
non-regular or unreadable (no Git index-attribute fallback); inherited
GIT_ATTR_SOURCE/attr.tree overrides and mutable core.whitespace/refresh/color
overrides are neutralized, local core.attributesFile and per-worktree/common
info/attributes fail closed, and diagnostics are color-normalized (--no-color).
Report names come from the selected state: worktree filesystem, index entries
(temporary copy --literal-pathspecs ls-files), or final --head tree
(--literal-pathspecs ls-tree with OI-04 resolve-entry plus trailing-slash
direct-child form accepting direct blob/symlink modes 100644/100755/120000
only); OI-03 literal magic-like report-dir names are handled literally, missing
report-dir yields an empty set and non-directory fails. Planning a future
current-worktree report uses worktree filesystem visibility; index mode answers
only indexed state; historical checks use --head. Linked worktrees and
subdirectory invocation are supported while scratch bases inside target/
common/linked/main/other-worktree/redirect/enclosing-repository marker
ancestors fail closed before any scratch creation. EU-14 verified
untracked unreadable-regular/symlink/directory .gitattributes entries are
native-ignored non-fatally; untracked FIFO/device/socket/other potentially
blocking special objects and EU-15 blocking special-file include targets are
outside mandatory support/guarantee (native Git may block; no deterministic
result/diagnostic/timeout is promised). Worktree mode does not whitespace-check
untracked files; standard ignored untracked paths (.gitignore/.git/info/
exclude) are outside non-ignored coverage; external core.excludesFile fails
closed. RR-01 concurrent external mutation between validation and Git commands
is not locked; RR-02 stale shared-index refusal is conservative with no auto
cleanup.

Exit status: 0 when every requested check passes, 1 when any check fails,
2 for CLI/repository/fail-closed prerequisite, boundary, config, state,
scratch or isolation errors.
"""

from __future__ import annotations

import argparse
import fnmatch
import os
import re
import shutil
import stat
import subprocess
import sys
from dataclasses import dataclass, field

HEX_OID_RE = re.compile(r"^[0-9a-fA-F]{40}$|^[0-9a-fA-F]{64}$")
REPORT_ROUND_RE = re.compile(r"^(.*)-r(\d+)(\.[^./]+)$", re.IGNORECASE)
DEV_NULL_PATH = "/dev/null"
GIT_BOOL_TRUE = {"true", "yes", "on", "1"}
GIT_BOOL_FALSE = {"false", "no", "off", "0"}
SUPPORTED_ATTR_INDEX_MODES = {"100644", "100755"}
REPORT_FILE_MODES = {"100644", "100755", "120000"}
DIFF_BASE_FLAGS = [
    "--no-ext-diff",
    "--no-textconv",
    "--no-renames",
    "--ignore-submodules=none",
    "--no-color",
]
# Fixed non-zero pre-epoch-ish (1970-01-01T00:00:01Z) mtime used only on the
# temporary index copy before worktree content checks. It makes every normal
# entry racily clean so Git rehashes working-tree content instead of trusting
# the copied index's fresh stat-cache timestamp.
RACY_TEMP_INDEX_MTIME_NS = 1_000_000_000

HELP_EPILOG = """\
Target modes:
  worktree  default (no --head, no --index): base..working-tree diff checks
            plus non-ignored untracked paths; reads working-tree regular
            readable .gitattributes only. Staged-only changes and untracked
            trailing whitespace are not checked; use --index or --head.
  index     --index (invalid with --head): base..staged-index checks using a
            temporary index copy outside the repository and an isolated empty
            worktree; merged, non-split index only (unmerged-index checks fail
            deterministically); unstaged/untracked content and untracked report
            drafts are not visible.
  commit    --head REV (base default HEAD): base..head diff checks and final
            head-tree state checks, independent of the index/working tree.

Bounded contract (not a universal proof over arbitrary Git configs,
extensions or versions): local plain Git repos, linked worktree and
subdirectory invocation are supported within explicit supported/unsupported
states. Supported POSIX environment requires an existing non-directory
character-device /dev/null (S_ISCHR) and an existing validated scratch base
selected literally from the first non-empty TMPDIR, TEMP or TMP (or POSIX
/tmp). Python tempfile.gettempdir()/default auto-probing is never used. No-write prerequisite/discovery/config validation precedes any scratch,
config-home, hooks directory, temporary index copy, temporary file or probe
file creation; scratch/temp-index data lives outside the target repository
after full boundary validation and is cleaned on all paths (cleanup failure is
FAIL, never PASS).

Read-only isolation: every Git invocation uses sanitized child environment
(GIT_* stripped; system/global config and attributes disabled; controlled
GIT_NO_LAZY_FETCH=1), global --no-replace-objects --no-lazy-fetch, and
phase-specific hook-disabling core.hooksPath (/dev/null only during validated
no-write bootstrap discovery/config; absolute empty isolated scratch hooks
directory post-bootstrap). Revision/commit/range/artifact/object commands use
an inaccessible GIT_INDEX_FILE path under an absent scratch subdirectory so
index-dependent/composite expressions fail without reading or modifying the
real/shared index. Target worktree/index operations use a mandatory temporary
index copy outside the repository; real/linked/common index files are never
written. Target repository receives zero writes in supported states.

Unsupported states fail closed deterministically before prohibited access:
missing/directory/symlink/FIFO/socket/regular/wrong /dev/null; missing/
non-directory/unsafe scratch base or one inside target/common/linked/main/
other-worktree/redirect/ancestor repository-marker boundaries; unreadable/
invalid raw config; include.path/includeIf (readable-regular targets rejected
via raw config; a blocking special-file include target such as FIFO/device/
socket is outside the guaranteed deterministic rejection path — EU-15, native
Git may block; bounded independent oracle only); worktreeConfig/extensions;
non-zero repositoryformatversion; partial-clone/promisor config or .promisor
pack markers (no lazy fetch/transport); core.worktree/core.bare redirection;
split/shared index for worktree/index modes (commit/range still works via
index-isolated resolution); sparse/untracked-cache/fsmonitor; external
filter.*/diff.external/diff.*.command/diff.*.textconv; repository-local
core.hooksPath; core.attributesFile and per-worktree/common info/attributes;
core.autocrlf/core.eol/core.safecrlf/core.filemode/core.ignoreCase/
core.symlinks/core.excludesFile; diff.ignoreSubmodules and submodule.*.ignore;
assume-unchanged or skip-worktree entries in worktree mode;
populated submodule worktree state (modules dir, gitlink working-tree .git,
local submodule.* config) before worktree path/whitespace diffs (commit/range
and --index retain changed-gitlink detection; unpopulated gitlink worktree
state supported).

Attributes/coverage: commit/range uses --attr-source=<head>; index uses staged
index attributes from the temporary index copy in an isolated empty worktree;
worktree uses working-tree regular readable .gitattributes only and fails
deterministically if an indexed .gitattributes path is absent, symlinked,
non-regular or unreadable (no Git index-attribute fallback). Inherited
GIT_ATTR_SOURCE/attr.tree overrides are neutralized; mutable core.whitespace/
refresh/color overrides are neutralized command-scoped. EU-14: untracked
regular readable .gitattributes is honored; verified untracked unreadable
regular (mode 000) emits native EACCES warnings and is ignored, symlink emits
ELOOP warnings and is ignored, directory is silently ignored (clean rc0/defect
rc2; non-fatal outside attribute source; no fail-closed/feature expansion).
Untracked FIFO/device/socket/other potentially blocking special .gitattributes
objects are OUTSIDE mandatory support and guarantee (native Git may block; no
deterministic PASS/FAIL, fail-closed diagnostic, timeout, traversal or custom
analyzer is promised or added). Worktree doesn't check untracked whitespace;
standard ignore rules (.gitignore/.git/info/exclude) exclude ignored untracked
paths from non-ignored coverage; external core.excludesFile fails closed.

Reports (OI-03/OI-04): existing names come from working-tree filesystem
(worktree), index entries (index, temporary copy --literal-pathspecs ls-files)
or final --head tree (commit/range, --literal-pathspecs ls-tree: resolve
literal entry then enumerate trailing-slash direct children; accept direct
blob/symlink modes 100644/100755/120000 only). Missing report-dir yields empty set; non-directory
fails; planned duplicate names are still checked; report-dir must be a
normalized repository-relative literal path (absolute/parent/./empty
components rejected). Planning a new current-worktree report uses worktree
mode (filesystem visibility); index mode answers only index state; historical
checks use --head. Diagnostics are color-normalized (--no-color on diff).
Residual accepted disclosures: RR-01 concurrent external mutation between
validation and Git commands is not locked; RR-02 stale sharedindex refusal is
conservative with no automatic cleanup. Required legacy behavior: check names,
line-oriented PASS/FAIL output, RESULT: PASS/FAIL and exit categories remain
compatible for supported normal repositories. This helper is existing-stage
evidence, not a substitute for Reviewer/QA/Verifier/Critic gates.
"""


class GitError(RuntimeError):
    """A Git command failed or returned unusable output."""


class FailClosed(RuntimeError):
    """A prerequisite, boundary, config, state, scratch or isolation failure."""

    def __init__(self, category: str, message: str) -> None:
        super().__init__(message)
        self.category = category
        self.message = message


@dataclass
class CheckResult:
    name: str
    errors: list[str] = field(default_factory=list)
    detail: str = "ok"

    @property
    def ok(self) -> bool:
        return not self.errors


def _canon(path: str) -> str:
    return os.path.realpath(os.path.abspath(path))


def _is_within(child: str, parent: str) -> bool:
    child = os.path.normpath(child)
    parent = os.path.normpath(parent)
    try:
        return os.path.commonpath([child, parent]) == parent
    except ValueError:
        return False


def _find_repo_marker_ancestor(path: str) -> str | None:
    cur = os.path.normpath(path)
    while True:
        if os.path.lexists(os.path.join(cur, ".git")):
            return cur
        head = os.path.join(cur, "HEAD")
        objects = os.path.join(cur, "objects")
        try:
            head_st = os.lstat(head)
            if stat.S_ISREG(head_st.st_mode) and os.path.isdir(objects):
                return cur
        except OSError:
            pass
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return None


def _strip_git_env(base_env: dict[str, str] | None = None) -> dict[str, str]:
    env = dict(os.environ if base_env is None else base_env)
    for key in list(env):
        if key.startswith("GIT_"):
            del env[key]
    return env


def _bootstrap_env() -> dict[str, str]:
    env = _strip_git_env()
    dn = DEV_NULL_PATH
    env.update(
        {
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_ATTR_NOSYSTEM": "1",
            "GIT_NO_LAZY_FETCH": "1",
            "GIT_CONFIG_GLOBAL": dn,
            "HOME": dn,
            "XDG_CONFIG_HOME": dn,
            "GIT_INDEX_FILE": os.path.join(dn, "index"),
            "TMPDIR": dn,
            "TEMP": dn,
            "TMP": dn,
            "GIT_PAGER": "cat",
            "PAGER": "cat",
        }
    )
    return env


def _subprocess_git(
    argv: list[str], *, env: dict[str, str], cwd: str | None
) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        argv,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    # Match POSIX argv/filesystem decoding, including surrogateescape for
    # non-UTF-8 names. Text mode would also translate embedded CR to LF.
    return subprocess.CompletedProcess(
        proc.args, proc.returncode,
        os.fsdecode(proc.stdout),
        os.fsdecode(proc.stderr),
    )


def _run_bootstrap_git(
    args: list[str],
    *,
    env: dict[str, str],
    repo: str | None = None,
    git_dir: str | None = None,
    cwd: str | None = None,
) -> subprocess.CompletedProcess[str]:
    argv = ["git"]
    if repo is not None:
        argv += ["-C", repo]
    if git_dir is not None:
        argv += [f"--git-dir={git_dir}"]
    argv += [
        "-c",
        f"core.hooksPath={DEV_NULL_PATH}",
        "--no-replace-objects",
        "--no-lazy-fetch",
        *args,
    ]
    return _subprocess_git(argv, env=env, cwd=cwd)


def _git_bool(value: str) -> bool | None:
    low = value.strip().lower()
    if low in GIT_BOOL_FALSE:
        return False
    if low == "" or low in GIT_BOOL_TRUE:
        return True
    return None


def _parse_config_null(text: str) -> list[tuple[str, str]]:
    items: list[tuple[str, str]] = []
    for item in text.split("\0"):
        if not item:
            continue
        if "\n" in item:
            key, value = item.split("\n", 1)
        else:
            key, value = item, ""
        items.append((key, value))
    return items


def _validate_dev_null() -> None:
    path = DEV_NULL_PATH
    try:
        st = os.lstat(path)
    except OSError as exc:
        raise FailClosed(
            "bootstrap",
            f"validated /dev/null prerequisite unavailable ({path}): {exc}; "
            "requires an existing non-directory character device with S_ISCHR true",
        ) from exc
    if stat.S_ISLNK(st.st_mode) or stat.S_ISDIR(st.st_mode) or not stat.S_ISCHR(st.st_mode):
        raise FailClosed(
            "bootstrap",
            f"unsafe /dev/null prerequisite ({path}: mode={oct(st.st_mode)}); "
            "requires an existing non-directory character device with S_ISCHR true",
        )


def _validate_supplied_repo(raw: str) -> str:
    if not raw or "\x00" in raw:
        raise FailClosed("repository", f"invalid repository path: {raw!r}")
    canon = _canon(raw)
    try:
        st = os.stat(canon)
    except OSError as exc:
        raise FailClosed(
            "repository", f"not a Git worktree: {raw} (cannot access supplied --repo: {exc})"
        ) from exc
    if not stat.S_ISDIR(st.st_mode):
        raise FailClosed(
            "repository", f"not a Git worktree: {raw} (supplied --repo is not a directory)"
        )
    return canon


def _validate_raw_config(
    items: list[tuple[str, str]], git_dir: str, common_dir: str
) -> None:
    by_key: dict[str, list[tuple[str, str]]] = {}
    for key, value in items:
        by_key.setdefault(key.lower(), []).append((key, value))

    def last_value(lower_key: str) -> tuple[str, str]:
        return by_key[lower_key][-1]

    # Unsupported extensions.
    for lower_key, pairs in by_key.items():
        if lower_key.startswith("extensions."):
            orig = pairs[-1][0]
            raise FailClosed(
                "state",
                f"unsupported repository extension {orig}={pairs[-1][1]!r} "
                "(includes worktreeConfig/partialClone/sparseIndex/objectFormat etc.)",
            )

    # Config includes (EU-15 blocking special-file include targets are outside guarantee).
    for lower_key, pairs in by_key.items():
        if lower_key == "include.path" or lower_key.startswith("includeif."):
            orig = pairs[-1][0]
            raise FailClosed(
                "config",
                f"unsupported repository-local Git config include {orig} "
                "(raw config includes are rejected before scratch; blocking "
                "special-file include targets are outside the guaranteed rejection path)",
            )

    # Redirection / bare rejection before worktree discovery.
    if "core.worktree" in by_key:
        orig, value = last_value("core.worktree")
        target = value.strip()
        if not target:
            target = git_dir
        if not os.path.isabs(target):
            target = os.path.join(git_dir, target)
        target_can = _canon(target)
        raise FailClosed(
            "state",
            f"unsupported repository redirection: local core.worktree redirects "
            f"to {target_can}; rejected before worktree discovery or scratch creation",
        )
    if "core.bare" in by_key:
        orig, value = last_value("core.bare")
        parsed = _git_bool(value)
        if parsed is not False:
            raise FailClosed(
                "state",
                f"unsupported core.bare={value!r}; bare repositories are rejected "
                "before worktree discovery or scratch creation",
            )

    # Hook configuration.
    if "core.hookspath" in by_key:
        orig, value = last_value("core.hookspath")
        raise FailClosed(
            "config",
            f"unsupported repository-local core.hooksPath={value!r}; hooks are "
            "disabled via command-scoped core.hooksPath and local override is rejected",
        )

    # Partial-clone / promisor configuration and pack markers.
    for lower_key, pairs in by_key.items():
        if re.match(r"^remote\..+\.promisor$", lower_key):
            for orig, value in pairs:
                parsed = _git_bool(value)
                if parsed is not False:
                    raise FailClosed(
                        "state",
                        f"unsupported partial-clone/promisor config {orig}={value!r} "
                        "(promisor remote enabled); refusing before checks/lazy fetch",
                    )
        if re.match(r"^remote\..+\.partialclonefilter$", lower_key):
            orig, value = pairs[-1]
            raise FailClosed(
                "state",
                f"unsupported partial-clone/promisor config {orig} is set "
                "(partialCloneFilter); refusing before checks/lazy fetch",
            )
    pack_dirs = {
        os.path.join(git_dir, "objects", "pack"),
        os.path.join(common_dir, "objects", "pack"),
    }
    for pack_dir in sorted(pack_dirs):
        if not os.path.isdir(pack_dir):
            continue
        try:
            names = os.listdir(pack_dir)
        except OSError as exc:
            raise FailClosed(
                "state", f"cannot inspect object pack directory {pack_dir}: {exc}"
            ) from exc
        for name in names:
            if name.endswith(".promisor"):
                raise FailClosed(
                    "state",
                    f"unsupported partial-clone/promisor pack marker present: "
                    f"{os.path.join(pack_dir, name)}; refusing lazy fetch/object mutation",
                )

    # Repository format (checked after specific promisor state so partial-clone
    # repositories identify their promisor/partial-clone configuration).
    if "core.repositoryformatversion" in by_key:
        for _, value in by_key["core.repositoryformatversion"]:
            if value.strip() != "0":
                raise FailClosed(
                    "state",
                    f"unsupported core.repositoryformatversion={value!r}; only 0 is supported "
                    "(partial-clone/promisor and unsupported repository formats fail closed)",
                )

    # Sparse checkout / untracked cache / fsmonitor.
    if "core.sparsecheckout" in by_key:
        orig, value = last_value("core.sparsecheckout")
        if _git_bool(value) is not False:
            raise FailClosed(
                "state", f"unsupported sparse-checkout config {orig}={value!r}"
            )
    if "core.sparsecheckoutcone" in by_key:
        orig, value = last_value("core.sparsecheckoutcone")
        if _git_bool(value) is not False:
            raise FailClosed(
                "state", f"unsupported sparse-checkout config {orig}={value!r}"
            )
    for directory in sorted({git_dir, common_dir}):
        sparse_file = os.path.join(directory, "info", "sparse-checkout")
        if os.path.lexists(sparse_file):
            raise FailClosed(
                "state", f"unsupported sparse-checkout state file present: {sparse_file}"
            )
    if "core.untrackedcache" in by_key:
        orig, value = last_value("core.untrackedcache")
        if value.strip().lower() not in GIT_BOOL_FALSE:
            raise FailClosed(
                "state", f"unsupported untracked-cache config {orig}={value!r}"
            )
    if "core.fsmonitor" in by_key:
        orig, value = last_value("core.fsmonitor")
        if _git_bool(value) is not False:
            raise FailClosed(
                "config",
                f"unsupported external fsmonitor config {orig}={value!r} "
                "(external program execution disabled/fail-closed)",
            )

    # External filter/diff execution configuration.
    for lower_key, pairs in by_key.items():
        orig = pairs[-1][0]
        if lower_key.startswith("filter."):
            raise FailClosed(
                "config",
                f"unsupported external filter config {orig} "
                "(filter execution is disabled/fail-closed before Git)",
            )
        if lower_key == "diff.external":
            raise FailClosed(
                "config", f"unsupported external diff config {orig}"
            )
        if lower_key.startswith("diff.") and (
            lower_key.endswith(".command") or lower_key.endswith(".textconv")
        ):
            raise FailClosed(
                "config", f"unsupported external diff driver config {orig}"
            )

    # Non-versioned attribute sources.
    if "core.attributesfile" in by_key:
        orig, value = last_value("core.attributesfile")
        raise FailClosed(
            "config",
            f"unsupported non-versioned attribute source {orig}={value!r}",
        )
    for directory in sorted({git_dir, common_dir}):
        info_attr = os.path.join(directory, "info", "attributes")
        if os.path.lexists(info_attr):
            raise FailClosed(
                "config",
                f"unsupported non-versioned attribute file present: {info_attr} "
                "(per-worktree/common info/attributes is rejected)",
            )

    # Unsafe conversion/mode/path/ignore overrides.
    if "core.autocrlf" in by_key:
        orig, value = last_value("core.autocrlf")
        if value.strip().lower() not in GIT_BOOL_FALSE:
            raise FailClosed(
                "config",
                f"unsupported content-conversion config {orig}={value!r} "
                "(only false/unset is supported)",
            )
    if "core.eol" in by_key:
        orig, value = last_value("core.eol")
        if value.strip().lower() != "native":
            raise FailClosed(
                "config",
                f"unsupported content-conversion config {orig}={value!r} "
                "(only native/unset is supported)",
            )
    if "core.safecrlf" in by_key:
        orig, value = last_value("core.safecrlf")
        if _git_bool(value) is not False:
            raise FailClosed(
                "config",
                f"unsupported content-conversion config {orig}={value!r} "
                "(only false/unset is supported)",
            )
    if "core.filemode" in by_key:
        orig, value = last_value("core.filemode")
        if _git_bool(value) is not True:
            raise FailClosed(
                "config",
                f"unsupported repository config {orig}={value!r}; core.filemode=true is required",
            )
    if "core.ignorecase" in by_key:
        orig, value = last_value("core.ignorecase")
        if _git_bool(value) is not False:
            raise FailClosed(
                "config",
                f"unsupported repository config {orig}={value!r}; core.ignoreCase=false is required",
            )
    if "core.symlinks" in by_key:
        orig, value = last_value("core.symlinks")
        if _git_bool(value) is not True:
            raise FailClosed(
                "config",
                f"unsupported repository config {orig}={value!r}; core.symlinks=true is required",
            )
    if "core.excludesfile" in by_key:
        orig, value = last_value("core.excludesfile")
        raise FailClosed(
            "config",
            f"unsupported repository-local external excludes override {orig}={value!r}; "
            "standard .gitignore/.git/info/exclude are accepted",
        )
    if "diff.ignoresubmodules" in by_key:
        orig, value = last_value("diff.ignoresubmodules")
        raise FailClosed(
            "state",
            f"unsupported gitlink ignore override {orig}={value!r}; changed gitlink "
            "paths must not be suppressed",
        )
    for lower_key, pairs in by_key.items():
        if re.match(r"^submodule\..+\.ignore$", lower_key):
            orig, value = pairs[-1]
            raise FailClosed(
                "state",
                f"unsupported gitlink ignore override {orig}={value!r}; "
                "submodule.*.ignore is rejected",
            )


def _inspect_split_index(
    env: dict[str, str], git_dir: str, common_dir: str
) -> tuple[bool, list[str]]:
    proc = _run_bootstrap_git(
        ["config", "--local", "--no-includes", "--bool", "--get", "core.splitIndex"],
        env=env,
        git_dir=git_dir,
        cwd=git_dir,
    )
    configured = False
    if proc.returncode == 0:
        value = proc.stdout.strip().lower()
        if value == "true":
            configured = True
        elif value == "false":
            configured = False
        else:
            raise FailClosed(
                "config",
                f"cannot resolve core.splitIndex boolean: unexpected output {proc.stdout!r}",
            )
    elif proc.returncode == 1:
        if proc.stdout.strip() or proc.stderr.strip():
            raise FailClosed(
                "config",
                f"cannot resolve core.splitIndex unset state: "
                f"{(proc.stderr or proc.stdout).strip()}",
            )
        configured = False
    else:
        detail = (proc.stderr or proc.stdout).strip()
        raise FailClosed(
            "config",
            f"repository-local config read failure for core.splitIndex "
            f"(rc={proc.returncode}): {detail}",
        )
    shared: list[str] = []
    for directory in sorted({git_dir, common_dir}):
        try:
            names = sorted(os.listdir(directory))
        except OSError as exc:
            raise FailClosed(
                "state", f"cannot inspect Git directory {directory} for sharedindex.*: {exc}"
            ) from exc
        for name in names:
            if name.startswith("sharedindex."):
                shared.append(os.path.join(directory, name))
    return configured, shared


@dataclass
class BootstrapContext:
    supplied_path: str
    worktree_root: str
    git_dir: str
    common_dir: str
    boundary: list[str]
    config_keys: list[str]
    scratch_base: str
    mode: str


def _select_scratch_base(boundary: list[str]) -> str:
    raw_base: str | None = None
    for name in ("TMPDIR", "TEMP", "TMP"):
        value = os.environ.get(name)
        if value:
            raw_base = value
            break
    if raw_base is None:
        raw_base = "/tmp"
    base = _canon(raw_base)
    try:
        st = os.stat(base)
    except OSError as exc:
        raise FailClosed(
            "scratch",
            f"validated scratch base {raw_base!r} ({base}) does not exist: {exc}; "
            "no alternate base/probing/fallback is allowed",
        ) from exc
    if not stat.S_ISDIR(st.st_mode):
        raise FailClosed(
            "scratch",
            f"validated scratch base {raw_base!r} ({base}) is not a directory; "
            "no alternate base/probing/fallback is allowed",
        )
    for path in boundary:
        if _is_within(base, path):
            raise FailClosed(
                "scratch",
                f"validated scratch base {base} is inside target repository boundary "
                f"{path}; refusing before scratch/config-home/hooks/temp-index creation",
            )
    marker = _find_repo_marker_ancestor(base)
    if marker is not None:
        raise FailClosed(
            "scratch",
            f"validated scratch base {base} is at or inside repository-marker "
            f"ancestor {marker} (.git or bare-like HEAD+objects marker); "
            "refusing before scratch/config-home/hooks/temp-index creation",
        )
    return base


def bootstrap_discovery(args: argparse.Namespace, mode: str) -> BootstrapContext:
    canonical_repo = _validate_supplied_repo(args.repo)
    _validate_dev_null()
    env = _bootstrap_env()

    git_dir_proc = _run_bootstrap_git(
        ["rev-parse", "--absolute-git-dir"], env=env, repo=canonical_repo, cwd=canonical_repo
    )
    if git_dir_proc.returncode != 0 or not git_dir_proc.stdout.strip():
        detail = (git_dir_proc.stderr or git_dir_proc.stdout).strip()
        raise FailClosed(
            "repository", f"not a Git worktree: {args.repo} ({detail or 'discovery failed'})"
        )
    git_dir = _canon(git_dir_proc.stdout.removesuffix("\n"))
    if not os.path.isdir(git_dir):
        raise FailClosed("repository", f"anchored Git directory is not a directory: {git_dir}")

    common_proc = _run_bootstrap_git(
        ["rev-parse", "--path-format=absolute", "--git-common-dir"],
        env=env,
        repo=canonical_repo,
        cwd=canonical_repo,
    )
    if common_proc.returncode != 0 or not common_proc.stdout.strip():
        detail = (common_proc.stderr or common_proc.stdout).strip()
        raise FailClosed(
            "repository",
            f"cannot resolve anchored common Git directory for {args.repo}: {detail}",
        )
    common_dir = _canon(common_proc.stdout.removesuffix("\n"))
    if not os.path.isdir(common_dir):
        raise FailClosed("repository", f"anchored common Git directory is not a directory: {common_dir}")

    cfg_proc = _run_bootstrap_git(
        ["config", "--local", "--no-includes", "--null", "--list"],
        env=env,
        git_dir=git_dir,
        cwd=git_dir,
    )
    if cfg_proc.returncode == 0:
        raw_text = cfg_proc.stdout
    elif (
        cfg_proc.returncode == 1
        and not cfg_proc.stdout
        and not (cfg_proc.stderr or "").strip()
    ):
        raw_text = ""
    else:
        detail = (cfg_proc.stderr or cfg_proc.stdout).strip()
        raise FailClosed(
            "config",
            f"raw repository-local config read failure (rc={cfg_proc.returncode}): {detail}",
        )
    items = _parse_config_null(raw_text)
    _validate_raw_config(items, git_dir, common_dir)

    split_configured, shared_files = _inspect_split_index(env, git_dir, common_dir)
    if mode in ("worktree", "index") and (split_configured or shared_files):
        shared_text = ", ".join(shared_files) if shared_files else "none"
        raise FailClosed(
            "state",
            "unsupported split/shared-index state for worktree/index modes "
            f"(core.splitIndex configured={split_configured}; sharedindex files: {shared_text}); "
            "use a non-split index or commit/range mode (--head); refusing before "
            "index-reading/temp-copy commands",
        )

    top_proc = _run_bootstrap_git(
        ["rev-parse", "--show-toplevel"], env=env, repo=canonical_repo, cwd=canonical_repo
    )
    if top_proc.returncode != 0 or not top_proc.stdout.strip():
        detail = (top_proc.stderr or top_proc.stdout).strip()
        raise FailClosed(
            "repository",
            f"not a Git worktree: {args.repo} (anchored worktree root discovery failed: {detail})",
        )
    worktree_root = _canon(top_proc.stdout.removesuffix("\n"))
    if not os.path.isdir(worktree_root):
        raise FailClosed(
            "repository", f"resolved worktree root is not a directory: {worktree_root}"
        )
    if not _is_within(canonical_repo, worktree_root):
        raise FailClosed(
            "repository",
            f"resolved worktree root {worktree_root} does not contain supplied --repo "
            f"{canonical_repo}",
        )
    dotgit = os.path.join(worktree_root, ".git")
    if os.path.isdir(dotgit):
        if _canon(dotgit) != git_dir:
            raise FailClosed(
                "repository",
                f"worktree root {worktree_root} .git directory {_canon(dotgit)} does not "
                f"correspond to anchored Git directory {git_dir}",
            )
    elif os.path.isfile(dotgit):
        try:
            with open(dotgit, "rb") as pointer:
                first_line = os.fsdecode(pointer.readline().removesuffix(b"\n"))
        except OSError as exc:
            raise FailClosed(
                "repository", f"cannot read worktree .git metadata {dotgit}: {exc}"
            ) from exc
        if not first_line.startswith("gitdir: "):
            raise FailClosed(
                "repository",
                f"worktree root {worktree_root} .git does not point to anchored Git directory",
            )
        target = first_line[len("gitdir: ") :]
        if not os.path.isabs(target):
            target = os.path.join(worktree_root, target)
        if _canon(target) != git_dir:
            raise FailClosed(
                "repository",
                f"worktree root {worktree_root} .git target {_canon(target)} does not "
                f"correspond to anchored Git directory {git_dir}",
            )
    else:
        raise FailClosed(
            "repository", f"worktree root {worktree_root} has no .git entry"
        )

    boundary: list[str] = []
    for path in (canonical_repo, worktree_root, git_dir, common_dir):
        if path not in boundary:
            boundary.append(path)
    scratch_base = _select_scratch_base(boundary)
    config_keys = sorted({key.lower() for key, _ in items})
    return BootstrapContext(
        supplied_path=canonical_repo,
        worktree_root=worktree_root,
        git_dir=git_dir,
        common_dir=common_dir,
        boundary=boundary,
        config_keys=config_keys,
        scratch_base=scratch_base,
        mode=mode,
    )


def _remove_tree(root: str) -> str | None:
    try:
        shutil.rmtree(root)
    except FileNotFoundError:
        return None
    except OSError as exc:
        return str(exc)
    return None


def _create_scratch_layout(root: str) -> None:
    for name in ("home", "xdg", "hooks", "index", "isolate", "empty-worktree", "tmp"):
        os.mkdir(os.path.join(root, name), 0o700)
    fd = os.open(os.path.join(root, "global.gitconfig"), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)


def _copy_index_file(src: str, dest: str) -> None:
    with open(src, "rb") as handle:
        data = handle.read()
    fd = os.open(dest, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data)
            out.flush()
    except Exception:
        try:
            os.unlink(dest)
        except OSError:
            pass
        raise


def _prepare_worktree_temp_index(path: str | None) -> None:
    """Force Git racily-clean rehash on the temporary worktree index copy."""
    if not path:
        raise FailClosed(
            "isolation",
            "temporary index copy is unavailable for worktree content checks; "
            "no fallback to the original index",
        )
    try:
        os.utime(path, ns=(RACY_TEMP_INDEX_MTIME_NS, RACY_TEMP_INDEX_MTIME_NS))
        st = os.lstat(path)
    except OSError as exc:
        raise FailClosed(
            "isolation",
            f"cannot set racily-clean timestamp on temporary index copy {path}: "
            f"{exc}; no fallback to the original index",
        ) from exc
    if not stat.S_ISREG(st.st_mode) or st.st_mtime_ns != RACY_TEMP_INDEX_MTIME_NS:
        raise FailClosed(
            "isolation",
            f"temporary index copy timestamp verification failed for {path} "
            f"(mtime_ns={st.st_mtime_ns}); no fallback to the original index",
        )


class Scratch:
    def __init__(self, root: str, boundary: list[str]) -> None:
        self.root = root
        self.boundary = list(boundary)
        self.home = os.path.join(root, "home")
        self.xdg = os.path.join(root, "xdg")
        self.hooks = os.path.join(root, "hooks")
        self.index_dir = os.path.join(root, "index")
        self.isolate = os.path.join(root, "isolate")
        self.isolated_index = os.path.join(root, "isolate", "unavailable", "index")
        self.empty_worktree = os.path.join(root, "empty-worktree")
        self.tmp = os.path.join(root, "tmp")
        self.global_config = os.path.join(root, "global.gitconfig")
        self._copy_counter = 0
        self.temp_index_paths: list[str] = []

    @classmethod
    def create(cls, base: str, boundary: list[str]) -> "Scratch":
        root = ""
        for _ in range(16):
            name = f".sdlc-preflight-{os.getpid()}-{os.urandom(8).hex()}"
            candidate = os.path.join(base, name)
            if any(_is_within(candidate, path) for path in boundary):
                raise FailClosed(
                    "scratch",
                    f"intended scratch path {candidate} is inside target repository boundary",
                )
            try:
                os.mkdir(candidate, 0o700)
                root = candidate
                break
            except FileExistsError:
                continue
            except OSError as exc:
                raise FailClosed(
                    "scratch",
                    f"cannot create scratch directory under validated base {base}: {exc}",
                ) from exc
        if not root:
            raise FailClosed("scratch", f"cannot allocate unique scratch directory under {base}")
        scratch = cls(root, boundary)
        try:
            os.chmod(root, 0o700)
            real_root = _canon(root)
            if any(_is_within(real_root, path) for path in boundary):
                raise FailClosed(
                    "scratch", f"created scratch root {real_root} is inside target boundary"
                )
            _create_scratch_layout(root)
            for path in (
                scratch.home,
                scratch.xdg,
                scratch.hooks,
                scratch.index_dir,
                scratch.isolate,
                scratch.empty_worktree,
                scratch.tmp,
                scratch.global_config,
            ):
                real_path = _canon(path)
                if any(_is_within(real_path, boundary_path) for boundary_path in boundary):
                    raise FailClosed(
                        "scratch",
                        f"scratch path {real_path} is inside target repository boundary",
                    )
        except FailClosed as exc:
            cleanup_err = _remove_tree(root)
            if cleanup_err:
                raise FailClosed(
                    "scratch", f"{exc.message}; partial scratch cleanup failed: {cleanup_err}"
                ) from exc
            raise
        except Exception as exc:
            cleanup_err = _remove_tree(root)
            message = f"temporary scratch setup failed under validated base {base}: {exc}"
            if cleanup_err:
                message += f"; partial scratch cleanup failed: {cleanup_err}"
            raise FailClosed("scratch", message) from exc
        return scratch

    def create_index_copy(self, git_dir: str) -> str:
        src = os.path.join(git_dir, "index")
        try:
            st = os.lstat(src)
        except OSError as exc:
            raise FailClosed(
                "isolation",
                f"target Git index is absent or unreadable: {src}: {exc}; "
                "no fallback to the original index",
            ) from exc
        if not stat.S_ISREG(st.st_mode):
            raise FailClosed(
                "isolation",
                f"target Git index is not a regular file: {src}; "
                "refusing temporary index copy with no fallback",
            )
        self._copy_counter += 1
        dest = os.path.join(self.index_dir, f"index-{self._copy_counter}")
        if any(_is_within(_canon(dest), path) for path in self.boundary):
            raise FailClosed(
                "isolation", f"temporary index copy path {dest} is inside target repository boundary"
            )
        try:
            _copy_index_file(src, dest)
        except OSError as exc:
            raise FailClosed(
                "isolation",
                f"temporary index copy failed for {src}: {exc}; "
                "no fallback to the original index",
            ) from exc
        if any(_is_within(_canon(dest), path) for path in self.boundary):
            raise FailClosed(
                "isolation", f"temporary index copy {dest} resolved inside target repository boundary"
            )
        self.temp_index_paths.append(dest)
        return dest

    def cleanup(self) -> str | None:
        return _remove_tree(self.root)


class PostGit:
    def __init__(self, ctx: BootstrapContext, scratch: Scratch) -> None:
        self.ctx = ctx
        self.scratch = scratch

    def env(self, index_file: str) -> dict[str, str]:
        env = _strip_git_env()
        env.update(
            {
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_ATTR_NOSYSTEM": "1",
                "GIT_NO_LAZY_FETCH": "1",
                "GIT_CONFIG_GLOBAL": self.scratch.global_config,
                "HOME": self.scratch.home,
                "XDG_CONFIG_HOME": self.scratch.xdg,
                "TMPDIR": self.scratch.tmp,
                "TEMP": self.scratch.tmp,
                "TMP": self.scratch.tmp,
                "GIT_INDEX_FILE": index_file,
                "GIT_PAGER": "cat",
                "PAGER": "cat",
            }
        )
        return env

    def _prefix(
        self,
        *,
        literal: bool = False,
        attr_source: str | None = None,
        extra_config: list[tuple[str, str]] | None = None,
    ) -> list[str]:
        opts = ["-c", f"core.hooksPath={self.scratch.hooks}"]
        for key, value in extra_config or []:
            opts += ["-c", f"{key}={value}"]
        if literal:
            opts.append("--literal-pathspecs")
        if attr_source is not None:
            opts.append(f"--attr-source={attr_source}")
        opts += ["--no-replace-objects", "--no-lazy-fetch"]
        return opts

    def run_anchor(
        self,
        args: list[str],
        *,
        index_file: str | None = None,
        literal: bool = False,
        attr_source: str | None = None,
        extra_config: list[tuple[str, str]] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        target_index = index_file if index_file is not None else self.scratch.isolated_index
        argv = [
            "git",
            "-C",
            self.ctx.worktree_root,
            *self._prefix(literal=literal, attr_source=attr_source, extra_config=extra_config),
            *args,
        ]
        return _subprocess_git(
            argv, env=self.env(target_index), cwd=self.ctx.worktree_root
        )

    def run_index_context(
        self,
        args: list[str],
        *,
        index_file: str,
        literal: bool = False,
        extra_config: list[tuple[str, str]] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        argv = [
            "git",
            *self._prefix(literal=literal, extra_config=extra_config),
            f"--git-dir={self.ctx.git_dir}",
            f"--work-tree={self.scratch.empty_worktree}",
            *args,
        ]
        return _subprocess_git(
            argv, env=self.env(index_file), cwd=self.scratch.empty_worktree
        )


def check_rev_argument(rev: str) -> str:
    if not isinstance(rev, str):
        raise GitError(f"invalid revision argument: {rev!r}")
    if rev.startswith(":"):
        raise GitError(
            f"invalid revision argument: {rev!r} (index-dependent colon-leading "
            "revision syntax is rejected before Git; use --index for index state)"
        )
    if not rev or rev.startswith("-") or any(ch.isspace() for ch in rev):
        raise GitError(f"invalid revision argument: {rev!r}")
    return rev


def _parse_single_oid(proc: subprocess.CompletedProcess[str], label: str) -> str:
    out = proc.stdout.strip()
    lines = [line.strip() for line in out.splitlines() if line.strip()]
    if len(lines) != 1 or not HEX_OID_RE.fullmatch(lines[0]):
        raise GitError(
            f"ambiguous or malformed object resolution for {label!r} under isolated "
            f"index (got {out!r})"
        )
    return lines[0]


def resolve_commit_git(git: PostGit, rev: str) -> str:
    rev = check_rev_argument(rev)
    proc = git.run_anchor(["rev-parse", "--verify", f"{rev}^{{commit}}"])
    if proc.returncode != 0 or not proc.stdout.strip():
        detail = (proc.stderr or proc.stdout).strip()
        message = f"commit not found: {rev}"
        if detail:
            message += f" ({detail})"
        raise GitError(message)
    if (proc.stderr or "").strip():
        raise GitError(
            f"ambiguous or warning revision resolution for {rev!r} under isolated index "
            f"(no fallback): {proc.stderr.strip()}"
        )
    return _parse_single_oid(proc, rev)


def normalize_repo_path(raw: str, *, allow_glob: bool = False) -> str:
    value = raw
    while value.startswith("./"):
        value = value[2:]
    if not value or value.startswith("/") or value.startswith("\\"):
        raise ValueError(f"path must be repository-relative: {raw!r}")
    parts = value.split("/")
    if any(part == ".." for part in parts):
        raise ValueError(f"parent traversal is not allowed: {raw!r}")
    value = "/".join(part for part in parts if part not in ("", "."))
    if not value:
        raise ValueError(f"empty repository-relative path: {raw!r}")
    if not allow_glob and any(ch in value for ch in "*?["):
        raise ValueError(f"write-set/protected exact path must not contain globs: {raw!r}")
    return value


def normalize_report_dir(raw: str) -> str:
    value = raw
    if not value or "\x00" in value:
        raise ValueError(f"report-dir must be a normalized repository-relative path: {raw!r}")
    if value.startswith("/") or "\\" in value:
        raise ValueError(f"report-dir must be repository-relative: {raw!r}")
    parts = value.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise ValueError(
            f"report-dir must be a normalized repository-relative path: {raw!r}"
        )
    return value


def parse_artifact(spec: str) -> tuple[str, str, str | None]:
    if spec.startswith(":"):
        raise ValueError(
            f"invalid revision argument: {spec!r} (index-dependent colon-leading "
            "artifact commit syntax is rejected before Git)"
        )
    if ":" not in spec:
        raise ValueError(f"artifact must be COMMIT:PATH[=BLOB]: {spec!r}")
    commit, rest = spec.split(":", 1)
    if not commit or not rest:
        raise ValueError(f"artifact must be COMMIT:PATH[=BLOB]: {spec!r}")
    expected_blob: str | None = None
    path = rest
    if "=" in rest:
        candidate_path, candidate_blob = rest.rsplit("=", 1)
        if HEX_OID_RE.fullmatch(candidate_blob):
            path = candidate_path
            expected_blob = candidate_blob.lower()
    if not path or path.startswith("/"):
        raise ValueError(f"artifact path must be relative: {spec!r}")
    return check_rev_argument(commit), path, expected_blob


def _parse_ls_files_stage(text: str) -> list[tuple[str, str, str, str]]:
    entries: list[tuple[str, str, str, str]] = []
    for record in text.split("\0"):
        if not record:
            continue
        if "\t" not in record:
            raise GitError(f"unexpected git ls-files --stage output record: {record!r}")
        meta, path = record.split("\t", 1)
        parts = meta.split()
        if len(parts) < 3:
            raise GitError(f"unexpected git ls-files --stage metadata: {meta!r}")
        entries.append((parts[0], parts[1], parts[2], path))
    return entries


def _parse_ls_tree(text: str) -> list[tuple[str, str, str, str]]:
    entries: list[tuple[str, str, str, str]] = []
    for record in text.split("\0"):
        if not record:
            continue
        if "\t" not in record:
            raise GitError(f"unexpected git ls-tree output record: {record!r}")
        meta, path = record.split("\t", 1)
        parts = meta.split()
        if len(parts) != 3:
            raise GitError(f"unexpected git ls-tree metadata: {meta!r}")
        entries.append((parts[0], parts[1], parts[2], path))
    return entries


def _with_state(message: str, state_desc: str) -> str:
    return f"{message} (checked state: {state_desc})"


def check_artifacts(git: PostGit, specs: list[str]) -> CheckResult:
    result = CheckResult("artifacts")
    for spec in specs:
        try:
            commit, path, expected_blob = parse_artifact(spec)
        except (ValueError, GitError) as exc:
            result.errors.append(str(exc))
            continue
        try:
            commit_oid = resolve_commit_git(git, commit)
        except GitError as exc:
            result.errors.append(str(exc))
            continue
        proc = git.run_anchor(
            ["rev-parse", "--verify", f"{commit_oid}:{path}"]
        )
        oid = proc.stdout.strip()
        if proc.returncode != 0 or not oid:
            detail = (proc.stderr or proc.stdout).strip()
            message = f"path not found at commit {commit} ({commit_oid}): {path}"
            if detail:
                message += f" ({detail})"
            result.errors.append(message)
            continue
        if (proc.stderr or "").strip():
            result.errors.append(
                f"ambiguous or warning path resolution for {commit}:{path} "
                f"under isolated index (no fallback): {proc.stderr.strip()}"
            )
            continue
        try:
            parsed_oid = _parse_single_oid(proc, f"{commit}:{path}")
        except GitError as exc:
            result.errors.append(str(exc))
            continue
        type_proc = git.run_anchor(["cat-file", "-t", parsed_oid])
        obj_type = type_proc.stdout.strip()
        if type_proc.returncode != 0 or obj_type != "blob":
            result.errors.append(
                f"path is not a blob at commit {commit}: {path} "
                f"(type={obj_type or 'unknown'})"
            )
            continue
        if expected_blob is not None and parsed_oid.lower() != expected_blob:
            result.errors.append(
                f"blob mismatch for {commit}:{path}: expected {expected_blob}, "
                f"actual {parsed_oid}"
            )
            continue
    if not result.errors:
        result.detail = (
            f"{len(specs)} binding(s) verified "
            "(explicit commit/path/blob inputs; isolated-index resolution)"
        )
    return result


def check_objects(git: PostGit, specs: list[str]) -> CheckResult:
    result = CheckResult("objects")
    types: list[str] = []
    for spec in specs:
        try:
            rev = check_rev_argument(spec)
            proc = git.run_anchor(["rev-parse", "--verify", rev])
            if proc.returncode != 0 or not proc.stdout.strip():
                detail = (proc.stderr or proc.stdout).strip()
                message = f"object not found: {spec}"
                if detail:
                    message += f" ({detail})"
                raise GitError(message)
            if (proc.stderr or "").strip():
                raise GitError(
                    f"ambiguous or warning object resolution for {spec!r} under isolated "
                    f"index (no fallback): {proc.stderr.strip()}"
                )
            oid = _parse_single_oid(proc, spec)
            type_proc = git.run_anchor(["cat-file", "-t", oid])
            obj_type = type_proc.stdout.strip()
            if type_proc.returncode != 0 or not obj_type:
                raise GitError(f"cannot read object type: {spec}")
            types.append(f"{spec}={obj_type}")
        except GitError as exc:
            result.errors.append(str(exc))
    if not result.errors:
        result.detail = (
            ", ".join(types) + " (explicit object inputs; isolated-index resolution)"
        )
    return result


def _required_paths_commit(
    git: PostGit, head_oid: str, paths: list[str], state_desc: str
) -> CheckResult:
    result = CheckResult("required-paths")
    for raw in paths:
        try:
            path = normalize_repo_path(raw)
        except ValueError as exc:
            result.errors.append(str(exc))
            continue
        proc = git.run_anchor(["cat-file", "-e", f"{head_oid}:{path}"])
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout).strip()
            message = f"required path missing at {head_oid}: {path}"
            if detail:
                message += f" ({detail})"
            result.errors.append(_with_state(message, state_desc))
    if not result.errors:
        result.detail = (
            f"{len(paths)} path(s) present in commit {head_oid} tree ({state_desc})"
        )
    return result


def _required_paths_worktree(
    ctx: BootstrapContext, paths: list[str], state_desc: str
) -> CheckResult:
    result = CheckResult("required-paths")
    for raw in paths:
        try:
            path = normalize_repo_path(raw)
        except ValueError as exc:
            result.errors.append(str(exc))
            continue
        if not os.path.lexists(os.path.join(ctx.worktree_root, path)):
            result.errors.append(
                _with_state(f"required path missing in worktree: {path}", state_desc)
            )
    if not result.errors:
        result.detail = f"{len(paths)} path(s) present in working tree ({state_desc})"
    return result


def _required_paths_index(
    git: PostGit,
    scratch: Scratch,
    temp_index: str,
    paths: list[str],
    state_desc: str,
) -> CheckResult:
    result = CheckResult("required-paths")
    for raw in paths:
        try:
            path = normalize_repo_path(raw)
        except ValueError as exc:
            result.errors.append(str(exc))
            continue
        try:
            proc = git.run_index_context(
                ["ls-files", "--stage", "-z", "--", path],
                index_file=temp_index,
                literal=True,
                extra_config=[("attr.tree", "")],
            )
            if proc.returncode != 0:
                detail = (proc.stderr or proc.stdout).strip()
                result.errors.append(
                    _with_state(
                        f"git ls-files failed for required path {path} "
                        f"(rc={proc.returncode}): {detail}",
                        state_desc,
                    )
                )
                continue
            records = _parse_ls_files_stage(proc.stdout)
        except GitError as exc:
            result.errors.append(_with_state(str(exc), state_desc))
            continue
        if not records:
            result.errors.append(
                _with_state(f"required path missing in Git index: {path}", state_desc)
            )
    if not result.errors:
        result.detail = (
            f"{len(paths)} path(s) present in Git index via temporary index copy ({state_desc})"
        )
    return result


def normalized_report_key(name: str) -> str:
    lowered = name.casefold()
    match = REPORT_ROUND_RE.match(lowered)
    if match:
        return f"{match.group(1)}-r{int(match.group(2))}{match.group(3)}"
    return lowered


def _build_report_result(
    report_dir: str | None,
    report_names: list[str],
    existing_names: list[str],
    state_label: str,
    listing_detail: str,
    initial_errors: list[str] | None = None,
) -> CheckResult:
    result = CheckResult("report-names")
    if initial_errors:
        result.errors.extend(initial_errors)
    existing_keys: dict[str, str] = {}
    for name in sorted(set(existing_names)):
        key = normalized_report_key(name)
        if key in existing_keys:
            result.errors.append(
                f"existing report name collision in {report_dir} ({state_label}): "
                f"{existing_keys[key]!r} and {name!r} normalize to {key!r}"
            )
        else:
            existing_keys[key] = name

    planned_keys: dict[str, str] = {}
    for name in report_names:
        if "/" in name or "\\" in name or name in (".", ".."):
            result.errors.append(f"report-name must be a basename: {name!r}")
            continue
        key = normalized_report_key(name)
        if key in planned_keys:
            result.errors.append(
                f"duplicate planned report name: {planned_keys[key]!r} and {name!r}"
            )
        elif key in existing_keys:
            result.errors.append(
                f"report name collision: planned {name!r} conflicts with existing "
                f"{existing_keys[key]!r} in {report_dir} ({state_label})"
            )
        else:
            planned_keys[key] = name

    if not result.errors:
        count = len(report_names) if report_names else len(existing_names)
        extra = f"; {listing_detail}" if listing_detail else ""
        result.detail = (
            f"{count} report name(s) unique (checked state: {state_label}; "
            f"report-dir: {report_dir}{extra})"
        )
    return result


def _report_names_worktree(
    ctx: BootstrapContext,
    report_dir: str | None,
    report_names: list[str],
) -> CheckResult:
    if report_dir is None:
        state_label = "working-tree report planning (no report-dir listing)"
        return _build_report_result(
            None,
            report_names,
            [],
            state_label,
            "planned names only; worktree filesystem is authoritative for future report planning",
        )
    full = os.path.join(ctx.worktree_root, report_dir)
    state_label = f"working-tree filesystem directory {report_dir}"
    if not os.path.lexists(full):
        return _build_report_result(
            report_dir,
            report_names,
            [],
            state_label,
            "direct filesystem entries; missing directory yields empty existing set",
        )
    if not os.path.isdir(full):
        return _build_report_result(
            report_dir,
            report_names,
            [],
            state_label,
            "",
            initial_errors=[f"report-dir is not a directory: {report_dir}"],
        )
    try:
        names = sorted(os.listdir(full))
    except OSError as exc:
        return CheckResult(
            "report-names",
            [f"cannot read report-dir {report_dir} in working tree: {exc}"],
        )
    existing: list[str] = []
    for name in names:
        entry = os.path.join(full, name)
        try:
            st = os.lstat(entry)
        except OSError:
            continue
        if stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode):
            existing.append(name)
    return _build_report_result(
        report_dir,
        report_names,
        existing,
        state_label,
        "direct filesystem file/symlink entries (tracked/untracked/ignored visible); "
        "planning a current-worktree report uses filesystem visibility",
    )


def _report_names_index(
    git: PostGit,
    temp_index: str,
    report_dir: str | None,
    report_names: list[str],
) -> CheckResult:
    if report_dir is None:
        state_label = "Git index report planning (no report-dir listing)"
        return _build_report_result(
            None,
            report_names,
            [],
            state_label,
            "planned names only; index state is authoritative only for indexed names",
        )
    state_label = f"Git index temporary index copy directory {report_dir}"
    try:
        proc = git.run_index_context(
            ["ls-files", "--stage", "-z", "--", report_dir],
            index_file=temp_index,
            literal=True,
            extra_config=[("attr.tree", "")],
        )
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout).strip()
            return CheckResult(
                "report-names",
                [
                    f"git ls-files failed for report-dir {report_dir} "
                    f"(rc={proc.returncode}): {detail} (checked state: {state_label})"
                ],
            )
        records = _parse_ls_files_stage(proc.stdout)
    except GitError as exc:
        return CheckResult("report-names", [_with_state(str(exc), state_label)])
    prefix = report_dir + "/"
    exact = [rec for rec in records if rec[3] == report_dir]
    if exact:
        return _build_report_result(
            report_dir,
            report_names,
            [],
            state_label,
            "",
            initial_errors=[f"report-dir is not a directory: {report_dir}"],
        )
    existing: list[str] = []
    for mode, _oid, _stage, path in records:
        if not path.startswith(prefix):
            continue
        remainder = path[len(prefix) :]
        if not remainder or "/" in remainder:
            continue
        if mode in REPORT_FILE_MODES:
            existing.append(remainder)
    return _build_report_result(
        report_dir,
        report_names,
        existing,
        state_label,
        "ls-files --stage temp-index copy with --literal-pathspecs; "
        "direct blob/symlink modes 100644/100755/120000 only; unstaged/untracked drafts invisible",
    )


def _report_names_commit(
    git: PostGit,
    head_oid: str,
    report_dir: str | None,
    report_names: list[str],
) -> CheckResult:
    if report_dir is None:
        state_label = f"--head tree {head_oid} report planning (no report-dir listing)"
        return _build_report_result(
            None,
            report_names,
            [],
            state_label,
            "planned names only; committed head tree is authoritative for historical names",
        )
    state_label = f"--head tree {head_oid} directory {report_dir}"
    try:
        entry_proc = git.run_anchor(
            ["ls-tree", "-z", head_oid, "--", report_dir],
            literal=True,
            extra_config=[("attr.tree", "")],
        )
        if entry_proc.returncode != 0:
            detail = (entry_proc.stderr or entry_proc.stdout).strip()
            return CheckResult(
                "report-names",
                [
                    f"git ls-tree entry lookup failed for report-dir {report_dir} "
                    f"(rc={entry_proc.returncode}): {detail} (checked state: {state_label})"
                ],
            )
        entry_records = _parse_ls_tree(entry_proc.stdout)
        matching = [rec for rec in entry_records if rec[3] == report_dir]
        if not matching:
            return _build_report_result(
                report_dir,
                report_names,
                [],
                state_label,
                "ls-tree resolve-entry then trailing-slash direct children with "
                "--literal-pathspecs; missing directory yields empty existing set",
            )
        mode, _typ, _oid, _path = matching[-1]
        if mode != "040000":
            return _build_report_result(
                report_dir,
                report_names,
                [],
                state_label,
                "",
                initial_errors=[f"report-dir is not a directory: {report_dir}"],
            )
        children_proc = git.run_anchor(
            ["ls-tree", "-z", head_oid, "--", report_dir + "/"],
            literal=True,
            extra_config=[("attr.tree", "")],
        )
        if children_proc.returncode != 0:
            detail = (children_proc.stderr or children_proc.stdout).strip()
            return CheckResult(
                "report-names",
                [
                    f"git ls-tree direct-child listing failed for report-dir {report_dir} "
                    f"(rc={children_proc.returncode}): {detail} (checked state: {state_label})"
                ],
            )
        children = _parse_ls_tree(children_proc.stdout)
    except GitError as exc:
        return CheckResult("report-names", [_with_state(str(exc), state_label)])
    prefix = report_dir + "/"
    existing: list[str] = []
    for mode, typ, _oid, path in children:
        if not path.startswith(prefix):
            continue
        remainder = path[len(prefix) :]
        if not remainder or "/" in remainder:
            continue
        if mode in REPORT_FILE_MODES and typ == "blob":
            existing.append(remainder)
    return _build_report_result(
        report_dir,
        report_names,
        existing,
        state_label,
        "ls-tree resolve-entry then trailing-slash direct children with "
        "--literal-pathspecs; direct blob/symlink modes 100644/100755/120000 only; "
        "child trees/gitlinks excluded",
    )


def _detect_populated_worktree(
    git: PostGit,
    ctx: BootstrapContext,
    scratch: Scratch,
    temp_index: str,
    base_oid: str | None,
) -> None:
    indicators: list[str] = []
    for label, directory in (("per-worktree", ctx.git_dir), ("common", ctx.common_dir)):
        modules_dir = os.path.join(directory, "modules")
        if os.path.isdir(modules_dir):
            indicators.append(f"{label} modules directory {modules_dir}")
    gitlinks: set[str] = set()
    if base_oid is not None:
        proc = git.run_anchor(
            ["ls-tree", "-r", "-z", "--full-tree", base_oid],
            extra_config=[("attr.tree", "")],
        )
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout).strip()
            raise FailClosed(
                "state",
                f"populated-submodule detection failed (git ls-tree): {detail}",
            )
        try:
            for mode, _typ, _oid, path in _parse_ls_tree(proc.stdout):
                if mode == "160000":
                    gitlinks.add(path)
        except GitError as exc:
            raise FailClosed("state", f"populated-submodule detection failed: {exc}") from exc
    ls_proc = git.run_anchor(
        ["ls-files", "--stage", "-z"],
        index_file=temp_index,
        extra_config=[("attr.tree", "")],
    )
    if ls_proc.returncode != 0:
        detail = (ls_proc.stderr or ls_proc.stdout).strip()
        raise FailClosed(
            "state", f"populated-submodule detection failed (git ls-files): {detail}"
        )
    try:
        for mode, _oid, _stage, path in _parse_ls_files_stage(ls_proc.stdout):
            if mode == "160000":
                gitlinks.add(path)
    except GitError as exc:
        raise FailClosed("state", f"populated-submodule detection failed: {exc}") from exc
    for path in sorted(gitlinks):
        dotgit = os.path.join(ctx.worktree_root, path, ".git")
        if os.path.lexists(dotgit):
            indicators.append(f"tracked gitlink {path} has working-tree .git entry")
    for key in ctx.config_keys:
        if key.startswith("submodule.") and not key.endswith(".ignore"):
            indicators.append(f"repository-local config {key}")
    if indicators:
        raise FailClosed(
            "state",
            "populated submodule worktree state is unsupported for worktree "
            "path/whitespace checks (detected: "
            + "; ".join(indicators)
            + "); use commit/range mode (--head) or --index for gitlink changes",
        )


def _validate_worktree_indexed_attrs(
    git: PostGit,
    ctx: BootstrapContext,
    temp_index: str,
) -> str | None:
    proc = git.run_anchor(
        ["ls-files", "--stage", "-z"],
        index_file=temp_index,
        extra_config=[("attr.tree", "")],
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        return (
            f"cannot enumerate indexed .gitattributes in worktree mode "
            f"(git ls-files rc={proc.returncode}): {detail}"
        )
    try:
        entries = _parse_ls_files_stage(proc.stdout)
    except GitError as exc:
        return f"cannot enumerate indexed .gitattributes in worktree mode: {exc}"
    attr_entries = [
        (mode, path)
        for mode, _oid, _stage, path in entries
        if path == ".gitattributes" or path.endswith("/.gitattributes")
    ]
    problems: list[str] = []
    for mode, path in attr_entries:
        if mode not in SUPPORTED_ATTR_INDEX_MODES:
            problems.append(f"{path}: indexed entry mode {mode} is not a regular file")
        disk = os.path.join(ctx.worktree_root, path)
        try:
            st = os.lstat(disk)
        except FileNotFoundError:
            problems.append(f"{path}: absent from working tree")
            continue
        except OSError as exc:
            problems.append(f"{path}: cannot inspect working-tree entry: {exc}")
            continue
        if not stat.S_ISREG(st.st_mode):
            problems.append(f"{path}: not a regular file (symlink/non-regular)")
            continue
        try:
            with open(disk, "rb"):
                pass
        except OSError as exc:
            problems.append(f"{path}: unreadable: {exc}")
    if problems:
        return (
            "unsupported/mixed worktree attribute state for indexed .gitattributes: "
            + "; ".join(problems)
            + "; refusing Git index-attribute fallback"
        )
    return None


def _validate_index_mode_attrs(git: PostGit, temp_index: str) -> str | None:
    proc = git.run_index_context(
        ["ls-files", "--stage", "-z"],
        index_file=temp_index,
        extra_config=[("attr.tree", "")],
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        return (
            f"cannot enumerate indexed .gitattributes in index mode "
            f"(git ls-files rc={proc.returncode}): {detail}"
        )
    try:
        entries = _parse_ls_files_stage(proc.stdout)
    except GitError as exc:
        return f"cannot enumerate indexed .gitattributes in index mode: {exc}"
    problems = [
        f"{path}: indexed .gitattributes entry mode {mode} is not a regular blob file"
        for mode, _oid, _stage, path in entries
        if (path == ".gitattributes" or path.endswith("/.gitattributes"))
        and mode not in SUPPORTED_ATTR_INDEX_MODES
    ]
    if problems:
        return (
            "unsupported indexed .gitattributes attribute state: "
            + "; ".join(problems)
            + "; no symlink/non-regular attribute support"
        )
    return None


def _validate_commit_mode_attrs(git: PostGit, head_oid: str) -> str | None:
    proc = git.run_anchor(
        ["ls-tree", "-r", "-z", "--full-tree", head_oid],
        extra_config=[("attr.tree", "")],
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        return (
            f"cannot enumerate target .gitattributes in --head tree "
            f"(git ls-tree rc={proc.returncode}): {detail}"
        )
    try:
        entries = _parse_ls_tree(proc.stdout)
    except GitError as exc:
        return f"cannot enumerate target .gitattributes in --head tree: {exc}"
    problems = [
        f"{path}: target entry mode {mode} is not a regular blob file"
        for mode, _typ, _oid, path in entries
        if (path == ".gitattributes" or path.endswith("/.gitattributes"))
        and mode not in SUPPORTED_ATTR_INDEX_MODES
    ]
    if problems:
        return (
            f"unsupported non-regular .gitattributes in --head tree {head_oid}: "
            + "; ".join(problems)
            + "; only regular blob modes 100644/100755 are supported and no "
            "symlink/non-regular attribute support is added"
        )
    return None


def _check_worktree_flags(git: PostGit, temp_index: str) -> None:
    proc = git.run_index_context(
        ["ls-files", "-v", "-z"], index_file=temp_index, extra_config=[("attr.tree", "")]
    )
    if proc.returncode != 0:
        raise FailClosed("state", f"cannot inspect worktree index flags: {proc.stderr.strip()}")
    # H is ordinary and M is unmerged. S skips the worktree and lowercase
    # tags indicate assume-unchanged. Neither is fixed by aging the copy.
    for entry in proc.stdout.split("\0"):
        if not entry or entry.startswith(("H ", "M ")):
            continue
        raise FailClosed(
            "state",
            f"unsupported worktree index entry {entry!r}: assume-unchanged, "
            "skip-worktree or unknown flags prevent reliable working-file checks",
        )


def _detect_unmerged_index(git: PostGit, temp_index: str) -> list[str]:
    proc = git.run_index_context(
        ["ls-files", "-u", "-z"], index_file=temp_index, extra_config=[("attr.tree", "")]
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        raise FailClosed(
            "state", f"unmerged index detection failed (git ls-files -u): {detail}"
        )
    try:
        entries = _parse_ls_files_stage(proc.stdout)
    except GitError as exc:
        raise FailClosed("state", f"unmerged index detection failed: {exc}") from exc
    return sorted({path for _mode, _oid, _stage, path in entries})


def _unmerged_error(paths: list[str]) -> str:
    return (
        "unmerged Git index entries are unsupported in index mode "
        f"(paths: {', '.join(paths)}); resolve the index before --index or use "
        "commit/range mode"
    )


def _state_desc(mode: str, base_oid: str | None, head_oid: str | None) -> str:
    base_label = base_oid or "unresolved"
    if mode == "worktree":
        return (
            f"working tree vs base {base_label} "
            "(temporary index copy outside repository; populated submodules refused)"
        )
    if mode == "index":
        return (
            f"Git index vs base {base_label} (merged non-split index via temporary "
            "index copy outside repository; isolated empty worktree)"
        )
    head_label = head_oid or "unresolved"
    return (
        f"commit range {base_label}..{head_label} "
        f"(final target attributes/state: --head tree {head_label})"
    )


def _attr_desc(mode: str, head_oid: str | None) -> str:
    if mode == "commit":
        return (
            f"attributes from --head tree {head_oid or 'unresolved'}; "
            "local/global attr.tree and inherited GIT_ATTR_SOURCE neutralized/overridden"
        )
    if mode == "index":
        return (
            "attributes from staged/index .gitattributes in temporary index copy; "
            "working-tree attributes excluded; attr.tree/GIT_ATTR_SOURCE neutralized"
        )
    return (
        "working-tree regular readable .gitattributes files only (indexed paths "
        "verified on disk; no Git index-attribute fallback); attr.tree/"
        "GIT_ATTR_SOURCE neutralized"
    )


def _whitespace_desc(mode: str) -> str:
    base = (
        "built-in default whitespace rules via command-scoped core.whitespace= plus "
        "target .gitattributes whitespace rules; color normalized with --no-color"
    )
    if mode == "worktree":
        return base + "; tracked working-tree changes only; untracked/standard-ignored whitespace not checked"
    if mode == "index":
        return base + "; staged index content only; unstaged/untracked content not checked"
    return base + "; base..head commit trees only"


def _coverage_desc(mode: str) -> str:
    shared = (
        "renames disabled (--no-renames); gitlinks via --ignore-submodules=none; "
        "no untracked-whitespace enforcement"
    )
    if mode == "worktree":
        return (
            "base..working-tree diff plus non-ignored untracked paths (standard "
            ".gitignore/.git/info/exclude semantics; ignored untracked paths outside "
            "coverage); " + shared + "; EU-14 verified untracked unreadable-regular/"
            "symlink/directory .gitattributes native-ignored non-fatally (blocking "
            "FIFO/device/socket/other special objects outside guarantee); EU-15 "
            "blocking special-file include targets outside guarantee"
        )
    if mode == "index":
        return (
            "base..staged-index diff via temporary index copy; unstaged/untracked "
            "content excluded; " + shared + "; literal report pathspecs"
        )
    return (
        "base..head commit-tree diff; index/working tree independent; "
        + shared
        + "; literal report pathspecs/OI-04 direct-entry ls-tree"
    )


def _coverage_line(mode: str) -> str:
    common = (
        "bounded supported plain Git repository contract (not universal proof over "
        "arbitrary Git configs/extensions/versions); no-write bootstrap before scratch; "
        "target repository receives zero writes; temp data outside and cleaned"
    )
    if mode == "worktree":
        return (
            common
            + "; working-tree mode does not whitespace-check untracked files; staged-only "
            "changes require --index; standard-ignored untracked paths (.gitignore/"
            ".git/info/exclude) are outside non-ignored untracked coverage; EU-14 "
            "untracked unreadable-regular/symlink/directory .gitattributes native-ignored "
            "non-fatally; untracked FIFO/device/socket/other .gitattributes and blocking "
            "special include targets (EU-15) are outside the guarantee (no promised "
            "diagnostic/timeout)"
        )
    if mode == "index":
        return (
            common
            + "; index mode uses staged content via temporary index copy; unstaged/"
            "untracked content outside; literal report pathspecs; no untracked-whitespace "
            "enforcement; EU-14/EU-15 outside-guarantee boundaries apply"
        )
    return (
        common
        + "; commit/range mode reads commit trees independently of index/working tree; "
        "literal report pathspecs and OI-04 resolve-entry + trailing-slash direct-child "
        "ls-tree; no untracked-whitespace enforcement; EU-14/EU-15 outside-guarantee "
        "boundaries apply"
    )


def _compute_changed_paths(
    git: PostGit,
    mode: str,
    base_oid: str,
    head_oid: str | None,
    temp_index: str | None,
) -> list[str]:
    if mode == "commit":
        proc = git.run_anchor(
            [
                "diff",
                *DIFF_BASE_FLAGS,
                "--name-only",
                "-z",
                base_oid,
                head_oid or "",
            ],
            attr_source=head_oid,
            extra_config=[("attr.tree", "")],
        )
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout).strip()
            raise GitError(f"git diff failed (rc={proc.returncode}): {detail}")
        paths = [p for p in proc.stdout.split("\0") if p]
    elif mode == "worktree":
        _prepare_worktree_temp_index(temp_index)
        proc = git.run_anchor(
            ["diff", *DIFF_BASE_FLAGS, "--name-only", "-z", base_oid],
            index_file=temp_index,
            extra_config=[("attr.tree", ""), ("diff.autoRefreshIndex", "true")],
        )
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout).strip()
            raise GitError(f"git diff failed (rc={proc.returncode}): {detail}")
        paths = [p for p in proc.stdout.split("\0") if p]
        untracked = git.run_anchor(
            ["ls-files", "--others", "--exclude-standard", "-z"],
            index_file=temp_index,
            extra_config=[("attr.tree", "")],
        )
        if untracked.returncode != 0:
            detail = (untracked.stderr or untracked.stdout).strip()
            raise GitError(f"git ls-files failed (rc={untracked.returncode}): {detail}")
        paths.extend(p for p in untracked.stdout.split("\0") if p)
    else:
        proc = git.run_index_context(
            ["diff", *DIFF_BASE_FLAGS, "--cached", "--name-only", "-z", base_oid],
            index_file=temp_index or "",
            extra_config=[("attr.tree", "")],
        )
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout).strip()
            raise GitError(f"git diff failed (rc={proc.returncode}): {detail}")
        paths = [p for p in proc.stdout.split("\0") if p]
    return sorted(set(paths))


def _run_diff_check(
    git: PostGit,
    mode: str,
    base_oid: str,
    head_oid: str | None,
    temp_index: str | None,
    state_desc: str,
    whitespace_desc: str,
    coverage_desc: str,
) -> CheckResult:
    if mode == "commit":
        proc = git.run_anchor(
            ["diff", *DIFF_BASE_FLAGS, "--check", base_oid, head_oid or ""],
            attr_source=head_oid,
            extra_config=[("attr.tree", ""), ("core.whitespace", "")],
        )
    elif mode == "worktree":
        _prepare_worktree_temp_index(temp_index)
        proc = git.run_anchor(
            ["diff", *DIFF_BASE_FLAGS, "--check", base_oid],
            index_file=temp_index,
            extra_config=[
                ("attr.tree", ""),
                ("diff.autoRefreshIndex", "true"),
                ("core.whitespace", ""),
            ],
        )
    else:
        proc = git.run_index_context(
            ["diff", *DIFF_BASE_FLAGS, "--cached", "--check", base_oid],
            index_file=temp_index or "",
            extra_config=[("attr.tree", ""), ("core.whitespace", "")],
        )
    result = CheckResult("diff-check")
    if proc.returncode != 0:
        raw = (proc.stdout or "") + "\n" + (proc.stderr or "")
        lines = [line for line in raw.splitlines() if line.strip()]
        if lines:
            result.errors.extend(lines)
        else:
            result.errors.append(f"git diff --check failed (rc={proc.returncode})")
        result.errors.append(
            f"checked state: {state_desc}; attribute/whitespace source: "
            f"{whitespace_desc}; coverage: {coverage_desc}"
        )
    else:
        result.detail = (
            f"no whitespace errors ({state_desc}; {whitespace_desc}; {coverage_desc})"
        )
    return result


def _make_write_set_result(
    changed: list[str],
    write_set: list[str],
    state_desc: str,
    attr_desc: str,
    coverage_desc: str,
) -> CheckResult:
    result = CheckResult("write-set")
    try:
        entries = [normalize_repo_path(item).rstrip("/") for item in write_set]
        if not entries:
            raise ValueError("empty write-set entry")
    except ValueError as exc:
        result.errors.append(str(exc))
        return result
    out_of_scope = [
        path
        for path in changed
        if not any(path == entry or path.startswith(entry + "/") for entry in entries)
    ]
    for path in out_of_scope:
        result.errors.append(_with_state(f"path outside write-set: {path}", state_desc))
    if not result.errors:
        result.detail = (
            f"{len(changed)} changed path(s) confined to write-set "
            f"({state_desc}; {attr_desc}; {coverage_desc})"
        )
    return result


def matches_pattern(path: str, pattern: str) -> bool:
    if pattern.endswith("/") and path.startswith(pattern):
        return True
    return fnmatch.fnmatchcase(path, pattern)


def _make_protected_result(
    changed: list[str],
    patterns: list[str],
    state_desc: str,
    attr_desc: str,
    coverage_desc: str,
) -> CheckResult:
    result = CheckResult("protected-paths")
    try:
        normalized_patterns: list[str] = []
        for item in patterns:
            trailing_slash = item.endswith("/")
            pattern = normalize_repo_path(item, allow_glob=True).rstrip("/")
            normalized_patterns.append(f"{pattern}/" if trailing_slash else pattern)
    except ValueError as exc:
        result.errors.append(str(exc))
        return result
    for path in changed:
        for pattern in normalized_patterns:
            if matches_pattern(path, pattern):
                result.errors.append(
                    _with_state(
                        f"protected path changed: {path} (matched {pattern!r})",
                        state_desc,
                    )
                )
                break
    if not result.errors:
        result.detail = (
            f"{len(changed)} changed path(s); {len(normalized_patterns)} protection pattern(s) matched no changes "
            f"({state_desc}; {attr_desc}; {coverage_desc})"
        )
    return result


def execute_checks(
    args: argparse.Namespace,
    ctx: BootstrapContext,
    scratch: Scratch,
    mode: str,
) -> tuple[list[CheckResult], dict[str, str]]:
    git = PostGit(ctx, scratch)
    base_oid: str | None = None
    head_oid: str | None = None
    base_err: str | None = None
    head_err: str | None = None
    try:
        base_oid = resolve_commit_git(git, args.base)
    except GitError as exc:
        base_err = f"base: {exc}"
    if args.head is not None:
        try:
            head_oid = resolve_commit_git(git, args.head)
        except GitError as exc:
            head_err = f"head: {exc}"
    resolve_errors = [err for err in (base_err, head_err) if err]

    state_desc = _state_desc(mode, base_oid, head_oid)
    attr_desc = _attr_desc(mode, head_oid)
    whitespace_desc = _whitespace_desc(mode)
    coverage_desc = _coverage_desc(mode)

    temp_index: str | None = None
    unmerged_paths: list[str] = []
    attr_error: str | None = None
    if mode == "worktree":
        temp_index = scratch.create_index_copy(ctx.git_dir)
        _check_worktree_flags(git, temp_index)
        _detect_populated_worktree(git, ctx, scratch, temp_index, base_oid)
        attr_error = _validate_worktree_indexed_attrs(git, ctx, temp_index)
    elif mode == "index":
        temp_index = scratch.create_index_copy(ctx.git_dir)
        unmerged_paths = _detect_unmerged_index(git, temp_index)
        if not unmerged_paths:
            attr_error = _validate_index_mode_attrs(git, temp_index)
    else:
        if head_oid is not None:
            attr_error = _validate_commit_mode_attrs(git, head_oid)

    diff_fail_messages: list[str] = []
    if mode == "commit":
        diff_fail_messages.extend(resolve_errors)
        if attr_error:
            diff_fail_messages.append(attr_error)
    elif mode == "index" and unmerged_paths:
        diff_fail_messages.append(_unmerged_error(unmerged_paths))
    else:
        if base_err:
            diff_fail_messages.append(base_err)
        if attr_error:
            diff_fail_messages.append(attr_error)

    changed_paths_list: list[str] = []
    changed_error: str | None = None
    diff_result: CheckResult | None = None
    if not diff_fail_messages and base_oid is not None:
        try:
            changed_paths_list = _compute_changed_paths(
                git, mode, base_oid, head_oid, temp_index
            )
        except GitError as exc:
            changed_error = str(exc)
        diff_result = _run_diff_check(
            git,
            mode,
            base_oid,
            head_oid,
            temp_index,
            state_desc,
            whitespace_desc,
            coverage_desc,
        )

    checks: list[CheckResult] = []
    if args.artifact:
        checks.append(check_artifacts(git, args.artifact))
    if args.object:
        checks.append(check_objects(git, args.object))

    if args.required_path:
        if mode == "commit":
            if head_oid is None:
                err = head_err or "head: commit not resolved"
                checks.append(
                    CheckResult(
                        "required-paths",
                        [
                            _with_state(
                                err
                                + "; required paths require a resolved --head commit "
                                "tree (no fallback to working tree)",
                                state_desc,
                            )
                        ],
                    )
                )
            else:
                checks.append(
                    _required_paths_commit(git, head_oid, args.required_path, state_desc)
                )
        elif mode == "worktree":
            checks.append(
                _required_paths_worktree(ctx, args.required_path, state_desc)
            )
        else:
            if unmerged_paths:
                checks.append(
                    CheckResult(
                        "required-paths",
                        [_with_state(_unmerged_error(unmerged_paths), state_desc)],
                    )
                )
            else:
                checks.append(
                    _required_paths_index(
                        git, scratch, temp_index or "", args.required_path, state_desc
                    )
                )

    if args.report_dir is not None or args.report_name:
        normalized_report_dir: str | None = None
        report_dir_error: str | None = None
        if args.report_dir is not None:
            try:
                normalized_report_dir = normalize_report_dir(args.report_dir)
            except ValueError as exc:
                report_dir_error = str(exc)
        if report_dir_error is not None:
            checks.append(
                CheckResult(
                    "report-names",
                    [f"{report_dir_error} (checked state: {state_desc})"],
                )
            )
        elif mode == "worktree":
            checks.append(
                _report_names_worktree(ctx, normalized_report_dir, args.report_name)
            )
        elif mode == "index":
            if unmerged_paths:
                checks.append(
                    CheckResult(
                        "report-names",
                        [_with_state(_unmerged_error(unmerged_paths), state_desc)],
                    )
                )
            else:
                checks.append(
                    _report_names_index(
                        git, temp_index or "", normalized_report_dir, args.report_name
                    )
                )
        else:
            if normalized_report_dir is not None and head_oid is None:
                err = head_err or "head: commit not resolved"
                checks.append(
                    CheckResult(
                        "report-names",
                        [
                            _with_state(
                                err
                                + "; report-dir state requires a resolved --head tree "
                                "(no fallback to working tree/report filesystem)",
                                state_desc,
                            )
                        ],
                    )
                )
            elif normalized_report_dir is None and head_oid is None:
                checks.append(
                    _build_report_result(
                        None,
                        args.report_name,
                        [],
                        "commit/range report planning (head unresolved; no report-dir listing)",
                        "planned names only",
                    )
                )
            else:
                checks.append(
                    _report_names_commit(
                        git, head_oid or "", normalized_report_dir, args.report_name
                    )
                )

    if args.write_set:
        if diff_fail_messages:
            checks.append(
                CheckResult(
                    "write-set",
                    [_with_state(msg, state_desc) for msg in diff_fail_messages],
                )
            )
        elif changed_error is not None:
            checks.append(
                CheckResult("write-set", [_with_state(changed_error, state_desc)])
            )
        else:
            checks.append(
                _make_write_set_result(
                    changed_paths_list,
                    args.write_set,
                    state_desc,
                    attr_desc,
                    coverage_desc,
                )
            )

    if diff_fail_messages:
        checks.append(
            CheckResult(
                "protected-paths",
                [_with_state(msg, state_desc) for msg in diff_fail_messages],
            )
        )
        checks.append(
            CheckResult(
                "diff-check",
                [_with_state(msg, state_desc) for msg in diff_fail_messages],
            )
        )
    else:
        if changed_error is not None:
            checks.append(
                CheckResult("protected-paths", [_with_state(changed_error, state_desc)])
            )
        else:
            checks.append(
                _make_protected_result(
                    changed_paths_list,
                    args.protected_path,
                    state_desc,
                    attr_desc,
                    coverage_desc,
                )
            )
        checks.append(
            diff_result
            if diff_result is not None
            else CheckResult(
                "diff-check",
                [_with_state("base/head commit not resolved", state_desc)],
            )
        )

    meta = {
        "mode": mode,
        "state_desc": state_desc,
        "coverage_line": _coverage_line(mode),
        "index_isolation": (
            "inaccessible GIT_INDEX_FILE under absent scratch subdirectory "
            "(revision/commit/range/artifact/object; no temporary index copy)"
            if mode == "commit"
            else "mandatory temporary index copy outside repository for target "
            "worktree/index operations; revision/commit/object commands use an "
            "inaccessible isolated index path"
        ),
    }
    return checks, meta


def print_result(result: CheckResult) -> None:
    if result.ok:
        print(f"PASS {result.name}: {result.detail}")
        return
    print(f"FAIL {result.name}:")
    for error in result.errors:
        print(f"  - {error}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Mechanical SDLC preflight (read-only existing-stage helper; native Git + "
            "explicit validated inputs; bounded supported-plain-repository contract, "
            "not a universal proof over arbitrary Git configs/extensions/versions)."
        ),
        epilog=HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--repo", default=".", help="Git worktree path (default: cwd)")
    parser.add_argument(
        "--base",
        default="HEAD",
        help="Base commit/ref for diff checks (default: HEAD)",
    )
    parser.add_argument(
        "--head",
        default=None,
        help=(
            "Target commit/ref for commit/range mode; omit for working-tree mode "
            "(or use --index for the Git index)"
        ),
    )
    parser.add_argument(
        "--index",
        action="store_true",
        help=(
            "Target the merged non-split Git index (invalid with --head); uses a "
            "mandatory temporary index copy outside the repository"
        ),
    )
    parser.add_argument(
        "--artifact",
        action="append",
        default=[],
        metavar="COMMIT:PATH[=BLOB]",
        help="Verify commit/path/blob existence and optional exact blob SHA",
    )
    parser.add_argument(
        "--object",
        action="append",
        default=[],
        metavar="REV",
        help="Verify that a Git object exists and report its type (index-isolated resolution)",
    )
    parser.add_argument(
        "--required-path",
        action="append",
        default=[],
        metavar="PATH",
        help=(
            "Path that must exist in the selected target state: --head tree "
            "(commit/range), temporary index copy (--index), or working tree"
        ),
    )
    parser.add_argument(
        "--report-dir",
        default=None,
        help=(
            "Normalized repository-relative report directory for collision checks; "
            "read from the selected state (worktree filesystem, index, or --head tree)"
        ),
    )
    parser.add_argument(
        "--report-name",
        action="append",
        default=[],
        metavar="NAME",
        help="Prospective report basename; checks duplicates and existing collisions",
    )
    parser.add_argument(
        "--write-set",
        action="append",
        default=[],
        metavar="PATH",
        help="Allowed exact path (or directory prefix) for changed paths",
    )
    parser.add_argument(
        "--protected-path",
        action="append",
        default=[],
        metavar="PATTERN",
        help="Protected path, directory prefix ending in / or glob (repeatable, none by default)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.head is not None and args.index:
        parser.error(
            "--index cannot be combined with --head; choose the Git index or a "
            "commit/range target"
        )
    mode = "index" if args.index else ("commit" if args.head is not None else "worktree")

    try:
        ctx = bootstrap_discovery(args, mode)
        scratch = Scratch.create(ctx.scratch_base, ctx.boundary)
    except FailClosed as exc:
        print(f"FAIL {exc.category}: {exc.message}")
        return 2
    except Exception as exc:
        print(f"FAIL internal: {type(exc).__name__}: {exc}")
        return 2

    fatal: FailClosed | None = None
    checks: list[CheckResult] | None = None
    meta: dict[str, str] | None = None
    cleanup_error: str | None = None
    try:
        checks, meta = execute_checks(args, ctx, scratch, mode)
    except FailClosed as exc:
        fatal = exc
    except Exception as exc:
        fatal = FailClosed("internal", f"{type(exc).__name__}: {exc}")
    finally:
        cleanup_error = scratch.cleanup()

    if fatal is not None:
        if cleanup_error:
            print(f"FAIL cleanup: {cleanup_error}")
        print(f"FAIL {fatal.category}: {fatal.message}")
        return 2

    if checks is None or meta is None:
        if cleanup_error:
            print(f"FAIL cleanup: {cleanup_error}")
        print("FAIL internal: no check results were produced")
        return 2

    base_label = args.base
    head_label = args.head if args.head is not None else "-"
    print(
        f"STATE: mode={mode}; target={meta['state_desc']}; base-ref={base_label!r}; "
        f"head-ref={head_label!r}; scope=bounded supported plain Git repository contract "
        "(not universal proof over arbitrary Git configs/extensions/versions); "
        "bootstrap=no-write prerequisite/discovery/config before scratch; "
        "hooks=phase-specific disabled core.hooksPath (/dev/null bootstrap; empty "
        f"scratch hooks post-bootstrap); index-isolation={meta['index_isolation']}"
    )
    print(f"COVERAGE: {meta['coverage_line']}")

    for result in checks:
        print_result(result)
    failed = any(not result.ok for result in checks)
    if cleanup_error is not None:
        print(f"FAIL cleanup: {cleanup_error}")
        failed = True
    print("RESULT:", "FAIL" if failed else "PASS")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
