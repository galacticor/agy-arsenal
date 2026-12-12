#!/usr/bin/env python3
"""
Cross-Platform Installer & Manager for `agy-arsenal` (Apex Rigor & Multi-Agent Skills).

Works seamlessly on macOS, Linux, and Windows.
Safely merges:
  1. `hooks/apex_reasoning_hook.py` -> `~/.gemini/config/apex_reasoning_hook.py` + `~/.gemini/config/hooks.json`
  2. `rules/GEMINI.apex.md`         -> `~/.gemini/config/GEMINI.md` (via idempotent HTML marker comments)
  3. `skills/*`                     -> `~/.gemini/config/skills/{apex-*,karpathy-guidelines,concise,obscura-fetch}/`
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
CONFIG_DIR = Path.home() / ".gemini" / "config"

HOOK_SCRIPT_NAME = "apex_reasoning_hook.py"
HOOK_SCRIPT_SRC = REPO_ROOT / "hooks" / HOOK_SCRIPT_NAME
HOOK_SCRIPT_DST = CONFIG_DIR / HOOK_SCRIPT_NAME
HOOKS_JSON_PATH = CONFIG_DIR / "hooks.json"

RULES_SRC = REPO_ROOT / "rules" / "GEMINI.apex.md"
GEMINI_MD_PATH = CONFIG_DIR / "GEMINI.md"

SKILLS_SRC_ROOT = REPO_ROOT / "skills"
SKILLS_DST_ROOT = CONFIG_DIR / "skills"
SKILL_NAMES = ["apex-think", "apex-exec", "apex-architect", "apex-orchestrate", "karpathy-guidelines", "concise", "obscura-fetch"]

HOOK_KEY = "apex-reasoning-booster"
BEGIN_MARKER = "<!-- BEGIN AGY-ARSENAL: APEX -->"
END_MARKER = "<!-- END AGY-ARSENAL: APEX -->"
MARKER_BLOCK_RE = re.compile(
    r"<!-- BEGIN AGY-ARSENAL:[^>]+-->[\s\S]*?<!-- END AGY-ARSENAL:[^>]+-->",
    re.MULTILINE,
)


def resolve_python_cmd() -> str:
    """Return a portable Python 3 command for the current OS without hardcoded user paths."""
    if platform.system() == "Windows":
        found = shutil.which("python")
        if found and "windowsapps" not in found.lower():
            return "python"
    else:
        if shutil.which("python3"):
            return "python3"
    if sys.executable:
        return sys.executable
    return "python" if platform.system() == "Windows" else "python3"


def build_hook_entry(mode: str) -> dict:
    """Build the `hooks.json` block using a relative script path (cwd is hooks.json dir)."""
    py_cmd = resolve_python_cmd()
    py_str = f'"{py_cmd}"' if " " in py_cmd else py_cmd
    script_rel = f"./{HOOK_SCRIPT_NAME}"

    entry: dict = {
        "enabled": True,
        "PreInvocation": [
            {
                "type": "command",
                "command": f"{py_str} {script_rel} --event pre",
                "timeout": 10,
            }
        ],
    }
    if mode == "split-plane":
        entry["Stop"] = [
            {
                "type": "command",
                "command": f"{py_str} {script_rel} --event stop",
                "timeout": 10,
            }
        ]
    return entry


def install_hook(mode: str) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(HOOK_SCRIPT_SRC, HOOK_SCRIPT_DST)
    if platform.system() != "Windows":
        os.chmod(HOOK_SCRIPT_DST, 0o755)

    for legacy_hook in CONFIG_DIR.glob("*_reasoning_hook.py"):
        if legacy_hook.name != HOOK_SCRIPT_NAME:
            legacy_hook.unlink()
            print(f"  [OK] Removed legacy hook script {legacy_hook.name}")

    hooks_data: dict = {}
    if HOOKS_JSON_PATH.is_file():
        try:
            hooks_data = json.loads(HOOKS_JSON_PATH.read_text(encoding="utf-8"))
            if not isinstance(hooks_data, dict):
                hooks_data = {}
        except Exception as e:
            print(f"  [WARN] Could not parse existing hooks.json ({e}); backing up.")
            shutil.copy2(HOOKS_JSON_PATH, HOOKS_JSON_PATH.with_suffix(".json.bak"))
            hooks_data = {}

    for old_key in [k for k in hooks_data if k.endswith("-reasoning-booster") and k != HOOK_KEY]:
        del hooks_data[old_key]
        print(f"  [OK] Removed legacy hook key `{old_key}` from {HOOKS_JSON_PATH}")

    hooks_data[HOOK_KEY] = build_hook_entry(mode)
    HOOKS_JSON_PATH.write_text(json.dumps(hooks_data, indent=2) + "\n", encoding="utf-8")
    print(f"  [OK] Installed hook `{HOOK_KEY}` (mode={mode}) in {HOOKS_JSON_PATH}")


def install_rules() -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    rule_block = RULES_SRC.read_text(encoding="utf-8").strip()

    if not GEMINI_MD_PATH.is_file():
        content = rule_block + "\n"
        GEMINI_MD_PATH.write_text(content, encoding="utf-8")
        print(f"  [OK] Created {GEMINI_MD_PATH} with Apex rules ({len(content.encode('utf-8'))} bytes)")
        return

    existing = GEMINI_MD_PATH.read_text(encoding="utf-8")
    if MARKER_BLOCK_RE.search(existing):
        updated = MARKER_BLOCK_RE.sub(lambda _: rule_block, existing, count=1).rstrip() + "\n"
    else:
        updated = existing.rstrip() + "\n\n" + rule_block + "\n"

    byte_len = len(updated.encode("utf-8"))
    if byte_len > 24000:
        print(f"  [WARN] {GEMINI_MD_PATH} is {byte_len} bytes (> 24,000 byte truncation limit)!")
    GEMINI_MD_PATH.write_text(updated, encoding="utf-8")
    print(f"  [OK] Merged Apex rules into {GEMINI_MD_PATH} ({byte_len} bytes)")


def install_skill() -> None:
    for sname in SKILL_NAMES:
        src_dir = SKILLS_SRC_ROOT / sname
        dst_dir = SKILLS_DST_ROOT / sname
        if not src_dir.is_dir():
            continue
        if dst_dir.is_symlink():
            dst_dir.unlink()
        elif dst_dir.exists():
            shutil.rmtree(dst_dir)
        shutil.copytree(src_dir, dst_dir)
        if platform.system() != "Windows":
            scripts_dir = dst_dir / "scripts"
            if scripts_dir.is_dir():
                for script in list(scripts_dir.rglob("*.py")) + list(scripts_dir.rglob("*.sh")):
                    os.chmod(script, 0o755)
        print(f"  [OK] Installed slash-command skill `/{sname}` to {dst_dir}")


def uninstall_all() -> None:
    print("Uninstalling `agy-arsenal` from ~/.gemini/config/...")
    if HOOKS_JSON_PATH.is_file():
        try:
            hooks_data = json.loads(HOOKS_JSON_PATH.read_text(encoding="utf-8"))
            if isinstance(hooks_data, dict):
                removed = [k for k in hooks_data if k.endswith("-reasoning-booster")]
                for k in removed:
                    del hooks_data[k]
                if removed:
                    HOOKS_JSON_PATH.write_text(json.dumps(hooks_data, indent=2) + "\n", encoding="utf-8")
                    print(f"  [OK] Removed {', '.join(removed)} from {HOOKS_JSON_PATH}")
        except Exception as e:
            print(f"  [WARN] Failed to update {HOOKS_JSON_PATH}: {e}")

    for hook_file in CONFIG_DIR.glob("*_reasoning_hook.py"):
        hook_file.unlink()
        print(f"  [OK] Removed {hook_file}")

    if GEMINI_MD_PATH.is_file():
        existing = GEMINI_MD_PATH.read_text(encoding="utf-8")
        if MARKER_BLOCK_RE.search(existing):
            cleaned = MARKER_BLOCK_RE.sub("", existing, count=1).strip() + "\n"
            GEMINI_MD_PATH.write_text(cleaned, encoding="utf-8")
            print(f"  [OK] Removed Apex rule block from {GEMINI_MD_PATH}")

    for sname in SKILL_NAMES:
        dst_dir = SKILLS_DST_ROOT / sname
        if dst_dir.is_symlink():
            dst_dir.unlink()
            print(f"  [OK] Removed skill symlink {dst_dir}")
        elif dst_dir.exists():
            shutil.rmtree(dst_dir)
            print(f"  [OK] Removed skill directory {dst_dir}")

    print("Uninstall complete.")


def print_status() -> None:
    print("=== agy-arsenal Installation Status ===")
    print(f"Target Config Dir : {CONFIG_DIR}")
    print(f"Hook Script       : {'INSTALLED' if HOOK_SCRIPT_DST.is_file() else 'MISSING'} ({HOOK_SCRIPT_DST})")

    hook_mode = "NOT REGISTERED"
    if HOOKS_JSON_PATH.is_file():
        try:
            hooks_data = json.loads(HOOKS_JSON_PATH.read_text(encoding="utf-8"))
            entry = hooks_data.get(HOOK_KEY)
            if isinstance(entry, dict):
                if not entry.get("enabled", True):
                    hook_mode = "DISABLED"
                elif "Stop" in entry and "PreInvocation" in entry:
                    hook_mode = "ACTIVE (split-plane: PreInvocation + Stop Guard)"
                elif "PreInvocation" in entry:
                    hook_mode = "ACTIVE (smart-pre: Adaptive PreInvocation)"
        except Exception:
            hook_mode = "ERROR READING hooks.json"
    print(f"hooks.json Status : {hook_mode}")

    rules_installed = False
    if GEMINI_MD_PATH.is_file():
        text = GEMINI_MD_PATH.read_text(encoding="utf-8")
        rules_installed = BEGIN_MARKER in text and END_MARKER in text
    print(f"GEMINI.md Rules   : {'INSTALLED' if rules_installed else 'MISSING'} ({GEMINI_MD_PATH})")
    for sname in SKILL_NAMES:
        sfile = SKILLS_DST_ROOT / sname / "SKILL.md"
        print(f"Slash Skill /{sname:<19}: {'INSTALLED' if sfile.is_file() else 'MISSING'} ({sfile.parent})")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Install, update, inspect, or remove `agy-arsenal` (Apex skills & worker hook)."
    )
    parser.add_argument(
        "--mode",
        choices=["smart-pre", "split-plane"],
        default="smart-pre",
        help=(
            "Hook enforcement mode: 'smart-pre' (Recommended default: Adaptive PreInvocation hook) "
            "or 'split-plane' (adds Stop hook blocking unverified code edits)."
        ),
    )
    parser.add_argument("--status", action="store_true", help="Show current installation status")
    parser.add_argument("--uninstall", action="store_true", help="Cleanly remove agy-arsenal from ~/.gemini/config")
    args = parser.parse_args()

    if args.status:
        print_status()
        return

    if args.uninstall:
        uninstall_all()
        return

    print(f"Installing `agy-arsenal` (mode={args.mode}) into {CONFIG_DIR}...")
    install_hook(args.mode)
    install_rules()
    install_skill()

    print("\nVerifying installed hook & orchestrator helper with self-test...")
    subprocess.run([sys.executable, str(HOOK_SCRIPT_DST), "--self-test"], check=True)
    orch_ctl = SKILLS_DST_ROOT / "apex-orchestrate" / "scripts" / "orch_ctl.py"
    if orch_ctl.is_file():
        subprocess.run([sys.executable, str(orch_ctl), "--help"], check=True, stdout=subprocess.DEVNULL)
    print("\nDone! Your Antigravity setup is now upgraded.")
    print_status()


if __name__ == "__main__":
    main()
