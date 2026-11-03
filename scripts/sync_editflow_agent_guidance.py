"""Apply bounded-context guidance to the three existing local EditFlow skills."""
from datetime import datetime
from pathlib import Path
import hashlib
import json

repo = Path(__file__).resolve().parents[1]
roots = [Path.home() / suffix for suffix in (
    '.codex/skills', '.gemini/config/skills', '.config/opencode/skills')]
marker = '<!-- editflow-efficient-production:start -->'
end_marker = '<!-- editflow-efficient-production:end -->'
block = '''<!-- editflow-efficient-production:start -->
## Bounded production context and verification

Start with `context --project "..." --compact` (MCP `editflow_project_context`,
`compact: true`). Keep its artifact paths and read relevant scripts, transcripts
and shot descriptions; request full arrays only when needed. Batch related source
checks and retain verified ranges/fingerprints instead of scanning them again.
Match word caches by exact source identity/revision, not the first same basename.

Use `validate-sequence --project-path "EXACT.prproj" --sequence-id "EXACT-ID"`
(MCP `premiere_validate_sequence`) for one bounded live read without changing the
active sequence. Check its verdicts; rendered picture and sound remain separate QA.
Save verified stages with `scripts/production_checkpoint.py`; resume unfinished work
after checking local fingerprints and the live target. Never replay an unknown edit.
An export queued with a real job ID still needs a verified completed media file.

For graphics, review a short animated preview in its intended footage composition.
Alpha talking-head overlays use the lower safe band; a full-screen interlude without
a visible speaker needs opaque footage/graphics so the alpha fitter does not shrink
it. Load the actual brand's style; old example brands are not production defaults.
Keep replies to changed facts, artifact paths, counts and actionable failures.
For actual final-picture QA use `scripts/inspect_sequence.py` and read
`D:/AI_VIDEO_AUTOMATION/EditFlowAI/docs/agent-production-qa.md`. Source thumbnails
and separately composited graphics do not prove the final Premiere picture.
Details: `D:/AI_VIDEO_AUTOMATION/EditFlowAI/docs/agent-workflow.md`.
<!-- editflow-efficient-production:end -->'''
backup_root = repo / 'data/output/controller-skill-backups' / datetime.now().strftime('%Y%m%d-%H%M%S')
results = []
for index, root in enumerate(roots):
    skill = root / 'editflow-controller/SKILL.md'
    original = skill.read_text(encoding='utf-8')
    if marker in original:
        start = original.index(marker)
        end = original.index(end_marker, start) + len(end_marker)
        updated = original[:start] + block + original[end:]
    else:
        front_end = original.index('\n---', 3) + 4
        updated = original[:front_end] + '\n\n' + block + original[front_end:]
    updated = updated.replace('and `context --project "<dated project>"`.',
                              'and `context --project "<dated project>" --compact`.')
    updated = updated.replace('Use `context --project ...` (MCP: `editflow_project_context`)',
                              'Use `context --project ... --compact` (MCP: `editflow_project_context`, `compact: true`)')
    changed = updated != original
    if changed:
        backup_root.mkdir(parents=True, exist_ok=True)
        (backup_root / f'{index}-SKILL.md').write_text(original, encoding='utf-8')
        skill.write_text(updated, encoding='utf-8', newline='\n')
    results.append({'path': str(skill), 'changed': changed,
                    'sha256': hashlib.sha256(updated.encode()).hexdigest()})
print(json.dumps({'skills': results, 'backup_root': str(backup_root)}, indent=2))
