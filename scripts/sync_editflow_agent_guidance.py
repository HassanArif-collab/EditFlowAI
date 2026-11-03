"""Compatibility command for the maintained installed-entrypoint deployer."""
from pathlib import Path
import sys
import json
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.deploy_agent_tools import deploy
if __name__ == '__main__':
    result = deploy(install=True)
    result['skills'] = [row for row in result['entrypoints'] if row['path'].endswith('SKILL.md')]
    print(json.dumps(result, indent=2))
