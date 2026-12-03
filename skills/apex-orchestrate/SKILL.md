---
name: apex-orchestrate
description: >-
  License-compliant, in-app multi-agent orchestrator (`/apex-orchestrate`).
  Runs a structured 5-phase Plan -> Wave Dispatch -> Scope-Firewalled Merge-Back
  -> Deterministic Gate -> Heterogeneous Verifier loop using native subagents
  and `orch_ctl.py`.
---

# `/apex-orchestrate` — In-App Multi-Agent Orchestrator

Use `/apex-orchestrate` **only for T3 tasks (`F >= 4` touched files AND `M >= 2` strictly disjoint modules)** when you need strict Git worktree isolation, deterministic `orch_ctl.py` scope firewalls, and code-enforced iteration caps. **Tool Distinction:**
- **`Orchestrator (Neon)` (model picker):** Single-agent conversation where Neon plans and Hydrogen executes sequentially (not parallel).
- **Native `/swarm` (on Gemini 4 Neon `HIGH`):** Parallel team on a shared board (shared workspace by default). Use for clean `R == 0` splits with this mandatory prompt pattern: explicitly name **Gemini 4 Hydrogen** for workers (default inherits Neon at 2x cost), keep `@verifier` on **Gemini 4 Neon** (1 per 2–4 workers), give every worker `OWNS / MUST_NOT_TOUCH / DONE (without weakening assertions)`, request separate working copies if edits are adjacent, and watch for quota-paused members (they stay paused until explicitly woken or model-switched).
- **`/apex-orchestrate`:** Deterministic 5-phase Git-worktree pipeline. For `R == 1` or cross-module coupling, consult **`/agentspace-advisor` (`gemini-4-neon` `HIGH` default; `gemini-4-carbon` `HIGH` only for `256k–1M` coupled systems)** upfront to lock shared interfaces and disjoint `owned_files` before dispatching worktrees. For `1–3` file serial tasks, use `/apex-exec` (on Hydrogen `MEDIUM`/`LOW`) or `/apex-architect`.

---

## Phase 1 — Pre-Flight, Schema Lock & Verbatim-Contract Decomposition
1. Initialize the run state:
   ```bash
   python3 ~/.gemini/config/skills/apex-orchestrate/scripts/orch_ctl.py init --run-id <slug> --spec-text "<goal>"
   ```
2. **Turn-0 Subagent Registration (Before Research/Reads)**: Read `~/.gemini/config/skills/apex-orchestrate/references/subagent-contracts.md` and call `define_subagent` for `apex-implementer` and `apex-verifier` **before** launching `research` subagents or reading repo files so tool-schema updates never invalidate cached Coordinator context.
3. **Locator Scout + Interface Lock + Structured Task Briefs:** For unfamiliar large codebases, fan out read-only `research` subagents returning **exact `path:line` contracts, verbatim interface signatures, and invariant constraints**. Lock shared types/SQL invariants in `.apex-orch/<slug>/spec.md`, and write one machine-parseable brief per worker to `.apex-orch/<slug>/tasks/<task_id>.brief.json`:
   ```json
   {"task_id": "t1", "model_tier": "hydrogen_medium", "owns": ["src/a.py"], "must_not_touch": ["src/b.py", "tests/conftest.py"], "invariants": ["preserve API signature"], "done_cmd": "pytest -q --tb=short tests/test_a.py", "allow_test_weakening": false, "max_retries": 1}
   ```
4. Choose workspace topology:
   - **Single worker or sequential chain:** `Workspace: "inherit"` (zero merge overhead, works on dirty trees and non-Git folders).
   - **2 to 4 independent tasks with strictly disjoint `owns` / `must_not_touch`:** `Workspace: "share"` (cap concurrency at **4 workers** per wave, paired with **1 verifier per 2–4 workers**).

---

