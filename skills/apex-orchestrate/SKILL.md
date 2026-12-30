---
name: apex-orchestrate
description: >-
  In-app multi-agent orchestrator (`/apex-orchestrate`). Runs a 5-phase
  Plan -> Parallel Wave Dispatch -> Scope-Firewalled Merge-Back ->
  Deterministic Gate -> Risk-Gated Heterogeneous Verifier loop using native
  subagents and `orch_ctl.py`.
---

# `/apex-orchestrate` — Multi-Agent Worktree Pipeline

Use `/apex-orchestrate` **only for T3 tasks (`F >= 4` touched files AND `M >= 2` strictly disjoint modules)** needing Git worktree isolation, `orch_ctl.py` scope firewalls, and code-enforced iteration caps.

**Host & Tool Selection (Hybrid Default):**
- **Hybrid `Gemini Helium (High)` Coordinator + `Gemini Neon (High)` Phase 1/4 (Recommended T3 default):** Cuts multi-turn Coordinator input cost ~30–38% vs. running the full loop on Neon while preserving Neon High planning (`/agentspace-advisor`) and pinned Neon High verification (Phase 4). Bump Coordinator to **`Gemini Helium (XHigh)`** for `>= 3` coupled waves.
- **`Gemini Neon (High)` Coordinator:** Use only for exploratory/evolving-spec runs where interfaces cannot freeze in Phase 1, or short runs (`<= 50` turns). Avoid `Neon Low`/`Medium` as Coordinator (pays 2× Neon input tax for weaker reasoning).
- **Coordinator Mismatch Rule (Thin-Shell Sub-Coordinator Offload):** If the chat started on `Neon (Medium/High)` and Turn-1 triage confirms a well-specified T3 run (`R == 0` or frozen spec, expected `> 15` turns), write `spec.md` + `tasks/*.brief.json` in 1–2 turns, then delegate Phases 2–3 to one `TypeName: "self"` sub-coordinator (`Model: "Gemini Helium (High)"`, or `"Gemini Helium (XHigh)"` for `>= 3` coupled waves). The parent Neon chat sleeps at zero tokens until Phase 4 verification.
- **`Orchestrator (Neon)` (standalone):** Use for `1–3` file or tightly coupled sequential tasks. Do **not** stack `/apex-orchestrate` inside `Orchestrator (Neon)` read-only plan mode.
- **Native `/swarm`:** Use for simple `R == 0` parallel splits (assign **Gemini Helium (High)** workers + **Gemini Neon (High)** verifier with `OWNS / MUST_NOT_TOUCH / DONE`).
- **Multi-Phase Rule (`> 20` files):** For tasks touching `> 20` files, run Phase 0 (`/apex-architect`) first to split work into a multi-phase plan capped at **max 2 waves per phase** (**Wave A:** contracts/core/security; **Wave B:** consumers/CLI/UI/docs), and start a **fresh chat per phase** instead of stacking `4+` waves in one long conversation.
- **Cross-platform CLI note:** Run `orch_ctl.py` with `python` on Windows or `python3` on macOS/Linux (both accept `"$HOME/.gemini/config/skills/apex-orchestrate/scripts/orch_ctl.py"` with forward slashes).

---

## Phase 1 — Init, Schema Lock & Brief Decomposition

1. Initialize run state (sets code-enforced limits `worker_retries<=1`, `repair_rounds<=2`, `verifier_cycles<=1`; pass `--risk-tier 0` only for low-risk `R == 0` tasks, otherwise defaults fail-closed to `1`):
   ```bash
   python "$HOME/.gemini/config/skills/apex-orchestrate/scripts/orch_ctl.py" init --run-id <slug> --risk-tier <0|1> --spec-text "<goal>"
   ```
2. **Turn-0 Subagent Lock:** Read `references/subagent-contracts.md` (next to this file) and call `define_subagent` for `apex-implementer` and `apex-verifier` **before** bulk repo reads so tool-header updates never invalidate cached context.
3. **Interfaces & Machine Briefs:** For `R == 1` or coupled modules, consult `/agentspace-advisor` (`gemini-4-neon` `HIGH`; `gemini-4-carbon` `HIGH` only for `>256k`) upfront. When invoked via CLI (`agentspace_cli.py --advise`), keep RPC `--timeout 600` (header buffering routinely takes `80s–300s+`, no timeout retries, pre-saved `session=<id>` logged to stderr immediately) while setting `NotificationTimeoutSeconds=225` (Warm Neon `>= 50k` tok to keep the 5-min implicit KV cache warm) or `300` (Helium / Thin Neon `< 50k` tok stall check). On timeout/cancel, recover via `agentspace_get_session(session_id="<id>")` before retrying with `--new-session`. Lock shared interfaces/invariants in `.apex-orch/<slug>/spec.md`, and write `.apex-orch/<slug>/tasks/<task_id>.brief.json` per worker:
   ```json
   {"task_id": "t1", "model_tier": "helium_high", "owns": ["src/a.py"], "must_not_touch": ["src/b.py", "tests/conftest.py"], "invariants": ["preserve API signature"], "done_cmd": "pytest -q --tb=short tests/test_a.py", "allow_test_weakening": false, "max_retries": 1}
   ```
