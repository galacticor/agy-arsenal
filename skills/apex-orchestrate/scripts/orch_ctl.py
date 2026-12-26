#!/usr/bin/env python3
"""Deterministic Git merge-back, scope guard, and log firewall for `/apex-orchestrate`."""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

SENSITIVE_PATH_RE = re.compile(
    r"(?:^|/)(?:auth|security|crypto|secret|token|perm|rbac|acl|oauth|jwt|session|"
    r"schema|migrat|alembic|prisma|sql|\.env|\.github/workflows)(?:$|/|_|-|\.)",
    re.IGNORECASE,
)
TEST_FILE_RE = re.compile(r"(?:^|/)(?:tests?/|test_[^/]+|[^/]+_test\.|[^/]+\.(?:test|spec)\.)", re.IGNORECASE)
ASSERT_RE = re.compile(r"\b(?:assert|pytest\.raises|expect\s*\(|\.should\b)")
SKIP_ADD_RE = re.compile(r"\b(?:pytest\.mark\.skip|pytest\.skip\s*\(|unittest\.skip|xfail|\.skip\s*\()")
DIFF_EXCLUDE_PATHSPECS = [
    ":(exclude,glob)graphify-out/**",
    ":(exclude,glob)**/graphify-out/**",
    ":(exclude,glob)dist/**",
    ":(exclude,glob)**/dist/**",
    ":(exclude,glob)*.generated.ts",
    ":(exclude,glob)**/*.generated.ts",
    ":(exclude,glob)package-lock.json",
    ":(exclude,glob)**/package-lock.json",
    ":(exclude,glob)uv.lock",
    ":(exclude,glob)**/uv.lock",
]


def _run_git(cwd: Path, args: list[str], env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        text=True,
        capture_output=True,
        shell=False,
        env=env,
    )


def _repo_roots(cwd: Path) -> tuple[bool, Path, Path]:
    """Return (is_git, work_root, common_root) safely across main repos and linked worktrees."""
    res = _run_git(cwd, ["rev-parse", "--show-toplevel"])
    if res.returncode != 0 or not res.stdout.strip():
        resolved = cwd.resolve()
        return False, resolved, resolved
    work_root = Path(res.stdout.strip()).resolve()
    common_root = work_root
    common_res = _run_git(work_root, ["rev-parse", "--git-common-dir"])
    if common_res.returncode == 0 and common_res.stdout.strip():
        cpath = Path(common_res.stdout.strip())
        cpath = (work_root / cpath).resolve() if not cpath.is_absolute() else cpath.resolve()
        if cpath.name == ".git":
            common_root = cpath.parent
    return True, work_root, common_root


def _repo_root(cwd: Path) -> tuple[bool, Path]:
    is_git, work_root, _ = _repo_roots(cwd)
    return is_git, work_root


def _state_dir(root: Path, run_id: str) -> Path:
    return root / ".apex-orch" / run_id


def _resolve_state_dir(work_root: Path, common_root: Path, run_id: str) -> Path:
    local_sdir = work_root / ".apex-orch" / run_id
    common_sdir = common_root / ".apex-orch" / run_id
    if local_sdir.exists() and not common_sdir.exists():
        return local_sdir
    return common_sdir


def _load_state(sdir: Path) -> dict:
    state_file = sdir / "state.json"
    if state_file.is_file():
        return json.loads(state_file.read_text(encoding="utf-8"))
    return {}