## Phase 2 — Time-Boxed Wave Dispatch & `<210s` Watchdog
1. Invoke `apex-implementer` (`Model: "flash"` — AGY Hydrogen worker alias; **never** `flash_lite`) with `[EFFORT: LOW]` for mechanical transforms, `[EFFORT: MEDIUM]` for scoped `R == 0` modules, or `[EFFORT: HIGH]` for coupled `R == 1` modules / repair turns.
   - **Prefix-Sharing Prompt Order (`>= 4,096` tok):** Pass the **byte-identical static prefix FIRST** (frozen `.apex-orch/<slug>/spec.md` + shared interfaces) and the worker-specific `.apex-orch/<slug>/tasks/<task_id>.brief.json` **LAST** so parallel Hydrogen workers maximize implicit prefix cache hits.
   - **Structured Worker Handoff (No Free-Text Returns):** Instruct every worker to batch parallel reads/edits (clearing `>= 2,050`-tok incremental checkpoints), run only `done_cmd` (`<= 180s`), and write `.apex-orch/<slug>/tasks/<task_id>.result.json` (`{"task_id","status":"PASS|FAIL|BLOCKED","head_sha","files_touched":[],"checks_run":[{"cmd","exit_code"}],"hypotheses_falsified":[]}`) before returning.
   - **Phase-Batching Invariant:** Gemini 4 implicit caches (`>= 4,096` tok) are private per model—complete all Phase 2 worker waves before switching back to Coordinator/Verifier; never ping-pong models turn-by-turn.
2. **KV-Cache Keepalive & Stall Watchdog (`210s` x Max 2 Cycles = `12m` Warm Window)**:
   - **Thin Coordinator (`<10k` tokens)**: Arm a single stall-check timer `schedule(DurationSeconds=300, TimerCondition="any", Prompt="[WATCHDOG] Check stalled workers")` and end your turn—cold re-prefill is cheaper than heartbeating a small prefix.
   - **Warm/Fat Coordinator (`>=10k` tokens — after research/interface reads)**: Arm `schedule(DurationSeconds=210, TimerCondition="any", Prompt="[KEEPALIVE 1/2] Re-arm 210s timer ONLY; zero status tools")` and end your turn immediately.
     - **On `[KEEPALIVE 1/2]` wakeup (`t = 210s`, no worker finished yet)**: Do **NOT** call `manage_subagents` or `read_file` (avoiding a 2-turn tool roundtrip). Immediately call `schedule(DurationSeconds=210, TimerCondition="any", Prompt="[KEEPALIVE 2/2] Check worker health once, then park")` with `<15` output tokens and end turn (extends warm TTL to `510s`).
     - **On `[KEEPALIVE 2/2]` wakeup (`t = 420s`, extends warm TTL to `720s / 12m`)**: Call `manage_subagents(Action="list")` **once** to repair/respawn dead workers, then **STOP scheduling timers** and end turn to wait reactively—beyond `2` pings, keepalives exceed cold-miss cost.
3. **Critical Lifecycle Rule:** Do **NOT** call `manage_subagents(Action="kill")` on any `Workspace: "share"` subagent until Phase 2.5 cherry-pick succeeds—killing a subagent immediately destroys its temporary worktree.

---

## Phase 2.5 — Scope Firewall & Merge-Back (For `Workspace: "share"`)
1. If a `share` worker reports a pre-merge failure or forgot to commit, wake that same `conversationId` via `send_message` (max 1 retry) so it repairs inside its worktree.
2. For each completed `share` worker, integrate its commit:
   ```bash
   python3 ~/.gemini/config/skills/apex-orchestrate/scripts/orch_ctl.py integrate --run-id <slug> --task-id <id> --ref <head_sha> --owned <csv>
   ```
3. On conflict or scope violation, reject the commit and re-execute that task sequentially using `Workspace: "inherit"`.
   - **Code-Tracked Retries & Scope Validation:** Increment/check `worker_retries[task_id]` in `.apex-orch/<slug>/state.json` (hard stop at `>= 1` retry; do not rely on conversation memory) and validate `result.json` `files_touched` against `owns`/`must_not_touch` before `orch_ctl.py integrate`.

