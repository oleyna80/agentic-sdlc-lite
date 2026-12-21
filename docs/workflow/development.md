# Development Protocol — SDLC Lite

**Single canonical lifecycle and assurance policy.** `AGENTS.md` is the shared contract; roles, templates, Skills, reports and diagrams provide techniques/evidence, never additional authority. Codex/Claude Code or another harness supplies native orchestration and its actual permissions. No Controller/runtime/registry is required.

## 1. Intake and classification

Owner states the intended result, constraints and any explicit approval boundaries. Orchestrator verifies repository/worktree identity and current task evidence; classifies by **impact, risk, reversibility, scope, interfaces, security, data and external effects**, not file type.

- **Routine:** small, low-risk, bounded, reversible task (including a safe localized code fix) without material contract/security/interface change. Owner can explicitly require stronger gates. Orchestrator or bounded Coder → focused checks/self-review → authorized task-branch commit/PR/CI when applicable → separate Owner merge GO. Project plan, stage W, Critic, independent Reviewer/Verifier may be **NOT_APPLICABLE with reason**.
- **Significant:** substantial feature, stage, broad refactor, normative workflow change, interface/data/auth/security boundary, consequential external effect or hard-to-reverse action. **Project definition + stage contract + independent gates below are required** for new work. A one-line policy edit can be significant.

Do not misclassify significant work as routine to bypass gates. Stop the affected action when classification or authority cannot be established. Preserve accepted **legacy** task plans and their original Owner/Critic provenance; do not retroactively apply the new order or use legacy as a shortcut for new work.

## 2. Project definition: Owner specification → P → Project Critic → Owner

1. Owner describes the initiative's intent, expected outcomes and constraints. A separately stored `docs/projects/<project-id>/intent.md` is **optional** when an authenticated, revision-bound Owner request/Issue supplies equivalent provenance. Orchestrator may consult Architect to draft **Requirements + Design** in `docs/projects/<project-id>/spec.md` (requirements, affected interfaces, acceptance criteria, material choices and risks); Owner accepts the **exact specification revision** before formal Project Critic. Record repository, project ID, commit/path/blob and attributable acceptance externally, never as a self-updating spec field.
2. Orchestrator prepares complete **project-local `docs/projects/<project-id>/plan.md`** for new significant work, bound to the exact accepted specification: objective, accepted spec/ADRs, finite in/out scope, stages/dependencies, acceptance, risks, delegated actions, Owner stops and integration criteria. This P is the frozen project execution strategy, **not** a mutable product ROADMAP or permission grant. Historical approved root `plan.md` keeps its original Git provenance; never use it as the default for new initiatives.
3. Commit candidate **P**; independent **Project Critic** reviews **exact P commit and plan/spec blobs** for consistency, scope, testability, feasibility of mandatory CI/assurance given known defects, and permissions. Report READY (Owner review) or REWORK separately. REWORK → bounded autonomous new P and new Critic. Critic READY **does not authorize implementation**.
4. Owner accepts/rejects **exact Critic-READY P** and specifies proposed Owner decisions/delegated bounds in a separate evidence record, with reviewed hashes/blobs and report reference. Changing substantive spec/P requires new applicable P/Critic/Owner cycle. **Do not edit reviewed/approved P** for status, signatures, progress or later SHA.

**Canonical significant-work binding/recovery:** resolve an authorized task and its exact W first, then validate repository identity + unique stable project ID + exact P commit/path/blob + original Project Critic READY on that P + separate Owner exact-P approval + accepted Spec commit/path/blob and exact Owner acceptance + authenticated initiative intent provenance. The W must demonstrably conform to that P and have its own independent Stage Critic READY. Verify Git ancestry, applicability, original reports and real permissions: a copied blob, matching filename, stale handoff, branch name or ROADMAP is not authority. Do not discover a replacement P by scanning folders, reading `main:plan.md`, or selecting the latest `plan.md`. Missing, conflicting, foreign-repository or wrong-revision binding means STOP before any affected write.

**Stable project IDs and concurrency:** use unique repository-scoped IDs matching `[a-z0-9]+(-[a-z0-9]+)*`; do not reuse, rename, case-alias or silently rebind approved IDs. A single project may have multiple task IDs/Ws. Inspect known existing and historical identities before accepting a new ID; this cooperative check is not a runtime registry. Parallel initiatives retain independent project-local Spec/P and branch-local W/handoff; shared-path overlap requires a designated single writer and actual merge/base-drift reassessment. Git worktrees share refs and are not security isolation.

**Revision discipline:** an approved Spec/P/W **revision** is byte-frozen at its exact Git subject, even if a subsequent proposal is committed at the same path. Material requirements/design change → new exact Owner spec acceptance and all affected planning/Critic/Owner gates; material P change → new Project Critic and Owner approval; conforming W-only change → new W/independent Stage Critic, **not** Owner-per-W approval. Previously approved W does not silently inherit a revised P. Keep approval/verdict/status evidence outside frozen subjects. Current `ROADMAP.md` is a dated human overview, not a scope/permission source.

