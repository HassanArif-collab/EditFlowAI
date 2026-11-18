import importlib.util
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "sync_agent_skills.py"
SPEC = importlib.util.spec_from_file_location("sync_agent_skills", SCRIPT)
sync = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(sync)


def test_preview_lists_both_skills_for_all_three_agent_locations(tmp_path):
    sync.REPO = tmp_path / "repo"
    for name in sync.SKILLS:
        source = sync.REPO / "skills" / name / "SKILL.md"
        source.parent.mkdir(parents=True)
        source.write_text(name, encoding="utf-8")
    plan = sync.preview(tmp_path)
    assert len(plan) == 10
    assert {Path(row["target"]).parent.name for row in plan} == {
        "brand-script-formulation", "editflow-controller"
    }
    assert sum(".codex" in row["target"] for row in plan) == 4
    assert sum(".gemini" in row["target"] for row in plan) == 4
    assert all(row["action"] == "create" for row in plan)


def test_sync_backs_up_existing_files_and_second_run_is_idempotent(tmp_path):
    sync.REPO = tmp_path / "repo"
    for name in sync.SKILLS:
        source = sync.REPO / "skills" / name / "SKILL.md"
        source.parent.mkdir(parents=True)
        source.write_text(name, encoding="utf-8")
    target = tmp_path / ".codex/skills/brand-script-formulation/SKILL.md"
    target.parent.mkdir(parents=True)
    target.write_text("local version\n", encoding="utf-8")
    backup_root = tmp_path / "backup"

    result = sync.synchronize(tmp_path, backup_root)

    assert any(Path(row["target"]) == target for row in result["changed"])
    backup = backup_root / target.relative_to(tmp_path)
    assert backup.read_text(encoding="utf-8") == "local version\n"
    canonical = (sync.REPO / "skills/brand-script-formulation/SKILL.md").read_text(encoding="utf-8")
    assert target.read_text(encoding="utf-8") == canonical

    second = sync.synchronize(tmp_path, backup_root)
    assert second["changed"] == []
    assert second["unchanged"] == 10
