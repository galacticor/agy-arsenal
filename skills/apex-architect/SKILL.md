---
name: apex-architect
description: >-
  Two-stage Architect -> Executor orchestrator (`/apex-architect`). Runs 1-turn parallel repo inspection, synthesizes a falsified `<implementation_manifest>` (causal trace, invariants, line-level contracts, adversarial checks), and hands off to a locked `apex-manifest-worker` (`Model: "flash"`) or escalates to `/agentspace-advisor` (Neon `HIGH` default; Carbon `HIGH` for `256k–1M` deep audits).
---

# `/apex-architect` — 1-Turn Falsified Blueprint + Locked Worker Handoff

Use `/apex-architect` for complex, multi-file, or high-blast-radius tasks requiring upfront codebase synthesis before mutation. (Role boundary: two-stage Planner $\rightarrow$ Executor orchestration — use `/apex-exec` for routine direct execution; escalate to `/agentspace-advisor` (Neon `HIGH` default; Carbon `HIGH` for `256k–1M` deep audits) when architecture is under-determined.)

---

## Stage 1: Schema-Locked Verbatim Inspection & Falsified Manifest

1. **Pre-Read Worker Registration + Verbatim Parallel Read**:
   - **Schema Lock First**: If delegating autonomously on a Frontier model and `apex-manifest-worker` is not yet registered, call `define_subagent` **alone in Turn 0** *before* reading repo files (batching `define_subagent` with `read_file` mutates Turn 2's tool header and invalidates all Turn 1 file-read caches):
     ```text
     Name: "apex-manifest-worker" | EnableWriteTools: true | EnableMCPTools: true | EnableSubagentTools: false
     Description: "Contract-bound workhorse executor with invariant preservation, parallel batching, and 2-strike Advisor circuit breaker."
     SystemPrompt: "Execute the provided <implementation_manifest> (and .apex-orch/manifest.json if present) verbatim. Respect OWNS and MUST_NOT_TOUCH strictly; never weaken or delete existing test assertions. Batch reads/edits in parallel, use surgical edit_file hunks (zero TODOs), preserve every listed invariant, rely on native internal reasoning (do NOT emit visible <thinking> XML blocks) to dry-trace 1 adversarial counterexample before mutating, run all verification commands (including visual inspection of rendered PNG/PDF frames for UI/Office deliverables), and write .apex-orch/worker_result.json. On test failure, formulate 2 hypotheses from the backward causal trace before patching. Track fix attempts in .apex-orch/strikes.json; if strikes >= 2 or an unlisted invariant breaks, STOP and return [BLOCKED_ESCALATE_ADVISOR] (or [BLOCKED_ESCALATE_CARBON]) with exact tracebacks."
     ```
   - **Verbatim Ground Truth (Zero Lossy Summaries)**: Batch `read_file` and `grep_search` across exact target files, upstream callers, downstream consumers, SQL schemas, and tests. *(Only if candidate scope exceeds `>15` unknown files, run a fast locator grep/scout to return exact `path:start-end` coordinates, then read those verbatim slices directly in Architect.)*
2. **Architect Internal Audit (Native Thinking — Zero Visible `<thinking>` Prose)**:
   - Perform `[CAUSAL_TRACE]` (`Symptom <- Transform <- Root`), `[HYPOTHESES]`, `[INVARIANTS]` (signatures, SQL row/sum conservation, PIT cutoffs, concurrency safety), `[COUNTEREXAMPLE]`, and `[CONFIDENCE: 0.00-1.00]` internally; emit only the compact `<implementation_manifest>` (persisted to `.apex-orch/manifest.md`) so visible output tokens and multi-turn history stay lean.
   - **Pre-Handoff Gate**: If `CONFIDENCE < 0.70` or $\ge 4$ coupled subsystems exhibit conflicting invariants, **ABORT Stage 2** and escalate to `/agentspace-advisor` (`gemini-4-neon` `HIGH`, or `gemini-4-carbon` `HIGH` if `>= 4` coupled subsystems exceed `256k` context).
3. **Synthesize `<implementation_manifest>` + `.apex-orch/manifest.json`:**
   - **Root Cause & Red-Team Findings:** Exact causal mechanism + prompt/math/domain traps falsified.
   - **Strict Scope Boundaries (`OWNS` / `MUST_NOT_TOUCH` / `DONE`):** Explicit owned file paths, explicit forbidden paths (`must_not_touch`), and `"allow_test_weakening": false`.
   - **Exact File, Symbol & Line Contracts:** Target paths, function signatures, and unambiguous surgical diff specs (`karpathy-guidelines`: minimal design, zero speculative abstractions).
   - **Invariants & Adversarial Guardrails:** Explicit pre/post conditions and 3 concrete edge cases to preserve.
   - **Deterministic & Visual Verification Suite:** Exact commands (`pytest -q --tb=short`, `python3 -m py_compile`). For `.pptx`/`.docx`/`.pdf`/UI changes, include rendered PNG/PDF visual inspection (low-res scan first, high-res zoom on defects—never text-only summary hooks alone).

---

## Stage 2: Cache-Safe Executor Handoff & Two-Tier Verification

- **Persist Manifest First & Static-Prefix Ordering:** Write both `.apex-orch/manifest.md` and compact `.apex-orch/manifest.json` (`{owns, must_not_touch, invariants, verify_cmds, max_strikes: 2}`) so zero contract detail is lost across retries. Keep stable prefix (`>= 4,096` tok) frozen at top; append execution logs to `.apex-orch/` rather than rewriting headers.
- **Default (Autonomous Subagent Handoff — on a Frontier Model, including Gemini 4 Neon):**
  1. **Tier 1 Wave (`<180s` Target to Preserve Warm Architect Cache):** Call `invoke_subagent` (`TypeName: "apex-manifest-worker"`, `Model: "flash"`, `Role: "Contract-Bound Apex Executor"`) with `[EFFORT: LOW]` for purely mechanical diffs, `[EFFORT: MEDIUM]` for deterministic `R == 0` manifests, or `[EFFORT: HIGH]` for `R == 1` / coupled manifests, instructing the worker to run compile + targeted unit/caller checks (`<180s`) and emit `.apex-orch/worker_result.json`.
  2. **Tier 2 Mandatory Full-Suite Outer Gate:** Immediately upon worker pass, run the **full cross-module regression/invariant suite** redirected to `.apex-orch/gate.log` (Same-Bar Validation).
  3. **Stage 2.5 Fresh-Context Heterogeneous Verifier (Mandatory for `R == 1` or `F >= 3`):** Spawn a clean-context diff audit passing **ONLY** `{manifest.json, git diff, gate.log}` (never worker chat history)—using `apex-verifier` (`Model: "inherit"`, Neon `HIGH`) on a Neon parent, or `/agentspace-advisor` (`gemini-4-neon`, `HIGH`, fresh `session_tag`) when executing locally on Hydrogen.
- **Local Worker-Tier Self-Split (if invoked on Hydrogen or Flash 3.7/3.8)**:
  Emit the complete `<implementation_manifest>` in Turn 1 *before* any write tool call, execute edits in-session strictly bound to your manifest, and run both Tier 1 and Tier 2 verification gates.
- **Manual UI Handoff (if user requests `"blueprint only"` or when Tier 1 build unavoidably exceeds `240s`)**:
  Save `.apex-orch/manifest.md` and output `<implementation_manifest>` inline so the user can switch the model dropdown to **Flash / Neon / Hydrogen** and reply `"Execute .apex-orch/manifest.md"`.

---

## Stage 3: Escalation Trigger to `/agentspace-advisor` (`Neon HIGH` -> `Carbon HIGH`)

Immediately escalate to `/agentspace-advisor` (`gemini-4-neon` `HIGH` default; pass `--model gemini-4-carbon --thinking HIGH` on a fresh `session_tag` if Neon fails or context `> 256k`) with `[CARBON_ESCALATION]` (manifest + falsified hypotheses + raw tracebacks) if Stage 1 `CONFIDENCE < 0.70` or `apex-manifest-worker` returns `[BLOCKED_ESCALATE_ADVISOR]` / `[BLOCKED_ESCALATE_CARBON]`.
