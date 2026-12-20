# Requirements + Design — reusable lessons from the DeFi pilot

## Initiative identity and provenance

- Repository `oleyna80/agentic-sdlc-lite`, project `defi-feedback`.
- Owner request of 2026-12-18, clarified in the same session — “Взять research за основу, сверить с defi_agents/main и адаптировать актуальные универсальные части”. The Owner selected local preparation of this candidate on a separate branch without publication or integration into main. On 2026-12-20 the Owner authorized merging updated main into the task branch and preparing a local R2 candidate covering A–C.
- [Template purpose](../../../PROJECT_BRIEF.md). Base `d3c0daa52cd893348a389b7f61ce820162f0e4ed`, tree `8a4ec0bb06b3dafe2165b9d6bef4edde1b6a4a9e`.
- Users are maintainers and agents in Lite and derived repositories. They need to detect untestable criteria, inconsistent drafts, incomplete reviews and wrong Git subjects before spending another review round. A derived application may use a different language and directory layout.

## Requirements and current evidence

Use these immutable comparison inputs from `oleyna80/defi_agents`. They are examples, never dependencies of a derived project.

| Input | What to reuse |
| --- | --- |
| Research `3a9f9a3b3f2ff299e0caa01edcc7d80ab3f8dc0b`, process changes from `e18491a9f3d99492aeefe8d0c7e91d95eb7d41c2` through `da9da20370893e7cf0d06c88bda6f84f7fe46b29` | Early feasibility, evidence ownership, delivery planning, runtime limits, two role skills and the original mechanical checks. Exclude the subsequent Task 039 audit. |
| Integrated `ae2ae9b46fc01ccf13b08510fff083b3c58b43be` | Prefer corrected 042–044 preflight and role guidance, 045 document checks, review recovery and ADR lookup improvements through PRs 17–19. |

Lite already has a [lifecycle](../../workflow/development.md), [workspace safeguards](../../workflow/workspaces.md),
[role briefs](../../../.agents/roles/README.md) and [memory rules](../../workflow/memory.md).
Preserve their existing guarantees. Add missing techniques where the responsible agent will find them.
The guide must still work when skills, an editor, Python or a particular model are unavailable.

### A. Authoring, review and delivery

1. For a nonstandard mandatory criterion, identify the observable outcome, comparison source, required environment and permissions, side effects and cleanup before committing to it. Distinguish feasibility from an executed test. Escalate an unavailable mandatory check without silently weakening the criterion.
2. Start from the simplest adequate design. Check applicable ADR status and supporting evidence. Explain the specific failure each added mechanism prevents. Recheck unchanged clauses, failure ordering, boundary examples and acceptance criteria after a correction. The coordinator compares the draft and mission with their exact parents before dispatch.
3. Give each mission its own outcome, inputs, scope, permitted actions and stop conditions. Record requested and observed runtime properties separately. Role prose cannot establish isolation. If output is truncated, recover missing ranges from the exact object, track comparisons remaining and report any real gaps under the existing verdict rules. Repeated returns should prompt a shared-cause check and a simpler option where justified.
4. Record integration target, starting base, unfinished dependencies, history preservation and strategy in P. For evidence, link to original reports and decision records. Keep one current handoff summary with the last result, unresolved gap and next action. Preserve earlier failures. Verify full changed paths independently of helpers and keep source S distinct from evidence delivery H.

### B. Optional saved-document validation

- Adapt the saved-document checker, its tests and a manual VS Code task to Lite. Use project IDs from the directory in `docs/projects/<project-id>/{intent,spec,plan}.md`, W in `docs/changes/<task-id>/work-block.md` and Markdown reports under that task. Honor Lite's task IDs, including legacy uppercase names. Report structural Markdown problems with file, line and rule. Use exit 0 for no findings, 1 for findings and 2 for unavailable or invalid input. A structural check cannot decide plan conformance.
- Keep tooling separate from application dependencies. Provide one documented command, `sdlc-document <kind> <relative-path>`, from the caller’s repository root. Once provisioned on PATH, the same tool environment must work across repositories without activating a project venv. Keep project identity checks separate from path safety. CLI and editor must use the same command and dependencies. For initial validation use the verified 045 versions of Python 3.14.4, markdown-it-py 4.4.0 and mdurl 0.1.2. Do not add Python as a runtime requirement for downstream applications. No implicit downloads, personal paths, installation hooks, automatic edits or editor startup actions. Missing tools must be visible. Only mandatory assurance already required by the contract can block on their absence.

### C. Optional Git preflight

- Adapt the corrected Git preflight and pertinent regression tests. Distinguish working files, index and committed ranges. Bind artifact, report-name, changed-path, whitespace, protected-path and write-set checks to the advertised source. Describe untracked coverage and unsupported states accurately. Target the upstream plain-repository POSIX environment (Linux/WSL, Git 2.53.0 for the initial checks). Retain the upstream safeguards for hooks, scratch, index and populated submodules. State the supported repository assumptions. Do not promise safety for arbitrary Git extensions or special files.

## Design and material decisions

