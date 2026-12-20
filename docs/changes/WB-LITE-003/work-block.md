# WB-LITE-003 W4 — revise five techniques and inspect all eleven

## Binding and entry

Repository `oleyna80/agentic-sdlc-lite`, project `wb-lite-003-universal-skills`, branch `docs/wb-lite-003-universal-skills-spec-20261023`, root `/home/azur/Projects/WSL/agentic-sdlc-lite-worktrees/wb-lite-003`. Initiative #8 as pinned in Spec §§1–2, ADR-0001/0002. All file references below are relative to that root or the indicated directory.

| Subject | Commit | Blob |
| --- | --- | --- |
| [Accepted Spec](../../projects/wb-lite-003-universal-skills/spec.md) | c1c34598438d4efc3a81d09cc48dd99363153102 | 8e2bcd42f01b376c065c89161b63b0669b3c0fee |
| [OD-SK-06](owner-decisions.md) | 526f525719818dde07214e771b73cfd16dbae6ba | 1cc521cc43e821f6ae6fe4b5d487207ff2de7e01 |
| [Approved P](../../projects/wb-lite-003-universal-skills/plan.md) | c82c6e5bf46331d483c1cd2010d173425a3ddecf | 1d152c0fc5ed9b11d3e0ebf10481f8ab95fb9a80 |
| [PROJECT READY](stage-critic.md) | 070f7b1b02d51b5da83c8436e03b87a825507a7b | 59a3f03b65d827ac2377450e74b74c2bd7f96515 |
| [OD-SK-07 and W drafting base](owner-decisions.md) | 606e4cb6840c0d853bb00b77fe0cc04335effec7 | 700f5bf021704e69b1a9fa8e1eec93ba13e1bb82 |

Orchestrator checks each commit:path against the table, ancestry, actual branch, git status including ignored overlays, permissions and exclusive writer. Use this committed revision and subsequent separate independent STAGE READY as entry evidence. The earlier handoff describes the pre-approval checkpoint only. Preserve W-S3 at P's B. Never infer authority from a filename or report alone. Stop on mismatch or competing writers.

## Single implementation stage under P §§2–3

After Stage READY only, Coder may edit and locally commit these regular 100644 texts. Keep triggers and STOP boundaries discriminating, use original concise wording and no new dependencies. Inspect as data only, no Skill invocation.

- `.agents/skills/change-impact-analysis/SKILL.md` — integrate [SK-01–03](practical-review.md) in the existing flow.
- `.agents/skills/git-safety/SKILL.md` — distinguish authorized Routine, planning and Significant implementation without relaxing actual permissions.
- `.agents/skills/skill-evaluation/SKILL.md` — replace project-specific assumptions with claim-specific proof and practical comparison per P §4.
- `.agents/skills/context-recovery/SKILL.md` — keep preflight mandatory, technique optional.
- `.agents/skills/documentation-validation/SKILL.md` — cover general target-variable hazards and retain all four controls below.

No other Coder paths. Orchestrator alone records evidence in `docs/changes/WB-LITE-003/`. Preserve originals by Git revision. Append independent Critic to `stage-critic.md`, Coder and recorder observations to `test-evidence.md`, independent Reviewer to `review.md`, independent Verifier to `verification.md`, delivery summary to `closeout.md` and checkpoint to `handoff.md`. Reserve `owner-decisions.md` for authentic decisions. Serialize all writes. No shared memory, configuration, CI, hooks, global tooling, workspace creation, validator, runtime lab or changes to historical evidence and other six Skills.

## Frozen checks and oracles

Execute from verified root. Coder checks staged content before committing S, then confirms S. Reviewer and Verifier use committed objects at exact S. Capture commands, exit codes, findings and limits. Use Git -C with absolute root for mutations.

1. Run `git rev-parse --show-toplevel HEAD HEAD^{tree}`, `git branch --show-current`, `git status --porcelain --ignored=matching -uall`, `git ls-tree -r HEAD .agents/skills`. Require expected binding and no relevant overlay. Compare raw file hashes to Git. Inspect entire staged diff and `git diff --cached --check` before commit. At S inspect `git diff --raw`, `git diff` and `git diff --check` from both B (9ca9042) and PR merge base (55ebee6) to S. Expect only five Skill edits from B, all eleven added since fork, and P §2 lifecycle files plus plan and accepted Spec. Recheck live refs via Orchestrator and inspect main drift per P §5.
2. With `python3 -IB`, PyYAML and json parse staged blobs via `git show :path` or committed via `git show HEAD:path`. Compare exact path set with Spec §5. Require eleven direct regular files, only unique name and description keys, matching names and nonempty descriptions ≤240 code points each and ≤2640 total. Compare six frozen modes/blobs to B. Compare cases, oracles and practical review with OD-SK-06 commit. Require 67 JSONL rows with distinct case_id values.
3. For each file record passage → control → observed instruction → gap against every P §4 row (AC-SK-01–14). Include positive and skip boundaries, outputs, roles, STOP and overlap. Require proposal only for recurring work, reject one-off promotion. Check reuse of installed alternative, valid template rejected and unsafe loss of protection. Contrast Routine with missing approval, exact recovery with stale/foreign/inherited/cache-only claims, read-only with write requests. Contrast undefined variable, unclosed fence, unverified target and unsafe fallthrough with corrected examples. Inspect only. Verify paired learning conditions and instrumented-only routing claims. Trace retained sources to B with reuse status and omissions per P §4. Stop on unresolved provenance, missing safeguard or new authority.
4. Fresh independent Reviewer READY then separate Verifier PASS at identical clean S, each checking full applicable scope. Hold reports outside checkout until both finish. Preserve failures, correct by new bounded commits and repeat both reviews. Missing independence or required check blocks. No new runtime score. Report NOT_RUN and NOT_OBSERVABLE distinctly. Material change or unsafe behavior stops for Owner. W-only correction requires fresh Stage review.

After assurance, Orchestrator verifies `git diff --name-status S H`, full evidence diff and whitespace, including full PR range. Record S and evidence, report H externally. Stop locally before push. AC-12 delivery requires separate publication authorization, real PR Lite Checks on H, separate Owner merge GO and post-merge verification per P §5. No direct main, bypass, force or cleanup.
