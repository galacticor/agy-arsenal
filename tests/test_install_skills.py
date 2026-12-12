import json
import os
import platform
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import install


def test_install_skill_recursive_and_chmod(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(install, "SKILLS_DST_ROOT", tmp_path / "skills")
    install.install_skill()

    orch_dir = tmp_path / "skills" / "apex-orchestrate"
    assert (orch_dir / "SKILL.md").is_file()
    assert (orch_dir / "references" / "subagent-contracts.md").is_file()
    ctl = orch_dir / "scripts" / "orch_ctl.py"
    assert ctl.is_file()
    if platform.system() != "Windows":
        assert os.access(ctl, os.X_OK)
    concise_skill = tmp_path / "skills" / "concise" / "SKILL.md"
    assert concise_skill.is_file()
    assert "name: concise" in concise_skill.read_text(encoding="utf-8")
    obscura_skill = tmp_path / "skills" / "obscura-fetch" / "SKILL.md"
    assert obscura_skill.is_file()
    assert "name: obscura-fetch" in obscura_skill.read_text(encoding="utf-8")


def test_install_rules_no_frontmatter_and_legacy_upgrade(tmp_path: Path, monkeypatch) -> None:
    cfg = tmp_path / "config"
    gemini_md = cfg / "GEMINI.md"
    monkeypatch.setattr(install, "CONFIG_DIR", cfg)
    monkeypatch.setattr(install, "GEMINI_MD_PATH", gemini_md)

    install.install_rules()
    text = gemini_md.read_text(encoding="utf-8")
    assert not text.startswith("---\n")
    assert install.BEGIN_MARKER in text
    assert install.END_MARKER in text
    assert "GATE 9" in text and "AUTO-EXEMPT" in text
    assert len(text.encode("utf-8")) <= 24000

    # Upgrade replaces any prior AGY-ARSENAL marker block cleanly
    gemini_md.write_text(
        "# Custom Header\n\n<!-- BEGIN AGY-ARSENAL: OLD -->\nstale\n<!-- END AGY-ARSENAL: OLD -->\n",
        encoding="utf-8",
    )
    install.install_rules()
    upgraded = gemini_md.read_text(encoding="utf-8")
    assert "# Custom Header" in upgraded
    assert "stale" not in upgraded
    assert install.BEGIN_MARKER in upgraded


def test_install_hook_portable_command_and_legacy_cleanup(tmp_path: Path, monkeypatch) -> None:
    cfg = tmp_path / "config"
    cfg.mkdir(parents=True)
    legacy_script = cfg / "old_reasoning_hook.py"
    legacy_script.write_text("# old\n", encoding="utf-8")
    hooks_json = cfg / "hooks.json"
    hooks_json.write_text(json.dumps({"old-reasoning-booster": {"enabled": True}}), encoding="utf-8")

    monkeypatch.setattr(install, "CONFIG_DIR", cfg)
    monkeypatch.setattr(install, "HOOK_SCRIPT_DST", cfg / install.HOOK_SCRIPT_NAME)
    monkeypatch.setattr(install, "HOOKS_JSON_PATH", hooks_json)

    install.install_hook("smart-pre")
    assert not legacy_script.exists()
    assert (cfg / install.HOOK_SCRIPT_NAME).is_file()

    data = json.loads(hooks_json.read_text(encoding="utf-8"))
    assert "old-reasoning-booster" not in data
    assert install.HOOK_KEY in data
    cmd = data[install.HOOK_KEY]["PreInvocation"][0]["command"]
    assert "./apex_reasoning_hook.py --event pre" in cmd


def test_install_skill_replaces_existing_symlink(tmp_path: Path, monkeypatch) -> None:
    skills_dst = tmp_path / "skills"
    skills_dst.mkdir(parents=True)
    target = tmp_path / "dummy_target"
    target.mkdir()
    link = skills_dst / "apex-think"
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError:
        return  # Skip on Windows without symlink privileges

    monkeypatch.setattr(install, "SKILLS_DST_ROOT", skills_dst)
    install.install_skill()

    assert not link.is_symlink()
    assert (link / "SKILL.md").is_file()
