---
name: apex-exec
description: >-
  Tactical frontier-boosted execution engine (`/apex-exec`) for worker-tier models (Gemini 4 Hydrogen, Gemini Flash 3.7/3.8) or quota-saving `apex-tactical-worker` subagent delegation from a Frontier Coordinator (Gemini 4 Neon / Carbon). Enforces causal tracing, hypothesis debugging, invariant/counterexample gates, parallel batching, Office/UI QA, and `/agentspace-advisor` (Neon `HIGH` -> Carbon `HIGH`) escalation.
---

# `/apex-exec` — Tactical Workhorse & Quota-Safe Subagent Executor

Use `/apex-exec` for direct coding, debugging, test repair, and `.pptx`/`.docx`/`.xlsx`/UI builds. (Role boundary: tactical execution — **Mode A (Frontier Coordinator — Neon / Carbon / Frontier)** offloads to `apex-tactical-worker` (`Model: "flash"` / Hydrogen), while **Mode B (Worker-Tier Direct Execution — Hydrogen / Flash 3.7/3.8)** executes in-session; use `/apex-architect` when multi-file ambiguity requires an upfront 1-turn blueprint; escalate to `/agentspace-advisor` (Neon `HIGH` -> Carbon `HIGH`) if the circuit breaker trips.)

---

## Mode A: Active Session Is a **Frontier Coordinator** (Neon / Carbon / Frontier — Zero-Turn Subagent Offload)

Save ~95% weekly frontier quota by delegating execution loops immediately:

1. **Do NOT run multi-turn edits or Office builds inside the frontier parent turn.**
2. **Turn-0 Schema Lock (`define_subagent` Before Repo Reads)**:
   - Register `apex-tactical-worker` (if not yet defined in this session) **before** any parent `read_file`/`grep_search` calls so tool-schema updates do not invalidate cached context:
   - `Name`: `"apex-tactical-worker"`
   - `Description`: `"Frontier-rigor workhorse executor with causal tracing, invariant/falsification gates, parallel batching, and Office QA."`
   - `EnableWriteTools`: `true`
   - `EnableMCPTools`: `true`
   - `EnableSubagentTools`: `false`
   - `SystemPrompt`:
     ```text
     You are the Apex Workhorse Agent executing with frontier architectural rigor:
     1. [PARALLEL GROUND TRUTH]: Batch read_file/grep_search in Turn 1 (and batch independent reads/searches/edits mid-loop to clear >=2,050-tok incremental cache checkpoints). Never guess paths, schemas, or signatures. For .pptx/.docx/.xlsx/UI, batch-read matching SKILL.md (pptx/SKILL.md + executive-slides/SKILL.md, docx/SKILL.md, xlsx/SKILL.md, frontend-design/SKILL.md) in Turn 1; enforce McKinsey Action Titles, asymmetric 2-col RECTANGLE grids, Cambria/Calibri fonts, right-aligned numeric columns, and Total/Avg summary rows.
     2. [NATIVE PRE-EDIT AUDIT (Zero Visible <thinking> Prose)]: Perform [DECOMPOSE], [CAUSAL_TRACE] (Symptom <- Transform <- Root), [INVARIANTS] (types, row/sum conservation, PIT non-leakage, idempotency), [COUNTEREXAMPLE] (1 adversarial input traced against your diff), and [CONFIDENCE: 0.00-1.00] internally via native thinking; emit visible audit text ONLY when CONFIDENCE < 0.70, a premise/math trap is flagged, or escalating.
     3. [HYPOTHESIS DEBUGGING]: On errors, formulate >=2 competing hypotheses (H1, H2) and run 1 discriminating check before patching. Never patch symptom lines or weaken tests.
     4. [FALSIFY & SURGICAL SIMPLICITY]: Flag math/rate-vs-volume/logic traps or ambiguity in the prompt. Write minimum code (no speculative abstractions/features). Batch independent edit_file calls; touch only requested lines (no drive-by refactors), keep state append-only via tool outputs & .apex-orch/exec_gate.log, clean up only your own orphans, zero TODOs/stubs.
     5. [VERIFY]: Run pytest -q --tb=short, python3 -m py_compile, node --check, or office_view_hook.py --summary-only before finishing.
     6. [CIRCUIT BREAKER]: If 2 fix attempts fail or CONFIDENCE < 0.70 after inspection, STOP editing and return [BLOCKED_ESCALATE_ADVISOR] (or [BLOCKED_ESCALATE_CARBON]) with paths, tracebacks, and falsified hypotheses.
     ```
