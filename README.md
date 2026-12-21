# Agentic SDLC Lite

**The process is the product; the harness executes it.** Agentic SDLC Lite is a portable, artifact-driven and Git-native engineering kit for Codex, Claude Code and other native AI-agent harnesses. It provides bounded delegation, exact Git provenance and durable task memory, not a Controller, permission registry, scheduler, database or competing lifecycle runtime.

## Getting started

1. **Derived projects:** complete [First-use Initialization](docs/workflow/initialization.md), replacing source Lite identity/active memory/decisions before feature work. Template GitHub protections and permissions are **not** copied.
2. Read [AGENTS.md](AGENTS.md), [canonical Development Protocol](docs/workflow/development.md), [Memory Protocol](docs/workflow/memory.md) and the actual task's branch/handoff. Verify repository/worktree/branch/HEAD and permissions, not chat state.
3. Classify work by impact/risk. **Routine** low-risk tasks (including safe tiny code fixes) use bounded checks, optional independent gates and an adequate task PR/issue; no mandatory P/W/handoff for one uninterrupted routine.
4. **Significant initiatives:** after verified Owner/Issue intent, Owner accepts exact project-local Requirements + Design `docs/projects/<project-id>/spec.md`. Orchestrator prepares `docs/projects/<project-id>/plan.md` as P. **Independent Project Critic reviews exact P before Owner approval**. Revisions remain byte-frozen; the historical root `plan.md` is legacy evidence only, never the default or ROADMAP.
5. **Autonomous stages:** Orchestrator prepares committed actionable W inside approved P, obtains its **own independent Stage Critic READY**, then delegates bounded Coder. Independent Reviewer READY and Verifier PASS cover the same source S. Authorized commits/push/actual CI and durable stage closeout allow the next stage inside P **without Owner approval per WB**. Merge/deployment are separate Owner decisions.
6. Optional conventional Git hooks can be connected with appropriate permissions; follow [Connecting Git hooks](docs/workflow/workspaces.md#connecting-git-hooks) to check existing hooks and configuration scope first. Hooks are cooperative and are not filesystem/sandbox enforcement; new hook rollout is a separate scoped decision.

## Navigation

- [Product intent](PROJECT_BRIEF.md), [verified project journey](ROADMAP.md), [project map](PROJECT_MAP.md) and [architecture](docs/architecture/overview.md).
- [Workspaces and target verification](docs/workflow/workspaces.md); [first-use procedure](docs/workflow/initialization.md).
- [Portable agent roles](.agents/roles/README.md), [role index](docs/workflow/agent-roles.md), [copy-on-use templates](docs/templates/).
- [Project-local accepted Spec/P](docs/projects/issue-010-documentation-model/spec.md) (example source initiative; **not** a global default), [task evidence and handoffs](docs/changes/), [integrated memory](memory_bank/README.md), [accepted decisions](docs/decisions/) and [security boundaries](docs/security/boundaries.md).

**Provenance and gates:** project P READY means only ready for Owner review; stage W READY plus approved P/conformance and actual permissions permits Coder; actual source assurance binds a single S and current-head CI binds delivery H. `DELIVERY_READY` is not task COMPLETE, merge or deployment. Task CHECKPOINT requirements depend on interruption, significance and parallel writers.

SDLC Lite is a documented workflow, **not** certified technical isolation. Significant changes to security or agent authority are significant even when Markdown-only. Original historic decisions/legacy contracts retain their SHA and verdict.

## Optional saved-document check

From a repository root run `sdlc-document <kind> <relative-path>` on a saved UTF-8 file. For example, run `sdlc-document spec docs/projects/issue-010-documentation-model/spec.md`. This advisory CommonMark check reads stable regular files in the working tree. It cannot establish plan conformance or replace review.

- `intent`, `spec` and `plan` use `docs/projects/<project-id>/<kind>.md`. The directory ID must be lowercase ASCII kebab-case.
- `work-block` uses `docs/changes/<task-id>/work-block.md`. These four kinds need one nonempty H1 and named H2 sections with content.
- `report` checks nonblank Markdown under `docs/changes/<task-id>/`. An H1 is optional and must be unique and nonempty if present. Legacy task IDs such as `WB-LITE-003` work. Quote paths containing spaces in the shell.

Exit 0 means no findings. Exit 1 lists file, line, column and rule, including invalid project IDs. Exit 2 indicates unavailable dependencies or invalid input, including absolute paths, empty or dot components, parent traversal and symlinks. A missing command is a separate launcher error. Check PATH in the invoking environment.

### Provision once on Linux or WSL

Use Python 3.14.4 independently of any application. From this Lite checkout, set `TOOLS` to a **new**, short absolute path without whitespace or colons in a trusted private directory outside checkouts. The explicit pip step downloads only hash-pinned wheels for markdown-it-py 4.4.0 and mdurl 0.1.2. Run only with installation and download permission.

```bash
(
  set -eu
  [[ ${TOOLS:?set TOOLS} == /* && $TOOLS != *[[:space:]:]* && ${#TOOLS} -lt 180 ]] || exit 2
  python3.14 -IB -c 'import sys; sys.exit(sys.version_info[:3] != (3, 14, 4))'
  mkdir -m 700 -- "$TOOLS"
  python3.14 -IB -m venv "$TOOLS/venv"
  "$TOOLS/venv/bin/python" -IB -m pip install --only-binary=:all: --require-hashes -r scripts/requirements-sdlc-document.txt
  mkdir "$TOOLS/bin"
  {
    printf '#!%s/venv/bin/python -IB\n' "$TOOLS"
    cat scripts/sdlc_document.py
  } > "$TOOLS/bin/sdlc-document"
  chmod 700 "$TOOLS/bin/sdlc-document"
)
```

After success, use `export PATH="$TOOLS/bin:$PATH"` in the shell and make the same directory available to VS Code. Verify with `command -v sdlc-document`. Use that one installation across repositories without activation. To test the checkout with disposable fixtures on executable local /tmp, run `"$TOOLS/venv/bin/python" -IB tests/test_sdlc_document.py -v`.

### Manual VS Code task

Open one repository root. Merge the task and input from the [template](scripts/vscode/tasks.json) into the respective arrays in your local `.vscode/tasks.json`. Preserve existing settings and entries. If the input ID collides, rename both the new ID and its task reference. Save the active document, choose **Tasks: Run Task → SDLC: Check saved document**, then select its kind. The process runs the same PATH command at the workspace root with two separate arguments. Read diagnostics in the task terminal.

## Optional Git preflight

Use [sdlc_preflight.py](scripts/sdlc_preflight.py) from a repository root to check one Git state at a time. It needs Git and standard-library Python only. It grants no permissions and leaves the existing review and verification steps in place.

```sh
python3 -IB scripts/sdlc_preflight.py --help
python3 -IB scripts/sdlc_preflight.py --write-set README.md --protected-path 'config/*.json'
python3 -IB scripts/sdlc_preflight.py --index --required-path AGENTS.md --protected-path config/
python3 -IB scripts/sdlc_preflight.py --base HEAD^ --head HEAD --artifact HEAD:README.md --object HEAD
```

Choose the approved base explicitly when comparing a whole task. The default base is `HEAD`. The last example requires a parent commit.

| Target | Changed paths versus base | Whitespace checked by Git |
| --- | --- | --- |
| Default | Working files plus non-ignored untracked names | Tracked changes only |
| `--index` | Staged index only, even when working bytes were restored | Staged changes only |
| `--head REV` | Committed tree at REV | Committed changes only |

Renames count as deletion and addition. Each mode uses its own attributes. Inspect untracked content separately, including whitespace. Ignored untracked paths are outside the changed-path checks.

- Repeat `--write-set` for allowed exact paths or directory prefixes. Repeat `--protected-path` to forbid changes even within that scope. No paths are protected by default. Quote names containing spaces. Leading and trailing spaces are significant. Use exact names, a trailing slash for a directory or quoted case-sensitive globs (`*` can match across slashes).
- Check required paths and prospective report collisions in the selected state, e.g. `--report-dir docs/changes/example --report-name review.md`. Explicit `--artifact COMMIT:PATH=BLOB` and `--object REV` always use their named revisions. Supply the expected blob for exact binding.
- Read the state and coverage lines. Exit 0 means the requested checks passed, 1 indicates failure and 2 indicates a usage or setup error. Resolve unsupported states before relying on results.

Use stable, ordinary local repositories on Linux or WSL (reference environment Git 2.53.0, Python 3.14.4). The helper disables hooks for its own Git calls, isolates revision lookups and uses temporary index copies for working files and staged checks. Provide a writable scratch directory outside all repositories via `TMPDIR` (fallback order `TEMP`, `TMP`, `/tmp`) and a character-device `/dev/null`.

Linked worktrees are supported within these limits. Local hooksPath, includes, external filters, partial clones and sparse checkouts are among the refused configurations. Working and staged checks require a non-split index. Staged checks require a merged index. Working-file checks refuse entries marked `assume-unchanged` or `skip-worktree` because Git can hide edits. These flags do not block staged or committed checks. Populated submodules block working-tree diffs. Staged and committed checks compare gitlinks only. See `--help` for details. Concurrent mutation, arbitrary Git extensions and potentially blocking special files such as FIFOs are outside the guarantees.

The [regression suite](tests/test_sdlc_preflight.py) uses disposable repositories, including a linked worktree, and checks CLI guidance directly so it needs no application checkout or role files. Synthetic JSON fixtures exercise explicit protection and the absence of an implicit rule. Run as a non-root user with separately provisioned pytest (tested with 8.4.2) and executable local scratch space.

```sh
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -IB -m pytest -p no:cacheprovider -q tests/test_sdlc_preflight.py
```
