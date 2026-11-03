"""A queued/unknown native outcome must not become production approval."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from backend.services import premiere_production as production


@pytest.fixture
def target(tmp_path):
    return {'expected_project_path': str(tmp_path / 'عمارت – edit.prproj'), 'sequence_id': 'exact-序列'}


@pytest.fixture
def sequence():
    return {'id': 'exact-序列', 'name': 'Native', 'duration': 60, 'fps': 25,
            'videoTracks': [{'clips': [{'startTime': i, 'endTime': i + 1} for i in range(60)]},
                            {'clips': [{'startTime': 10.1, 'endTime': 10.2}]}]}


def rpc_for(sequence, dispatch=None, fallback=False):
    calls = []

    def rpc(command, payload, **kwargs):
        assert command == 'callModule'
        assert kwargs['queue_if_offline'] is False
        calls.append(payload)
        action = payload['action']
        if action == 'snapshot':
            data = {'success': True, 'sequence': sequence}
        elif action == 'capabilities':
            data = {'success': True, 'host_version': 'test-25.6', 'ame_api': True,
                    'direct_export': True, 'native_png': {'status': 'available', 'verified_capture': False}}
        elif action == 'capture':
            frames = []
            for index, time in enumerate(payload['times']):
                path = Path(payload['output_dir']) / f"frame-{payload['frame_keys'][index]}.png"
                Image.new('RGB', (10, 20), (10, 100, 200)).save(path)
                frames.append({'success': True, 'time': time, 'path': str(path),
                               'method': 'sourceClip' if fallback else 'exportFramePNG'})
            data = {'success': True, 'frames': frames}
        elif action == 'export':
            data = dispatch(payload) if dispatch else {'success': True, 'status': 'queued', 'job_id': 'opaque-job:123'}
        else:
            data = {'success': True, 'status': 'saved', 'save_return_value': '0'}
        return {'success': True, 'live': True, 'result': data}

    return rpc, calls


def test_capture_pages_keep_every_cut_ending_and_overlay_boundary(target, sequence, tmp_path):
    rpc, calls = rpc_for(sequence)
    args = {**target, 'output_dir': str(tmp_path / 'QA – منظر')}
    result = production.inspect_sequence(args, rpc)
    assert result['page_frames'] == 24 and result['next_cursor'] == 24
    assert 59.96 in result['sampled_times'] and 59.96 not in result['unsampled_times']
    assert result['picture_review']['status'] == result['speech_review']['status'] == 'unknown'
    planned = result['sample_times']
    while result['next_cursor'] is not None:
        result = production.inspect_sequence({**args, 'cursor': result['next_cursor']}, rpc)
    assert result['capture_status'] == 'complete'
    assert result['native_frames'] == len(planned)
    assert result['sampled_times'] == planned
    assert {10.06, 10.1, 10.15, 10.16, 10.2, 59.96} <= set(planned)
    assert all(len(call['times']) <= 24 for call in calls if call['action'] == 'capture')
    assert Path(result['contact_sheet']).is_file()
    assert result['picture_review']['status'] == 'unknown'


def test_source_fallback_never_becomes_native_picture_approval(target, sequence, tmp_path):
    rpc, _ = rpc_for(sequence, fallback=True)
    result = production.inspect_sequence({**target, 'output_dir': str(tmp_path), 'times': [5]}, rpc)
    assert result['success'] and result['native_frames'] == 0
    assert result['capture_status'] == 'incomplete' and result['contact_sheet'] is None
    assert result['unknown_native_times'] == [0, 5, 59.96]
    assert result['picture_review']['status'] == 'unknown'


def test_resume_rejects_changed_sequence_before_capturing(target, sequence, tmp_path):
    rpc, calls = rpc_for(sequence)
    args = {**target, 'output_dir': str(tmp_path)}
    first = production.inspect_sequence(args, rpc)
    sequence['name'] = 'Different snapshot'
    before = sum(call['action'] == 'capture' for call in calls)
    result = production.inspect_sequence({**args, 'cursor': first['next_cursor']}, rpc)
    assert not result['success'] and 'snapshot' in result['error']
    assert before == sum(call['action'] == 'capture' for call in calls)


def test_wrong_target_response_does_not_dispatch_capture(target, tmp_path):
    calls = []
    def rpc(command, payload, **kwargs):
        calls.append(payload['action'])
        return {'success': False, 'result': {'success': False, 'dispatched': False, 'status': 'failed',
                                             'error': 'The active sequence changed.'}}
    result = production.inspect_sequence({**target, 'output_dir': str(tmp_path)}, rpc)
    assert not result['success'] and calls == ['snapshot']


def test_save_timeout_is_unknown_and_never_retried(target):
    calls = []
    def rpc(*args, **kwargs):
        calls.append(args)
        return {'success': False, 'error': 'Premiere RPC timed out', 'outcome_unknown': True}
    result = production.save_project(target, rpc)
    assert result['status'] == 'unknown' and result['outcome_unknown']
    assert not result['retry_safe'] and len(calls) == 1


def test_save_preserves_structured_zero_success(target, sequence):
    rpc, calls = rpc_for(sequence)
    result = production.save_project(target, rpc)
    assert result['status'] == 'saved' and result['success']
    assert result['save_return_value'] == '0'
    assert calls[0]['expected_project_path'] == target['expected_project_path'].replace('\\', '/')
    assert calls[0]['expected_sequence_id'] == target['sequence_id']


@pytest.fixture
def export_args(target, tmp_path, monkeypatch):
    preset = tmp_path / 'اردو – preset.epr'
    preset.write_text('<preset/>', encoding='utf-8')
    monkeypatch.setattr(production, '_INSTALL_CACHE', {
        'ame_installation': {'status': 'detected', 'paths': ['test-only']}, 'checked_at': 'test'})
    return {**target, 'preset_path': str(preset), 'output_path': str(tmp_path / 'منظر – final.mp4'), 'route': 'ame'}


def test_queued_export_is_not_completed_and_pending_job_is_not_duplicated(export_args, sequence):
    rpc, calls = rpc_for(sequence)
    first = production.export_sequence(export_args, rpc)
    assert first['success'] and first['status'] == 'queued' and not first['completed']
    second = production.export_sequence(export_args, rpc)
    assert second['existing_job'] and second['job_id'] == first['job_id']
    assert sum(call['action'] == 'export' for call in calls) == 1
    saved = json.loads(Path(first['manifest_path']).read_text(encoding='utf-8'))
    assert saved['output_before_dispatch'] == {'exists': False}
    assert saved['expected_sequence_id'] == export_args['sequence_id']
    assert saved['picture_review']['status'] == saved['speech_review']['status'] == 'unknown'


def test_verify_route_does_not_dispatch_and_requires_recorded_identity(export_args, sequence, monkeypatch):
    rpc, calls = rpc_for(sequence)
    assert not production.export_sequence({**export_args, 'route': 'verify'}, rpc)['success']
    production.export_sequence(export_args, rpc)
    monkeypatch.setattr(production, 'verify_export_file', lambda *args: {'status': 'passed', 'ffprobe': 'passed', 'decode': 'passed'})
    result = production.export_sequence({**export_args, 'route': 'verify'}, rpc)
    assert result['completed'] and result['existing_job']
    assert sum(call['action'] == 'export' for call in calls) == 1
    assert result['export_review']['status'] == 'unknown'


def test_preexisting_file_is_never_claimed_or_overwritten(export_args, sequence):
    Path(export_args['output_path']).write_bytes(b'unrelated')
    rpc, calls = rpc_for(sequence)
    result = production.export_sequence(export_args, rpc)
    assert not result['success'] and 'already exists' in result['error']
    assert calls == []


def test_export_rpc_timeout_retains_unknown_manifest_and_blocks_duplicate(export_args, sequence):
    def timeout(payload):
        raise TimeoutError('native export timed out')
    rpc, calls = rpc_for(sequence, dispatch=timeout)
    result = production.export_sequence(export_args, rpc)
    assert result['status'] == 'unknown' and not result['completed']
    assert result['native_result']['outcome_unknown']
    result = production.export_sequence(export_args, rpc)
    assert result['existing_job'] and sum(call['action'] == 'export' for call in calls) == 1


def test_native_error_stays_failed_even_if_file_decodes(export_args, sequence, monkeypatch):
    rpc, _ = rpc_for(sequence, dispatch=lambda payload: {'success': False, 'status': 'failed', 'error': 'Error: bad preset'})
    monkeypatch.setattr(production, 'verify_export_file', lambda *args: {'status': 'passed'})
    result = production.export_sequence(export_args, rpc)
    assert result['status'] == 'failed' and not result['completed']


def test_media_verification_requires_probe_and_full_decode(tmp_path, monkeypatch):
    output = tmp_path / 'منظر.mp4'
    output.write_bytes(b'media')
    monkeypatch.setattr(production, '_tool_paths', lambda: ('ffprobe-test', 'ffmpeg-test'))
    calls = []
    def run(command, **kwargs):
        calls.append(command)
        if command[0] == 'ffprobe-test':
            return SimpleNamespace(returncode=0, stderr='', stdout=json.dumps({'format': {'duration': '2'},
                'streams': [{'codec_type': 'video', 'codec_name': 'h264'}]}))
        return SimpleNamespace(returncode=1, stderr='corrupt final packet', stdout='')
    monkeypatch.setattr(production.subprocess, 'run', run)
    result = production.verify_export_file(output, 2)
    assert result['status'] == 'failed' and 'decode' in result['reason']
    assert len(calls) == 2 and '-xerror' in calls[1]
    assert '-t' not in calls[1] and str(output) in calls[1]


def test_ame_not_detected_is_honest_and_does_not_queue(export_args, sequence, monkeypatch):
    monkeypatch.setattr(production, '_INSTALL_CACHE', {'ame_installation': {'status': 'not_detected', 'paths': []}})
    rpc, calls = rpc_for(sequence)
    result = production.export_sequence(export_args, rpc)
    assert not result['success'] and 'not detected' in result['error']
    assert all(call['action'] != 'export' for call in calls)


def test_missing_identity_has_no_native_call(tmp_path):
    result = production.save_project({'sequence_id': 'id'}, lambda *args, **kwargs: pytest.fail('must not call'))
    assert not result['success']


def test_direct_unknown_error_diagnosis_blocks_new_output_retry(export_args, sequence, tmp_path, monkeypatch):
    monkeypatch.setattr(production, '_DIAGNOSIS_PATH', tmp_path / 'diagnoses.json')
    rpc, calls = rpc_for(sequence, dispatch=lambda payload: {
        'success': False, 'status': 'failed', 'error': 'Unknown Error', 'native_return': 'Unknown Error'})
    result = production.export_sequence({**export_args, 'route': 'direct'}, rpc)
    assert result['status'] == 'failed'
    retry = production.export_sequence({**export_args, 'route': 'direct',
        'output_path': str(tmp_path / 'another-output.mp4')}, rpc)
    assert not retry['success'] and 'No retry dispatched' in retry['error']
    assert sum(call['action'] == 'export' for call in calls) == 1


def test_recorded_completed_export_loses_completion_if_file_disappears_or_changes():
    manifest = {'status': 'queued'}
    production._reconcile_file(manifest, {'status': 'passed', 'size_bytes': 100, 'mtime_ns': 10})
    assert manifest['status'] == 'completed'
    production._reconcile_file(manifest, {'status': 'unknown', 'reason': 'File missing'})
    assert manifest['status'] == 'unknown'
    production._reconcile_file(manifest, {'status': 'passed', 'size_bytes': 200, 'mtime_ns': 20})
    assert manifest['status'] == 'unknown'
    assert 'identity changed' in manifest['file_verification']['reason']
