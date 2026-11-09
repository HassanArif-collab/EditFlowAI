"""Run one bounded prepared-review task in Antigravity; keep its raw result on disk.

This launcher never edits a timeline itself or changes global agent permissions.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--brief', required=True)
    parser.add_argument('--project-folder', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--model', default='gemini-3.8-flash-high')
    parser.add_argument('--timeout', type=int, default=1200)
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    agy = Path.home() / '.gemini/bin/agy.exe'
    brief = Path(args.brief).resolve()
    folder = Path(args.project_folder).resolve()
    output = Path(args.output).resolve()
    if not agy.is_file() or not brief.is_file() or not folder.is_dir():
        parser.error('Existing Antigravity CLI, brief and production folder required.')
    output.mkdir(parents=True, exist_ok=True)
    settings = output / 'session-settings.json'
    settings.write_text(json.dumps({'toolPermission': 'always-proceed',
        'artifactReviewPolicy': 'always-proceed', 'verbosity': 'low'}), encoding='utf-8')
    command = [str(agy), '--print', brief.read_text(encoding='utf-8'),
        '--model', args.model, '--mode', 'accept-edits', '--output-format', 'json',
        '--settings', str(settings), '--add-dir', str(repo), '--add-dir', str(folder),
        '--print-timeout', f'{args.timeout}s']
    started = time.monotonic()
    record = {'started_at': datetime.now(timezone.utc).isoformat(), 'model': args.model,
              'brief': str(brief), 'project_folder': str(folder), 'status': 'running'}
    receipt = output / 'dispatch.json'
    if receipt.exists():
        parser.error('This benchmark already has a dispatch receipt; inspect it instead of replaying.')
    with receipt.open('x', encoding='utf-8') as stream:
        json.dump(record, stream, indent=2)
    stdout_path, stderr_path = output / 'result.json', output / 'stderr.log'
    try:
        with stdout_path.open('wb') as out, stderr_path.open('wb') as err:
            proc = subprocess.run(command, cwd=repo, stdin=subprocess.DEVNULL,
                stdout=out, stderr=err, timeout=args.timeout + 60, shell=False,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        record.update(returncode=proc.returncode, status='returned' if proc.returncode == 0 else 'failed')
        # CLI success alone does not establish that production finished.
        try:
            result = json.loads(stdout_path.read_text(encoding='utf-8-sig'))
            record['conversation_id'] = result.get('conversation_id') or result.get('conversationId')
            record['cli_status'] = result.get('status')
        except (ValueError, AttributeError):
            record['parse_error'] = 'Inspect the saved CLI result; no replay is automatic.'
    except subprocess.TimeoutExpired:
        record.update(status='unknown', outcome_unknown=True,
                      error='Agent timeout; inspect artifacts/conversation before any continuation.')
    except OSError as exc:
        record.update(status='failed', error=str(exc))
    record.update(elapsed_seconds=round(time.monotonic() - started, 3),
                  result_path=str(stdout_path), stderr_path=str(stderr_path))
    receipt.write_text(json.dumps(record, indent=2), encoding='utf-8')
    print(json.dumps(record, ensure_ascii=False))
    return 0 if record['status'] == 'returned' else 1


if __name__ == '__main__':
    raise SystemExit(main())
