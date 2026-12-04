"""Preview or synchronize the maintained EditFlow skills to Codex/Antigravity."""
from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import shutil

REPO = Path(__file__).resolve().parent.parent
SKILLS = ("brand-script-formulation", "editflow-controller")
PLUGIN_RULES_SOURCE = "skills/editflow-plugin-rules.md"
PLUGIN_RULES_TARGET = ".gemini/config/plugins/editflow/rules/AGENTS.md"


def destinations(home: Path) -> list[tuple[Path, Path]]:
    roots = [
        REPO / "codex-plugin/skills",
        home / ".codex/plugins/editflow/skills",
        home / ".codex/skills",
        home / ".gemini/config/skills",
        home / ".gemini/config/plugins/editflow/skills",
        home / ".config/opencode/skills",
    ]
    pairs = [
        (REPO / "skills" / name / "SKILL.md", root / name / "SKILL.md")
        for root in roots
        for name in SKILLS
    ]
    pairs.append((REPO / PLUGIN_RULES_SOURCE, home / PLUGIN_RULES_TARGET))
    return pairs


def preview(home: Path) -> list[dict]:
    result = []
    for source, target in destinations(home):
        if not source.is_file():
            raise FileNotFoundError(source)
        current = target.read_text(encoding="utf-8-sig") if target.is_file() else None
        desired = source.read_text(encoding="utf-8-sig")
        result.append({"source": str(source), "target": str(target),
                       "action": "unchanged" if current == desired else "create" if current is None else "update"})
    manifest = home / ".gemini/config/plugins/editflow/plugin.json"
    if manifest.is_file():
        data = json.loads(manifest.read_text(encoding="utf-8-sig"))
        result.append({"source": None, "target": str(manifest), "action": "unchanged",
                       "plugin": data.get("name"), "version": data.get("version")})
    return result


def synchronize(home: Path, backup_root: Path | None = None) -> dict:
    plan = preview(home)
    changed = [x for x in plan if x["action"] in ("create", "update")]
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup_root = backup_root or REPO / "data/output/agent-skill-sync-backups" / stamp
    for item in changed:
        target = Path(item["target"])
        if target.is_file():
            try:
                relative = target.relative_to(home)
            except ValueError:
                relative = Path("repository") / target.relative_to(REPO)
            backup = backup_root / relative
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, backup)
            item["backup"] = str(backup)
        target.parent.mkdir(parents=True, exist_ok=True)
        source = Path(item["source"])
        shutil.copy2(source, target)
    return {"changed": changed, "unchanged": len(plan) - len(changed),
            "backup_root": str(backup_root) if any("backup" in x for x in changed) else None}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Back up differing installed copies and synchronize them")
    parser.add_argument("--home", type=Path, default=Path.home(), help="Agent home; defaults to the current user")
    args = parser.parse_args()
    result = synchronize(args.home) if args.apply else {"preview": preview(args.home)}
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
