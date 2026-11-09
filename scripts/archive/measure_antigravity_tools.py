"""Count observable tool records in an Antigravity CLI SQLite trace, read-only.

Only exact known tool identifiers are decoded. No arbitrary message, reasoning,
command body, credentials or assistant text is returned. Unknown trace formats
leave the target unverified instead of silently counting zero calls.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sqlite3

TOOLS = {'run_command', 'read_file', 'write_file', 'edit_file', 'call_mcp_tool',
         'manage_task', 'wait_for_command', 'view_file', 'view_image'}


def _varint(raw, position):
    value = shift = 0
    while position < len(raw) and shift < 70:
        byte = raw[position]
        position += 1
        value |= (byte & 127) << shift
        if byte < 128:
            return value, position
        shift += 7
    raise ValueError('Invalid protobuf wire value')


def _known_names(raw, depth=0):
    if not isinstance(raw, bytes) or depth > 8:
        return set()
    found = set()
    try:
        value = raw.decode('utf-8')
        if value in TOOLS:
            found.add(value)
    except UnicodeError:
        pass
    position = 0
    try:
        while position < len(raw):
            tag, position = _varint(raw, position)
            if not tag:
                break
            wire = tag & 7
            if wire == 0:
                _, position = _varint(raw, position)
            elif wire == 1:
                position += 8
            elif wire == 5:
                position += 4
            elif wire == 2:
                size, position = _varint(raw, position)
                if position + size > len(raw):
                    break
                found.update(_known_names(raw[position:position + size], depth + 1))
                position += size
            else:
                break
    except ValueError:
        pass
    return found


def measure(conversation, limit=60):
    root = Path.home() / '.gemini/antigravity-cli/conversations'
    path = (root / (conversation + '.db')).resolve()
    if path.parent != root.resolve() or not path.is_file():
        raise ValueError('An existing single conversation ID is required.')
    with sqlite3.connect(path.as_uri() + '?mode=ro', uri=True) as db:
        rows = list(db.execute('SELECT idx,step_type,metadata,step_payload FROM steps ORDER BY idx'))
    counts, unknown, upper_bound, requests, asynchronous = Counter(), [], 0, 0, 0
    for index, kind, metadata, payload in rows:
        # Current CLI format:14 user,15 assistant,132 explicit tool,101 async event.
        if kind in (14, 15):
            continue
        names = _known_names(metadata) | _known_names(payload)
        if kind not in (101, 132) or len(names) != 1:
            unknown.append({'index': index, 'step_type': kind})
            continue
        upper_bound += 1
        if kind == 132:
            requests += 1
            counts[next(iter(names))] += 1
        else:
            asynchronous += 1
    verified = bool(requests and not unknown)
    return {'success': True, 'conversation_id': conversation, 'read_only': True,
            'tool_requests': requests, 'tools': dict(counts),
            'asynchronous_command_events': asynchronous,
            'tool_calls_upper_bound': upper_bound if verified else None,
            'unknown_records': unknown, 'target': limit,
            'target_status': ('met' if upper_bound <= limit else 'exceeded') if verified else 'unverified',
            'scope': 'This CLI trace only; source preparation and other agents are excluded.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('conversation')
    parser.add_argument('--limit', type=int, default=60)
    args = parser.parse_args()
    try:
        print(json.dumps(measure(args.conversation, args.limit), ensure_ascii=False, indent=2))
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(json.dumps({'success': False, 'error': str(exc)}))
        raise SystemExit(1)
