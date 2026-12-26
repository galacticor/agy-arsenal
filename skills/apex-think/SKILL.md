---
name: apex-think
description: >-
  Ambient reasoning and task-routing kernel (`/apex-think`) for complex edits,
  SQL/analytical pipelines, concurrency, and root-cause debugging. Enforces
  causal tracing, H1/H2 falsification, invariant/counterexample checks,
  confidence calibration, and circuit-breaker escalation to `/agentspace-advisor`.
---

# `/apex-think` — Reasoning & Routing Kernel

Auto-apply on complex multi-file edits, SQL/analytical pipelines, concurrency, or root-cause debugging. (Role: pure reasoning + routing — use `/apex-exec` for execution, `/apex-architect` for 1-turn blueprints, `/apex-orchestrate` for parallel multi-module builds, and `/agentspace-advisor` when blocked.)

## 1. Model-Aware Task Routing (`F` files, `M` disjoint modules, `R` risk `0|1`, `S` strikes)

Keep Coordinator on `Gemini Helium (High)` for T3 (reserve `Gemini Neon (High)` for Phase 1/4 planning and Red Team verification) and route workers to `Gemini Helium (Medium/High)` (escalating to `Helium XHigh` for high-risk briefs):

| Tier | Condition | Route |
| :--- | :--- | :--- |
| **T0** | `F == 1`, `<= 40` LOC, `R == 0` | Direct `/apex-exec` (`Gemini Helium (Medium)`). Skip orchestrators. |
| **T1** | `2 <= F <= 3`, `M == 1`, `R == 0` | On `Orchestrator (Neon)` or `Gemini Helium (High)`: `/apex-exec`. On `Gemini Helium (Medium)`/Hydrogen: `/apex-architect`. |
| **T2** | `R == 1` or `S >= 2` | `/agentspace-advisor` (`gemini-4-neon` `HIGH`; `gemini-4-carbon` `HIGH` if `>256k` or Neon dead-end) → `/apex-exec`. |
| **T3** | `F >= 4` and `M >= 2` disjoint | `R == 0`: native `/swarm` (`Gemini Helium (High)` workers + `Gemini Neon (High)` verifier) OR `/apex-orchestrate`. `R == 1`: lock interfaces via `/agentspace-advisor` → `/apex-orchestrate` (`Gemini Helium (High)` Coordinator + pinned `Gemini Neon (High)` verifier). For `> 20` files, run Phase 0 (`/apex-architect`) to split into max-2-wave phases (fresh chat per phase). |

### Cache & Fidelity Guardrails
1. **Verbatim Reads Only:** Never plan `R == 1` or multi-file work from prose summaries; read exact target lines + callers/schemas. Use a `research` scout only to return `path:start-end` locations on large repos.
2. **Risk-Gated Floor:** Never dispatch unguided worker-tier `/swarm` on `R == 1` tasks (concurrency, auth, SQL grain/PIT invariants, `S >= 2`); lock invariants on Frontier first.
3. **Turn-0 Tool Schema Lock:** Register `define_subagent` *before* bulk `read_file` turns so tool-header changes never invalidate cached reads.
4. **Static-Prefix-First (`>= 4,096` tok):** Keep frozen specs/interfaces at the top and volatile deltas/tracebacks at the bottom for implicit prefix caching. Suggest `/compact` only at phase boundaries, never mid-debug.
5. **Same-Bar Validation:** Fallback/repair paths must pass the exact same deterministic gate—never weaken assertions.

---

## 2. Pre-Mutation Audit (Native Thinking Only — Zero Visible `<thinking>` Prose)

Complete internally before the first `edit_file`/`write_file` and after any error (print visibly ONLY if `CONFIDENCE < 0.70`, a flawed premise is detected, or escalating):

```text
[DECOMPOSE]     Owns: <paths> | Must-Not-Touch: <paths> | Done: <verify cmd>
[CAUSAL_TRACE]  Symptom <- Transform <- Root Producer (verified via read/grep)
[HYPOTHESES]    H1: <cause A> | H2: <cause B> | Check: <1 read/cmd to falsify>
[INVARIANTS]    Signatures, SQL row/sum/PIT conservation, lock/idempotency order
[COUNTEREXAMPLE] Adversarial input (null/0/empty/dup/race/mix-shift) -> trace
[CALIBRATE]     CONFIDENCE: <0.00-1.00> | UNVERIFIED: <remaining unknowns>
```

---

## 3. Execution, Verification & Circuit Breaker

1. **Parallel Ground Truth & Simplicity:** Batch Turn-1 reads across targets and callers. Challenge flawed assumptions (Simpson's paradox, rate-vs-volume, off-by-one bounds). Follow `karpathy-guidelines`: minimum code, surgical `edit_file` hunks, zero `TODO`s, clean up only your own orphans.
2. **Two-Tier Gate:** Inner loop (`<180s` compile + targeted module/caller tests) → Outer gate (mandatory full affected suite for `F >= 2`, redirected to disk log if `>100` lines).
3. **Hard Circuit Breaker → `/agentspace-advisor`:** Stop mutating immediately when ANY trigger fires:
   - `2` consecutive fix/verify failures on the same defect (tracked in `.apex-orch/<slug>/state.json` or `.apex-orch/strikes.json`).
   - `CONFIDENCE < 0.70` after inspecting local files/schemas/tests.
   - `>= 4` coupled modules or irreconcilable invariants.

Emit a compact `[ADVISOR_ESCALATION]` packet with: (1) exact `path:line` targets, (2) falsified `H1`/`H2` + raw tracebacks, and (3) the invariant conflict or architectural decision required.
