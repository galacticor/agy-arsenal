# `agy-arsenal` — Apex Rigor, Cost-Efficient Hooks & Multi-Agent Skills

Make worker-tier models (**Gemini 4 Hydrogen**, **Gemini 3.7 / 3.8 Flash**) think, decompose, verify, and execute with frontier rigor in Google Antigravity—while keeping **Gemini 4 Neon / Carbon** sessions fast and zero-overhead.

---

## Key Features

| Component | What It Does | Cost & Quality Benefit |
| :--- | :--- | :--- |
| **Adaptive Worker Hook (`hooks/apex_reasoning_hook.py`)** | Injects concise pre-action, error-recovery, unread-skill, and unverified-edit gates on worker models. | **0 tokens on Gemini 4 Neon & Carbon** (auto-bypass) and **0 tokens on clean mid-turn reads** (eliminates trajectory bloat). |
| **Compact Global Gates (`rules/GEMINI.apex.md`)** | 9 concise IF/THEN/NEVER execution, routing, and output-discipline gates merged into `~/.gemini/config/GEMINI.md`. | ~60% leaner per-turn global prompt with full rigor preserved. |
| **`/apex-*` Skill Suite** | `/apex-think`, `/apex-exec`, `/apex-architect`, `/apex-orchestrate`, `karpathy-guidelines`, plus `/concise`. | Seamless macOS, Linux, and Windows support; zero hardcoded paths; code-enforced `orch_ctl.py` scope & retry caps. |

---

## Quick Start (macOS, Linux, Windows)

Uses 100% Python 3 standard library—zero `pip` dependencies. Run with `python` on Windows or `python3` on macOS/Linux:

```bash
git clone git@github.com:galacticor/agy-arsenal.git
cd agy-arsenal

# Recommended default: Adaptive PreInvocation hook + GEMINI.md gates + Apex skills
python install.py

# Optional Split-Plane mode: Also enables the Stop-Hook guard for unverified code edits
python install.py --mode split-plane
```

### Status, Self-Test, or Uninstall

```bash
python install.py --status
python hooks/apex_reasoning_hook.py --self-test
python install.py --uninstall
```

---

## `/` Slash Commands

| Slash Command | When to Use It | What It Does |
| :--- | :--- | :--- |
| **`/apex-think`** | Complex edits, SQL/analytics, concurrency, root-cause debugging. | Routing matrix (`T0`–`T3`), internal pre-mutation audit (`[DECOMPOSE]` → `[CALIBRATE]`), and 2-strike `/agentspace-advisor` breaker. |
| **`/apex-exec`** | Routine `1–3` file coding, debugging, and Office/UI builds. | Offloads execution from Frontier parents to `apex-tactical-worker` (`Model: "flash"`) or runs 6 rigor gates in-session on worker models. |
| **`/apex-architect`** | Coupled `1–3` file tasks needing upfront blueprint synthesis. | 1-turn verbatim read → falsified `<implementation_manifest>` → contract-bound `apex-manifest-worker` handoff. |
| **`/apex-orchestrate`** | `T3` tasks (`>= 4` files across `>= 2` disjoint modules). Run from ordinary `Gemini 4 Neon (High)`. | 5-phase parallel Git-worktree pipeline with `orch_ctl.py` scope/cap enforcement and risk-gated fresh-context Neon verification. |
| **`/karpathy-guidelines`** | Any code write, review, or refactor. | Simplicity first, surgical diffs, explicit assumptions, verifiable goals. |
| **`/concise [mode]`** | Toggle chat output compression (`lite` default, `terse`, `normal`, `commit`, `review`) without compressing `<thinking>`, `apex-*` schemas, or deliverables. | Switches visible reply style per session (`lite`: grammatical diff/table-first; `terse`: telegraphic `path:line` receipts; `normal`/`off`: overrides `GATE 9`; `commit`/`review`: format-locked). |
| **`/obscura-fetch`** | JS-rendered SPA docs/articles when `search_web` returns empty client-side shells. | Read-only non-stealth `obscura fetch --dump markdown --timeout 15` extraction with strict anti-bot abort and private-network blocks. |

---

## Repository Structure

```text
agy-arsenal/
├── plugin.json
├── hooks/
│   └── apex_reasoning_hook.py          # Adaptive worker PreInvocation + Stop hook (0 deps)
├── rules/
│   └── GEMINI.apex.md                  # Compact 9-gate global rules merged into GEMINI.md
├── skills/
│   ├── apex-think/SKILL.md
│   ├── apex-exec/SKILL.md
│   ├── apex-architect/SKILL.md
│   ├── apex-orchestrate/
│   │   ├── SKILL.md
│   │   ├── references/subagent-contracts.md
│   │   └── scripts/orch_ctl.py
│   ├── concise/SKILL.md                # /concise Engineering-Lite output compression toggle
│   ├── karpathy-guidelines/SKILL.md
│   └── obscura-fetch/SKILL.md          # /obscura-fetch read-only SPA Markdown extraction
├── tests/
│   ├── test_install_skills.py
│   └── test_orch_ctl.py
├── install.py                          # Cross-OS idempotent installer & uninstaller
└── README.md
```
