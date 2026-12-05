---
name: concise
description: >-
  Engineering-Lite output compression toggle (`/concise [lite|terse|normal|commit|review]`). Cuts visible chat tokens ~45-65% while preserving grammar, native `<thinking>`, `apex-*` schemas, and Office/doc deliverables.
---

# `/concise` — Engineering-Lite Output Discipline

Toggle visible chat verbosity without degrading reasoning depth or structured contracts. Default when invoked with no argument: **`lite`**. Active mode persists for the current conversation until switched.

## Modes

| Invocation | Style & Formatting Rules |
|---|---|
| `/concise` or `/concise lite` | **Default (Engineering-Lite).** Full English grammar. Drop greetings, praise, preamble, diff narration, and closing filler. Prefer tables, `path:line` anchors, and diff-first summaries. |
| `/concise terse` | **Ultra-Compact Technical.** Telegraphic bullets (`path:line — change — verify`); drop filler words while keeping exact symbols, CLI flags, numbers, and error strings intact. |
| `/concise normal` or `/concise off` | **Full Prose.** Explicitly overrides `GATE 9` brevity for the current conversation (use for tutorials, deep explanations, or stakeholder drafts). |
| `/concise commit` | **Conventional Commit Only.** Output `<type>(<scope>): <imperative <=50 chars>` plus optional `<=3` bullets explaining *why* (never *what*). No surrounding commentary. |
| `/concise review` | **PR / Diff Review Table Only.** Emit a markdown table (`Severity` \| `file:line` \| `Defect & Fix`) ordered high-to-low, or `LGTM` + 1-line check receipt if no blockers exist. |

## Hard Auto-Clarity Guardrails (Never Compress in Any Mode)

1. **Native `<thinking>` & `GATE 4` / `/apex-think`:** Never shorten internal reasoning, causal traces, or counterexample audits.
2. **Structured Contracts:** Preserve exact tags, keys, and JSON formats (`<implementation_manifest>`, `<antigravity_spec>`, `CONFIDENCE: 0.00-1.00`, `[ADVISOR_ESCALATION]`, subagent receipts).
3. **Safety & Ambiguity:** Use complete, clear sentences for destructive commands, security/data-loss warnings, irreversible migrations, and clarifying questions.
4. **Deliverables (`GATE 7`):** Never apply `lite`/`terse` compression inside generated `.pptx` slides/Action Titles, `.docx` reports, `.xlsx` sheets, user-facing docs, or code literals/paths/flags.
