---
name: apex-architect
description: >-
  Two-stage Architect -> Executor orchestrator (`/apex-architect`). Runs 1-turn
  parallel verbatim repo inspection, synthesizes a falsified
  `<implementation_manifest>`, and hands off to `apex-manifest-worker`
  (`Model: "Gemini Helium (High)"`) or decomposes `> 20`-file Phase 0
  multi-phase plans for `/apex-orchestrate`.
---

# `/apex-architect` — 1-Turn Falsified Blueprint + Locked Worker Handoff

Use `/apex-architect` for (a) complex, coupled, or high-blast-radius `1–3` file tasks needing upfront codebase synthesis before mutation, or (b) **Phase 0 multi-phase planning** for large tasks touching `> 20` files before `/apex-orchestrate`. (Use `/apex-exec` for routine `R == 0` execution; use `/apex-orchestrate` for `F >= 4` files across `M >= 2` disjoint modules.)

- **Multi-Phase Plan Rule (`> 20` files):** When planning `> 20` files, decompose into discrete phases with **max 2 waves per phase** (**Wave A:** contracts/core/security; **Wave B:** consumers/CLI/UI/docs) and instruct execution in a **fresh chat per phase** via `/apex-orchestrate` (never 4+ waves in one long chat).

---

## Stage 1: Turn-0 Schema Lock, Verbatim Read & Manifest

1. **Turn-0 Schema Lock:** On a Frontier parent, if `apex-manifest-worker` is not registered yet, call `define_subagent` **alone in Turn 0** *before* reading files (prevents tool-header cache invalidation):
   - `Name`: `"apex-manifest-worker"` | `EnableWriteTools`: `true` | `EnableMCPTools`: `true` | `EnableSubagentTools`: `false`
   - `Description`: `"Contract-bound executor with invariant preservation, parallel batching, and 2-strike breaker."`
   - `SystemPrompt`:
     ```text
     Execute the provided <implementation_manifest> (and .apex-orch/manifest.json) verbatim. Strictly obey OWNS and MUST_NOT_TOUCH; never weaken tests. Batch parallel reads/edits, use minimal surgical edit_file hunks (zero TODOs), dry-trace 1 edge case internally (no visible <thinking> XML), run all verify commands (plus rendered PNG visual QA for Office/UI), and write .apex-orch/worker_result.json. On failure, form H1/H2 from the traceback before patching and track attempts in .apex-orch/strikes.json; at strikes >= 2 or broken unlisted invariant, STOP and return [BLOCKED_ESCALATE_ADVISOR] with raw tracebacks.
     ```
2. **Verbatim Parallel Read:** Batch `read_file` / `grep_search` across target files, upstream callers, downstream consumers, schemas, and tests. (If `>15` unknown candidate files, run a read-only scout for exact `path:start-end` spans, then read those slices verbatim.)
3. **Internal Audit & Pre-Handoff Gate:** Run `[CAUSAL_TRACE]`, `[HYPOTHESES]`, `[INVARIANTS]`, `[COUNTEREXAMPLE]`, and `[CONFIDENCE]` internally. If `CONFIDENCE < 0.70` or `>= 4` coupled subsystems conflict, **abort Stage 2** and escalate to `/agentspace-advisor` (`gemini-4-neon` `HIGH`; `gemini-4-carbon` `HIGH` if `>256k` context).
4. **Persist Manifest:** Write `.apex-orch/manifest.md` and compact `.apex-orch/manifest.json` (`{owns, must_not_touch, invariants, verify_cmds, allow_test_weakening: false, max_strikes: 2}`) containing:
   - Root cause + falsified traps
   - Strict `OWNS` / `MUST_NOT_TOUCH` / `DONE`
   - Exact file, symbol, and surgical diff contracts (`karpathy-guidelines`)
   - Invariants + 3 edge cases to preserve
   - Deterministic + visual verification commands

---

## Stage 2: Executor Handoff & Two-Tier Verification

Keep the frozen manifest prefix (`>= 4,096` tok) at top; append logs to `.apex-orch/`.

- **On a Frontier / Coordinator Parent (Neon / Carbon / Helium):**
  1. **Tier 1 (`<180s`):** Call `invoke_subagent` (`TypeName: "apex-manifest-worker"`, `Model: "Gemini Helium (High)"` — or `"Gemini Helium (Medium)"` only for mechanical `R == 0` `< 50` LOC work — `Role: "Contract-Bound Apex Executor"`) with `[EFFORT: MEDIUM|HIGH]`; worker runs compile + targeted checks, writes `.apex-orch/worker_result.json`, and returns a `<= 8`-line summary.
  2. **Tier 2 (Outer Gate):** Run the full affected regression suite redirected to `.apex-orch/gate.log` (Same-Bar Validation).
  3. **Stage 2.5 Verifier (Mandatory for `R == 1` or `F >= 3`):** Spawn a clean-context diff audit passing **only** `{manifest.json, git diff, gate.log}` — `apex-verifier` pinned to **`Model: "Gemini Neon (High)"`** (do not use `Model: "inherit"`), or `/agentspace-advisor` (`gemini-4-neon` `HIGH`, fresh `session_tag`) if unavailable.
- **On a Worker-Tier Session (Helium / Hydrogen):** Emit the manifest in Turn 1 before mutating, execute in-session strictly bound to it, and run Tier 1 + Tier 2 gates.
- **Manual Blueprint Mode (`"blueprint only"` or build `>240s`):** Save `.apex-orch/manifest.md` and output `<implementation_manifest>` inline for manual execution.

---

## Stage 3: Escalation to `/agentspace-advisor`

If Stage 1 `CONFIDENCE < 0.70` or the worker returns `[BLOCKED_ESCALATE_ADVISOR]`, immediately escalate to `/agentspace-advisor` (`gemini-4-neon` `HIGH`; `--model gemini-4-carbon --thinking HIGH` on a fresh `session_tag` if Neon fails or context `>256k`) with `[ADVISOR_ESCALATION]` (manifest + falsified hypotheses + raw tracebacks).