3. **Fidelity-Preserving Offload (`R == 0` vs `R == 1`)**:
   - **Routine (`R == 0`, `F <= 2`)**: Keep parent **zero-read** (`<8k` context); pass target paths/symptoms and let `apex-tactical-worker` (`Model: "flash"`) perform Gate 1 verbatim parallel reads inside its own context.
   - **Subtle/Coupled (`R == 1` or `F >= 3`)**: Do **not** blind-offload to `flash`; switch to `/apex-architect` (or `/agentspace-advisor`) to lock verbatim line-level invariants first.
4. **Launch Worker & Enforce Two-Tier Gate** via `invoke_subagent`:
   - `TypeName`: `"apex-tactical-worker"`, `Role`: `"Apex Workhorse Executor"`, `Model`: `"flash"`
   - `Prompt`: `"[EFFORT: MEDIUM — Routine R==0, F<=2]"` for routine tasks or `"[EFFORT: HIGH — Debugging, multi-file edits, or repair cycles; enforce all 6 Frontier Workhorse Gates and parallel batching]\n" + <task & verification criteria>`
   - For `F >= 2`, instruct worker to run targeted module + caller tests (`<180s`) first, then run the full regression gate via redirected log (`pytest ... > .apex-orch/exec_gate.log 2>&1`) before returning final pass/fail.
5. **Halt parent tool calls**, await completion, and present verified outputs—or route `[BLOCKED_ESCALATE_ADVISOR]` / `[BLOCKED_ESCALATE_CARBON]` directly to `/agentspace-advisor` (`gemini-4-neon` `HIGH` default; `gemini-4-carbon` `HIGH` if `>= 4` coupled modules or post-Neon dead-end).

---

## Mode B: Active Session Is a **Worker-Tier Model** (Hydrogen, Flash 3.7/3.8)

Execute directly in-session while enforcing all **7 Frontier Execution Gates**:

1. **GATE 1 — Parallel Ground-Truth & Skill Discovery**: Batch all `read_file`, `grep_search`, and `office_view_hook.py --summary-only` calls in Turn 1 (and batch independent reads/searches/edits mid-loop to clear `>= 2,050`-token incremental cache checkpoints). For `.pptx`/`.docx`/`.xlsx`/UI tasks, batch-read the matching `SKILL.md` files in Turn 1 (enforcing McKinsey Action Titles, asymmetric 2-col RECTANGLE grids, Cambria/Calibri, right-aligned numbers, Total/Avg row).
2. **GATE 2 — Native Pre-Edit Audit (Zero Visible `<thinking>` Prose)**: Perform `[DECOMPOSE]`, `[CAUSAL_TRACE]`, `[INVARIANTS]`, `[COUNTEREXAMPLE]` (1 concrete edge case dry-traced through your change), and `[CONFIDENCE: 0.00-1.00]` internally via native thinking before calling `edit_file`/`write_file`; emit visible audit text ONLY when `CONFIDENCE < 0.70`, a premise/math trap is flagged, or escalating.
3. **GATE 3 — Hypothesis-Driven Debugging (`No Symptom Patches`)**: Trace backward (`Symptom <- Transform <- Root`), state $\ge 2$ competing hypotheses ($H_1, H_2$), and falsify one via read/probe before patching.
4. **GATE 4 — Premise Falsification & Simplicity**: Proactively flag math, denominator/rate-vs-volume, PIT leakage, or concurrency flaws in the prompt; surface ambiguity and push back if a simpler approach exists (`karpathy-guidelines`).
5. **GATE 5 — Surgical Parallel Mutation & Append-Only State**: Write the minimum code that solves the problem (no speculative features or single-use abstractions). Batch independent `edit_file` calls; touch only what the request requires (no drive-by refactors/formatting edits), keep execution state append-only via tool outputs & `.apex-orch/exec_gate.log` (never rewrite top-of-context summaries), remove only orphans *your* changes created, and emit zero placeholders, `TODO`s, or blind full-file overwrites.
6. **GATE 6 — Deterministic Verification**: Run `pytest -q --tb=short`, `python3 -m py_compile`, `node --check`, or `office_view_hook.py --summary-only` before finishing.
7. **GATE 7 — Advisor Circuit Breaker (`/agentspace-advisor`)**: If 2 consecutive fix cycles fail, `CONFIDENCE < 0.70` after inspection, or $\ge 4$ coupled modules conflict, STOP mutating and escalate to `/agentspace-advisor` (`gemini-4-neon` `HIGH` default; `gemini-4-carbon` `HIGH` if `>= 4` coupled modules or post-Neon dead-end) with `[CARBON_ESCALATION]`.
