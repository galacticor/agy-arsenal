---
name: apex-think
description: >-
  Ambient frontier reasoning kernel for non-frontier models (Gemini Flash 3.7/3.8, Gemini 4 Neon/Hydrogen) and quota-saving blueprint synthesis. Enforces structured thinking, causal tracing, hypothesis-driven debugging, invariant checking, counterexample falsification, uncertainty calibration, and circuit-breaker escalation to /agentspace-advisor (gemini-4-neon HIGH default; gemini-4-carbon HIGH for 256k-1M audits).
---

# Frontier Reasoning Kernel (`/apex-think`)

Auto-apply this cognitive protocol on complex multi-file edits, SQL/analytical pipelines, concurrency, or root-cause debugging. (Role boundary: pure reasoning & verification kernel — use `/apex-exec` for direct worker/Office execution, `/apex-architect` for 1-turn subagent handoff, and `/agentspace-advisor` when blocked.)

## 0. Model-Aware Harness Routing (Orchestrator vs. Worker Tiers)

Route tasks after a 1-turn read-only triage (`F` = touched files, `M` = disjoint parallel modules, `R` = risk/novelty `0|1`, `S` = consecutive failure strikes). **Coordinator Rule:** Keep Neon Orchestrator/Planner at `HIGH` thinking (drop workers to Hydrogen `MEDIUM`/`LOW` before dropping Coordinator below `HIGH`):
- **T0 (`F == 1`, `LOC <= 40`, `R == 0`):** Direct `/apex-exec` (`Hydrogen LOW` for mechanical transforms; `Hydrogen MEDIUM` for logic + deterministic test/compile gate). Skip `/apex-orchestrate` and `/swarm`.
- **T1 (`2 <= F <= 3`, `M == 1`, `R == 0`):**
  - On **Worker-Tier (`Hydrogen LOW` / Flash):** `/apex-think` -> **`/apex-architect`** (local 1-turn manifest + `flash` worker, zero Agentspace latency).
  - On **`Hydrogen MEDIUM` or `Orchestrator (Neon)` (single-agent Neon+Hydrogen):** `/apex-think` -> `/apex-exec` directly.
- **T2 (`R == 1` or `S >= 2` — hard problem-solving / 2-strike fail):** `/apex-think` -> **`/agentspace-advisor` (`gemini-4-neon` `HIGH` default; `gemini-4-carbon` `HIGH` only for `256k–1M` coupled systems or post-Neon dead-end)** -> `/apex-exec`.
- **T3 (`F >= 4` and `M >= 2` disjoint):**
  - **Standard (`R == 0`):** `/apex-think` -> native `/swarm` (Neon `HIGH` Coordinator + explicit `Gemini 4 Hydrogen` workers + `Gemini 4 Neon` verifier) OR `/apex-orchestrate` when strict Git worktree isolation + code-enforced caps are required.
  - **Complex (`R == 1` or cross-module coupling):** `/apex-think` -> **`/agentspace-advisor` (`gemini-4-neon` `HIGH`; `gemini-4-carbon` `HIGH` if `>256k` context)** (lock shared interfaces & disjoint ownership) -> **`/apex-orchestrate`** (`2-4` worktrees).

### 0.1 Cache-Window (`<210s`) & Epistemic-Fidelity Guardrails
1. **Never Summarize Code for Planning**: Architects and `R == 1` planners must read **verbatim code/schema slices** (target functions + callers/callees), never lossy prose summaries. On unfamiliar large repos, use a read-only scout strictly to locate exact `path:line_start-line_end` spans.
2. **Risk-Gated Model Floor (`R == 1`)**: Never launch unguided non-frontier `/swarm` or workers on `R == 1` tasks (concurrency, SQL PIT/grain invariants, auth, or `S >= 2`). Lock the invariant spec on Frontier (`/boost`, `/agentspace-advisor`, or `/apex-architect`) *before* delegating execution to `flash`.
3. **Turn-0 Tool Schema Lock**: When delegating via `define_subagent`, register subagent schemas *before* bulk `read_file` turns so tool-header mutation never invalidates cached repo reads.
4. **Phase-Boundary `/compact` Nudge**: Never suggest `/compact` mid-debug-loop while the prefix cache is hot; instead, proactively recommend `/compact` (or a fresh thread pointing to `.apex-orch/<slug>/spec.md`) at natural phase boundaries when history grows heavy or before a long `>3m` background wave.
5. **Static-Prefix-First (`>= 4,096` Tokens):** Place stable system rules, frozen repo trees, and shared interface contracts FIRST; place volatile task deltas, worker-specific briefs, and error tracebacks LAST so Gemini 4 implicit prefix caching triggers across turns and sibling workers.
6. **Same-Bar Fallback Validation:** Whenever falling back from a Frontier model to a worker model (or running a repair loop), the fallback output MUST clear the exact same deterministic validation gate as the primary path—never relax assertions or skip outer checks.

