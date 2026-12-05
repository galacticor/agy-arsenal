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
