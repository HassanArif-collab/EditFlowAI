"""Repair the installed dispatcher after an OpenCode desktop CLI update."""
from datetime import datetime
from pathlib import Path
import shutil

DISPATCH = Path.home() / '.gemini/config/plugins/opencode/skills/opencode-delegation/scripts/opencode_dispatch.py'
ROOT = Path(__file__).resolve().parent.parent


def main():
    text = DISPATCH.read_text(encoding='utf-8')
    start = text.index('OPENCODE_CLI_CANDIDATES = [')
    end = text.index('\nDEFAULT_PORT', start)
    block = '''# Desktop updates replace versioned CLI directories; never pin one release.
from pathlib import Path
_cli_root = Path.home() / "AppData/Roaming/ai.opencode.desktop/cli"
def _version_key(path):
    return tuple(int(part) if part.isdigit() else 0 for part in path.parent.name.split("-")[0].split("."))
OPENCODE_CLI_CANDIDATES = [
    os.environ.get("OPENCODE_CLI", ""),
    *[str(path) for path in sorted(_cli_root.glob("*/opencode-cli.exe"), key=_version_key, reverse=True)],
    str(Path.home() / "AppData/Local/Programs/ai.opencode.desktop/resources/opencode-cli.exe"),
    "opencode-cli.exe", "opencode-cli"
]
'''
    revised = text[:start] + block + text[end:]
    compile(revised, str(DISPATCH), 'exec')
    if revised != text:
        backup = ROOT / 'data/output/opencode-dispatch-backups' / datetime.now().strftime('%Y%m%d-%H%M%S')
        backup.mkdir(parents=True, exist_ok=True)
        shutil.copy2(DISPATCH, backup / DISPATCH.name)
        DISPATCH.write_text(revised, encoding='utf-8')
    print('Dispatcher CLI discovery updated.')


if __name__ == '__main__':
    main()
