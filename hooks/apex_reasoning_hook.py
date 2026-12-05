#!/usr/bin/env python3
"""
Apex Reasoning Hook for Google Antigravity (Worker-Tier Models: Hydrogen / Flash).

Boosts reasoning, instruction-following, and verification on worker-tier models
while staying completely silent (0 tokens) on frontier models (Neon / Carbon)
and on clean mid-turn tool steps so conversation trajectories never bloat.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

SKILLS_DIR = (Path.home() / ".gemini" / "config" / "skills").as_posix()
TMP_DIR = Path(tempfile.gettempdir())

CODE_EXTENSIONS = (
    ".py", ".js", ".ts", ".tsx", ".jsx", ".swift", ".go", ".rs",
    ".java", ".kt", ".c", ".cpp", ".h", ".cs", ".rb", ".php",
    ".sh", ".zsh", ".bash", ".sql", ".html", ".css",
)

EDIT_TOOLS = {"edit_file", "write_file", "replace_file_content", "multi_replace_file_content"}
VERIFY_TOOLS = {"run_command", "read_file", "view_file", "grep_search"}
FRONTIER_MODEL_MARKERS = ("neon", "carbon", "opus", "sonnet", "frontier", "apex-bypass")

PROMPT_TURN_START = """<apex_reasoning_protocol mode="turn_start">
PRE-ACTION GATE (internal thinking only — never dump raw plans in chat):
1. [SCOPE & INVARIANTS]: Separate verified facts from assumptions. Read target files, callers, and schemas before editing.
2. [ADVERSARIAL CHECK]: Trace root cause + 1 edge case (null/0/race/mix-shift). Flag flawed premises before coding.
3. [SKILLS FIRST]: For .pptx/.docx/.xlsx/UI tasks, read matching SKILL.md in Turn 1 before writing generator code.
4. [BATCH & VERIFY]: Batch independent tool calls in parallel, make minimal surgical edits (zero TODOs), and verify before finishing.
OUTPUT: Keep visible replies concise, grammatical, and diff/table-first (auto-exempt: `<thinking>`, schemas, warnings, deliverables).
</apex_reasoning_protocol>"""

PROMPT_PPTX_DESIGN_ADDON = f"""
<apex_pptx_design_mandate>
SLIDE GATE: Read `{SKILLS_DIR}/pptx/SKILL.md` + `{SKILLS_DIR}/executive-slides/SKILL.md` in Turn 1. Use quantified McKinsey action titles, asymmetric 2-column RECTANGLE grids (no stacked rounded boxes), Cambria/Calibri typography, right-aligned numeric columns, Total/Avg row, and rendered PNG visual QA.
</apex_pptx_design_mandate>"""

PROMPT_MID_TURN_UNREAD_SKILLS = """<apex_reasoning_protocol mode="unread_skills_gate">
SKILL GATE: Read required domain skill(s) in parallel before writing output code: {skills}
</apex_reasoning_protocol>"""

PROMPT_ERROR_RECOVERY = """<apex_reasoning_protocol mode="error_recovery">
ERROR GATE: Previous command/tool failed. Do NOT blind-retry or patch symptoms. State exact root cause + 2 hypotheses in thinking and inspect the source/traceback before editing.
</apex_reasoning_protocol>"""

PROMPT_MID_TURN_UNVERIFIED_EDITS = """<apex_reasoning_protocol mode="unverified_edits">
VERIFY GATE: Unverified edit(s) pending ({files}). Run syntax/test/render verification before ending the turn. Keep final chat summary terse (`path:line` + verify result; skip prose diff narration).
</apex_reasoning_protocol>"""


def tail_jsonl_lines(path: str, max_bytes: int = 262144) -> list[dict[str, Any]]:
    """Read the last `max_bytes` of a JSONL transcript and parse valid JSON dicts."""
    if not path or not os.path.isfile(path):
        return []
    try:
        file_size = os.path.getsize(path)
        with open(path, "rb") as f:
            if file_size > max_bytes:
                f.seek(file_size - max_bytes)
                raw = f.read().decode("utf-8", errors="ignore")
                lines = raw.splitlines()[1:]
            else:
                raw = f.read().decode("utf-8", errors="ignore")
                lines = raw.splitlines()
        parsed: list[dict[str, Any]] = []
        for line in lines:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                if isinstance(obj, dict):
                    parsed.append(obj)
            except Exception:
                continue
        return parsed
    except Exception:
        return []


def is_turn_trigger_step(step: dict[str, Any]) -> bool:
    stype = step.get("type")
    if stype == "USER_INPUT" and step.get("source") == "USER_EXPLICIT":
        return True
    if stype == "SYSTEM_MESSAGE":
        content = str(step.get("content") or "")
        if "[Message]" in content and "<SYSTEM_MESSAGE>" in content:
            return True
    return False


def detect_active_model(payload: dict[str, Any], steps: list[dict[str, Any]]) -> str:
    """Resolve active model from payload, explicit bypass marker, or settings change."""
    model_name = str(payload.get("modelName") or "").strip()
    conv_id = str(payload.get("conversationId") or payload.get("sessionId") or "").strip()
    bypass_list_file = str(TMP_DIR / "agy_hook_bypass_convs.txt")
    bypass_next_file = str(TMP_DIR / "agy_hook_bypass_next")

    if conv_id and os.path.isfile(bypass_list_file):
        try:
            with open(bypass_list_file, "r", encoding="utf-8") as f:
                if conv_id in {line.strip() for line in f if line.strip()}:
                    return "apex-bypass"
        except Exception:
            pass

    if conv_id and not is_frontier_model(model_name) and os.path.isfile(bypass_next_file):
        try:
            os.remove(bypass_next_file)
            with open(bypass_list_file, "a", encoding="utf-8") as f:
                f.write(conv_id + "\n")
            return "apex-bypass"
        except Exception:
            pass

    for step in reversed(steps):
        if is_turn_trigger_step(step):
            content = str(step.get("content") or "")
            if "[AGY_HOOK_BYPASS]" in content:
                if conv_id:
                    try:
                        with open(bypass_list_file, "a", encoding="utf-8") as f:
                            f.write(conv_id + "\n")
                    except Exception:
                        pass
                return "apex-bypass"
            if not model_name:
                matches = re.findall(
                    r"changed setting `Model Selection` from .+ to ([^\.\n]+)",
                    content,
                )
                if matches:
                    return matches[-1].strip()
            break

    if not model_name:
        for step in reversed(steps):
            content = str(step.get("content") or "")
            matches = re.findall(
                r"changed setting `Model Selection` from .+ to ([^\.\n]+)",
                content,
            )
            if matches:
                return matches[-1].strip()

    return model_name


def is_frontier_model(model_str: str) -> bool:
    """Return True for frontier models that do not need worker-tier hook scaffolding."""
    if os.environ.get("AGY_FORCE_APEX_HOOK", "").strip().lower() in ("1", "true", "yes"):
        return False
    lowered = model_str.lower()
    if not lowered:
        return False
    return any(marker in lowered for marker in FRONTIER_MODEL_MARKERS)


def extract_tool_arg_path(args: dict[str, Any]) -> str:
    for key in ("Path", "TargetFile", "AbsolutePath", "file_path", "path"):
        val = args.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip().strip('"').strip("'")
    return ""


def _norm_path(p: str) -> str:
    return os.path.normcase(os.path.normpath(os.path.abspath(os.path.expanduser(p))))


def analyze_current_turn(steps: list[dict[str, Any]]) -> dict[str, Any]:
    """Analyze steps since the latest turn trigger."""
    result: dict[str, Any] = {
        "is_turn_start": True,
        "last_tool_errored": False,
        "unverified_files": [],
        "unverified_code_files": [],
        "forced_continues_in_turn": 0,
        "needs_pptx_design": False,
        "unread_required_skills": [],
        "unread_skills_reminded": False,
        "unverified_reminded_since_edit": False,
    }
    if not steps:
        return result

    last_user_idx = -1
    for i in range(len(steps) - 1, -1, -1):
        if is_turn_trigger_step(steps[i]):
            last_user_idx = i
            break

    trigger_text = str(steps[last_user_idx].get("content") or "").lower() if last_user_idx >= 0 else ""
    required_skills: list[str] = []

    if any(k in trigger_text for k in (".pptx", "python-pptx", "slide deck", "executive readout", "presentation")):
        result["needs_pptx_design"] = True
        for sp in (f"{SKILLS_DIR}/pptx/SKILL.md", f"{SKILLS_DIR}/executive-slides/SKILL.md"):
            if os.path.isfile(sp):
                required_skills.append(sp)
    if any(k in trigger_text for k in (".docx", "python-docx", "word doc", "memorandum")):
        sp = f"{SKILLS_DIR}/docx/SKILL.md"
        if os.path.isfile(sp):
            required_skills.append(sp)
    if any(k in trigger_text for k in (".xlsx", "openpyxl", "excel workbook")):
        sp = f"{SKILLS_DIR}/xlsx/SKILL.md"
        if os.path.isfile(sp):
            required_skills.append(sp)

    read_paths: set[str] = set()
    for step in steps:
        if step.get("type") == "PLANNER_RESPONSE":
            tcalls = step.get("tool_calls") or []
            if isinstance(tcalls, list):
                for tc in tcalls:
                    if isinstance(tc, dict) and tc.get("name") in ("read_file", "view_file"):
                        p = extract_tool_arg_path(tc.get("args") or {})
                        if p:
                            read_paths.add(_norm_path(p))

    result["unread_required_skills"] = [
        sp for sp in required_skills if _norm_path(sp) not in read_paths
    ]

    turn_steps = steps[last_user_idx + 1 :] if last_user_idx >= 0 else steps
    if not turn_steps:
        result["is_turn_start"] = True
        return result

    result["is_turn_start"] = False

    unverified_all: list[str] = []
    unverified_code: list[str] = []
    reminded_since_edit = False

    for step in turn_steps:
        stype = step.get("type", "")
        content = str(step.get("content") or "")
        if "AGY-STOP-GUARD:" in content:
            result["forced_continues_in_turn"] += 1
        if 'mode="unread_skills_gate"' in content:
            result["unread_skills_reminded"] = True
        if 'mode="unverified_edits"' in content:
            reminded_since_edit = True

        if stype == "PLANNER_RESPONSE":
            tool_calls = step.get("tool_calls") or []
            if isinstance(tool_calls, list):
                for tc in tool_calls:
                    if not isinstance(tc, dict):
                        continue
                    tname = str(tc.get("name") or "")
                    targs = tc.get("args") or {}
                    if not isinstance(targs, dict):
                        targs = {}

                    if tname in EDIT_TOOLS:
                        fpath = extract_tool_arg_path(targs)
                        bname = os.path.basename(fpath) if fpath else tname
                        is_artifact = "/brain/" in fpath.replace("\\", "/") and fpath.endswith(".md")
                        if not is_artifact:
                            reminded_since_edit = False
                            if bname not in unverified_all:
                                unverified_all.append(bname)
                            if fpath.lower().endswith(CODE_EXTENSIONS) and bname not in unverified_code:
                                unverified_code.append(bname)
                    elif tname in VERIFY_TOOLS:
                        if tname == "run_command":
                            unverified_all.clear()
                            unverified_code.clear()
                            reminded_since_edit = False
                        elif tname in ("read_file", "view_file"):
                            fpath = extract_tool_arg_path(targs)
                            bname = os.path.basename(fpath) if fpath else ""
                            if bname in unverified_all:
                                unverified_all.remove(bname)
                            if bname in unverified_code:
                                unverified_code.remove(bname)

    last_planner_idx = -1
    for i in range(len(turn_steps) - 1, -1, -1):
        if turn_steps[i].get("type") == "PLANNER_RESPONSE":
            last_planner_idx = i
            break

    if last_planner_idx >= 0:
        last_tool_names = {
            str(tc.get("name") or "")
            for tc in (turn_steps[last_planner_idx].get("tool_calls") or [])
            if isinstance(tc, dict)
        }
        ran_command = "run_command" in last_tool_names
        recent_outputs = turn_steps[last_planner_idx + 1 :]
        for out_step in recent_outputs:
            if out_step.get("status") == "ERROR":
                result["last_tool_errored"] = True
                break
            if ran_command:
                out_text = str(out_step.get("content") or "")
                exit_match = re.search(r"Command exited with code (\d+)", out_text)
                if exit_match and exit_match.group(1) != "0":
                    result["last_tool_errored"] = True
                    break
                if "Traceback (most recent call last):" in out_text or "SyntaxError:" in out_text:
                    result["last_tool_errored"] = True
                    break

    result["unverified_files"] = unverified_all
    result["unverified_code_files"] = unverified_code
    result["unverified_reminded_since_edit"] = reminded_since_edit
    return result


def log_hook_trace(event: str, payload: dict[str, Any], active_model: str, mode: str, injected_chars: int) -> None:
    enable_flag = TMP_DIR / "agy_enable_hook_trace"
    if os.environ.get("AGY_HOOK_TRACE", "").strip().lower() not in ("1", "true", "yes") and not enable_flag.exists():
        return
    try:
        import datetime
        trace_path = TMP_DIR / "agy_apex_hook_trace.jsonl"
        entry = {
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "event": event,
            "conversationId": payload.get("conversationId") or payload.get("sessionId") or "",
            "active_model": active_model,
            "mode": mode,
            "injected_chars": injected_chars,
        }
        with open(trace_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except Exception:
        pass


def _inject_step(msg: str) -> dict[str, Any]:
    return {"injectSteps": [{"systemMessage": {"systemMessage": msg}}]}


def handle_pre_invocation(payload: dict[str, Any]) -> dict[str, Any]:
    transcript_path = str(payload.get("transcriptPath") or "")
    steps = tail_jsonl_lines(transcript_path)
    active_model = detect_active_model(payload, steps)

    if is_frontier_model(active_model):
        log_hook_trace("PreInvocation", payload, active_model, "bypass_frontier", 0)
        return {}

    turn_state = analyze_current_turn(steps)

    if turn_state["is_turn_start"]:
        mode = "turn_start"
        msg = PROMPT_TURN_START
        if turn_state.get("needs_pptx_design"):
            mode = "turn_start+pptx_design"
            msg = msg + PROMPT_PPTX_DESIGN_ADDON
    elif turn_state["last_tool_errored"]:
        mode = "error_recovery"
        msg = PROMPT_ERROR_RECOVERY
    elif turn_state.get("unread_required_skills") and not turn_state.get("unread_skills_reminded"):
        mode = "unread_skills_gate"
        skills_str = ", ".join(turn_state["unread_required_skills"])
        msg = PROMPT_MID_TURN_UNREAD_SKILLS.format(skills=skills_str)
    elif turn_state["unverified_files"] and not turn_state.get("unverified_reminded_since_edit"):
        mode = "unverified_edits"
        files_str = ", ".join(turn_state["unverified_files"][:5])
        msg = PROMPT_MID_TURN_UNVERIFIED_EDITS.format(files=files_str)
    else:
        log_hook_trace("PreInvocation", payload, active_model, "clean_noop", 0)
        return {}

    log_hook_trace("PreInvocation", payload, active_model, mode, len(msg))
    return _inject_step(msg)


def handle_stop(payload: dict[str, Any]) -> dict[str, Any]:
    term_reason = str(payload.get("terminationReason") or "")
    exec_num = int(payload.get("executionNum") or 1)
    if term_reason != "NO_TOOL_CALL" or exec_num > 1 or payload.get("continuationActive"):
        return {"decision": "allow"}

    transcript_path = str(payload.get("transcriptPath") or "")
    steps = tail_jsonl_lines(transcript_path)
    active_model = detect_active_model(payload, steps)

    if is_frontier_model(active_model):
        return {"decision": "allow"}

    turn_state = analyze_current_turn(steps)
    if turn_state["forced_continues_in_turn"] > 0:
        return {"decision": "allow"}

    unverified_code = turn_state["unverified_code_files"]
    if unverified_code:
        files_list = ", ".join(unverified_code[:5])
        return {
            "decision": "continue",
            "reason": (
                f"AGY-STOP-GUARD: Unverified code edit(s) ({files_list}). "
                "Verify syntax/tests before concluding the turn."
            ),
        }

    return {"decision": "allow"}


def _extract_injected_text(res: dict[str, Any]) -> str:
    steps = res.get("injectSteps") or []
    if not steps:
        return ""
    step = steps[0]
    if isinstance(step.get("systemMessage"), dict):
        return str(step["systemMessage"].get("systemMessage") or "")
    return str(step.get("ephemeralMessage") or "")


def run_self_test() -> int:
    print("Running Apex Reasoning Hook self-test...\n")

    for frontier in ("Gemini 4 Neon (High)", "Gemini 4 Carbon (High)"):
        res = handle_pre_invocation({"modelName": frontier})
        assert res == {}, f"Expected empty dict for {frontier}, got {res}"
    print("  [PASS] Frontier Bypass (Neon & Carbon) -> 0 tokens injected ({})")

    for worker in ("Gemini 4 Hydrogen (Medium)", "Gemini 3.8 Flash (Medium)"):
        res_start = handle_pre_invocation({"modelName": worker})
        injected = _extract_injected_text(res_start)
        assert 'mode="turn_start"' in injected, f"Expected turn_start prompt for {worker}"
        assert "OUTPUT:" in injected and "auto-exempt" in injected, (
            f"Expected concise OUTPUT anchor in turn_start prompt for {worker}"
        )
    print("  [PASS] Worker Turn-Start (Hydrogen & Flash) -> Compact Apex gate + OUTPUT anchor injected")

    with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False, encoding="utf-8") as tf:
        tf_path = tf.name
        tf.write(json.dumps({"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "Inspect and fix app.py"}) + "\n")
        tf.write(json.dumps({
            "step_index": 1,
            "source": "MODEL",
            "type": "PLANNER_RESPONSE",
            "tool_calls": [{"name": "read_file", "args": {"Path": "/tmp/app.py"}}],
        }) + "\n")
        tf.write(json.dumps({
            "step_index": 2,
            "source": "MODEL",
            "type": "GENERIC",
            "content": "File contains literal string: Traceback (most recent call last): SyntaxError: test",
        }) + "\n")

    try:
        res_read = handle_pre_invocation({"modelName": "Gemini 4 Hydrogen", "transcriptPath": tf_path})
        assert res_read == {}, f"Expected clean_noop after read_file, got {res_read}"
        print("  [PASS] Clean Mid-Turn & read_file False-Positive Guard -> 0 tokens injected")

        with open(tf_path, "a", encoding="utf-8") as tf:
            tf.write(json.dumps({
                "step_index": 3,
                "source": "MODEL",
                "type": "PLANNER_RESPONSE",
                "tool_calls": [{"name": "edit_file", "args": {"Path": "/tmp/app.py"}}],
            }) + "\n")
            tf.write(json.dumps({"step_index": 4, "source": "MODEL", "type": "GENERIC", "content": "Edited /tmp/app.py"}) + "\n")

        res_mid = handle_pre_invocation({"modelName": "Gemini 4 Hydrogen", "transcriptPath": tf_path})
        mid_msg = _extract_injected_text(res_mid)
        assert 'mode="unverified_edits"' in mid_msg and "app.py" in mid_msg
        assert "terse" in mid_msg.lower(), "Expected terse summary reminder in unverified_edits prompt"
        print("  [PASS] Unverified Edit Gate -> Tracks `app.py` once + terse summary reminder")

        res_stop = handle_stop({
            "modelName": "Gemini 4 Hydrogen",
            "terminationReason": "NO_TOOL_CALL",
            "executionNum": 1,
            "transcriptPath": tf_path,
        })
        assert res_stop.get("decision") == "continue"
        print("  [PASS] Stop Guard -> Catches unverified `app.py` edit on NO_TOOL_CALL")

        with open(tf_path, "a", encoding="utf-8") as tf:
            tf.write(json.dumps({
                "step_index": 5,
                "source": "MODEL",
                "type": "PLANNER_RESPONSE",
                "tool_calls": [{"name": "run_command", "args": {"CommandLine": "python /tmp/app.py"}}],
            }) + "\n")
            tf.write(json.dumps({
                "step_index": 6,
                "source": "MODEL",
                "type": "GENERIC",
                "content": "Command exited with code 1\nTraceback (most recent call last):\nSyntaxError: invalid syntax",
            }) + "\n")

        res_err = handle_pre_invocation({"modelName": "Gemini 4 Hydrogen", "transcriptPath": tf_path})
        err_msg = _extract_injected_text(res_err)
        assert 'mode="error_recovery"' in err_msg
        print("  [PASS] Real Command Error Recovery -> Injects Root-Cause gate")
    finally:
        os.remove(tf_path)

    print("\nAll self-tests passed!")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Apex Reasoning Hook for Worker-Tier Models")
    parser.add_argument(
        "--event",
        choices=["pre", "stop", "auto"],
        default="auto",
        help="Hook lifecycle event type (default: auto-detect from stdin JSON)",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Run built-in unit/diagnostic tests",
    )
    args = parser.parse_args()

    if args.self_test:
        sys.exit(run_self_test())

    try:
        raw = sys.stdin.read()
        if not raw.strip():
            print("{}")
            return
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            print("{}")
            return

        event = args.event
        if event == "auto":
            if "terminationReason" in payload or "fullyIdle" in payload:
                event = "stop"
            else:
                event = "pre"

        out = handle_stop(payload) if event == "stop" else handle_pre_invocation(payload)
        print(json.dumps(out))
    except Exception:
        print("{}")


if __name__ == "__main__":
    main()