---

## Phase 3 — Mandatory Full-Suite Deterministic Gate (Outer Regression Shield)
1. Because Phase 2 waves run fast `<180s` targeted checks, Phase 3 MUST run the **complete cross-module test, lint, typecheck, and data-invariant suite** on the integrated parent checkout:
   ```bash
   python3 ~/.gemini/config/skills/apex-orchestrate/scripts/orch_ctl.py gate --run-id <slug> -- <command...>
   ```
   *(Never skip Phase 3 even when all Phase 2 module tests pass; never run unscoped `git diff` directly into Coordinator stdout.)*
2. **Post-Merge Repair Routing (Same-Bar Gate + Hard Code Cap):** If any gate fails, do **not** `send_message` stale `Workspace: "share"` workers. Increment `repair_rounds` in `.apex-orch/<slug>/state.json`; if `repair_rounds > 2` (or `orch_ctl.py` exits with cap-exceeded), **HARD STOP** and escalate to `/agentspace-advisor` (`gemini-4-neon` `HIGH`; `gemini-4-carbon` `HIGH` on a fresh `session_tag` if Neon fails or context `> 256k`) or offer `orch_ctl.py cleanup --run-id <slug> --rollback`. Otherwise invoke a single sequential `apex-implementer` (`Workspace: "inherit"`, `Model: "flash"`, `[EFFORT: HIGH]`) pointing at `.apex-orch/<slug>/gate.log`, then **re-run the exact same Phase 3 full suite** (Same-Bar Validation).

---

## Phase 4 — Heterogeneous Verification & Teardown
1. **Fresh-Context Heterogeneous Adversarial Verification (1 Verifier per 2–4 Workers):**
   - **Context Firewall (Anti-Confirmation Bias):** The verifier MUST start in a **clean context** with **ZERO worker chat history and ZERO Coordinator planning rationale**. Pass **ONLY** `.apex-orch/<slug>/{spec.md,combined.diff,gate.log}` plus the task `brief.json` files. Mandate adversarial auditing (explicitly check for weakened/deleted test assertions, `must_not_touch` violations, and untested edge cases).
   - **Model Heterogeneity Rule:**
     - **If Coordinator is Neon / Frontier (and workers were Hydrogen):** Invoke `apex-verifier` with `Model: "inherit"` + `[EFFORT: HIGH]` (never `Model: "pro"` or `flash_lite`).
     - **If Coordinator is Hydrogen / Flash:** Escalate **ALL** T3 Phase 4 audits (not only `R == 1`) to `/agentspace-advisor` (`gemini-4-neon`, `HIGH`, fresh `session_tag`) passing `.apex-orch/<slug>/{spec.md,combined.diff,gate.log}` so Hydrogen never self-verifies Hydrogen work.
   - **Structured Verdict Contract:** Require the verifier to output `.apex-orch/<slug>/verdict.json`:
     `{"verdict":"APPROVE|NEEDS_CHANGES","verifier_model":"...","fresh_context":true,"assertions_intact":true,"blockers":[{"file","line","invariant_violated","severity","owner_task_id"}]}`.
2. **Hard-Capped Verifier Repair Cycle:** If `verdict == "NEEDS_CHANGES"`, increment `verifier_cycles` in `.apex-orch/<slug>/state.json` (hard cap: `1` cycle; if `> 1`, STOP and escalate to user/Advisor). Route blockers through one `Workspace: "inherit"` implementer and re-run the full Phase 3 gate before re-verifying.
3. **Mandatory Cleanup:** Call `manage_subagents(Action="kill_all")` and run:
   ```bash
   python3 ~/.gemini/config/skills/apex-orchestrate/scripts/orch_ctl.py cleanup --run-id <slug>
   ```
   so `Stop` hooks observe a clean, verified workspace before presenting the final summary.