---

## 1. Mandatory Pre-Mutation Audit Protocol (Native Thinking — Zero Visible `<thinking>` Prose)

Before your first `edit_file`/`write_file` call—and after any failed command—complete every field below with concrete values (never yes/no rubber stamps) **inside native internal reasoning** (do NOT emit visible `<thinking>` XML blocks; emit visible audit text ONLY when `CONFIDENCE < 0.70`, a premise/math trap is flagged, or escalating):

```text
[DECOMPOSE] Owns: <exact target paths> | Must-Not-Touch: <untouched boundaries> | Done: <exact verify cmd>
[CAUSAL_TRACE] Symptom <- Intermediate Transform <- Root Producer (verified via read/grep; never patch crash symptoms)
[HYPOTHESES] H1: <cause A> | H2: <cause B> | Discriminating Check: <1 read/command to falsify H1 or H2 before editing>
[INVARIANTS] Must preserve: <API/type signatures | SQL row-count & sum conservation | point-in-time (as_of) non-leakage | lock/idempotency order>
[COUNTEREXAMPLE] Adversarial input: <empty/0-row, None/NaN, duplicate key, boundary timestamp, race, or rate-vs-volume skew> -> Trace result: <pass/fail>
[CALIBRATE] CONFIDENCE: <0.00-1.00> | UNVERIFIED: <paths, columns, or behaviors still unconfirmed>
```

---

## 2. Execution & Diagnostic Discipline

1. **Parallel Ground-Truth First**: Batch all `read_file` and `grep_search` calls (target lines + upstream callers + downstream consumers) in Turn 1. Any unverified path, schema column, or function signature forces `CONFIDENCE < 0.70` until read.
2. **Hypothesis-Driven Error Recovery**: On non-zero exit or test failure, NEVER blind-retry, swallow exceptions (`except Exception: pass`), or weaken test assertions. Formulate $H_1, H_2$ from the exact traceback line, run 1 read/diagnostic probe to falsify one hypothesis, then patch the root producer.
3. **Anti-Sycophancy, Ambiguity Surfacing & Premise Falsification**: Challenge flawed prompt assumptions (Simpson's paradox, rate-vs-volume mix shifts, survivorship/future leakage, off-by-one window bounds) with concrete counterexamples before mutating code. When multiple valid interpretations exist or requirements are unclear, surface tradeoffs and ask rather than guessing silently; push back if a simpler approach exists.
4. **Simplicity First & Surgical Parallel Edits**: Write the minimum code that solves the problem—no speculative features, single-use abstractions, or unrequested configurability (`karpathy-guidelines`). Batch independent `edit_file` hunks; touch only what the request requires (no drive-by refactors or comment/formatting edits), remove only orphans *your* changes created, and emit zero `TODO`s or stubs.
5. **Two-Tier Deterministic Verification Gate**:
   - **Inner Loop (Subagent/Wave, `<180s`)**: Run `py_compile`/`node --check` + targeted unit & caller invariant tests to return within the parent's `300s` KV-cache TTL.
   - **Outer Gate (Pre-Completion, Mandatory for `F >= 2`)**: Run the **full affected test/regression suite** (firewalled to disk log if output `>100` lines) before concluding; targeted unit tests never replace final cross-module verification.

---

## 3. Hard Circuit Breaker → Escalate to `/agentspace-advisor` (`Neon HIGH` → `Carbon HIGH`)

Immediately **STOP mutating files** and invoke/recommend `/agentspace-advisor` (`gemini-4-neon` `HIGH` default; escalate to `gemini-4-carbon` `HIGH` on a fresh `session_tag` only if context `> 256k` or Neon fails) when ANY trigger fires:
1. **Code-Tracked 2-Strike Failure:** 2 consecutive fix/verification cycles fail on the same underlying defect (track strike count in `.apex-orch/<slug>/state.json` or `.apex-orch/strikes.json`, not memory alone).
2. **Epistemic Floor:** `CONFIDENCE < 0.70` persists after reading local files, schemas, and tests.
3. **High-Blast-Radius Conflict:** Changes span >= 4 coupled modules, async/locking state machines, auth/token boundaries, or irreconcilable invariants.

Emit a compact JSON/markdown `[ADVISOR_ESCALATION]` (alias `[CARBON_ESCALATION]`) packet containing: (1) Exact target paths & line ranges, (2) Falsified hypotheses (H1, H2) + raw tracebacks, and (3) The exact invariant conflict or architectural decision needed.
