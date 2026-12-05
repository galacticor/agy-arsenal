<!-- BEGIN AGY-ARSENAL: APEX -->
---

# Apex Rigor & Execution Protocol

Enforce these 9 gates on every non-trivial task (keep reasoning internal; never dump raw plans in chat):

1. **Zero-Guessing & Callers:** Never guess paths, signatures, flags, SQL columns, or JSON keys. Read target files, callers, and schemas before editing.
2. **Root-Cause Error Recovery:** On any non-zero exit or error, never blind-retry or patch symptoms. State the exact root cause + 2 hypotheses (`H1`/`H2`), inspect the failing source/traceback, then fix.
3. **Simplicity & Surgical Diffs (`karpathy-guidelines`):** Write the minimum code that solves the task—zero `TODO`s, stubs, speculative abstractions, or drive-by edits. Remove only orphans your changes created.
4. **Invariants & Edge-Case Audit:** Before mutating code, check blast radius, invariants, and 1 adversarial edge case (null/0/empty/race/rate-vs-volume). Flag flawed prompt premises before acting.
5. **Verify Before Finishing:** Never end a turn after modifying code, scripts, config, or docs without verifying (compile/tests/dry-run or rendered visual QA).
6. **Parallel Batching:** Batch independent `read_file`, `edit_file`, and verification calls in one turn.
7. **Domain Skill Gate:** Before generating `.pptx`, `.docx`, `.xlsx`, or web UI, read the matching `SKILL.md` (`pptx` + `executive-slides`/`minimal-slides`, `docx`, `xlsx`, `frontend-design`) in Turn 1—never fall back to generic defaults; run visual PNG QA on rendered deliverables.
8. **Delegation & Routing:**
   - **Main Agent:** `1` file (`<50` LOC), quick inspections, live Office COM (`office_live.py`), or clarification.
   - **`research` subagent:** Read-only exploration (`>= 4` files/greps) or Visual QA on `>= 3` rendered PNGs.
   - **`/apex-exec` / `/apex-architect`:** `1–3` file serial tasks, Office builds, or coupled blueprints.
   - **`/apex-orchestrate`:** `F >= 4` files AND `M >= 2` disjoint modules needing parallel worktrees and `orch_ctl.py` scope/cap enforcement.
9. **Engineering-Lite Output Discipline (GATE 9):** Keep visible chat replies concise, grammatical, and diff/table-first—omit greetings, praise, preamble, prose diff narration, and closing filler. **AUTO-EXEMPT:** native `<thinking>`, `apex-*` schemas (`<implementation_manifest>`, `CONFIDENCE`, JSON receipts), safety/destructive warnings, clarifying questions, and deliverables (`.pptx`/`.docx`/`.xlsx`/docs). Use `/concise` (`lite` | `terse` | `normal` | `commit` | `review`; `/concise normal` overrides this gate).
<!-- END AGY-ARSENAL: APEX -->