**Legacy route:** approved historical root P and per-task plans recover only from their original exact commits/paths/blobs and their own Owner/Critic/assurance exceptions; no automatic copy migration or reapproval. New downstream repos must complete `docs/workflow/initialization.md` and establish their own identity/decisions; inherited source Spec/P/approvals are inactive.

A standalone routine task needs no project P, separate initiative intent file, ROADMAP, Stage W or Project/Stage Critic unless Owner requires stronger gates. New significant stage work requires approved parent P; existing legacy contracts retain their original provenance.

### Design and feasibility

When drafting a Spec, P or W, check which ADRs apply, their status and the evidence behind them. Trace the simplest adequate design from discovery through cleanup. What concrete failure would each extra mechanism prevent? Distinguish inputs the design promises to reject from states outside its guarantees.

Before promising a nonstandard mandatory check, identify the observable result, its comparison source, required environment and permissions, side effects and cleanup. Escalate missing prerequisites before adopting the criterion. Keep the requirement intact and describe feasibility separately from test results. Continue manual checks when optional aids are absent.

After a correction, replay boundary examples in execution order. Check which failure should surface first and reconcile the change with untouched clauses, summaries and acceptance criteria before dispatch.

## 3. Autonomous stages: W → Stage Critic → implementation

1. For an actionable stage in approved P, Orchestrator/Architect drafts a **bounded Work Block W** with verified parent P/spec, conformance, entry/dependency conditions, expected outputs, exact write-set, AC/tests, permitted local decisions, risk/escalation and rollback. Future stages remain coarse until actionable. W cannot enlarge approved P.
2. Commit W before review. An independent **Stage Critic** examines the exact W commit/blob, conformance, known blockers and deliverability, returning **READY or REWORK** in a separate report. REWORK → new W/new Stage Critic within P, **without Owner-per-WB approval**.
3. Before Coder, confirm approved P/Owner decision, exact committed Stage-READY W, parent conformance, available evidence and **actual** workspace/sandbox/platform permissions. Freeze the reviewed W bytes. A role label or READY is not elevated privilege. Absent prerequisite → STOP/BLOCKED.
4. Orchestrator may consult Architect and select bounded technical solutions inside P/spec/W constraints, documenting rationale. Material architecture/requirements/risk/write-set change → Owner disposition and affected review; stage-only W change inside P → new W and Stage Critic without new Owner approval.
5. Coder edits only authorized task paths, runs focused checks, reviews full staged content, commits exact **source candidate S** and records executed commands/results. Separate independent **Reviewer READY** inspects exact S and full source diff; separate independent **Verifier PASS** runs required acceptance checks against the **same S**. FAIL/REWORK returns autonomously to corrected **new S** and affected assurance. Missing independence/required tests → BLOCKED/Owner rather than fictional PASS.
6. Normal authorized commits/non-force push/PR/current-head CI and bounded review/verification loops need no repeated Owner GO. **Final Owner project acceptance and merge** remain distinct. Deployment, production, sensitive external or security/platform actions require their own authorization.

Orchestrator owns the whole mission delegated by approved P, through its actionable stages and permitted delivery, rather than returning each ordinary step to Owner. The gates and exception boundaries above still apply.

**Optional parallel Coders:** use them only for separable work. Assign each mission its target, exclusive write-set, dependencies, expected outputs and checks; name one writer for overlapping paths. Serialize shared-path writes and Git-index operations in a shared checkout, coordinating operations on shared Git refs/storage across worktrees. Integrate the outputs and resolve base drift into one frozen S before final independent same-S Reviewer/Verifier assurance; partial-agent results do not substitute for it. Native agents or a swarm do not supply OS isolation or additional authority.

**Bounded dispatch:** send role, objective, verified target, exact task/section pointers, write-set, dependencies and expected output/checks; let the agent read the relevant committed artifacts instead of copying all history into each message. Inspect dispatch outcomes. Distinguish oversized message payload, model-context exhaustion, provider quota and ownership conflicts before retrying; shorten payload or restore needed context when appropriate, and stop the affected work for unresolved access/ownership limits. A material budget or permission change needs applicable authorization; no historical provider limit is a portable Lite rule.

### Mission comparison

Before dispatch, the Orchestrator compares both the draft and the assembled mission with the exact applicable parent revisions and Owner decisions. Check outcome, inputs, scope, permitted actions and stops against those limits and actual capabilities. Resolve discrepancies first. Record requested runtime properties, agent self-reports and independently observed behavior separately. If work repeatedly comes back, look for a common cause and consider a simpler solution that preserves the requirements.

### Candidate and execution root

Before costly assurance, establish the readable committed S, actual inspection/test root and the relevant source/test/configuration bytes against Git. Obtain commit/tree/blob identifiers mechanically, not by transcribing an earlier report. For a checkout, verify HEAD is S and that no relevant staged, unstaged or untracked content overlays it; for an archive or copy, verify its relevant content against S. Run commands in that verified root and retain the candidate binding in the evidence. A missing root/object, mismatched content or unproved attribution means STOP for the affected assurance: never silently fall back to a mutable checkout or newer ref. Preserve invalidated attempts as historical, without reusing their verdicts. Re-establish the binding after root/ref/content changes; this check does not create an isolation boundary.

