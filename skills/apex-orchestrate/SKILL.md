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

**Host & Tool Selection:**
- **Ordinary `Gemini 4 Neon (High)` + `/apex-orchestrate` (Recommended host):** Keeps Neon as active Coordinator so `orch_ctl.py` runs directly and Phase 4 `Model: "inherit"` stays on Neon. Do **not** stack `/apex-orchestrate` inside `Orchestrator (Neon)` read-only plan mode.
- **`Orchestrator (Neon)` (standalone):** Use for `1–3` file or tightly coupled sequential tasks.
- **Native `/swarm` (Neon `HIGH`):** Use for simple `R == 0` parallel splits (explicitly assign **Gemini 4 Hydrogen** workers + **Gemini 4 Neon** verifier with `OWNS / MUST_NOT_TOUCH / DONE`).
- **Cross-platform CLI note:** Run `orch_ctl.py` with `python` on Windows or `python3` on macOS/Linux (both accept `"$HOME/.gemini/config/skills/apex-orchestrate/scripts/orch_ctl.py"` with forward slashes).

---

## Phase 1 — Init, Schema Lock & Brief Decomposition

1. Initialize run state (sets code-enforced limits `worker_retries<=1`, `repair_rounds<=2`, `verifier_cycles<=1`; pass `--risk-tier 0` only for low-risk `R == 0` tasks, otherwise defaults fail-closed to `1`):
   ```bash
   python "$HOME/.gemini/config/skills/apex-orchestrate/scripts/orch_ctl.py" init --run-id <slug> --risk-tier <0|1> --spec-text "<goal>"
   ```
2. **Turn-0 Subagent Lock:** Read `references/subagent-contracts.md` (next to this file) and call `define_subagent` for `apex-implementer` and `apex-verifier` **before** bulk repo reads so tool-header updates never invalidate cached context.
3. **Interfaces & Machine Briefs:** For `R == 1` or coupled modules, consult `/agentspace-advisor` (`gemini-4-neon` `HIGH`; `gemini-4-carbon` `HIGH` only for `>256k`) upfront. Lock shared interfaces/invariants in `.apex-orch/<slug>/spec.md`, and write `.apex-orch/<slug>/tasks/<task_id>.brief.json` per worker:
   ```json
   {"task_id": "t1", "model_tier": "hydrogen_medium", "owns": ["src/a.py"], "must_not_touch": ["src/b.py", "tests/conftest.py"], "invariants": ["preserve API signature"], "done_cmd": "pytest -q --tb=short tests/test_a.py", "allow_test_weakening": false, "max_retries": 1}
   ```
4. **Workspace Topology:**
   - Single worker or sequential chain: `Workspace: "inherit"` (zero merge overhead; works on dirty trees / non-Git dirs).
   - `2–4` independent tasks with strictly disjoint `owns`/`must_not_touch`: `Workspace: "share"` (cap at **4 workers** per wave).

---

## Phase 2 — Parallel Wave Dispatch & Watchdog

1. Invoke `apex-implementer` (`Model: "flash"` — Hydrogen worker; never `flash_lite`) with `[EFFORT: LOW|MEDIUM|HIGH]`.
   - **Static-Prefix-First (`>= 4,096` tok):** Pass byte-identical frozen `.apex-orch/<slug>/spec.md` + shared interfaces FIRST and task-specific `brief.json` LAST so sibling workers share implicit prefix caches.
   - **Structured Handoff:** Each worker finalizes via one guarded `orch_ctl.py worker-finish` call (runs `done_cmd <= 180s`, commits `owns` on `apex/<slug>/<task_id>` when `share`, and writes `.apex-orch/<slug>/tasks/<task_id>.result.json`).
   - **Phase-Batching:** Complete all Phase 2 workers before switching back to Coordinator/Verifier.
2. **Keepalive & Stall Watchdog:**
   - **Thin Coordinator (`<10k` tok):** Single timer `schedule(DurationSeconds=300, TimerCondition="any", Prompt="[WATCHDOG] Check stalled workers")` and end turn.
   - **Warm Coordinator (`>=10k` tok):** Arm `schedule(DurationSeconds=225, TimerCondition="any", Prompt="[KEEPALIVE 1/2] Re-arm 225s ONLY; zero status tools")` → on 1/2 wakeup immediately re-arm `[KEEPALIVE 2/2]` with `<15` tokens → on 2/2 wakeup call `manage_subagents(Action="list")` once, then park reactively (stop timers).
3. **Lifecycle Rule:** Never `kill` a `Workspace: "share"` subagent until Phase 2.5 `integrate` succeeds (killing destroys its worktree).

---

## Phase 2.5 & Phase 3 — Guarded Integration, Scope Firewall & Full-Suite Gate

1. **Pre-Merge Worker Failure (`status != "PASS"`):** Record the retry first—if exit code is `2` (`cap_exceeded`), stop retrying that worker:
   ```bash
   python "$HOME/.gemini/config/skills/apex-orchestrate/scripts/orch_ctl.py" record --run-id <slug> --kind worker_retry --task-id <id>
   ```
   If `status == "ok"`, wake that same `conversationId` via `send_message`.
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
   - Otherwise invoke one sequential `apex-implementer` (`Workspace: "inherit"`, `Model: "flash"`, `[EFFORT: HIGH]`) reading `.apex-orch/<slug>/gate.log`, then re-run `orch_ctl.py execute --run-id <slug> -- <command...>` (already-integrated `share` SHAs are skipped idempotently).

---

## Phase 4 — Risk-Gated Heterogeneous Verifier & Cleanup

1. **Risk-Gated Fresh-Context Verifier (`execute` `verifier_required` flag):**
   - **Mandatory (`verifier_required == true`):** Triggered automatically by `orch_ctl.py execute` when `risk_tier != 0`, `repair_rounds > 0`, total diff churn `> 300` LOC, binary/auth/security/schema/migration/CI paths are touched, or test assertions/skip markers regress.
   - **Skippable (`verifier_required == false`):** Proceed directly to Step 3 (`kill_all` + `cleanup`), saving a full Frontier audit turn.
   - **Context Firewall:** Pass **only** `.apex-orch/<slug>/{spec.md,combined.diff,gate.log}` + `tasks/*.brief.json` (zero worker chat or coordinator rationale).
   - **Model Heterogeneity:**
     - Frontier Coordinator (Neon/Carbon): invoke `apex-verifier` (`Model: "inherit"`, `[EFFORT: HIGH]`).
     - Worker Coordinator (Hydrogen/Flash): escalate to `/agentspace-advisor` (`gemini-4-neon` `HIGH`, fresh `session_tag`) so Hydrogen never self-verifies.
   - Verifier returns strict verdict JSON matching `references/subagent-contracts.md` (persist it to `.apex-orch/<slug>/verdict.json`).
2. **Capped Verifier Repair (`<= 1` cycle):** If `verdict == "NEEDS_CHANGES"`, run `orch_ctl.py record --run-id <slug> --kind verifier_cycle` (if exit `2`, STOP and escalate). Otherwise route blockers through one `Workspace: "inherit"` implementer, re-run Phase 3 gate, and re-verify.
3. **Cleanup:** Call `manage_subagents(Action="kill_all")` and run:
   ```bash
   python "$HOME/.gemini/config/skills/apex-orchestrate/scripts/orch_ctl.py" cleanup --run-id <slug>
   ```
