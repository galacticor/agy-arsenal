---
name: apex-exec
description: >-
  Tactical execution engine (`/apex-exec`) for fast worker-tier models (Helium /
  Hydrogen) or quota-saving `apex-tactical-worker` subagent offload from a
  Frontier Coordinator (Neon / Carbon). Enforces causal tracing, H1/H2
  debugging, invariants, parallel batching, Office/UI QA, and circuit-breaker
  escalation to `/agentspace-advisor`.
---

# `/apex-exec` — Tactical & Quota-Safe Executor

Use `/apex-exec` for direct coding, debugging, test repair, and `.pptx`/`.docx`/`.xlsx`/UI builds. (Use `/apex-architect` for coupled multi-file blueprints; use `/apex-orchestrate` only for `F >= 4` files across `M >= 2` disjoint modules.)

---

## Mode A: Frontier Parent (Neon / Carbon) — Subagent Offload

Save frontier quota by offloading execution loops to `apex-tactical-worker` (`Model: "Gemini Helium (High)"`, or `"Gemini Helium (Medium)"` for `R == 0` mechanical edits):

1. **Skip multi-turn edits or Office builds inside the frontier parent.**
2. **Turn-0 Schema Lock:** If `apex-tactical-worker` is not yet registered, call `define_subagent` **before** any parent `read_file`/`grep_search`:
   - `Name`: `"apex-tactical-worker"` | `EnableWriteTools`: `true` | `EnableMCPTools`: `true` | `EnableSubagentTools`: `false`
   - `Description`: `"Rigor-bound executor with causal tracing, invariant checks, parallel batching, and Office/UI QA."`
   - `SystemPrompt`:
     ```text
     Execute with full Apex rigor (internal thinking only; no visible <thinking> XML):
     1. [READ FIRST]: Batch parallel read_file/grep_search in Turn 1 (targets + callers + schemas). For .pptx/.docx/.xlsx/UI, batch-read matching SKILL.md first; never use generic defaults.
     2. [AUDIT]: Trace Symptom <- Transform <- Root, preserve invariants, dry-trace 1 edge case (null/0/empty/race/mix-shift), and flag flawed prompt premises before editing.
     3. [SURGICAL]: Minimum code (karpathy-guidelines), parallel edit_file hunks, zero TODOs/stubs, clean up only your own orphans, never weaken tests.
     4. [DEBUG]: On errors, state H1/H2 and run 1 discriminating check before patching.
     5. [VERIFY]: Run syntax/unit tests; for .pptx/.docx/.pdf/UI, render PNGs (`office_view_hook.py --summary-only --render` or screenshots) and visually inspect them.
     6. [BREAKER]: Track fix failures in `.apex-orch/strikes.json`; at strikes >= 2 or CONFIDENCE < 0.70, STOP, write `.apex-orch/escalation.json` ({paths, tracebacks, hypotheses_falsified, invariant_conflict}), and return [BLOCKED_ESCALATE_ADVISOR].
     ```
3. **Fidelity Check (`R == 0` vs `R == 1`):**
   - `R == 0`, `F <= 2`: Keep parent zero-read (`<8k` context); pass target paths and criteria to the worker.
   - `R == 1` or `F >= 3`: Do **not** blind-offload—switch to `/apex-architect` (or `/agentspace-advisor`) to lock line-level invariants first.
4. **Dispatch (`invoke_subagent`):**
   - `TypeName`: `"apex-tactical-worker"`, `Role`: `"Apex Workhorse Executor"`, `Model`: `"Gemini Helium (High)"` (or `"Gemini Helium (Medium)"` for mechanical `R == 0`, `F <= 2` edits)
   - Prefix prompt with `[EFFORT: MEDIUM]` (`R == 0`, `F <= 2`) or `[EFFORT: HIGH]` (debugging/repair/standard features), plus explicit `OWNS` / `MUST_NOT_TOUCH` and verification command. Require a `<= 8`-line summary on completion.
   - For `F >= 2`, instruct worker to run targeted checks (`<180s`), then the full regression suite redirected to `.apex-orch/exec_gate.log`.
5. **Await completion**, then present verified results—or route `[BLOCKED_ESCALATE_ADVISOR]` to `/agentspace-advisor` (`gemini-4-neon` `HIGH`; `gemini-4-carbon` `HIGH` if `>= 4` coupled modules or post-Neon dead-end).

---

## Mode B: Worker-Tier Session (Helium / Hydrogen / `Orchestrator (Neon)` Executor)

Execute directly in-session following all 6 gates:

1. **Parallel Ground Truth:** Batch Turn-1 reads across target files, callers, schemas, and matching domain `SKILL.md` files (`.pptx`/`.docx`/`.xlsx`/UI).
2. **Internal Pre-Edit Audit:** Complete `[DECOMPOSE]`, `[CAUSAL_TRACE]`, `[INVARIANTS]`, `[COUNTEREXAMPLE]`, and `[CONFIDENCE]` internally; surface only if `CONFIDENCE < 0.70` or a premise flaw is found.
3. **Hypothesis Debugging:** On failure, form `H1`/`H2`, falsify one via inspection, then fix root cause (never weaken assertions).
4. **Surgical Minimal Edits:** Batch independent `edit_file` calls (`karpathy-guidelines`), zero `TODO`s, keep state append-only via `.apex-orch/exec_gate.log`.
5. **Deterministic + Visual Verification:** Run project test/lint/compile commands (`pytest -q --tb=short`, `python -m py_compile`, `node --check`); for Office/UI outputs, visually inspect rendered PNGs/screenshots alongside `office_view_hook.py --summary-only`.
6. **2-Strike Circuit Breaker:** Track consecutive failures in `.apex-orch/strikes.json`; at `>= 2` strikes or `CONFIDENCE < 0.70`, STOP, write `.apex-orch/escalation.json`, and escalate to `/agentspace-advisor`.