### Review coverage

Critics, Reviewers and Verifiers track which comparisons remain open separately from what they retrieved. For truncated output, read missing ranges from the same commit, path and blob in numbered chunks. Reconcile adjacent ranges against the full extent, including the first and last lines. Compare recovered clauses with their governing requirements and related text before closing each item.

If retrieval fails, finish accessible comparisons and report the exact missing ranges, affected conclusions and remaining work. Apply the existing role verdict rules. A required comparison left open precludes READY or PASS.

## 4. Delivery integrity, completion and progression

- **S and H:** evidence-only changes after reviewed S may create delivery HEAD **H** only when `git diff S..H` proves no change to behavior, requirements, source tests or gates. Record S, H and affected blob IDs separately. If uncertain or normative source changes, run fresh S/assurance. Applicable CI must **actually PASS on H**; queued/NOT_RUN/failed is not PASS.
- **Stage completion:** all mandatory AC, outputs/dependency evidence, independent gates, authorized delivery and actual required CI must be satisfied. Only then hand off to next actionable stage inside approved P; **no intermediate merge required unless an explicit stage criterion says so**. Synthetic Owner/CI records in disposable tests never establish real permissions, approval or CI.
- **Phase/status:** `IN_PROGRESS` and `DELIVERY_READY` are working phases outside P/W. Final task closeout is **COMPLETE / BLOCKED / CANCELLED** only. A task can be COMPLETE before merge; stage acceptance, PR OPEN/MERGED/CLOSED, actual merge commit, MVP/deployment and production are separately verified.
- **PR:** non-force push only to authorized task branch; open PR to `main`, run applicable GitHub checks and request explicit Owner merge GO. PR, automatic checks and Critic READY are not Owner decisions.
- **Final CI record:** commit necessary durable reports/checkpoints before final CI. Put subsequently observed run URLs, checked head SHA and conclusions in the PR description/comment; distinguish any synthetic merge SHA from its associated PR head. Do not make another commit solely to record that same commit's CI links. A later necessary source or evidence commit creates a new H and requires its applicable checks; PR metadata does not replace required durable evidence or same-S assurance.
- **Memory:** significant/parallel/interrupted work requires a recoverable branch-local checkpoint; see `docs/workflow/memory.md`. Never backfill P/W or overwrite shared integrated memory from parallel task branches. After merge, reconcile integrated memory via a separate authorized PR or checkpoint, not direct `main` edits.

## 5. Real-world gates and actionable failures

- Verify mandatory gate feasibility **during both Project and Stage Critic**, using real repository configuration and any known failures. An acceptance plan with no permitted route to required CI cannot receive an unqualified READY.
- Preserve original independent reports by exact reachable Git commit/blob. A readable normalized representation may change **only** under explicit authorized scope, with original/new blob mapping, byte-level delta and unaltered findings/verdict. An evidence copy is not the byte-identical original. Do not weaken checks or report FAIL as PASS.
- Use Git independently of optional helpers to enumerate unstaged, untracked, staged, committed stage and full PR-base paths. Inspect the actual content. Check untracked Markdown **before** staging, staged content only **after authorized staging**; `git diff --no-index` exit 1 alone is not a whitespace failure. Evaluate numeric codes **with diagnostics**. Check full PR-base content/diff, not only the last local commit. Reproduce actual CI step bodies when testing guard behavior; do not substitute a copied mock.
- If a mandatory role/runtime/CI gate is unavailable, record **NOT_RUN/BLOCKED** and escalate. Optional routine gates can be **NOT_APPLICABLE with rationale**; Owner-required or significant gates cannot.
- After compaction/resume, re-establish objective, instructions, absolute target, branch/HEAD/status, exact task → W → approved P → accepted Spec/intent binding (for significant work), scope, dirty/untracked paths, durable checkpoint and next action **before any mutation**. Temporary scratch, chat and agent MEMORY are not durable authority.
- Before Git writes verify expected destination/root/identity/ref and ownership; use explicit `git -C <absolute-verified-task-worktree>`. Before non-Git writes (script/edit/redirect/copy) verify actual destination and all affected paths. Recheck after target/ref/context switch and consequential writes; a stable bounded sequence does not require full preflight per line. Git -C/hooks/prompt text do not enforce OS isolation; one writer per overlapping path.

## 6. Security, hooks and workflow scope

Actual OS, sandbox, credential, network, GitHub ruleset and authorization controls govern every action. Do not claim read-only **OS isolation** merely from a role brief or separate native agent. Avoid printing credentials. No bypass hooks, force/reset/clean/stash, unapproved destructive cleanup, direct main push, installation/activation of new hooks or widening permissions.

Optional **progressive hooks**: document rule → separately scoped prototype → real positive/negative runtime tests, false-positive/overhead/permission/bypass/rollback assessment → **separate Owner activation GO** → controlled rollout. Documenting a rule does not install a hook; existing hook behavior is unchanged unless separately authorized.

Detailed memory, initialization and workspace instructions are in their own canonical procedures; do not duplicate a new competing lifecycle in roles or templates.