4. **Workspace Topology & Pre-Flight Runner Check:**
   - Single worker or sequential chain: `Workspace: "inherit"` (zero merge overhead; works on dirty trees / non-Git dirs).
   - `2–4` independent tasks with strictly disjoint `owns`/`must_not_touch`: `Workspace: "share"` (cap at **4 workers** per wave, **max 2 waves** per phase).
   - Before spawning parallel `share` workers, verify every brief's `done_cmd` executable / `.venv` test runner exists:
     ```bash
     python "$HOME/.gemini/config/skills/apex-orchestrate/scripts/orch_ctl.py" preflight --run-id <slug>
     ```

---

## Phase 2 — Parallel Wave Dispatch & Watchdog

1. **Auto-Routed `apex-implementer` Dispatch** (never use `flash_lite` or `LOW` effort):
   - **Default (`helium_high`):** `Model: "Gemini Helium (High)"` with `[EFFORT: HIGH]` for standard feature/API/UI/test briefs.
   - **Downgrade (`helium_medium`):** `Model: "Gemini Helium (Medium)"` ONLY when `risk_tier == 0` AND mechanical `< 50` LOC work (docs, boilerplate, renames) with a deterministic `done_cmd`.
   - **Auto-Escalate (`helium_xhigh`):** `Model: "Gemini Helium (XHigh)"` with `[EFFORT: HIGH]` when a brief touches auth/security, schema/migrations, concurrency/async state, or `> 3` invariants (preserves shared prefix cache with sibling `Helium High` workers).
   - **Static-Prefix-First (`>= 4,096` tok):** Pass byte-identical frozen `.apex-orch/<slug>/spec.md` + shared interfaces FIRST and task-specific `brief.json` LAST so sibling workers share implicit prefix caches.
   - **Thin Coordinator & Context Diet (`< 25k` Coordinator budget):** Each worker finalizes via one guarded `orch_ctl.py worker-finish` call (runs `done_cmd <= 180s`, commits `owns` on `apex/<slug>/<task_id>` when `share`, writes full details to `.apex-orch/<slug>/tasks/<task_id>.result.json`) and returns a `<= 8`-line (`<= 200`-token) summary only (never raw diffs or tracebacks) to preserve high prefix-cache hit rates.
   - **Phase-Batching:** Complete all Phase 2 workers before switching back to Coordinator/Verifier.
2. **Keepalive & Stall Watchdog:**
   - **Helium Coordinators & Thin Neon Coordinators (`< 50k` tok):** Disable keepalive timers; arm a single stall watchdog `schedule(DurationSeconds=300, TimerCondition="any", Prompt="[WATCHDOG] Check stalled workers")` and end turn (reactive wakeup handles completion).
   - **Warm Neon Coordinator (`>= 50k` tok):** Arm `schedule(DurationSeconds=225, TimerCondition="any", Prompt="[KEEPALIVE 1/2] Re-arm 225s ONLY; zero status tools")` → on 1/2 wakeup immediately re-arm `[KEEPALIVE 2/2]` with `< 15` tokens → on 2/2 wakeup call `manage_subagents(Action="list")` once, then park reactively (stop timers). For background `run_command` calls (e.g., `agentspace_cli.py --advise --timeout 600`), prefer `NotificationTimeoutSeconds=225` instead of a redundant `schedule` timer so the coordinator wakes before the 5-min (`300s`) KV-cache TTL without cancelling the RPC.
3. **Lifecycle Rule:** Never `kill` a `Workspace: "share"` subagent until Phase 2.5 `integrate` succeeds (killing destroys its worktree).

---

## Phase 2.5 & Phase 3 — Guarded Integration, Scope Firewall & Full-Suite Gate

1. **Pre-Merge Worker Failure (`status != "PASS"`):** Record the retry first—if exit code is `2` (`cap_exceeded`), stop retrying that worker:
   ```bash
   python "$HOME/.gemini/config/skills/apex-orchestrate/scripts/orch_ctl.py" record --run-id <slug> --kind worker_retry --task-id <id>
   ```
   If `status == "ok"`, **escalate** rather than repeating the failed tier: wake that worker via `send_message` only for trivial typo/scope fixes; for logic/test failures on `Helium Medium/High`, dispatch a fresh retry on **`Model: "Gemini Helium (XHigh)"`** (re-using the same `owns` and static prefix).
