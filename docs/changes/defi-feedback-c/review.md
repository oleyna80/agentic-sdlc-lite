# Source Review — defi-feedback-c R2

- **Repository / branch** — `oleyna80/agentic-sdlc-lite` / `docs/defi-feedback`
- **Exact candidate commit SHA** — `a4b32df177b6fd5d37535b261285fa119442f769`
- **Reviewer identity/session** — independent native `/root/reviewc2`, read-only on shared writable storage
- **Verdict** — REWORK

## Scope and changed paths

`f738e4d..a4b32df` contains `README.md`, executable `scripts/sdlc_preflight.py`, `tests/test_sdlc_preflight.py` and prior R1 evidence at `07be27e`. Checked Spec `37860fd`, P `2b72e0e`, decisions, B acceptance, W `d499f1c` blob `48aa63edb1a73f4cf696ff70531f9df8116d2839` and Stage READY `f738e4d`.

## Defects, regressions and maintainability

C-R1 whitespace substitution is corrected. New regressions distinguish spaced names, carriage returns and ordinary counterparts across all three states. Explicit protection and disposable fixtures replace downstream dependencies.

## Security and data effects

Hook, temporary index, scratch and submodule safeguards remain. Path decoding can still defeat protection.

## Blocking findings

**C-R2 — lossy Git path decoding.** `scripts/sdlc_preflight.py:306,2065–2095,2166–2169,2181–2184` replaces invalid UTF-8 bytes with U+FFFD. On Linux, argv preserves byte `0xff` via surrogate escape. An exact protection argument therefore misses that filename, while a write-set containing the replacement character can authorize it. Ordinary POSIX files are in scope. Orchestrator reported a reproduced untracked false PASS. I confirmed the mechanism statically. Preserve filename bytes consistently or fail visibly before comparison. Test both distinct names across all modes.

## Tests and evidence reviewed

Clean Git status, tracked bytes against HEAD, `git diff --check`, README diff and full script/test deltas against DeFi `ae2ae9b`. Source only. No tests or CI executed.

## Residual risks

Repeat independent assurance on corrected S.
