"""Preserve UTF-8 CLI output and avoid replaying uncertain HTTP mutations."""
from datetime import datetime
from pathlib import Path
import json
import shutil

repo = Path(__file__).resolve().parents[1]
folders = ['.codex/skills', '.gemini/config/plugins/opencode/skills', '.config/opencode/skills']
backup = repo / 'data/output/opencode-dispatch-backups' / datetime.now().strftime('%Y%m%d-%H%M%S-transport')
results = []
for index, folder in enumerate(folders):
    path = Path.home() / folder / 'opencode-delegation/scripts/opencode_dispatch.py'
    if not path.is_file():
        continue
    original = path.read_text(encoding='utf-8')
    updated = original.replace('subprocess.run(cmd, capture_output=True, text=True, check=True)',
                              'subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=True)')
    updated = updated.replace('"id": args.model or DEFAULT_MODEL_ID,',
                              '"id": (args.model or DEFAULT_MODEL_ID).removeprefix(DEFAULT_PROVIDER_ID + "/"),')
    old = 'except (urllib.error.URLError, urllib.error.HTTPError):\n        # Fall back to CLI binary'
    new = '''except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError) as exc:
        # A timeout/5xx can follow an accepted mutation. Never replay it through CLI.
        reason = getattr(exc, "reason", None)
        safe_fallback = method.upper() == "GET" or (
            isinstance(exc, urllib.error.HTTPError) and exc.code in (404, 405)) or (
            isinstance(reason, ConnectionRefusedError) or getattr(reason, "winerror", None) == 10061)
        if not safe_fallback:
            raise RuntimeError("HTTP outcome is unknown; inspect the existing session/job before retrying. " + str(exc)) from exc
        # Fall back to CLI binary'''
    updated = updated.replace(old, new)
    compile(updated, str(path), 'exec')
    if updated != original:
        backup.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, backup / f'{index}-opencode_dispatch.py')
        path.write_text(updated, encoding='utf-8', newline='\n')
    results.append({'path': str(path), 'changed': updated != original})
print(json.dumps({'dispatchers': results, 'backup_root': str(backup)}, indent=2))