- Keep [ADR-0001](../../decisions/0001-lite-foundation.md) and [ADR-0002](../../decisions/0002-project-documentation-model.md) in force within their scope. Use Lite paths and IDs. Never import the downstream ADR with the same number, DeFi domain rules, runtime data, credentials, task history, mandatory model choices or platform-specific ownership rules.
- Keep common rules in the existing workflow and role pointers in the existing briefs. Prefer a short addition to the relevant brief or existing skill. A separate optional skill under `.agents/skills/` needs a distinct trigger and a reason existing guidance is insufficient. Explicit reading is sufficient. No dispatcher, registry, symlinks or assumed native activation.
- Reuse the corrected helper behavior and narrow path conventions directly. Copying the research script would reintroduce missed index changes and report checks against the wrong tree. Copying the integrated scripts unchanged would assume downstream document paths and protected JSON. Select additional protected paths explicitly for the consuming project. No configuration framework or parallel lifecycle.
- No changes to approval order, optional intent, existing Critic/Reviewer/Verifier independence, required CI, branch protection or permissions. No new Spec Critic or QA gate, automatic rollout to downstream repositories, cleanup of existing branches or resolution of other drafts. This initiative changes process guidance and tooling, so it follows the significant route.

### Stage A reuse decisions

[PR #16](https://github.com/oleyna80/agentic-sdlc-lite/pull/16) is integrated. Compare the DeFi techniques with the [eleven skills](../../../.agents/skills/) at the pinned base. Reference existing techniques where useful without requiring all of them.

| DeFi input and Lite role | Existing coverage to reuse | Specific gap to address |
| --- | --- | --- |
| `architecture-discovery` · Architect | `requirements-clarification` separates assumptions and decisions. `change-impact-analysis` traces consumers and alternatives. `test-design` defines observable cases. | Verify prerequisites and ADR applicability before promising a check. Trace discovery through cleanup. Distinguish promised rejection from excluded states. Reconcile unchanged clauses after a revision. |
| `sdlc-orchestrator` · Orchestrator | `context-recovery` restores authority. `task-decomposition` bounds work. `systematic-debugging` isolates causes. | Check the assembled mission against its actual parents and available capabilities. Recheck the draft before dispatch. Group recurring findings by cause and consider simplification without a round-count gate. |
| `independent-review` · Project and Stage Critics | `documentation-validation` checks structure and examples. `assurance-evidence` binds observations to subjects. | Separate retrieval from completed comparisons. Recover omitted middle ranges of the same object, check continuity, finish accessible comparisons and disclose remaining gaps under existing verdict rules. |
| All three | `git-safety` checks targets. `skill-evaluation` bounds runtime claims. `workflow-to-skill` proposes reuse only. | Keep permissions and verdicts in the lifecycle. B and C provide optional diagnostics. No skill authoring by the proposal technique or new evaluation campaign. |

## Observable acceptance criteria

- [ ] AC-01. Map the research additions and integrated corrections to the resulting guidance, existing equivalents or exclusions in the existing plan or review. Verify all active references resolve in Lite without either DeFi checkout. Check role triggers against the integrated skills and resolve conflicting instructions.
- [ ] AC-02. Exercise the guidance on an unavailable UI check and a revision that leaves a contradictory clause outside the diff. Demonstrate the feasibility question and the contradiction before independent review. Show that optional tool absence does not invent a gate.
- [ ] AC-03. Exercise an intentionally truncated exact document with a missing middle section. Recover the omitted comparison or report the gap if access is denied. Preserve the earlier result, accurately attribute runtime observations and avoid unsupported claims of successful review.
- [ ] AC-04. In disposable local Git fixtures test staged-only changes with restored working bytes, unauthorized and protected paths, whitespace, missing bindings, literal paths and report collisions in both directions between a historical commit and working files. Compare to native Git and known fixture bytes. Check target snapshots, an inert hook marker, unsafe scratch rejection and supported versus unsupported submodule modes. Retain relevant upstream regressions and explain exclusions.
- [ ] AC-05. Run the document command on actual Lite paths for each kind using saved examples or isolated fixtures. Cover valid input, malformed headings, invalid ID, missing dependency, escaping paths and symlinks. Verify diagnostics, exit codes and unchanged inputs. Parse the manual task configuration and execute its resolved command from the root, including a path with spaces. Live editor activation is outside this check.
- [ ] AC-06. Verify the complete diff, local references and existing Lite Checks. Demonstrate recovery from a handoff with distinct S and H and a prior failed report. Record executed tests, omissions and limits separately. No claimed time savings, native routing or production behavior without corresponding evidence.

Apply AC-01 and AC-06 across stages. A covers AC-02 and AC-03, B covers AC-05, C covers AC-04. A must work without B or C. For B run the same provisioned command from two different roots without project activation.

Use isolated temporary data for behavioral checks, with allowed scratch and cleanup specified in W. No external service, live credentials or write to another checkout is required for these scenarios. Hosted CI remains a separate delivery observation.

## Approval and revision boundary

The proposed scope includes advisory tools as well as documentation. The Owner can narrow it before accepting the exact candidate. Keep the decision and immutable subject outside this file. Material changes require renewed acceptance and affected reviews under the canonical lifecycle.
