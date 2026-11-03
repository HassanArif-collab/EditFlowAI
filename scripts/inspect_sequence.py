"""Capture one guarded page of actual Premiere frames; never assemble or trim."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.services.premiere_production import inspect_sequence

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project-path', required=True)
    parser.add_argument('--sequence-id', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--times', type=float, nargs='*')
    parser.add_argument('--max-frames', type=int, default=24)
    parser.add_argument('--cursor', type=int, default=0)
    args = parser.parse_args()
    from backend.mcp_server import _call_premiere_rpc
    result = inspect_sequence({'expected_project_path': args.project_path,
        'sequence_id': args.sequence_id, 'output_dir': str(Path(args.output).resolve()),
        'times': args.times, 'max_frames': args.max_frames, 'cursor': args.cursor}, _call_premiere_rpc)
    print(json.dumps({key: value for key, value in result.items()
        if key not in {'frames', 'sequence', 'sample_times', 'sampled_times'}}, ensure_ascii=False))
    return 0 if result.get('success') else 1

if __name__=='__main__':
    raise SystemExit(main())