2. **Single-Call Guarded Pipeline (Phase 2.5 -> 3 -> 4 `risk_eval`):** Once all task briefs have `PASS` results, run integration + full cross-module test/lint/typecheck gate + deterministic risk evaluation in one process (never dump raw `git diff` into Coordinator stdout):
   ```bash
   python "$HOME/.gemini/config/skills/apex-orchestrate/scripts/orch_ctl.py" execute --run-id <slug> -- <command...>
   ```
   - On `phase == "2.5"` (`conflict` or `scope_violation`): reject that worker commit and re-run that task sequentially with `Workspace: "inherit"`, then re-run `execute`.
3. **Post-Merge Repair (Code-Capped at 2 Rounds):** On `phase == "3"` (`gate_failed`), do **not** message stale `share` workers. Record the round:
   ```bash
   python "$HOME/.gemini/config/skills/apex-orchestrate/scripts/orch_ctl.py" record --run-id <slug> --kind repair_round
   ```
   - If exit code `2` (`cap_exceeded`): **HARD STOP** and escalate to `/agentspace-advisor` (`gemini-4-neon` `HIGH`; `gemini-4-carbon` `HIGH` if `>256k` or Neon fails) or offer `orch_ctl.py cleanup --run-id <slug> --rollback`.
   - Otherwise invoke one sequential `apex-implementer` (`Workspace: "inherit"`, escalated to **`Model: "Gemini Neon (Medium)"`** for `< 40k` fresh-context thinking efficiency or **`Model: "Gemini Helium (XHigh)"`**, `[EFFORT: HIGH]`) reading `.apex-orch/<slug>/gate.log`, then re-run `orch_ctl.py execute --run-id <slug> -- <command...>` (already-integrated `share` SHAs are skipped idempotently).

---

## Phase 4 — Risk-Gated Pinned `Neon High` Verifier & Cleanup

1. **Risk-Gated Fresh-Context Verifier (`execute` `verifier_required` flag):**
   - **End-of-Run Cadence:** Run `orch_ctl.py execute` (deterministic gate) per wave, but defer Phase 4 verification to **final integration** unless Wave N mutates shared contracts consumed by Wave N+1.
   - **Mandatory (`verifier_required == true`):** Triggered automatically by `orch_ctl.py execute` when `risk_tier != 0`, `repair_rounds > 0`, total diff churn `> 300` LOC, binary/auth/security/schema/migration/CI paths are touched, or test assertions/skip markers regress.
   - **Skippable (`verifier_required == false`):** Proceed directly to Step 3 (`kill_all` + `cleanup`), saving a full Frontier audit turn.
   - **Context Firewall & Slim Diffs:** `orch_ctl.py execute` automatically excludes generated/lock/graph blobs (`graphify-out/`, `*/dist/`, `*.generated.ts`, `package-lock.json`, `uv.lock`) from `combined.diff` while keeping them in `diff_stat`. Pass **only** `.apex-orch/<slug>/{spec.md,combined.diff,gate.log}` + `tasks/*.brief.json` (zero worker chat or coordinator rationale). On Cycle-2 re-verification, pass `.apex-orch/<slug>/patch.diff` instead of `combined.diff`.
   - **Pinned Model Heterogeneity (Uncoupled from Coordinator):**
     - Always invoke `apex-verifier` with **`Model: "Gemini Neon (High)"`** (do **not** rely on `Model: "inherit"`, so Helium or Neon-Medium Coordinators still get full `Neon High` verification and never self-verify).
     - Fallback only if `Gemini Neon (High)` is unavailable in `invoke_subagent`: escalate to `/agentspace-advisor` (`gemini-4-neon` `HIGH`, fresh `session_tag`).
   - Verifier returns strict verdict JSON matching `references/subagent-contracts.md` (`NEEDS_CHANGES` strictly on `severity: "high"` blockers; `medium` hygiene nits go to `advisories[]`) and Coordinator persists it to `.apex-orch/<slug>/verdict.json`.
2. **Capped Verifier Repair (`<= 1` cycle):** If `verdict == "NEEDS_CHANGES"`, run `orch_ctl.py record --run-id <slug> --kind verifier_cycle` (snapshots the pre-repair tree for delta diffs; if exit `2`, STOP and escalate). Otherwise route `severity: "high"` blockers through one `Workspace: "inherit"` implementer escalated to **`Model: "Gemini Neon (Medium)"`** (or **`Model: "Gemini Helium (XHigh)"`**), re-run Phase 3 gate with `--patch-diff` (`orch_ctl.py execute --run-id <slug> --patch-diff -- <command...>`), and re-verify against `.apex-orch/<slug>/patch.diff`.
3. **Cleanup:** Call `manage_subagents(Action="kill_all")` and run:
   ```bash
   python "$HOME/.gemini/config/skills/apex-orchestrate/scripts/orch_ctl.py" cleanup --run-id <slug>
   ```
