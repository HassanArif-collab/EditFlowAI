"""Install thin maintained EditFlow/OpenCode entrypoints; preserve host configuration."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
from datetime import datetime

REPO = Path(__file__).resolve().parents[1]
CONTROLLERS = ('.codex/skills', '.gemini/config/skills', '.gemini/config/plugins/editflow/skills', '.config/opencode/skills')
DELEGATORS = ('.codex/skills', '.gemini/config/skills', '.gemini/config/plugins/opencode/skills', '.config/opencode/skills')

def entry_wrapper(target: str) -> str:
    return f'''"""editflow-maintained-entrypoint: delegates to the repository; no copied logic."""
import os
from pathlib import Path
import runpy
import sys
repo = Path(os.environ.get("EDITFLOW_REPO_ROOT", {str(REPO)!r}))
sys.path.insert(0, str(repo))
target = repo / {target!r}
if __name__ == "__main__":
    runpy.run_path(str(target), run_name="__main__")
else:
    _exports = runpy.run_path(str(target), run_name="editflow_adapter")
    globals().update({{key:value for key,value in _exports.items() if not key.startswith("__")}})
'''

def deploy(install: bool = False) -> dict:
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    backup = REPO / 'data/output/agent-entrypoint-backups' / stamp
    result = []
    def update(path: Path, text: str):
        original = path.read_text(encoding='utf-8') if path.exists() else None
        changed = original != text
        if install and changed:
            backup.mkdir(parents=True, exist_ok=True)
            if original is not None:
                shutil.copy2(path, backup / (hashlib.sha256(str(path).encode()).hexdigest()[:16] + '-' + path.name))
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding='utf-8', newline='\n')
        result.append({'path':str(path), 'current':not changed or install, 'changed':changed and install})
    for suffix in CONTROLLERS:
        folder = Path.home() / suffix / 'editflow-controller'
        skill = folder / 'SKILL.md'
        if not skill.exists(): continue
        original = skill.read_text(encoding='utf-8')
        front = re.match(r'\A---\s*\n.*?\n---', original, flags=re.S)
        if not front: raise ValueError(f'Missing skill frontmatter: {skill}')
        guidance = front.group() + '\n\n<!-- editflow-maintained-entrypoint -->\n'
        guidance += '# EditFlow maintained controller\n\nRead `' + str(REPO / 'skills/editflow-controller/SKILL.md').replace('\\','/') + '` before production.\n'
        guidance += 'Use the existing host tool namespace with the underlying MCP names in that controller.\n'
        if 'OpenCode tool namespace' in original or suffix.startswith('.config/opencode'):
            guidance += 'OpenCode exposes EditFlow tools under `tools.editflow.<tool>`.\n'
        update(skill, guidance)
        update(folder / 'scripts/editflow_cli.py', entry_wrapper('scripts/editflow_cli.py'))
    for suffix in DELEGATORS:
        folder = Path.home() / suffix / 'opencode-delegation'
        if not (folder / 'SKILL.md').exists(): continue
        original = (folder / 'SKILL.md').read_text(encoding='utf-8')
        front = re.match(r'\A---\s*\n.*?\n---', original, flags=re.S)
        if not front: raise ValueError(f'Missing skill frontmatter: {folder}')
        body = front.group() + '\n\n<!-- editflow-maintained-entrypoint -->\n'
        body += '# Maintained OpenCode delegation\n\nRead `' + str(REPO / 'docs/opencode_adapter.md').replace('\\','/') + '`.\n'
        body += 'Use the existing authenticated CLI adapter; do not guess HTTP endpoints or inspect app internals.\n'
        body += 'The raw default model ID is `deepseek-v4.1-flash-free` with provider `opencode`.\n'
        body += 'Use one scoped session/job; bounded wait returns compact status. Never replay an unknown mutation.\n'
        body += 'Use the selected brand and supplied graphics brief; review animated previews before full rendering.\n'
        update(folder / 'SKILL.md', body)
        update(folder / 'scripts/opencode_dispatch.py', entry_wrapper('scripts/opencode_dispatch.py'))
    return {'success':True, 'installed':install, 'entrypoints':result,
            'backup_dir':str(backup) if install and backup.exists() else None,
            'configuration_changed':False}

if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--install', action='store_true')
    print(json.dumps(deploy(parser.parse_args().install),indent=2))
