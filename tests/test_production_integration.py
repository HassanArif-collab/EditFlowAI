"""Production integration refuses repeats and preserves independent QA outcomes."""
import json
import subprocess
from pathlib import Path
from unittest.mock import Mock

from backend import mcp_server as mcp
from backend.services import edit_preparation, production_execution
from scripts import editflow_cli


def artifact(tmp_path, monkeypatch):
    project = tmp_path / 'edit.prproj'
    project.write_bytes(b'fixture')
    plan = tmp_path / 'plan.json'
    plan.write_text('{}')
    value = {'project_folder': str(tmp_path), 'artifact_revision': 'a'*64,
             'plan': {'title': 'Test'}, 'operations': [{'action': 'create_sequence'}, {'action': 'endUndoGroup'}]}
    monkeypatch.setattr(edit_preparation, 'load_prepared_edit', lambda *a, **k: value)
    return {'compiled_plan_path': str(plan), 'expected_project_path': str(project)}, project


def test_execute_dispatches_once_even_with_different_request_id(tmp_path, monkeypatch):
    args, project = artifact(tmp_path, monkeypatch)
    def rpc(command, payload, **kwargs):
        if command == 'getProjectDirectory':
            return {'success': True, 'result': {'projectPath': str(project)}}
        assert kwargs['request_id'].startswith('prepared-')
        assert payload['expected_project_path'] == str(project)
        return {'success': True, 'live': True, 'result': {'success': True, 'failedCount': 0,
             'results': [{'action': 'create_sequence', 'id': 'new-review'}]}}
    call = Mock(side_effect=rpc)
    first = production_execution.execute_prepared_edit(args, call)
    assert first['status'] == 'assembled' and first['sequence_id'] == 'new-review'
    assert first['review']['speech'] == 'pending'
    second = production_execution.execute_prepared_edit({**args, 'request_id': 'different'}, call)
    assert second['reused'] and not second['dispatched']
    assert call.call_count == 2


def test_timeout_is_durable_unknown_and_not_replayed(tmp_path, monkeypatch):
    args, project = artifact(tmp_path, monkeypatch)
    def rpc(command, *a, **k):
        if command == 'getProjectDirectory':
            return {'success': True, 'result': {'projectPath': str(project)}}
        raise TimeoutError('unknown native outcome')
    call = Mock(side_effect=rpc)
    result = production_execution.execute_prepared_edit(args, call)
    assert result['outcome_unknown'] and result['status'] == 'unknown'
    assert production_execution.execute_prepared_edit(args, call)['reused']
    assert call.call_count == 2


def test_wrong_project_never_dispatches(tmp_path, monkeypatch):
    args, project = artifact(tmp_path, monkeypatch)
    call = Mock(return_value={'success': True, 'result': {'projectPath': str(tmp_path/'other.prproj')}})
    result = production_execution.execute_prepared_edit(args, call)
    assert not result['success'] and not result['dispatched']
    assert call.call_count == 1 and not list(tmp_path.glob('execution-*'))


def test_assembly_without_sequence_identity_is_unknown(tmp_path, monkeypatch):
    args, project = artifact(tmp_path, monkeypatch)
    call = Mock(side_effect=[{'success': True, 'result': {'projectPath': str(project)}},
        {'success': True, 'result': {'success': True, 'failedCount': 0, 'results': []}}])
    result = production_execution.execute_prepared_edit(args, call)
    assert not result['success'] and result['outcome_unknown'] and result['status'] == 'unknown'
    assert production_execution.execute_prepared_edit(args, call)['reused']
    assert call.call_count == 2


def test_mcp_wrappers_preserve_native_unknown(monkeypatch):
    from backend.services import premiere_production
    monkeypatch.setattr(mcp, 'ensure_backend_online', lambda: {'online': True})
    expected = {'success': False, 'status': 'unknown', 'outcome_unknown': True}
    monkeypatch.setattr(premiere_production, 'save_project', lambda args, rpc: expected)
    assert mcp.execute_tool('premiere_save_project', {'expected_project_path': 'x', 'sequence_id':'y'}) == expected


def test_preparation_does_not_start_backend(monkeypatch):
    def forbidden():
        raise AssertionError('Local preparation must not start/check the backend')
    monkeypatch.setattr(mcp, 'ensure_backend_online', forbidden)
    monkeypatch.setattr(edit_preparation, 'prepare_edit', lambda **kw: {'success': True, 'executable': False})
    assert mcp.execute_tool('editflow_prepare_edit', {'project_folder': 'p', 'script_path': 's'})['success']


def test_inspection_wrapper_is_compact_without_hiding_remaining_samples(monkeypatch):
    from backend.services import premiere_production
    monkeypatch.setattr(mcp, 'ensure_backend_online', lambda: {'online': True})
    monkeypatch.setattr(premiere_production, 'inspect_sequence', lambda *a: {
        'success': True, 'sequence': {'many': 'clips'}, 'frames': [
            {'path': 'actual.png', 'success': True, 'method': 'exportFramePNG'}],
        'page_frames': 1, 'sample_times': [0, 1], 'sampled_times': [0],
        'unsampled_times': [1], 'next_cursor': 1, 'report': 'saved.json'})
    result = mcp.execute_tool('premiere_inspect_sequence', {})
    assert 'sequence' not in result and 'frames' not in result
    assert result['frame_paths'] == ['actual.png'] and result['unsampled_times'] == [1]


def test_cli_new_contracts_are_discoverable():
    parse = editflow_cli.build_parser().parse_args
    assert parse(['doctor']).func == editflow_cli.cmd_production
    assert parse(['prepare-edit', '--project','p','--script','s']).project_folder == 'p'
    assert parse(['execute-plan','--plan','p','--project-path','x']).compiled_plan_path == 'p'
    assert parse(['inspect-sequence','--project-path','x','--sequence-id','s','--output','o','--cursor','24']).cursor == 24


def test_cli_bad_package_exits_nonzero_with_location(tmp_path):
    source = tmp_path / 'invalid.json'
    source.write_text('{"file":"D:\\MARKETING\\broken"}')
    result = subprocess.run([str(Path('.venv/Scripts/python.exe').resolve()), 'scripts/editflow_cli.py',
        'write-package','--project',str(tmp_path),'--script',str(tmp_path/'script.md'),'--input',str(source)],
        capture_output=True, encoding='utf-8', timeout=20)
    assert result.returncode == 1
    data = json.loads(result.stdout)
    assert data['file'] == str(source) and data['line'] == 1 and data['column'] > 0
