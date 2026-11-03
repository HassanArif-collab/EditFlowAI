"""Small production coordinator: diagnostics and one revision-bound dispatch."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Callable


def doctor(args: dict, http: Callable, rpc: Callable) -> dict:
    from .agent_environment import doctor as environment_doctor
    from .premiere_production import production_capabilities
    installation = environment_doctor(refresh=bool(args.get('refresh')))
    bridge = http('GET', '/api/premiere/bridge-status', timeout=3)
    online = bool(bridge.get('backend_online') or bridge.get('success'))
    connected = bool(bridge.get('cep_panel_connected'))
    capabilities = production_capabilities({'refresh': bool(args.get('refresh'))}, None)
    repo = Path(__file__).resolve().parents[2]
    entrypoints = []
    for base in ('.codex/skills', '.gemini/config/skills', '.gemini/config/plugins/editflow/skills', '.config/opencode/skills'):
        skill = Path.home() / base / 'editflow-controller/SKILL.md'
        if skill.is_file():
            entrypoints.append({'path': str(skill), 'canonical_guidance': 'editflow-maintained-entrypoint' in skill.read_text(encoding='utf-8')})
    return {'success': True, 'installation': installation,
        'bridge': {'backend_online': online, 'connected': connected},
        'export_capabilities': capabilities, 'entrypoints': entrypoints,
        'commands': ['doctor', 'prepare-edit', 'execute-plan', 'inspect-sequence', 'validate-sequence', 'save-project', 'export-sequence'],
        'controller': str(repo / 'skills/editflow-controller/SKILL.md'),
        'ready': bool(installation.get('success') and online and connected and entrypoints
                      and all(row['canonical_guidance'] for row in entrypoints)),
        'next_step': 'Read the exact live project before editing; installation caches are not live target validation.'}


def execute_prepared_edit(args: dict, rpc: Callable) -> dict:
    from .edit_preparation import load_prepared_edit
    try:
        project_path = str(Path(args['expected_project_path']).resolve())
        artifact_path = Path(args['compiled_plan_path']).resolve()
        artifact = load_prepared_edit(artifact_path)
        project_folder = Path(artifact['project_folder']).resolve()
        if not Path(project_path).is_relative_to(project_folder) or Path(project_path).suffix.lower() != '.prproj':
            raise ValueError('The exact saved Premiere project must belong to the prepared production project.')
        revision = artifact['artifact_revision']
        request = args.get('request_id') or 'prepared-' + hashlib.sha256((str(artifact_path)+revision+project_path).encode()).hexdigest()[:32]
        name = args.get('sequence_name') or artifact.get('plan', {}).get('title', 'EditFlow') + ' - Review ' + revision[:8]
        # One receipt per immutable artifact/project, independent of caller-supplied IDs.
        key = hashlib.sha256((revision+project_path).encode()).hexdigest()[:24]
        receipt_path = artifact_path.parent / ('execution-' + key + '.json')
        if receipt_path.exists():
            recorded = json.loads(receipt_path.read_text(encoding='utf-8'))
            return {**recorded, 'reused': True, 'dispatched': False,
                'next_step': 'Inspect the recorded sequence/request. This artifact will not be dispatched twice.'}
        # Read-only identity check occurs before writing a dispatch receipt.
        current = rpc('getProjectDirectory', {}, queue_if_offline=False)
        value = current.get('result', {})
        if isinstance(value, str):
            value = json.loads(value)
        normalize = lambda p: str(p).replace('\\', '/').rstrip('/').casefold()
        if not current.get('success') or normalize(value.get('projectPath')) != normalize(project_path):
            return {'success': False, 'error': 'Open the exact prepared Premiere project before execution.', 'dispatched': False}
        operations = artifact['operations']
        if sum(op.get('action') == 'create_sequence' for op in operations) != 1:
            raise ValueError('A prepared production must create exactly one new review sequence.')
        for op in operations:
            if op.get('action') == 'create_sequence':
                op['name'] = name
        receipt = {'success': False, 'status': 'unknown', 'outcome_unknown': True,
            'request_id': request, 'sequence_name': name, 'artifact_revision': revision,
            'expected_project_path': project_path, 'receipt_path': str(receipt_path), 'dispatched': True}
        # Exclusive write establishes ownership before any mutation; crashes cannot replay.
        try:
            with receipt_path.open('x', encoding='utf-8') as stream:
                json.dump(receipt, stream, indent=2)
        except FileExistsError:
            return {'success': False, 'status': 'unknown', 'dispatched': False, 'receipt_path': str(receipt_path),
                    'error': 'Another process already owns this artifact execution.'}
        try:
            result = rpc('processEDL', {'ops': operations, 'sequence_name': name,
                'expected_project_path': project_path}, queue_if_offline=False, timeout=120, request_id=request)
            inner = result.get('result', {})
            if isinstance(inner, str):
                inner = json.loads(inner)
            sequence_id = next((r.get('id') for r in inner.get('results', []) if r.get('action') == 'create_sequence'), None)
            unknown = bool(result.get('outcome_unknown')) or not result.get('live', True)
            done = bool(not unknown and result.get('success') and inner.get('success')
                        and not inner.get('failedCount') and sequence_id)
            if result.get('success') and inner.get('success') and not sequence_id:
                unknown = True
            receipt.update(success=done, status='assembled' if done else ('unknown' if unknown else 'failed'),
                outcome_unknown=unknown, sequence_id=sequence_id, operation_count=len(operations),
                failed_count=inner.get('failedCount'), error=inner.get('error') or result.get('error'),
                review={'structure': 'pending', 'picture': 'pending', 'speech': 'pending', 'export': 'pending'})
        except Exception as exc:
            receipt['error'] = str(exc)
        temporary = receipt_path.with_suffix('.tmp')
        temporary.write_text(json.dumps(receipt, indent=2), encoding='utf-8')
        temporary.replace(receipt_path)
        return receipt
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return {'success': False, 'error': str(exc), 'dispatched': False}
