# Fast Premiere production and final-picture inspection

Use the existing EditFlow controller, compact context and project script package.
Reuse existing source/graphics manifests before searching or making utilities.

## Required before calling a video reviewed

1. Verify the exact project and sequence ID with `validate-sequence`. Its media/link
   and gap checks do not certify shot relevance, crops, color or complete speech.
2. Capture ACTUAL Premiere output, not a separately composited graphics mockup:

```
.venv/Scripts/python.exe scripts/editflow_cli.py inspect-sequence --project-path "D:/Brand/Project/Finals/Edit.prproj" --sequence-id "EXACT-ID" --output "D:/Brand/Project/QA/Native"
```

The sequence must already be active; another target fails without switching it.
Default capture samples all video-track midpoints and overlay boundaries. Each
batch is capped at 24 frames; the first page prioritizes the ending when paginated. For
targeted checks use `--times 2.7 8.5 15.3 21.1 27.5`. The helper restores the
playhead via the existing capture API and never trims/assembles/saves the project.
Read the returned manifest/contact-sheet paths, then visually open the sheet. Only genuine
`exportFramePNG` results enter the sheet; raw-source fallback is not final QA.
Native PNGs show actual crop, effects and graphics. They do not prove audible sound.
MCP equivalent: `premiere_inspect_sequence`. `next_cursor` and `unsampled_times`
identify remaining work; repeat with the same arguments/output and that cursor.
Changed sequence state invalidates the previous inspection. An incomplete page is
never a completed picture review. `scripts/inspect_sequence.py` remains a compatible
entry point using the same maintained service.

3. Reject an unrelated shot even when it is correctly scaled and tagged as B-roll.
   For each chosen source RANGE, inspect start/middle/end and record what is actually
   visible and why it supports that spoken beat. A correct file can move away from
   the site during a drone shot. Fit-to-screen alone does not make it appropriate.
4. Check speech at every join using native playback or an actual exported audio mix.
   Store exact source identity, quotation, verified word range and absolute excerpt
   offset once. Keep source handles. If evidence is segment-only, mark timing
   unverified; never shave a sentence to force30seconds. Re-align only flagged short
   excerpts; do not retranscribe the library. ASR cannot replace listening sign-off.
5. Verify one actual export for duration, completed words, mix/true peak and picture.
   A queued job or Unknown Error is not completion. A native API error alone does
   not prove that the host version cannot export headlessly.

## Bounded iteration

One preparation manifest, one scoped OpenCode graphics job, one assembly batch,
one native review sheet. Fix only identified failures, then check affected times.
If the same setup command fails twice, record the failure and use the maintained
helper or return a precise blocker; do not keep exploring app internals. Report
artifact paths, failed checks and needed corrections instead of full tool logs.
Use stage checkpoints so another agent resumes work rather than repeating discovery.

Save with `save-project --project-path "EXACT.prproj" --sequence-id "EXACT-ID"`
or `premiere_save_project`. A timeout preserves an unknown outcome and must not be
blindly retried. Save/export/capture require the exact active target and never switch
to a different project or sequence to make a command succeed.

Export with `export-sequence --project-path "EXACT.prproj" --sequence-id "EXACT-ID"
--output "NEW.mp4" --preset "EXISTING.epr" --route ame` (MCP:
`premiere_export_sequence`). Use `--route direct` only when that capability and
diagnostics support it. The output receipt stores request/job identity before
dispatch, so repeated calls cannot queue duplicate exports. `--route verify`
reconciles that same receipt against the output, ffprobe and full decode. Queued
does not mean completed; truthy error strings are errors. Reuse diagnosed failures
for the same host/preset; an encoder reported `not_detected` requires installing or
opening a working encoder route, rather than another application-source search.

Track four independent verdicts: structure, picture, speech and export. Record
unknown/pending explicitly. Passing one does not imply the other three passed.
For picture sign-off, record each category (relevance, crop, graphics, color,
ending) with timeline times and actual native frame references. Compare adjacent
speakers for unnormalized flat/log footage. Describe the actual replaced interval,
not the nearest unrelated construction sample. A generic "zero defects" verdict
does not establish these checks. Opaque full-screen graphics and transparent
talking-head overlays have different placement rules.
