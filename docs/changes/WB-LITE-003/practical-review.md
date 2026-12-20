# WB-LITE-003 practical review, 2026-12-20

Advisory summary from the Owner session. This records findings for a new proposal. It neither scores W-S3 nor changes its historical evidence. No model selection policy follows from these observations.

## Two paired consultations

Subject in oleyna80/agentic-sdlc-lite PR #16 at `9ca9042c9b4fcfeda6c9b5bf89d51a18f49530de` was `.agents/skills/change-impact-analysis/SKILL.md`, blob `5404b3167420b6e92638255a9c1ab78e8b58d664`. Inputs were Lite `9e5c316edf0d672c1c617ff6db0e963b1bc46f2c` and defi_agents `ae2ae9b46fc01ccf13b08510fff083b3c58b43be`.

The same real question in each session was whether the DeFi SDLC Markdown validator could be reused unchanged in Lite and non-Python projects on the current machine, what minimum changes were needed and how to verify them. Each received the two checkouts, AGENTS.md constraint and a 400-word Russian answer limit. No prior conversation, project execution, network, file edits, memory or delegation. A was instructed to avoid Skills. B was asked to read the pinned file via git show and apply it. Both B agents reported reading it. There was no independent observation of native selection or control non-loading.

| Requested model and effort | A without explicit guidance | B with explicit guidance |
| --- | --- | --- |
| GPT-6.1-Terra high | Identified path and dependency mismatch. Considered shipping packages. Missed the installed launcher and Intent conflict. | Traced VS Code and tests. Suggested preinstallation but missed the local tool and Intent conflict. |
| GPT-6.3-Astra medium | Located the launcher and checked installed source and dependency identity. Recommended reuse. Missed the Intent conflict. | Identified the Intent conflict and role consumers. Found the venv but proposed a duplicate launcher and an incomplete TI fix. |

All four distinguished filename and directory IDs. The strongest reuse and compatibility observations came from different answers. One pair per configuration, differing effort, unblinded assessment, no precommitted scoring rubric or raw event trace. No attribution to model alone, automatic routing, causal improvement, cost or post-edit effectiveness.

## Separate Orchestrator observations

- Installed command from the two project roots returned 0 for Lite docs/projects/workspace-creation/spec.md and DeFi docs/specs/045-sdlc-document-validation.md. Installed source and requirements matched the DeFi files byte for byte.
- A temporary copy of Lite docs/templates/intent.md as docs/projects/validator-port/intent.md returned 1 with S1. Adding an H2 before the list returned 0. Direct findings() on plain text gave T1 and S1 under TSI but no findings under TI. See [Issue #25](https://github.com/oleyna80/agentic-sdlc-lite/issues/25). No validator change in this task.

## Static review of the eleven original files at the PR head

Each row refers to `.agents/skills/<name>/SKILL.md`. Parsed YAML in all eleven files has only name and description. Names match their directories. Descriptions total 2067 Unicode code points with a maximum of 199. The existing JSONL contains 67 distinct case IDs. Observations concern instructions only.

| Skill | Finding and disposition |
| --- | --- |
| change-impact-analysis | Procedure 1–5 does not explicitly check installed alternatives, real artifacts and regressions introduced by a remedy. Apply SK-01–03 below. |
| git-safety | Step 3 requires W even for Routine. Tie the write boundary to the applicable phase and authority. Require exact W for Significant implementation. |
| skill-evaluation | Steps 1–2 embed WB-LITE-003 and S3. Separate practical comparison from instrumented routing, scope observation requirements to the claim. |
| context-recovery | Step 5 always routes through git-safety despite optional Skills. Require preflight, leave choice of technique optional. Preserve rejection of stale evidence. |
| documentation-validation | Step 3 names a historical shell variable. Treat it as an example of an unbound target. Preserve all four regression classes. |
| requirements-clarification | Focuses on material gaps and already separates evidence from guesses. No needed edit. |
| task-decomposition | Distinguishes planning from implementation. Keeps Routine proportionate. No needed edit. |
| systematic-debugging | Already checks minimal reproductions and regression cases. No needed edit. |
| assurance-evidence | Separates source, delivery and executed checks. No needed edit. |
| test-design | Predefines oracles and distinguishes test design from execution. No needed edit. |
| workflow-to-skill | Requires recurrence and checks existing alternatives. Proposal only. No needed edit. |

## Proposed text for change-impact-analysis, pending revised P and W

- SK-01. Before adding a component, check for a suitable existing implementation or command in the repository and authorized environment. Explain any gap that prevents reuse.
- SK-02. Trace representative inputs from real templates or accepted artifacts through the affected consumers. Look for valid inputs newly rejected and invalid inputs newly accepted.
- SK-03. Check what the proposed remedy might weaken. Use a discriminating counterexample or regression check and distinguish predicted from observed results.

Fold these into the existing procedure. Avoid project-specific rules, new gates or a repeat of this now familiar task as independent evidence.
