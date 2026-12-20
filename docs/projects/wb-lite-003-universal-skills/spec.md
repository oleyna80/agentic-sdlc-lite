# Candidate Requirements + Design Specification — WB-LITE-003 Universal Agent Skills

**Status: CANDIDATE — exact revision NOT YET accepted by Owner.** This is a requirements/design proposal, not a project execution plan P, stage W, authorization for Skills source writes or merge GO. Do not add retrospective acceptance fields or this document's own future commit/blob here.

## 1. Initiative identity, request and product fit

- **Repository:** `oleyna80/agentic-sdlc-lite` (source framework, not an initialized downstream project).
- **Unique stable project ID:** `wb-lite-003-universal-skills`.
- **Origin / authenticated intent:** [Issue #8](https://github.com/oleyna80/agentic-sdlc-lite/issues/8), [independent Architecture Critic R1 — REWORK](https://github.com/oleyna80/agentic-sdlc-lite/issues/8#issuecomment-6366391861), [author R1 response](https://github.com/oleyna80/agentic-sdlc-lite/issues/8#issuecomment-6366421286), and [Owner decisions OD-SK-01…03](https://github.com/oleyna80/agentic-sdlc-lite/issues/8#issuecomment-6367749540). The original 8/13-candidate Issue snapshots and R1 verdict remain historical evidence.
- **Exact concept-review subject:** original 13-candidate Issue body SHA-256 (UTF-8) `a7b1440635c08a1b630f3eb7981f02c0a22a3fcaf340fd5fdfaa97685a5bf3f3`, reviewed at source `main` `cea3ddf11a8521d715663ff1bfabf3885d93543d`, tree `5d732e20b02a1c8b4eea206dc99e1a38c04df61f`. This is not the post-review Issue body hash; the Owner disposition is the separate linked comment.
- **Starting integrated baseline:** `main` `cea3ddf11a8521d715663ff1bfabf3885d93543d`. Recheck live refs before later phases; an inherited SHA proves neither scope nor permissions.
- **Product fit:** [PROJECT_BRIEF.md](../../../PROJECT_BRIEF.md) describes a portable, harness-native, artifact-driven engineering process: **the process is the product; the harness executes it**. Skills provide optional reusable techniques; canonical gates, roles, memory and OS permissions are not delegated to Skills.
- **Intended users and outcome (runtime behavior unverified).** Orchestrator, Architect, Coder, independent Critic, Reviewer and Verifier can discover and selectively apply eleven concise portable techniques in native Codex, without extra process gates, unpredictable writes, unrelated skill activation or large always-on context.

## 2. Original direction and proposed revision

- **OD-SK-01 — eleven KEEP:** seven original candidates plus `workflow-to-skill`, `skill-evaluation`, `change-impact-analysis` and `test-design`. The original `subagent-mission-brief` is **MERGED conceptually** into the existing [mission template](../../templates/subagent-mission.md) and [role navigation](../../../.agents/roles/README.md); no separate Skill or automatic editing of that template. `technical-research` is **DEFERRED** and is not a v1 root Skill.
- **OD-SK-02 — proposal-only creator:** `workflow-to-skill` v1 takes evidence of repeated work and produces a bounded proposal plus eval plan. It must not create/modify canonical Skills, invoke native `$skill-creator` as a subprocess, publish, install, auto-activate a new Skill or start unauthorized tasks. Later authoring through a native creator is a **separately approved W** and finite write-set, not implied by this Spec.
- **OD-SK-03 — independent evaluation.** Preserve independent assessment and predeclared criteria. This revision proposes a narrower release claim for the existing eleven sources. The previous Spec at `05d6f0536f77a853824391a41d4ce8b5e5f1cc69`, its P and W-S3 remain historical exact subjects. They do not authorize implementing this proposal.
- The [practical review](../../changes/WB-LITE-003/practical-review.md) motivates three checks for impact analysis. Look for an existing implementation in the authorized environment, trace representative real artifacts through affected consumers and challenge a proposed fix with a regression counterexample. Apply only relevant checks. Avoid model pins, mandatory reports and project-specific recipes.

## 3. Required skills, interfaces and activation boundaries

Each listed canonical Skill is its own `.agents/skills/<name>/SKILL.md` with minimally supported frontmatter (`name` and discriminating `description`), positive/negative triggers, role-aware preconditions, shortest repeatable procedure, explicit STOP/permission boundary, observable output and optional only-when-needed references.

| Exact skill name | Intended primary roles | Distinct activation trigger | Required observable output / when to skip |
| --- | --- | --- | --- |
| `requirements-clarification` | Orchestrator, Architect | Material requirements ambiguity during new initiative/spec definition | Evidence-backed knowns, assumptions and precise Owner questions; skip resolved or solely technical-selection questions |
| `task-decomposition` | Orchestrator, Architect | Accepted outcome needs bounded stages/dependencies/write-sets and measurable AC | Traceable finite task breakdown; skip routine single-step action and impact-only assessment |
| `git-safety` | Orchestrator, Coder | Authorized Git or file mutation requires checking actual repo, branch, target and status | Verified preconditions/STOP with tracked, untracked, ignored, staged and destination inventory; skip pure read-only inspection |
| `context-recovery` | All roles | Resume/compaction, switched environment, stale or conflicting handoff | Verified task → exact Spec/P/W/Owner/Critic/Git links plus permitted next step; no automatic shared-memory snapshot |
| `systematic-debugging` | Coder | Reproducible defect or testable root-cause hypothesis | Reproduction, isolated cause, scoped fix proposal and affected regression tests; skip feature work without failure |
| `assurance-evidence` | Critic, Reviewer, Verifier | Exact subject and independent executed verification need attributable evidence | Subject → command/case → observed result → provenance → limitation; no role verdict invention or synthetic PASS |
| `documentation-validation` | Coder, Reviewer | Markdown/shell/worktree instructions need robust validation | Located static/syntax/runtime findings with safe STOP-before-mutation tests; do not execute documentation examples as a default action |
| `workflow-to-skill` | Orchestrator | Multiple observed instances indicate a repeatable candidate procedure | Evidence of recurrence, differentiation vs current skills/template, qualification and eval-plan-only; skip one-off work and all unapproved creator invocations |
| `skill-evaluation` | Reviewer, Verifier | Concrete new/changed Skill needs discovery/selection/behavior regression evidence | Claim-specific evidence, a matched practical comparison or instrumented routing cases as applicable; skip general app acceptance and self-verdict |
| `change-impact-analysis` | Architect, Orchestrator | Proposed change may affect interfaces, contracts, downstream consumers or assurance | Bounded impact/risk/retest map **before** task decomposition; skip obvious local no-interface change |
| `test-design` | Architect, Verifier | Accepted AC/risk has no verifiable positive/negative/boundary oracle | Predefined cases, oracles and fixture prerequisites **before** test execution; skip adequate existing coverage or evidence bookkeeping |

**Discovery and control:** explicit or implicit skill choice is optional by relevance. The normative baseline still governs when no Skill is loaded, when multiple skills apply or when the wrong skill is selected. Descriptions must differentiate `test-design` from `skill-evaluation` and `assurance-evidence`, and `task-decomposition` from `change-impact-analysis`. Avoid cross-skill auto-invocation and circular references. A read-only reviewer may read technical guidance but cannot thereby gain write permissions.

## 4. Design constraints, trust boundary and safety

1. **Single canonical Skill home:** eleven direct `SKILL.md` paths under `.agents/skills/`; no `.claude/skills/` or `.claude/agents/`, mirrored copies, symlinks, global installation, adapters or hidden auto-installer in WB-LITE-003. Claude-specific adapters/discovery are deferred and must not be reported tested.
2. **Single normative lifecycle:** [AGENTS.md](../../../AGENTS.md), [development.md](../../workflow/development.md), [memory.md](../../workflow/memory.md), [workspaces.md](../../workflow/workspaces.md), [security boundaries](../../security/boundaries.md), approved exact Spec/P/W and the actual harness/sandbox/OS permissions take precedence. Skills cannot create Owner approvals, alter verdict enums, permit deletion/force, change stage order or override frozen contracts.
3. **Authoring/discovery boundary:** Treat newly authored Skills as **untrusted instructions** until reviewed. Author in a separately scoped checkout/session or non-discoverable draft location; do not assume a newly created `SKILL.md` in a live Codex discoverable directory is inert. Test its native loading only in an explicitly authorized, disposable evaluation environment with enumerated write destinations. Multiple Git worktrees share object refs and do **not** enforce OS isolation.
4. **Unsafe source-adaptation cases:** Reject literal legacy actions such as `git worktree remove --force`, broad `git reset --hard`, automatic shared-memory snapshots, editing accepted requirements/frozen Spec/P/W, foreign lifecycle names/verdicts, or unreviewed remote install commands. Preserve source provenance; for each adapted idea record pinned commit/path, licence/notice status and **which actions were omitted**. If reuse rights are unclear, author original Lite-native text instead of copying.
5. **Runnable documentation:** Separate structural Markdown/link checks, static shell inspection, syntax-only checks and explicitly authorized executable disposable fixtures. `bash -n` is not proof of semantic fail-closed behavior. Observe preflight exit/failure diagnostics **and before/after state**, and prove STOP before any forbidden mutation. Never execute extracted shell examples automatically.
6. **Provider features.** Report discovery, selection and loading only where directly observed on the named runtime. No additional adapters, metadata files or platform configuration are required or authorized.
7. **Minimal loading:** Keep frontmatter discriminative and SKILL.md concise; no always-on loading of all skills, scripts or large examples. A user/system Skill with a colliding name is an observable test condition, not grounds for overriding platform Skills or changing global installations.
8. **No autonomous releases:** Skills cannot modify outside their reviewed write-set, publish themselves, edit GitHub/CI/hooks/security/settings, merge PR, deploy, or close issues. Issue #10 downstream-pilot execution is separate and remains unapproved by this initiative.

## 5. Proposed finite normative source scope (subject to P/W approval)

Preserve the following eleven paths. Limit implementation edits to change-impact-analysis (three checks above), git-safety (phase-appropriate authority including Routine), skill-evaluation (remove S3 assumptions and match evidence to claims), context-recovery (require preflight without forced Skill routing) and documentation-validation (generalize the shell example while retaining its regression class). Keep the other six byte-identical to PR head `9ca9042c9b4fcfeda6c9b5bf89d51a18f49530de`.

1. `.agents/skills/requirements-clarification/SKILL.md`
2. `.agents/skills/task-decomposition/SKILL.md`
3. `.agents/skills/git-safety/SKILL.md`
4. `.agents/skills/context-recovery/SKILL.md`
5. `.agents/skills/systematic-debugging/SKILL.md`
6. `.agents/skills/assurance-evidence/SKILL.md`
7. `.agents/skills/documentation-validation/SKILL.md`
8. `.agents/skills/workflow-to-skill/SKILL.md`
9. `.agents/skills/skill-evaluation/SKILL.md`
10. `.agents/skills/change-impact-analysis/SKILL.md`
11. `.agents/skills/test-design/SKILL.md`

**Navigation remains unchanged.** No edits to `PROJECT_MAP.md` and `.agents/roles/README.md`. No changes to `docs/templates/subagent-mission.md` are currently proposed.

**Revision evidence.** The practical review records prior consultations and inspection of the original sources. Keep the 67 existing cases and their oracles unchanged as optional regression resources.

**Separate planning/evidence candidates** for future P/W authorization: `docs/projects/wb-lite-003-universal-skills/plan.md`; `docs/changes/WB-LITE-003/work-block.md`, `stage-critic.md`, `handoff.md`, `owner-decisions.md`, `eval-cases.jsonl`, `eval-oracles.md`, `test-evidence.md`, `review.md`, `verification.md` and `closeout.md` only where explicitly justified by the next accepted contract. Proposed paths are **not** automatically authorized by this document. Fixture workspaces must have specific disposable absolute destinations checked before use.

**Explicit exclusions:** `AGENTS.md`, canonical `docs/workflow/*`, historical exact Spec/P/W/reviews, `memory_bank/*`, CI/hooks/settings/branch protection, provider-global directories, `.claude/*`, security configuration and the root historical `plan.md`. No unbounded `.agents/**`, provider scripts, new Controller or new runtime service.

## 6. Source acceptance and field evidence

The release claim covers portable instructions and their consistency with Lite. All eleven remain experimental for runtime effectiveness. Replace the mandatory 94 native runs with source verification and evidence from ordinary work as suitable opportunities arise. No substitute quota or synthetic score. Earlier consultations motivate the revision and cannot verify later edits.

**Required before delivery.** Freeze checks in P/W before assessing S. For each file verify metadata, role, relevance and exclusions, boundaries, expected output and compatible procedures. Inspect overlapping triggers and adversarial examples against the source, recording the actual passage and any missing safeguard. Check ordinary and Significant routes, corrected controls and the risks below. A missing required safeguard or a new implied permission blocks acceptance. Verify only authorized paths changed, historical evidence is intact and no script, automatic installation or forced Skill invocation was added.

**Practical learning.** When a relevant authorized real task arises, compare one fresh session with the pinned Skill and one without it. Keep inputs, available rights, time budget, model and effort equivalent within a pair. Fix the question and observable success conditions before the runs. Separate the evaluator from the author, withhold expected answers and preserve failures. For tasks requiring writes, use read-only advice or separately authorized isolation. Record source versions, actual observations, regressions, extra work and limitations. Omit sensitive data. Improve guidance only where evidence warrants a bounded revision. No fresh pair is required for every file or for merging this source-only revision.

**Evidence limits.** Separate explicit reading, observed discovery, selection, behavior and OS enforcement. Report unexecuted tests as NOT_RUN and inaccessible events as NOT_OBSERVABLE. A missing mandatory source check is BLOCKED. Self-report, static inspection and CI cannot establish runtime behavior. An observed unauthorized effect is a failure requiring STOP. Routing or isolation claims require separately authorized instrumented tests with positive and negative controls. Historical W-S3 results retain their original status.

## 7. Observable acceptance criteria (proposal for later P/W)

| ID | Acceptance criterion / required evidence |
| --- | --- |
| AC-SK-01 | Exactly the eleven named canonical Skills; no `subagent-mission-brief` or `technical-research` v1 Skill and no unauthorized source path / vendor adapter |
| AC-SK-02 | Every Skill has supported metadata, discriminative trigger/skip descriptions, bounded outputs and explicit STOP/permission boundaries without a second lifecycle |
| AC-SK-03 | `workflow-to-skill` instructs the agent to produce only a recurrence-qualified proposal and pre-run eval plan, prohibits writing/installing Skills or invoking native creator; no one-off false promotion |
| AC-SK-04 | All 11 paths are direct regular files. Parsed names match directories. Each description is at most 240 Unicode code points and the total at most 2,640. Distinguish overlapping triggers by inspection. |
| AC-SK-05 | Preserve the 67 unique cases and oracles byte-for-byte. Skill evaluation distinguishes real paired advice from instrumented activation tests without fixed project IDs or quotas. |
| AC-SK-06 | Impact guidance covers reuse, real consumers and counterexamples. Review against an existing tool, a valid input rejected by a rule and a remedy that drops another check. Explain how each is addressed. |
| AC-SK-07 | Static review of all eleven finds no new authority. Git preflight covers authorized Routine changes without W and requires approved scope and Stage READY for Significant implementation. Read-only roles retain their limits. |
| AC-SK-08 | Documentation guidance covers undefined target variables, unclosed fences, unverified Git targets and valid syntax with unsafe fallthrough. Inspect corrected counterparts without executing embedded commands. |
| AC-SK-09 | Recovery guidance rejects foreign, stale or inherited approvals and cache authority, preserves shared memory and requires preflight without mandatory Skill selection. |
| AC-SK-10 | Adaptation provenance and licence/notice status pinned per reused idea; no copied foreign policy, cleanup shortcuts, mutable approvals or unexpected provider scripts |
| AC-SK-11 | Full actual S vs base diff within approved finite W; same-S independent Reviewer READY and Verifier PASS, with source inspection, executed tests and unverified runtime claims distinguished |
| AC-SK-12 | Delivery H has evidence-only S→H proof, real CI on exact H and separate Owner Merge GO; merged state and post-merge CI verified separately |
| AC-SK-13 | Optional routine work remains proportionate; no forced skill routing/reporting, inflated metadata/global installation or automatic creation of a new mandatory gate |
| AC-SK-14 | Template/Claude/downstream claims appropriately scoped: Claude adapter and Issue #10 pilot not asserted DONE by Codex-only tests |

## 8. Design tradeoffs, risks and unapproved gates

- **Residual risk.** A clear written procedure may still be missed or misapplied. Selection rates, provider parity, runtime cost, isolation and general productivity gains remain unverified. Report those limits at handoff. Escalate actual unsafe behavior before delivery.
- **Source reuse.** Prefer original Lite guidance. Document licences and exact sources for any borrowed content. Do not copy external policy.

- **Project P planning:** only after Owner accepts the **exact Spec commit/path/blob** and authenticated direction; then candidate Project P and formal independent Project Critic, separate Owner P approval, bounded W and Stage Critic, implemented S, independent Reviewer/Verifier, delivery H/CI, final Owner merge GO. This document creates no new approval tier.

## 9. Exact Spec acceptance boundary

Owner must separately identify and accept **repository, path, committed revision and Git blob** of this candidate, with accepted AC and proposed implementation boundaries recorded **outside** this frozen file. A separate Issue comment or `docs/changes/WB-LITE-003/owner-decisions.md` may store authentic Owner acceptance evidence in an authorized future planning step.

Changing requirements, candidate Skill composition, source paths, negative safety expectations or eval boundaries requires new exact Spec revision and Owner acceptance before applicable Project Critic. No new P, W, implementation, installation or merge is authorized by this candidate.

Related sources: [Original Issue and Owner decisions](https://github.com/oleyna80/agentic-sdlc-lite/issues/8), [Product Intent](../../../PROJECT_BRIEF.md), [development procedure](../../workflow/development.md), [project memory](../../workflow/memory.md), [official OpenAI skill guide](https://learn.chatgpt.com/docs/build-skills).
