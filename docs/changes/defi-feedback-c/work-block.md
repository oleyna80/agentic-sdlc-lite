# Work Block W — defi-feedback-c

## Authority and entry

Deliver stage C optional Git preflight in `oleyna80/agentic-sdlc-lite`, project `defi-feedback`, task `defi-feedback-c`, branch `docs/defi-feedback` at `/home/azur/Projects/WSL/agentic-sdlc-lite-worktrees/defi-feedback`. Base main `d3c0daa52cd893348a389b7f61ce820162f0e4ed`. Clean entry after B acceptance below. Follow Lite ADR-0001/0002 and the existing [lifecycle](../../workflow/development.md).

- [Spec R2](../../projects/defi-feedback/spec.md) at `37860fd8c659117e2e410b004490f04e0e8e9a14`, blob `7835497bf049521f22d055f0adc648eb625afc19`, records the Owner's Dec 18 reuse request. [Acceptance](../defi-feedback/owner-spec-r2.md) at `2a5b70c1ae65bdce3651f9d0d77cad1a42c7033e`.
- [P](../../projects/defi-feedback/plan.md) at `2b72e0e4603953a26956e700fe941cf84f2c6319`, blob `09ebbf7b4791b7eb76f710b478f5e0a98d555533`. [Project Critic READY](../defi-feedback/project-critic-r1.md) at `264ed6bb960b285dd130f13cade88a4da1619cad`, blob `3d8314105150387332d71734799610d63303a107`. [Owner approval and limits](../defi-feedback/owner-plan.md) at `b2dbb6960f7847fc6f99bb5d7572a71b0943d197`, blob `3b2ca012928144b8e530cd4f9637121661eb46e0`.

[Owner accepted B and requested C](../defi-feedback/handoff.md) at `4a3bfcd4200035cf6100bb02fe798f9719dd64d5`, blob `fa6dbf1c8f867004d7a1984c80011798fd66cc5d`. B delivery `30577a42d0117375a13315919bf94b2f2330516d` passed Lite Checks on draft PR #27. Same branch, no competing writes observed, GitHub ADMIN checked. Recheck clean entry, exact parents, current rights and exclusive paths before writing.

## C scope and writers

Following independent Stage Critic READY on exact W, native Coder alone writes and commits S with exactly three paths per Spec and P §C. Adapt the integrated DeFi revision `ae2ae9b46fc01ccf13b08510fff083b3c58b43be` read-only. Exclude downstream policy and explain regression substitutions. No runtime dependency on another checkout, application packages or stage B.

- `scripts/sdlc_preflight.py` executable, source blob `c677e5656adf78e0ff859700ccd1fa39dced348d`. Preserve corrected state selection and safeguards. Select protection explicitly, no default JSON restriction.
- `tests/test_sdlc_preflight.py`, source blob `a274f38ed51bc409285441df37bb3361234936e4`. Retain relevant regressions. Use synthetic protected fixtures. Exercise the absence of implicit protection.
- `README.md` — optional invocation, examples, protection, state and whitespace coverage, unsupported states and limits. Preserve B, roles, Skills, shared memory, hooks and CI.

Orchestrator alone commits evidence. Under `docs/changes/defi-feedback-c/` Orchestrator writes work-block.md and handoff.md, also updates the project handoff. Stage Critic writes stage-critic.md. Independent Reviewer returns review.md text to Orchestrator for transcription after independent Verifier writes verification.md or on rework. Preserve originals by commit and blob across rounds.

## Checks and boundaries

Confirmed non-root Linux, Git 2.53.0, Python 3.14.4 and separate temporary test-only pytest 8.4.2 environment from existing local packages. No implicit installation. Use that interpreter read-only with -IB, plugin autoload and cache disabled. Use private UID-owned disposable scratch under /tmp outside targets, isolated home and Git configuration. No live services or credentials. Verify cleanup and unchanged target state. Orchestrator retires only its temporary environment after checks.

Coder runs regressions and inspects working, untracked, staged and committed changes. Reviewer challenges full diff, safety and coverage. Verifier independently repeats tests and checks below from clean exact S after same-S Reviewer READY.

- AC-04. Compare native Git without renames and known bytes in disposable plain repositories. Expect clean PASS and visible failures for violations. Distinguish base to working files plus non-ignored untracked names (exclude untracked whitespace), staged index only and committed head only. Check required paths, report collisions unique to each state in both directions, literal characters, deletions, tracked whitespace, unauthorized paths, staged-only protected edits with working bytes restored and missing or mismatched bindings. Explicit revision/path/blob and object checks stay on named revisions.
- Preserve attribute, stale metadata, temporary index, linked worktree, config/environment redirection, unsafe scratch and partial cleanup cases. Compare snapshots including Git metadata and require absent inert hook marker. Reject populated submodules for worktree diffs, show safe index and commit behavior. No fallback on unsupported-state errors. Bound guarantees to stable ordinary files and supported repository assumptions, excluding arbitrary extensions and blocking special files.
- AC-01/06. Map C against pilot and eleven Skill triggers, check local links without DeFi. Enumerate all Git states and stage and full PR-base paths, inspect diffs, whitespace and run five actual Lite Checks shell bodies. In disposable history recover earlier failed report, corrected S and evidence-only H from handoff. Verify original, latest result, remaining gap and next step.

## Delivery and stops

Orchestrator inspects evidence-only S..H after PASS, pushes normally to existing task branch, verifies Lite Checks on H and records outcome in PR #27. Pause after C. No merge or other publication. Stop on mismatch, drift, overlap, missing rights or mandatory capability. Correct forward and repeat affected gates, fresh Stage Critic for revised W. Escalate material changes for Owner and affected reviews. Revert needs separate authority. No bypass or rewrite.
