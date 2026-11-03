"""Incomplete/changed traces must never falsely meet a call-budget target."""
from pathlib import Path
import sqlite3

from scripts import measure_antigravity_tools as metrics


def _tool(name):
    value = name.encode()
    return b'\x0a' + bytes([len(value)]) + value


def _trace(tmp_path, monkeypatch, rows):
    monkeypatch.setattr(Path, 'home', lambda: tmp_path)
    root = tmp_path / '.gemini/antigravity-cli/conversations'
    root.mkdir(parents=True)
    with sqlite3.connect(root / 'test.db') as db:
        db.execute('CREATE TABLE steps(idx INTEGER, step_type INTEGER, metadata BLOB, step_payload BLOB)')
        db.executemany('INSERT INTO steps VALUES (?,?,?,?)', rows)


def test_counts_calls_conservatively_without_counting_assistant_text(tmp_path, monkeypatch):
    _trace(tmp_path, monkeypatch, [(0,14,b'',_tool('run_command')),
        (1,132,_tool('run_command'),b''), (2,101,_tool('run_command'),b''),
        (3,15,b'',_tool('read_file')), (4,132,_tool('read_file'),b'')])
    value = metrics.measure('test')
    assert value['tool_requests'] == 2 and value['tool_calls_upper_bound'] == 3
    assert value['asynchronous_command_events'] == 1 and value['target_status'] == 'met'
    assert value['tools'] == {'run_command':1,'read_file':1}


def test_unknown_trace_format_does_not_pass_budget(tmp_path, monkeypatch):
    _trace(tmp_path, monkeypatch, [(0,132,_tool('run_command'),b''), (1,777,b'unknown',b'')])
    assert metrics.measure('test')['target_status'] == 'unverified'
    assert metrics.measure('test')['tool_calls_upper_bound'] is None


def test_empty_trace_does_not_claim_zero_call_success(tmp_path, monkeypatch):
    _trace(tmp_path, monkeypatch, [])
    assert metrics.measure('test')['target_status'] == 'unverified'