def _save_state(sdir: Path, state: dict) -> None:
    sdir.mkdir(parents=True, exist_ok=True)
    (sdir / "state.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def _resolve_argv(argv: list[str]) -> list[str]:
    if not argv:
        return []
    exe = shutil.which(argv[0]) or argv[0]
    return [exe, *argv[1:]]


def _parse_cmd_str(cmd_str: str) -> list[str]:
    raw = shlex.split(cmd_str, posix=(os.name != "nt"))
    if os.name == "nt":
        raw = [t[1:-1] if len(t) >= 2 and t[0] == t[-1] and t[0] in ('"', "'") else t for t in raw]
    return _resolve_argv(raw)


def _ensure_git_exclude(root: Path) -> None:
    res = _run_git(root, ["rev-parse", "--git-common-dir"])
    if res.returncode != 0 or not res.stdout.strip():
        return
    git_dir = Path(res.stdout.strip())
    if not git_dir.is_absolute():
        git_dir = (root / git_dir).resolve()
    exclude_file = git_dir / "info" / "exclude"
    exclude_file.parent.mkdir(parents=True, exist_ok=True)
    existing = exclude_file.read_text(encoding="utf-8") if exclude_file.is_file() else ""
    lines = [ln.strip() for ln in existing.splitlines()]
    if ".apex-orch/" not in lines:
        sep = "\n" if existing and not existing.endswith("\n") else ""
        exclude_file.write_text(existing + sep + ".apex-orch/\n", encoding="utf-8")


def _norm_rel(path: str) -> str:
    norm = path.replace("\\", "/").strip().strip('"')
    while norm.startswith("./"):
        norm = norm[2:]
    return norm.strip("/")


def _matches_prefix(path: str, prefixes: list[str]) -> bool:
    norm = _norm_rel(path)
    for prefix in prefixes:
        p = _norm_rel(prefix)
        if not p:
            continue
        if norm == p or norm.startswith(p + "/"):
            return True
    return False


def _matches_owned(path: str, owned_prefixes: list[str]) -> bool:
    return _matches_prefix(path, owned_prefixes)


def _is_ignored_artifact(path: str) -> bool:
    parts = _norm_rel(path).split("/")
    return _matches_prefix(path, [".apex-orch", ".pytest_cache"]) or "__pycache__" in parts


def _dirty_paths(work_root: Path) -> list[str]:
    res = _run_git(work_root, ["status", "--porcelain", "-uall"])
    if res.returncode != 0:
        return []
    paths: list[str] = []
    for ln in res.stdout.splitlines():
        if len(ln) < 4:
            continue
        entry = ln[3:].strip()
        if " -> " in entry:
            old_p, new_p = entry.split(" -> ", 1)
            for candidate in (old_p, new_p):
                norm = _norm_rel(candidate)
                if norm and not _is_ignored_artifact(norm):
                    paths.append(norm)
        else:
            norm = _norm_rel(entry)
            if norm and not _is_ignored_artifact(norm):
                paths.append(norm)
    return sorted(set(paths))


def cmd_init(args: argparse.Namespace) -> int:
    is_git, work_root, common_root = _repo_roots(Path.cwd())
    base_sha = ""
    dirty_files: list[str] = []

    if is_git:
        head = _run_git(work_root, ["rev-parse", "HEAD"])
        if head.returncode == 0:
            base_sha = head.stdout.strip()
        status = _run_git(work_root, ["status", "--porcelain"])
        if status.returncode == 0:
            dirty_files = [ln for ln in status.stdout.splitlines() if ln.strip()]
        _ensure_git_exclude(work_root)

    sdir = _state_dir(common_root, args.run_id)
    (sdir / "tasks").mkdir(parents=True, exist_ok=True)

    spec_content = ""
    if args.spec_file:
        spec_content = Path(args.spec_file).read_text(encoding="utf-8")
    elif args.spec_text:
        spec_content = args.spec_text
    (sdir / "spec.md").write_text(spec_content, encoding="utf-8")

    state = {
        "run_id": args.run_id,
        "is_git": is_git,
        "risk_tier": args.risk_tier,
        "base_sha": base_sha,
        "dirty_tracked_files": dirty_files,
        "integrated_refs": [],
        "integrated_tasks": {},
        "worker_retries": {},
        "repair_rounds": 0,
        "verifier_cycles": 0,
        "max_worker_retries": args.max_worker_retries,
        "max_repair_rounds": args.max_repair_rounds,
        "max_verifier_cycles": args.max_verifier_cycles,
    }
    _save_state(sdir, state)

    out = {
        "is_git": is_git,
        "risk_tier": args.risk_tier,
        "base_sha": base_sha,
        "dirty_tracked_files": dirty_files,
        "scratch_dir": f".apex-orch/{args.run_id}",
        "limits": {
            "max_worker_retries": args.max_worker_retries,
            "max_repair_rounds": args.max_repair_rounds,
            "max_verifier_cycles": args.max_verifier_cycles,
        },
    }
    print(json.dumps(out))
    return 0


def _integrate_one(
    root: Path,
    sdir: Path,
    state: dict,
    task_id: str,
    ref: str,
    owned_list: list[str],
    forbidden_list: list[str],
) -> tuple[int, dict]:
    base_sha = state.get("base_sha", "")
    ref_res = _run_git(root, ["rev-parse", "--verify", ref])
    if ref_res.returncode != 0:
        return 1, {"status": "error", "task_id": task_id, "message": f"Invalid ref: {ref}"}
    resolved_sha = ref_res.stdout.strip()

    diff_range = f"{base_sha}..{resolved_sha}" if base_sha else f"{resolved_sha}~1..{resolved_sha}"
    touched_res = _run_git(root, ["diff", "--name-only", diff_range])
    if touched_res.returncode != 0:
        return 1, {"status": "error", "task_id": task_id, "message": touched_res.stderr.strip()}
    touched = [_norm_rel(ln) for ln in touched_res.stdout.splitlines() if ln.strip()]

    integrated_tasks = state.setdefault("integrated_tasks", {})
    if integrated_tasks.get(task_id) == resolved_sha:
        return 0, {"status": "already_integrated", "task_id": task_id, "ref": resolved_sha, "touched_files": touched}

    forbidden_hits = [f for f in touched if _matches_prefix(f, forbidden_list)] if forbidden_list else []
    unauthorized = [f for f in touched if not _matches_owned(f, owned_list)]
    if forbidden_hits or unauthorized:
        payload: dict = {"status": "scope_violation", "task_id": task_id, "unauthorized_files": unauthorized}
        if forbidden_hits:
            payload["must_not_touch_violations"] = forbidden_hits
        return 1, payload

    if touched:
        cp = _run_git(root, ["cherry-pick", "--no-commit", diff_range if base_sha else resolved_sha])
        if cp.returncode != 0:
            conf_res = _run_git(root, ["diff", "--name-only", "--diff-filter=U"])
            conflicts = [_norm_rel(ln) for ln in conf_res.stdout.splitlines() if ln.strip()]
            _run_git(root, ["cherry-pick", "--abort"])
            _run_git(root, ["reset", "HEAD"])
            return 1, {"status": "conflict", "task_id": task_id, "conflicting_files": conflicts}

        _run_git(root, ["reset", "HEAD"])
        existing_touched = [f for f in touched if (root / f).exists()]
        if existing_touched:
            _run_git(root, ["add", "-N", "--", *existing_touched])

    refs = state.setdefault("integrated_refs", [])
    for candidate_ref in (ref, f"apex/{state.get('run_id', '')}/{task_id}"):
        if candidate_ref and candidate_ref not in refs:
            refs.append(candidate_ref)
    integrated_tasks[task_id] = resolved_sha
    _save_state(sdir, state)
    return 0, {"status": "integrated", "task_id": task_id, "ref": resolved_sha, "touched_files": touched}


def cmd_integrate(args: argparse.Namespace) -> int:
    is_git, work_root, common_root = _repo_roots(Path.cwd())
    if not is_git:
        print(json.dumps({"status": "error", "message": "Not inside a Git repository"}))
        return 1

    sdir = _resolve_state_dir(work_root, common_root, args.run_id)
    state = _load_state(sdir)
    owned_list = [p.strip() for p in args.owned.split(",") if p.strip()]
    forbidden_list = [p.strip() for p in (args.must_not_touch or "").split(",") if p.strip()]
    code, payload = _integrate_one(work_root, sdir, state, args.task_id, args.ref, owned_list, forbidden_list)
    print(json.dumps(payload))
    return code


def _load_briefs(sdir: Path) -> list[dict]:
    tdir = sdir / "tasks"
    if not tdir.is_dir():
        return []
    briefs: list[dict] = []
    for bf in sorted(tdir.glob("*.brief.json")):
        briefs.append(json.loads(bf.read_text(encoding="utf-8")))
    briefs.sort(key=lambda b: str(b.get("task_id", "")))
    return briefs


def _snapshot_worktree_tree(root: Path, sdir: Path) -> str:
    """Capture a read-only Git tree SHA of the current worktree without mutating .git/index."""
    tmp_idx = sdir / ".tmp_snapshot.index"
    if tmp_idx.exists():
        tmp_idx.unlink()
    env = dict(os.environ)
    env["GIT_INDEX_FILE"] = str(tmp_idx)
    try:
        rt = _run_git(root, ["read-tree", "HEAD"], env=env)
        if rt.returncode != 0:
            return ""
        dirty = _dirty_paths(root)
        if dirty:
            _run_git(root, ["add", "-A", "--", *dirty], env=env)
        wt = _run_git(root, ["write-tree"], env=env)
        return wt.stdout.strip() if wt.returncode == 0 else ""
    finally:
        if tmp_idx.exists():
            tmp_idx.unlink()


def _detect_venv_bins(work_root: Path, common_root: Path) -> list[Path]:
    bins: list[Path] = []
    for base in dict.fromkeys([work_root, common_root]):
        for vdir in (".venv", "venv"):
            for sub in ("Scripts", "bin"):
                cand = base / vdir / sub
                if cand.is_dir():
                    bins.append(cand)
    return bins


def _check_cmd_executable(cmd_str: str, work_root: Path, venv_bins: list[Path]) -> dict:
    raw = shlex.split(cmd_str, posix=(os.name != "nt"))
    if os.name == "nt":
        raw = [t[1:-1] if len(t) >= 2 and t[0] == t[-1] and t[0] in ('"', "'") else t for t in raw]
    if not raw:
        return {"ok": False, "executable": "", "reason": "empty_command"}
    exe = raw[0]
    p = Path(exe)
    if p.is_file():
        return {"ok": True, "executable": exe, "resolved": str(p.resolve())}
    rel_p = work_root / exe
    if rel_p.is_file():
        return {"ok": True, "executable": exe, "resolved": str(rel_p.resolve())}
    found = shutil.which(exe)
    if found:
        return {"ok": True, "executable": exe, "resolved": found}
    for vbin in venv_bins:
        vfound = shutil.which(exe, path=str(vbin))
        if vfound:
            return {
                "ok": False,
                "executable": exe,
                "reason": "not_on_path_found_in_venv",
                "suggested_executable": vfound,
            }
    return {"ok": False, "executable": exe, "reason": "executable_not_found"}


def cmd_preflight(args: argparse.Namespace) -> int:
    _, work_root, common_root = _repo_roots(Path.cwd())
    sdir = _resolve_state_dir(work_root, common_root, args.run_id)
    briefs = _load_briefs(sdir)
    venv_bins = _detect_venv_bins(work_root, common_root)

    checked: list[dict] = []
    missing: list[dict] = []

    for brief in briefs:
        tid = str(brief.get("task_id", ""))
        done_cmd = str(brief.get("done_cmd", "")).strip()
        res = _check_cmd_executable(done_cmd, work_root, venv_bins)
        entry = {"task_id": tid, "cmd": done_cmd, **res}
        checked.append(entry)
        if not res["ok"]:
            missing.append(entry)

    if args.gate_cmd:
        gate_cmd = args.gate_cmd.strip()
        res = _check_cmd_executable(gate_cmd, work_root, venv_bins)
        entry = {"task_id": "__gate__", "cmd": gate_cmd, **res}
        checked.append(entry)
        if not res["ok"]:
            missing.append(entry)

    out = {
        "status": "preflight_failed" if missing else "ok",
        "briefs_checked": len(briefs),
        "venv_bins": [str(b) for b in venv_bins],
        "missing": missing,
    }
    print(json.dumps(out))
    return 1 if missing else 0


def _run_gate(
    root: Path,
    is_git: bool,
    sdir: Path,
    state: dict,
    raw_cmd: list[str],
    patch_diff: bool = False,
) -> tuple[int, dict, str]:
    sdir.mkdir(parents=True, exist_ok=True)
    cmd = raw_cmd[1:] if raw_cmd and raw_cmd[0] == "--" else list(raw_cmd)
    if not cmd:
        return 1, {"status": "error", "message": "No gate command provided"}, ""

    resolved_cmd = _resolve_argv(cmd)
    try:
        proc = subprocess.run(
            resolved_cmd,
            cwd=str(root),
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            shell=False,
        )
        out_text = proc.stdout or ""
        rc = proc.returncode
    except FileNotFoundError as exc:
        out_text = f"Command not found: {cmd[0]} ({exc})\n"
        rc = 127

    log_path = sdir / "gate.log"
    log_path.write_text(out_text, encoding="utf-8")

    diff_stat = ""
    diff_text = ""
    diff_path = sdir / "combined.diff"
    patch_diff_path_rel = ""
    pre_repair_tree = str(state.get("pre_repair_tree", "")).strip()
    want_patch = patch_diff or (bool(pre_repair_tree) and int(state.get("verifier_cycles", 0)) > 0)

    if is_git:
        all_owned: list[str] = []
        for brief in _load_briefs(sdir):
            all_owned.extend(brief.get("owns", []))
        if all_owned:
            untracked_owned = [
                f for f in _dirty_paths(root) if _matches_owned(f, all_owned) and (root / f).exists()
            ]
            if untracked_owned:
                _run_git(root, ["add", "-N", "--", *untracked_owned])
        stat_res = _run_git(root, ["diff", "--stat", "HEAD"])
        diff_stat = stat_res.stdout.strip()
        diff_res = _run_git(root, ["diff", "HEAD", "--", ".", *DIFF_EXCLUDE_PATHSPECS])
        diff_text = diff_res.stdout or ""
        diff_path.write_text(diff_text, encoding="utf-8")

        if want_patch:
            patch_base = pre_repair_tree or "HEAD"
            patch_res = _run_git(root, ["diff", patch_base, "--", ".", *DIFF_EXCLUDE_PATHSPECS])
            patch_text = patch_res.stdout or ""
            (sdir / "patch.diff").write_text(patch_text, encoding="utf-8")
            patch_diff_path_rel = f".apex-orch/{state.get('run_id', sdir.name)}/patch.diff"
    else:
        diff_path.write_text("", encoding="utf-8")

    tail = ""
    if rc != 0 and out_text:
        lines = out_text.splitlines()
        tail = "\n".join(lines[-40:])
        if len(tail) > 1500:
            tail = tail[-1500:]

    run_id = state.get("run_id", sdir.name)
    out = {
        "exit_code": rc,
        "diff_stat": diff_stat[:500],
        "log_path": f".apex-orch/{run_id}/gate.log",
        "diff_path": f".apex-orch/{run_id}/combined.diff",
        "repair_rounds": state.get("repair_rounds", 0),
        "max_repair_rounds": state.get("max_repair_rounds", 2),
        "tail": tail,
    }
    if patch_diff_path_rel:
        out["patch_diff_path"] = patch_diff_path_rel
    if len(json.dumps(out)) > 2500:
        out["tail"] = out["tail"][-800:]
    return rc, out, diff_text


def cmd_gate(args: argparse.Namespace) -> int:
    is_git, work_root, common_root = _repo_roots(Path.cwd())
    sdir = _resolve_state_dir(work_root, common_root, args.run_id)
    state = _load_state(sdir)
    if not state:
        state = {"run_id": args.run_id}
    rc, out, _ = _run_gate(work_root, is_git, sdir, state, args.cmd, patch_diff=args.patch_diff)
    print(json.dumps(out))
    return rc


def _write_worker_result(sdir: Path, payload: dict) -> None:
    tdir = sdir / "tasks"
    tdir.mkdir(parents=True, exist_ok=True)
    task_id = payload["task_id"]
    (tdir / f"{task_id}.result.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def cmd_worker_finish(args: argparse.Namespace) -> int:
    is_git, work_root, common_root = _repo_roots(Path.cwd())
    sdir = _resolve_state_dir(work_root, common_root, args.run_id)
    brief_file = sdir / "tasks" / f"{args.task_id}.brief.json"
    if not brief_file.is_file():
        print(json.dumps({"status": "error", "message": f"Missing brief: {brief_file}"}))
        return 1

    brief = json.loads(brief_file.read_text(encoding="utf-8"))
    state = _load_state(sdir)
    base_sha = state.get("base_sha", "")
    owns = [str(p).strip() for p in brief.get("owns", []) if str(p).strip()]
    forbidden = [str(p).strip() for p in brief.get("must_not_touch", []) if str(p).strip()]
    done_cmd = str(brief.get("done_cmd", "")).strip()
    if not done_cmd:
        print(json.dumps({"status": "error", "message": f"Empty done_cmd in {brief_file.name}"}))
        return 1

    mode = args.mode
    branch_name = f"apex/{args.run_id}/{args.task_id}" if mode == "share" else None

    if mode == "share":
        if not is_git:
            print(json.dumps({"status": "error", "message": "share mode requires a Git repository"}))
            return 1
        _ensure_git_exclude(work_root)
        dirty_now = _dirty_paths(work_root)
        committed_now: list[str] = []
        if base_sha:
            c_res = _run_git(work_root, ["diff", "--name-only", f"{base_sha}..HEAD"])
            if c_res.returncode == 0:
                committed_now = [_norm_rel(ln) for ln in c_res.stdout.splitlines() if ln.strip()]
        candidate_touched = sorted(set(dirty_now + committed_now))
        forb_hits = [f for f in candidate_touched if _matches_prefix(f, forbidden)] if forbidden else []
        unauth_hits = [f for f in candidate_touched if not _matches_owned(f, owns)]
        if forb_hits or unauth_hits:
            res_payload = {
                "task_id": args.task_id,
                "mode": mode,
                "branch": branch_name,
                "head_sha": None,
                "files_touched": candidate_touched,
                "checks_run": [],
                "hypotheses_falsified": [],
                "status": "FAIL",
            }
            _write_worker_result(sdir, res_payload)
            err: dict = {
                "status": "scope_violation",
                "task_id": args.task_id,
                "unauthorized_files": unauth_hits,
            }
            if forb_hits:
                err["must_not_touch_violations"] = forb_hits
            print(json.dumps(err))
            return 1

    argv = _parse_cmd_str(done_cmd)
    try:
        proc = subprocess.run(
            argv,
            cwd=str(work_root),
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=args.timeout,
            shell=False,
        )
        cmd_out = proc.stdout or ""
        rc = proc.returncode
    except subprocess.TimeoutExpired as exc:
        cmd_out = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
        cmd_out += f"\nTIMEOUT after {args.timeout}s"
        rc = 124
    except FileNotFoundError as exc:
        cmd_out = f"Command not found: {argv[0] if argv else done_cmd} ({exc})"
        rc = 127

    if rc != 0:
        touched_fail = [f for f in _dirty_paths(work_root) if _matches_owned(f, owns)] if is_git else []
        fail_payload = {
            "task_id": args.task_id,
            "mode": mode,
            "branch": branch_name,
            "head_sha": None,
            "files_touched": touched_fail,
            "checks_run": [{"cmd": done_cmd, "exit_code": rc}],
            "hypotheses_falsified": [],
            "status": "FAIL",
        }
        _write_worker_result(sdir, fail_payload)
        tail = "\n".join(cmd_out.splitlines()[-30:])[-1200:] if cmd_out else ""
        print(json.dumps({"status": "done_cmd_failed", "task_id": args.task_id, "exit_code": rc, "tail": tail}))
        return rc

    head_sha: str | None = None
    files_touched: list[str] = []

    if mode == "share" and is_git:
        cur_br = _run_git(work_root, ["rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip()
        if cur_br != branch_name and branch_name:
            co = _run_git(work_root, ["checkout", "-B", branch_name])
            if co.returncode != 0:
                print(json.dumps({"status": "error", "message": co.stderr.strip()}))
                return 1

        dirty_owned = [f for f in _dirty_paths(work_root) if _matches_owned(f, owns)]
        if dirty_owned:
            add_res = _run_git(work_root, ["add", "-A", "--", *dirty_owned])
            if add_res.returncode != 0:
                print(json.dumps({"status": "error", "message": add_res.stderr.strip()}))
                return 1

        staged = _run_git(work_root, ["diff", "--cached", "--name-only"]).stdout.strip()
        if staged:
            msg = f"apex({args.task_id}): {args.summary.strip() or 'complete task'}"
            cm = _run_git(work_root, ["commit", "-m", msg])
            if cm.returncode != 0:
                print(json.dumps({"status": "error", "message": cm.stderr.strip() or cm.stdout.strip()}))
                return 1

        leftover = _dirty_paths(work_root)
        if leftover:
            print(json.dumps({"status": "error", "message": "Uncommitted files remain", "files": leftover}))
            return 1

        head_sha = _run_git(work_root, ["rev-parse", "HEAD"]).stdout.strip() or None
        diff_rng = f"{base_sha}..HEAD" if base_sha else "HEAD~1..HEAD"
        ft_res = _run_git(work_root, ["diff", "--name-only", diff_rng])
        if ft_res.returncode == 0:
            files_touched = [_norm_rel(ln) for ln in ft_res.stdout.splitlines() if ln.strip()]
    elif is_git:
        files_touched = [f for f in _dirty_paths(work_root) if _matches_owned(f, owns)]

    pass_payload = {
        "task_id": args.task_id,
        "mode": mode,
        "branch": branch_name,
        "head_sha": head_sha,
        "files_touched": files_touched,
        "checks_run": [{"cmd": done_cmd, "exit_code": 0}],
        "hypotheses_falsified": [],
        "status": "PASS",
    }
    _write_worker_result(sdir, pass_payload)
    print(json.dumps(pass_payload))
    return 0


def _has_test_weakening(diff_text: str) -> bool:
    cur_file = ""
    in_test = False
    removed_asserts = 0
    added_asserts = 0

    def _flushed_weakened() -> bool:
        return in_test and removed_asserts > added_asserts

    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            if _flushed_weakened():
                return True
            removed_asserts = 0
            added_asserts = 0
            parts = line.split(" b/", 1)
            cur_file = _norm_rel(parts[1]) if len(parts) == 2 else ""
            in_test = bool(TEST_FILE_RE.search(cur_file))
        elif in_test:
            if line.startswith("-") and not line.startswith("---"):
                if ASSERT_RE.search(line[1:]):
                    removed_asserts += 1
            elif line.startswith("+") and not line.startswith("+++"):
                body = line[1:]
                if SKIP_ADD_RE.search(body):
                    return True
                if ASSERT_RE.search(body):
                    added_asserts += 1
    return _flushed_weakened()


def _eval_risk(
    root: Path,
    is_git: bool,
    state: dict,
    briefs: list[dict],
    diff_text: str,
) -> tuple[bool, int, list[str]]:
    reasons: list[str] = []
    if not is_git:
        reasons.append("non_git_workspace")
        return True, 0, reasons

    if int(state.get("risk_tier", 1)) != 0:
        reasons.append("risk_tier_nonzero")
    if int(state.get("repair_rounds", 0)) > 0:
        reasons.append("repair_rounds_nonzero")

    diff_loc = 0
    numstat = _run_git(root, ["diff", "--numstat", "HEAD"])
    if numstat.returncode == 0:
        for ln in numstat.stdout.splitlines():
            parts = ln.split("\t")
            if len(parts) >= 3:
                add_s, del_s = parts[0].strip(), parts[1].strip()
                if add_s == "-" or del_s == "-":
                    reasons.append("binary_file_touched")
                else:
                    diff_loc += int(add_s) + int(del_s)
    if diff_loc > 300:
        reasons.append(f"diff_loc_exceeded:{diff_loc}")

    names_res = _run_git(root, ["diff", "--name-only", "HEAD"])
    touched_files = [_norm_rel(ln) for ln in names_res.stdout.splitlines() if ln.strip()]
    if any(SENSITIVE_PATH_RE.search(f) for f in touched_files):
        reasons.append("sensitive_path_touched")

    allow_weakening = bool(briefs) and all(bool(b.get("allow_test_weakening", False)) for b in briefs)
    if not allow_weakening and _has_test_weakening(diff_text):
        reasons.append("test_assertion_or_skip_delta")

    deduped = list(dict.fromkeys(reasons))
    return bool(deduped), diff_loc, deduped


def cmd_execute(args: argparse.Namespace) -> int:
    is_git, work_root, common_root = _repo_roots(Path.cwd())
    sdir = _resolve_state_dir(work_root, common_root, args.run_id)
    state = _load_state(sdir)
    if not state:
        print(json.dumps({"status": "error", "message": f"Run '{args.run_id}' not initialized"}))
        return 1

    cmd = args.cmd[1:] if args.cmd and args.cmd[0] == "--" else list(args.cmd)
    if not cmd:
        print(json.dumps({"status": "error", "message": "No gate command provided"}))
        return 1

    briefs = _load_briefs(sdir)
    tdir = sdir / "tasks"
    missing_or_failed: list[dict] = []
    results_by_id: dict[str, dict] = {}

    for brief in briefs:
        tid = str(brief.get("task_id", ""))
        rf = tdir / f"{tid}.result.json"
        if not rf.is_file():
            missing_or_failed.append({"task_id": tid, "reason": "missing_result"})
            continue
        res_obj = json.loads(rf.read_text(encoding="utf-8"))
        results_by_id[tid] = res_obj
        if res_obj.get("status") != "PASS":
            missing_or_failed.append({"task_id": tid, "reason": f"status_{res_obj.get('status')}"})
        elif res_obj.get("mode") == "share" and not res_obj.get("head_sha"):
            missing_or_failed.append({"task_id": tid, "reason": "missing_head_sha"})

    if missing_or_failed:
        print(json.dumps({"status": "incomplete_wave", "phase": "2.5", "tasks": missing_or_failed}))
        return 1

    integrated_now: list[str] = []
    for brief in briefs:
        tid = str(brief.get("task_id", ""))
        res_obj = results_by_id[tid]
        if res_obj.get("mode") != "share":
            continue
        if not is_git:
            print(json.dumps({"status": "error", "phase": "2.5", "message": "Not inside a Git repository"}))
            return 1
        owns = [str(p).strip() for p in brief.get("owns", []) if str(p).strip()]
        forbidden = [str(p).strip() for p in brief.get("must_not_touch", []) if str(p).strip()]
        code, payload = _integrate_one(
            work_root, sdir, state, tid, str(res_obj["head_sha"]), owns, forbidden
        )
        if code != 0:
            payload["phase"] = "2.5"
            print(json.dumps(payload))
            return code
        integrated_now.append(tid)

    gate_rc, gate_out, diff_text = _run_gate(
        work_root, is_git, sdir, state, cmd, patch_diff=args.patch_diff
    )
    if gate_rc != 0:
        gate_out["status"] = "gate_failed"
        gate_out["phase"] = "3"
        gate_out["integrated_tasks"] = integrated_now
        print(json.dumps(gate_out))
        return gate_rc

    verifier_required, diff_loc, reasons = _eval_risk(work_root, is_git, state, briefs, diff_text)
    out = {
        "status": "ok",
        "phase": "4",
        "integrated_tasks": integrated_now,
        "exit_code": 0,
        "diff_loc": diff_loc,
        "diff_stat": gate_out["diff_stat"],
        "log_path": gate_out["log_path"],
        "diff_path": gate_out["diff_path"],
        "verifier_required": verifier_required,
        "verifier_reasons": reasons,
        "next_action": "run_apex_verifier" if verifier_required else "kill_all_and_cleanup",
    }
    if "patch_diff_path" in gate_out:
        out["patch_diff_path"] = gate_out["patch_diff_path"]
    print(json.dumps(out))
    return 0


def cmd_record(args: argparse.Namespace) -> int:
    is_git, work_root, common_root = _repo_roots(Path.cwd())
    sdir = _resolve_state_dir(work_root, common_root, args.run_id)
    state = _load_state(sdir)
    if not state:
        print(json.dumps({"status": "error", "message": f"Run '{args.run_id}' not initialized"}))
        return 1

    kind = args.kind
    if kind == "worker_retry":
        if not args.task_id:
            print(json.dumps({"status": "error", "message": "--task-id is required for worker_retry"}))
            return 1
        retries = state.setdefault("worker_retries", {})
        count = int(retries.get(args.task_id, 0)) + 1
        retries[args.task_id] = count
        limit = int(state.get("max_worker_retries", 1))
    elif kind == "repair_round":
        count = int(state.get("repair_rounds", 0)) + 1
        state["repair_rounds"] = count
        limit = int(state.get("max_repair_rounds", 2))
    elif kind == "verifier_cycle":
        count = int(state.get("verifier_cycles", 0)) + 1
        state["verifier_cycles"] = count
        limit = int(state.get("max_verifier_cycles", 1))
        if count <= limit and is_git:
            snap_tree = _snapshot_worktree_tree(work_root, sdir)
            if snap_tree:
                state["pre_repair_tree"] = snap_tree
    else:
        print(json.dumps({"status": "error", "message": f"Unknown kind: {kind}"}))
        return 1

    _save_state(sdir, state)
    exceeded = count > limit
    out = {
        "status": "cap_exceeded" if exceeded else "ok",
        "kind": kind,
        "count": count,
        "max": limit,
    }
    if args.task_id:
        out["task_id"] = args.task_id
    print(json.dumps(out))
    return 2 if exceeded else 0


def cmd_cleanup(args: argparse.Namespace) -> int:
    is_git, work_root, common_root = _repo_roots(Path.cwd())
    sdir = _resolve_state_dir(work_root, common_root, args.run_id)
    state = _load_state(sdir)

    if is_git:
        if args.rollback and not state.get("dirty_tracked_files"):
            _run_git(work_root, ["checkout", "--", "."])
            _run_git(work_root, ["clean", "-fd"])
        _run_git(work_root, ["worktree", "prune"])
        branches_to_delete = {
            ref for ref in state.get("integrated_refs", []) if ref.startswith(f"apex/{args.run_id}/")
        }
        br_res = _run_git(work_root, ["branch", "--list", f"apex/{args.run_id}/*"])
        if br_res.returncode == 0:
            for ln in br_res.stdout.splitlines():
                name = ln.strip().lstrip("* ").strip()
                if name.startswith(f"apex/{args.run_id}/"):
                    branches_to_delete.add(name)
        for ref in sorted(branches_to_delete):
            _run_git(work_root, ["branch", "-D", ref])

    if sdir.exists():
        shutil.rmtree(sdir)
    parent = sdir.parent
    if parent.exists() and not any(parent.iterdir()):
        parent.rmdir()

    print(json.dumps({"status": "cleaned", "run_id": args.run_id}))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Deterministic helper for /apex-orchestrate")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init")
    p_init.add_argument("--run-id", required=True)
    p_init.add_argument("--spec-text", default="")
    p_init.add_argument("--spec-file", default="")
    p_init.add_argument("--risk-tier", type=int, choices=[0, 1], default=1)
    p_init.add_argument("--max-worker-retries", type=int, default=1)
    p_init.add_argument("--max-repair-rounds", type=int, default=2)
    p_init.add_argument("--max-verifier-cycles", type=int, default=1)

    p_int = sub.add_parser("integrate")
    p_int.add_argument("--run-id", required=True)
    p_int.add_argument("--task-id", required=True)
    p_int.add_argument("--ref", required=True)
    p_int.add_argument("--owned", required=True)
    p_int.add_argument("--must-not-touch", default="")

    p_pre = sub.add_parser("preflight")
    p_pre.add_argument("--run-id", required=True)
    p_pre.add_argument("--gate-cmd", default="")

    p_gate = sub.add_parser("gate")
    p_gate.add_argument("--run-id", required=True)
    p_gate.add_argument("--patch-diff", action="store_true")
    p_gate.add_argument("cmd", nargs=argparse.REMAINDER)

    p_wf = sub.add_parser("worker-finish")
    p_wf.add_argument("--run-id", required=True)
    p_wf.add_argument("--task-id", required=True)
    p_wf.add_argument("--mode", choices=["inherit", "share"], required=True)
    p_wf.add_argument("--summary", default="complete task")
    p_wf.add_argument("--timeout", type=int, default=180)

    p_exec = sub.add_parser("execute")
    p_exec.add_argument("--run-id", required=True)
    p_exec.add_argument("--patch-diff", action="store_true")
    p_exec.add_argument("cmd", nargs=argparse.REMAINDER)

    p_rec = sub.add_parser("record")
    p_rec.add_argument("--run-id", required=True)
    p_rec.add_argument("--kind", choices=["worker_retry", "repair_round", "verifier_cycle"], required=True)
    p_rec.add_argument("--task-id", default="")

    p_clean = sub.add_parser("cleanup")
    p_clean.add_argument("--run-id", required=True)
    p_clean.add_argument("--rollback", action="store_true")

    args = parser.parse_args()
    dispatch = {
        "init": cmd_init,
        "preflight": cmd_preflight,
        "integrate": cmd_integrate,
        "gate": cmd_gate,
        "worker-finish": cmd_worker_finish,
        "execute": cmd_execute,
        "record": cmd_record,
        "cleanup": cmd_cleanup,
    }
    fn = dispatch.get(args.command)
    return fn(args) if fn else 1


if __name__ == "__main__":
    sys.exit(main())
