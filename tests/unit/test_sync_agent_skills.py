import importlib.util
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "sync_agent_skills.py"
SPEC = importlib.util.spec_from_file_location("sync_agent_skills", SCRIPT)
sync = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(sync)


def _seed_repo(repo: Path) -> None:
    for name in sync.SKILLS:
        source = repo / "skills" / name / "SKILL.md"
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text(name, encoding="utf-8")
    rules_source = repo / sync.PLUGIN_RULES_SOURCE
    rules_source.parent.mkdir(parents=True, exist_ok=True)
    rules_source.write_text("# EditFlow Plugin Rules\n", encoding="utf-8")


def test_preview_lists_both_skills_and_plugin_rules_for_all_agent_locations(tmp_path):
    sync.REPO = tmp_path / "repo"
    _seed_repo(sync.REPO)
    plan = sync.preview(tmp_path)
    assert len(plan) == 13
    skill_rows = [row for row in plan if Path(row["target"]).name == "SKILL.md"]
    rule_rows = [row for row in plan if Path(row["target"]).name == "AGENTS.md"]
    assert len(skill_rows) == 12
    assert len(rule_rows) == 1
    assert {Path(row["target"]).parent.name for row in skill_rows} == {
        "brand-script-formulation", "editflow-controller"
    }
    assert sum(".codex" in row["target"] for row in skill_rows) == 4
    assert sum(".gemini" in row["target"] for row in skill_rows) == 4
    assert sum(".config" in row["target"] and "opencode" in row["target"] for row in skill_rows) == 2
    assert all(row["action"] == "create" for row in plan)


def test_sync_backs_up_existing_files_including_rules_and_second_run_is_idempotent(tmp_path):
    sync.REPO = tmp_path / "repo"
    _seed_repo(sync.REPO)
    target = tmp_path / ".codex/skills/brand-script-formulation/SKILL.md"
    target.parent.mkdir(parents=True)
    target.write_text("local version\n", encoding="utf-8")

    rules_target = tmp_path / sync.PLUGIN_RULES_TARGET
    rules_target.parent.mkdir(parents=True)
    rules_target.write_text("stale rules\n", encoding="utf-8")

    backup_root = tmp_path / "backup"

    result = sync.synchronize(tmp_path, backup_root)

    assert any(Path(row["target"]) == target for row in result["changed"])
    assert any(Path(row["target"]) == rules_target for row in result["changed"])

    backup = backup_root / target.relative_to(tmp_path)
    assert backup.read_text(encoding="utf-8") == "local version\n"
    rules_backup = backup_root / rules_target.relative_to(tmp_path)
    assert rules_backup.read_text(encoding="utf-8") == "stale rules\n"

    canonical = (sync.REPO / "skills/brand-script-formulation/SKILL.md").read_text(encoding="utf-8")
    assert target.read_text(encoding="utf-8") == canonical
    canonical_rules = (sync.REPO / sync.PLUGIN_RULES_SOURCE).read_text(encoding="utf-8")
    assert rules_target.read_text(encoding="utf-8") == canonical_rules

    second = sync.synchronize(tmp_path, backup_root)
    assert second["changed"] == []
    assert second["unchanged"] == 13
