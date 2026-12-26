import json
import subprocess
import sys
from pathlib import Path

ORCH_CTL = Path(__file__).resolve().parent.parent / "skills" / "apex-orchestrate" / "scripts" / "orch_ctl.py"


def _run_ctl(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(ORCH_CTL), *args],
        cwd=str(cwd),
        text=True,
        capture_output=True,
        shell=False,
    )


def _git(cwd: Path, *args: str) -> str:
    res = subprocess.run(["git", *args], cwd=str(cwd), text=True, capture_output=True, check=True)
    return res.stdout.strip()


def _init_repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Test User")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "src" / "locked.py").write_text("z = 0\n", encoding="utf-8")
    (tmp_path / "other.py").write_text("y = 2\n", encoding="utf-8")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "init")
    return tmp_path


def test_init_and_exclude_idempotent(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    res1 = _run_ctl(repo, "init", "--run-id", "r1", "--spec-text", "hello")
    assert res1.returncode == 0
    data = json.loads(res1.stdout)
    assert data["is_git"] is True
    assert data["dirty_tracked_files"] == []
    assert data["limits"] == {"max_worker_retries": 1, "max_repair_rounds": 2, "max_verifier_cycles": 1}

    res2 = _run_ctl(repo, "init", "--run-id", "r1", "--spec-text", "hello")
    assert res2.returncode == 0
    exclude = (repo / ".git" / "info" / "exclude").read_text(encoding="utf-8")
    assert exclude.count(".apex-orch/") == 1


def test_integrate_scope_firewall_windows_slashes_and_must_not_touch(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    _run_ctl(repo, "init", "--run-id", "r2", "--spec-text", "test")

    _git(repo, "checkout", "-b", "apex/r2/t1")
    (repo / "other.py").write_text("y = 99\n", encoding="utf-8")
    _git(repo, "add", "other.py")
    _git(repo, "commit", "-m", "bad")
    bad_sha = _git(repo, "rev-parse", "HEAD")

    _git(repo, "checkout", "-")
    res_bad = _run_ctl(repo, "integrate", "--run-id", "r2", "--task-id", "t1", "--ref", bad_sha, "--owned", "src/app.py")
    assert res_bad.returncode != 0
    assert json.loads(res_bad.stdout)["status"] == "scope_violation"

    # must-not-touch blocks edits even inside an owned parent folder
    _git(repo, "checkout", "-b", "apex/r2/t_locked")
    (repo / "src" / "locked.py").write_text("z = 5\n", encoding="utf-8")
    _git(repo, "add", "src/locked.py")
    _git(repo, "commit", "-m", "touch locked")
    locked_sha = _git(repo, "rev-parse", "HEAD")

    _git(repo, "checkout", "-")
    res_locked = _run_ctl(
        repo, "integrate", "--run-id", "r2", "--task-id", "t_locked",
        "--ref", locked_sha, "--owned", "src", "--must-not-touch", r"src\locked.py",
    )
    assert res_locked.returncode != 0
    locked_payload = json.loads(res_locked.stdout)
    assert locked_payload["status"] == "scope_violation"
    assert locked_payload["must_not_touch_violations"] == ["src/locked.py"]

    # Windows backslash owned path normalizes cleanly
    _git(repo, "checkout", "-b", "apex/r2/t2")
    (repo / "src" / "app.py").write_text("x = 42\n", encoding="utf-8")
    _git(repo, "add", "src/app.py")
    _git(repo, "commit", "-m", "good")
    good_sha = _git(repo, "rev-parse", "HEAD")

    _git(repo, "checkout", "-")
    res_good = _run_ctl(
        repo, "integrate", "--run-id", "r2", "--task-id", "t2",
        "--ref", good_sha, "--owned", r"src\app.py",
    )
    assert res_good.returncode == 0
    assert (repo / "src" / "app.py").read_text(encoding="utf-8") == "x = 42\n"


def test_record_enforces_hard_caps(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    _run_ctl(repo, "init", "--run-id", "r_caps", "--spec-text", "caps")

    # worker_retry cap = 1
    r1 = _run_ctl(repo, "record", "--run-id", "r_caps", "--kind", "worker_retry", "--task-id", "t1")
    assert r1.returncode == 0
    assert json.loads(r1.stdout)["status"] == "ok"
    r2 = _run_ctl(repo, "record", "--run-id", "r_caps", "--kind", "worker_retry", "--task-id", "t1")
    assert r2.returncode == 2
    assert json.loads(r2.stdout)["status"] == "cap_exceeded"

    # repair_round cap = 2
    assert _run_ctl(repo, "record", "--run-id", "r_caps", "--kind", "repair_round").returncode == 0
    assert _run_ctl(repo, "record", "--run-id", "r_caps", "--kind", "repair_round").returncode == 0
    r3 = _run_ctl(repo, "record", "--run-id", "r_caps", "--kind", "repair_round")
    assert r3.returncode == 2
    assert json.loads(r3.stdout)["status"] == "cap_exceeded"

    # verifier_cycle cap = 1
    assert _run_ctl(repo, "record", "--run-id", "r_caps", "--kind", "verifier_cycle").returncode == 0
    v2 = _run_ctl(repo, "record", "--run-id", "r_caps", "--kind", "verifier_cycle")
    assert v2.returncode == 2
    assert json.loads(v2.stdout)["status"] == "cap_exceeded"


def test_gate_caps_stdout(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    _run_ctl(repo, "init", "--run-id", "r3", "--spec-text", "gate")
    res = _run_ctl(repo, "gate", "--run-id", "r3", "--", sys.executable, "-c", "print('line\\n' * 200); raise SystemExit(1)")
    assert res.returncode == 1
    assert len(res.stdout) <= 2500
    data = json.loads(res.stdout)
    assert data["exit_code"] == 1
    assert data["repair_rounds"] == 0
    assert data["max_repair_rounds"] == 2
    assert (repo / ".apex-orch" / "r3" / "gate.log").is_file()


def test_combined_diff_excludes_generated_blobs_and_patch_diff_captures_cycle2_delta(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    (repo / "graphify-out").mkdir()
    (repo / "graphify-out" / "graph.json").write_text('{"v": 1}\n', encoding="utf-8")
    (repo / "web" / "dist").mkdir(parents=True)
    (repo / "web" / "dist" / "bundle.js").write_text("console.log(1);\n", encoding="utf-8")
    (repo / "src" / "api.generated.ts").write_text("export const a = 1;\n", encoding="utf-8")
    (repo / "package-lock.json").write_text('{"lockfileVersion": 3}\n', encoding="utf-8")
    (repo / "uv.lock").write_text("version = 1\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "add blobs")

    _run_ctl(repo, "init", "--run-id", "r_diff", "--spec-text", "slim diff")

    # Wave 1 edits: real code + generated/lock blobs
    (repo / "src" / "app.py").write_text("x = 100\n", encoding="utf-8")
    (repo / "graphify-out" / "graph.json").write_text('{"v": 2}\n', encoding="utf-8")
    (repo / "web" / "dist" / "bundle.js").write_text("console.log(2);\n", encoding="utf-8")
    (repo / "src" / "api.generated.ts").write_text("export const a = 2;\n", encoding="utf-8")
    (repo / "package-lock.json").write_text('{"lockfileVersion": 4}\n', encoding="utf-8")
    (repo / "uv.lock").write_text("version = 2\n", encoding="utf-8")

    g1 = _run_ctl(repo, "gate", "--run-id", "r_diff", "--", sys.executable, "-c", "print('ok')")
    assert g1.returncode == 0
    g1_data = json.loads(g1.stdout)
    # diff_stat still includes blobs
    assert "package-lock.json" in g1_data["diff_stat"]
    assert "uv.lock" in g1_data["diff_stat"]
    # combined.diff excludes all 5 blob patterns but keeps src/app.py
    combined = (repo / ".apex-orch" / "r_diff" / "combined.diff").read_text(encoding="utf-8")
    assert "src/app.py" in combined
    for excluded in ("graphify-out/graph.json", "web/dist/bundle.js", "api.generated.ts", "package-lock.json", "uv.lock"):
        assert excluded not in combined

    # Cycle-2 verifier repair snapshot + --patch-diff
    rec = _run_ctl(repo, "record", "--run-id", "r_diff", "--kind", "verifier_cycle")
    assert rec.returncode == 0
    # Repair touches only other.py (and another blob)
    (repo / "other.py").write_text("y = 777\n", encoding="utf-8")
    (repo / "uv.lock").write_text("version = 3\n", encoding="utf-8")

    g2 = _run_ctl(repo, "gate", "--run-id", "r_diff", "--patch-diff", "--", sys.executable, "-c", "print('ok2')")
    assert g2.returncode == 0
    g2_data = json.loads(g2.stdout)
    assert g2_data["patch_diff_path"] == ".apex-orch/r_diff/patch.diff"
    patch = (repo / ".apex-orch" / "r_diff" / "patch.diff").read_text(encoding="utf-8")
    assert "other.py" in patch
    assert "y = 777" in patch
    assert "src/app.py" not in patch
    assert "uv.lock" not in patch


def test_preflight_checks_done_cmds_and_detects_venv(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    _run_ctl(repo, "init", "--run-id", "r_pre", "--spec-text", "preflight")
    tdir = repo / ".apex-orch" / "r_pre" / "tasks"

    # Valid executable (current python)
    (tdir / "t1.brief.json").write_text(
        json.dumps({"task_id": "t1", "owns": ["src/app.py"], "done_cmd": f'"{sys.executable}" -c "pass"'}),
        encoding="utf-8",
    )
    ok_res = _run_ctl(repo, "preflight", "--run-id", "r_pre")
    assert ok_res.returncode == 0
    assert json.loads(ok_res.stdout)["status"] == "ok"

    # Missing executable + fake .venv binary detection
    venv_bin = repo / ".venv" / ("Scripts" if sys.platform == "win32" else "bin")
    venv_bin.mkdir(parents=True)
    fake_runner = venv_bin / ("fake_apex_runner.exe" if sys.platform == "win32" else "fake_apex_runner")
    fake_runner.write_text("#!/bin/sh\n", encoding="utf-8")
    if sys.platform != "win32":
        fake_runner.chmod(0o755)

    (tdir / "t2.brief.json").write_text(
        json.dumps({"task_id": "t2", "owns": ["other.py"], "done_cmd": "fake_apex_runner -q"}),
        encoding="utf-8",
    )
    bad_res = _run_ctl(repo, "preflight", "--run-id", "r_pre")
    assert bad_res.returncode == 1
    bad_data = json.loads(bad_res.stdout)
    assert bad_data["status"] == "preflight_failed"
    assert bad_data["missing"][0]["task_id"] == "t2"
    assert bad_data["missing"][0]["reason"] == "not_on_path_found_in_venv"
    assert "fake_apex_runner" in bad_data["missing"][0]["suggested_executable"]
