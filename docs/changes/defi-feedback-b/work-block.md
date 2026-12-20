# Work Block W — defi-feedback-b

## Authority and entry

Deliver stage B saved-document checks in `oleyna80/agentic-sdlc-lite`, project `defi-feedback`, task `defi-feedback-b`, branch `docs/defi-feedback` at `/home/azur/Projects/WSL/agentic-sdlc-lite-worktrees/defi-feedback`. Base main `d3c0daa52cd893348a389b7f61ce820162f0e4ed`. Clean entry after A acceptance below. Follow Lite ADR-0001/0002 and the existing [lifecycle](../../workflow/development.md).

- [Spec R2](../../projects/defi-feedback/spec.md) at `37860fd8c659117e2e410b004490f04e0e8e9a14`, blob `7835497bf049521f22d055f0adc648eb625afc19`, records the Owner's Dec 18 reuse request. [Acceptance](../defi-feedback/owner-spec-r2.md) at `2a5b70c1ae65bdce3651f9d0d77cad1a42c7033e`.
- [P](../../projects/defi-feedback/plan.md) at `2b72e0e4603953a26956e700fe941cf84f2c6319`, blob `09ebbf7b4791b7eb76f710b478f5e0a98d555533`. [Project Critic READY](../defi-feedback/project-critic-r1.md) at `264ed6bb960b285dd130f13cade88a4da1619cad`, blob `3d8314105150387332d71734799610d63303a107`. [Owner approval and limits](../defi-feedback/owner-plan.md) at `b2dbb6960f7847fc6f99bb5d7572a71b0943d197`, blob `3b2ca012928144b8e530cd4f9637121661eb46e0`.

[Owner accepted A and requested B](../defi-feedback/handoff.md) at `a5502d342bf4690b38716b6df01ae3d07afe63f5`, blob `$(git rev-parse HEAD:docs/changes/defi-feedback/handoff.md)`. A delivery `cc2db6ac14bcadd30fe6461d605cd9e8eb9fe659` passed Lite Checks on draft PR #27. Keep that branch and PR.

## B scope and writers

Following independent Stage Critic READY on exact W, recheck clean root, authority, base, rights and exclusive paths. Native Coder alone writes and commits S with exactly these five paths under P §B and Spec §B. Adapt integrated 045 and PR #18 from the Spec's ae2ae9b source, preserving relevant regressions. Explain exclusions. No DeFi runtime dependency.

- `scripts/sdlc_document.py` and `scripts/requirements-sdlc-document.txt` — advisory structural checks on stable saved regular files relative to caller root. Keep 045 rules by kind. Separate path rejection from project ID findings.
- `scripts/vscode/tasks.json` and `README.md` — manual process template and explicit standalone provisioning of `sdlc-document <kind> <relative-path>` on PATH. Explain merging task and inputs without replacing local settings. No application activation, startup, implicit installs, automatic edits or personal paths.
- `tests/test_sdlc_document.py` — reproducible AC-05 regressions below. Keep the implementation simple. Preserve Skills, hooks, workflow, shared memory, user tools and ignored editor settings.

Orchestrator alone commits evidence. Under `docs/changes/defi-feedback-b/` Orchestrator writes work-block.md and handoff.md, also updates the project handoff. Stage Critic writes stage-critic.md. Independent Reviewer returns review.md text to Orchestrator for transcription after independent Verifier writes verification.md or on rework. Preserve originals by commit and blob across rounds.

## Checks and boundaries

Use the existing separate Python 3.14.4 environment with markdown-it-py 4.4.0 and mdurl 0.1.2 read-only, hash pins from 045. No downloads. Provision the candidate in verified private UID-owned scratch under local /tmp outside checkouts. Confirm cleanup and unchanged target state. No live services in tests. Isolate fixture Git configuration and hooks.

Coder runs regressions and inspects actual working, untracked, staged and committed changes. Reviewer challenges full diff, safety and test coverage. Verifier independently repeats tests and checks below from clean exact S after same-S Reviewer READY.

- AC-05. From two disposable roots run one candidate executable without activation. Expect 0 on valid intent/spec/plan at docs/projects/<project-id>/<kind>.md, work-block at docs/changes/<task-id>/work-block.md and Markdown reports under that task. Include WB-LITE-003 and spaces. Expect 1 with file, line and rule for malformed headings, empty sections or report and invalid project ID. Expect visible 2 for missing parser, invalid input, escape and symlink components. Demonstrate missing executable separately. Parse template, resolve root and arguments including spaces, execute actual vector, compare CLI results and unchanged bytes. No live editor claim.
- AC-01/06. Map B against pilot and eleven Skill triggers, check local links without DeFi. Enumerate all Git states and stage and full PR-base paths, inspect diffs, whitespace and run five actual Lite Checks shell bodies. In disposable history recover earlier failed report, corrected S and evidence-only H from handoff. Verify original, latest result, remaining gap and next step.

## Delivery and stops

Orchestrator inspects evidence-only S..H after PASS, pushes normally to existing task branch, verifies Lite Checks on H and records outcome in PR #27. Pause after B. No C, merge or other publication. Stop on mismatch, drift, overlap, missing rights or mandatory capability. Correct forward and repeat affected gates, fresh Stage Critic for revised W. Escalate material changes for Owner and affected reviews. Revert needs separate authority. No bypass or rewrite.
