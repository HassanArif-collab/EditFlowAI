# EditFlow agent workflow

The creative agent remains external: Codex, Antigravity, OpenCode, or another MCP/CLI
host. EditFlow resolves and validates media, transcribes when needed, previews plans,
and executes deterministic Premiere operations. There is no internal LLM requirement.

Assemble through one `processEDL` batch, never per-clip agent calls. Camera footage
on V1 retains linked native A1 audio and source handles; generated narration uses A2.
The batch policy accepts legacy `path`, `time`, `in_point`, `out_point`, and `bin_path`
fields, restores native camera audio, and interprets legacy scale=108 as a fitted
relative punch. Transparent overlay bounds are checked across their animation and
placed in Y1350–1720 at 1080×1920, scaled proportionally for other output sizes.
Alpha quantization noise below 1% opacity is excluded from the visible bounds.
These checks are cached by asset revision. Write standalone Python utility scripts;
reuse the existing OpenCode delegation workflow for graphics without duplicate jobs.

1. Run `.venv/Scripts/python.exe scripts/editflow_cli.py doctor` once. Installation
   checks are cached. An offline bridge blocks editing; cached project data is not
   live identity. Installed controller/plugin scripts load the maintained repository.
2. Select the actual brand and dated project with `projects --brand "..."` and
   `scripts --project "..." --prepare`. Source footage may remain shared at brand level.
3. Run `context --project "..." --compact` for bounded counts and source paths, or
   omit `--compact` when the full media/visual context is needed. MCP equivalent:
   `editflow_project_context` with optional `compact: true` (full remains the default).
   Read existing local instructions, transcript files,
   speaker cross references, shot logs and the current brief. This command returns
   file paths and verified visual metadata; it does not generate scripts or consume
   provider credits. MCP equivalent: `editflow_project_context`.
4. Write `<project>/Scripts/<campaign>.md`, including exact quotes and source ranges.
   Explicitly label generated narration, graphics and any footage still required.
5. Write `<campaign>.editflow.json` through `editflow_write_script_package`, or
   `write-package --project "..." --script "..." --input "package.json"`. The writer
   serializes paths and calculates the Markdown revision; invalid JSON identifies
   its filename, line and column. The schema is
   [agent-script-package.schema.json](agent-script-package.schema.json). Every cut
   links a real file, its type, and exact source IN/OUT. Alternative versions have
   unique IDs including `primary`. `script_revision` is SHA-256 of the Markdown text
   decoded as UTF-8 and encoded back to UTF-8, with normal text newline normalization.
6. For production use `prepare-edit --project "..." --script "..." --evidence
   "speech.json" --reviewed-media "shots.json" --output "..."`. The legacy
   `compile-script` remains a preview. Preparation saves a compact manifest,
   immutable compiled plan and frame-aligned operations. It reuses evidence tied
   to the exact source path, revision and fingerprint. Segment-only timestamps
   remain unverified and produce no executable production artifact.
   Review cuts, durations, missing assets, narration, graphics and proposed B-roll.
   The API returns the entire intended plan even when sources are missing, but returns
   no executable operations until blocking errors are resolved. A changed Markdown
   revision blocks an outdated execution sidecar. The panel rechecks revisions on apply.
7. Apply with `execute-plan --plan "COMPILED_PLAN.json" --project-path "EXACT.prproj"`.
   This dispatches the compiler operations once. A durable execution receipt prevents
   another dispatch even if the caller changes request ID. An uncertain outcome
   requires inspecting that receipt and the live sequence. Rough cuts create a new sequence; timeline overlays
   duplicate the current sequence first. The open Premiere project must match the
   selected dated project. A failure stops later operations and labels a partial
   draft INCOMPLETE. Premiere does not expose a transaction/rollback API for this batch;
   the original sequence remains the reference, and multiple undo steps may be needed.

Speech evidence input is a JSON object with `schema_version: 1` and `cuts`:

```json
{"cut_index":1,"source_file":"D:/Brand/Raw/speaker.mp4",
 "source_revision":"SIZE:MTIME_NS","intended_quote":"Don't miss out",
 "transcript_path":"D:/Brand/Evidence/words.json","excerpt_offset":0,
 "timing_basis":"absolute","start":1.22,"end":2.6,
 "words":[{"word":"Don't","start":1.22,"end":1.58},
          {"word":"miss","start":1.58,"end":1.8},
          {"word":"out","start":1.8,"end":2.6}]}
```

Use one item per intended spoken cut, with actual word timestamps. Include adjacent
words to detect an OUT entering the next sentence. `excerpt_relative` timing adds
the explicit excerpt offset once. A phrase's first and last words must fit within
the selected cut; changing only the declared start/end cannot manufacture evidence.
ASR provenance and final listening approval remain distinct.

Reviewed-media input has `schema_version: 1` and `placements`. Each placement has
`reviewed: true`, `kind` (`visual`, `graphic`, `music`), absolute `source_file`,
`source_in`, `source_out`, `timeline_start`, and zero-based `track`. Its `review`
contains `purpose`, an `inspected_range` covering the selected range, and existing
`sample_paths` keyed `start`, `mid`, `end` for pictures. Music requires
`listening_notes` instead of images. Visual/graphic tracks start at1 (V2), music
at2 (A3). These placements replace automatic B-roll guesses for this plan. A visual
or music tail uses `ending: true`; dialogue OUT must not be extended to fill it.
The service blocks uncovered visual intervals, including a narration/music tail.
Prepared artifacts also guard their evidence, samples, script and sidecar against
later changes; regenerate a plan after an actual input revision.

Before export or resuming a paused edit, run this read-only check with the saved
Premiere project path and the exact intended sequence ID:

```
.venv/Scripts/python.exe scripts/editflow_cli.py validate-sequence --project-path "D:/Brand/Project/Finals/Edit.prproj" --sequence-id "EXACT-ID" --max-problems 20
```

MCP equivalent: `premiere_validate_sequence`. It performs one live native read,
does not activate the target sequence, and refuses another project or an unknown
sequence ID. `success` means the read succeeded; inspect `checks` and `counts` for
the validation verdict. Missing/offline file checks exclude known generated graphics
and adjustment layers. A fileless item is unknown rather than a missing file.
V1 footage requires a verified native link to source-aligned, enabled audio on A1;
hosts without the link API report unknown. Temporal visual coverage merges enabled,
unmuted clips on every video track, so V2 can cover a V1 gap. It does not establish
rendered black frames, full-frame opaque coverage, audible dialogue, or mixing levels;
those checks remain unknown and require media/render inspection.

Save a local resume checkpoint after each verified stage. Record the exact target
project/sequence, current script revision, asset fingerprints, completed stages,
the one `processEDL` request ID, and any queued export job ID. This small utility
writes JSON evidence only and makes no Premiere or provider calls:

```
.venv/Scripts/python.exe scripts/production_checkpoint.py save --output "D:/Brand/Project/Scripts/resume.checkpoint.json" --project-path "D:/Brand/Project/Finals/Edit.prproj" --sequence-id "EXACT-ID" --script "D:/Brand/Project/Scripts/campaign.md" --asset "D:/Brand/Project/Visuals/card.mov" --completed-stage compiled --completed-stage assets_verified --request-id "ONE-BATCH-ID"
.venv/Scripts/python.exe scripts/production_checkpoint.py verify --checkpoint "D:/Brand/Project/Scripts/resume.checkpoint.json" --max-problems 20
```

Repeat `--asset` and `--completed-stage` as needed. Use `--export-job-id` for a real
queued AME job. Existing checkpoints require explicit `--replace`. Script revisions
use normalized UTF-8 text; asset fingerprints use resolved path, byte size and
nanosecond modification time to avoid rereading large footage. These fingerprints
detect normal file revisions, not adversarial changes that preserve size/time.
Stage names record observed evidence; the helper does not certify a completed edit.
On resume, verify local fingerprints, read the recorded live sequence, then continue
only the unfinished work. A changed script or asset requires review/recompilation.
Reuse the reviewed operations in one `processEDL` batch. Never replay a timed-out
mutation or launch a second generation/export job without inspecting its outcome.

Keep agent replies bounded: identity and paths, stage/count summary, at most 20
actionable problems, and omitted counts. Read individual relevant artifacts next;
avoid printing full transcript, media, visual, or timeline arrays repeatedly.

For Antigravity headless delegation, verify that the selected account supports the
requested execution mode. A CLI response labelled `SUCCESS` with an empty response
and `denied_actions` is a blocked run, not a finished production. Add the actual
brand/project directories to that session's workspace. When the user has authorized
execution, use documented per-session command/artifact settings that permit that
work while preserving deny rules; do not change global permissions. Resume the same
conversation and inspect artifacts before retrying jobs. CLI versions that store
conversations in SQLite may not produce the legacy transcript.jsonl polled by older
delegators; inspect bounded status/artifacts instead of dumping the conversation.

Design graphics in the composition where they will be used. Transparent talking-head
overlays are fitted to the lower face-safe band by the existing policy. Full-screen
graphic interludes without visible speakers should be delivered as opaque video
with their intended background, rather than alpha cards that the policy would shrink.
Review animated previews composited with real footage before a full render. Pixel
and safe-zone checks do not establish creative quality.

`exportSequence` validates any supplied project/sequence guards, an existing `.epr`
preset and an absolute output file path whose parent exists. An existing preset
file still needs encoder compatibility; prefer an explicitly reviewed preset.
Only a valid nonzero encoder job ID establishes `queued: true`; the response
returns that ID and requests `startBatch`. Queued means accepted by AME, and the
batch-start return value is reported as observed. `completed` remains false and
completion status unknown until encoder completion and the resulting file have
been verified. A queue/start failure must be inspected before another export.

Recorded dialogue must not be paraphrased into a fake quote. Segment-only transcripts
do not establish word timing. Reuse the fingerprinted Whisper cache/registry where
word timing exists; request transcription/alignment only for sources that need it.
An ellipsis is not permission to invent sub-phrase timings. Preserve curated ranges.

Visual selection is brand-scoped. Verified descriptions override filename heuristics.
Frame samples/thumbnails are excluded. Talking heads, banned assets and unapproved
AI assets are excluded from automatic B-roll. Relevant distinct shots take priority;
leave the speaker visible when the relevant pool is empty. Do not depict snow,
elderly drop-offs or other factual events with unrelated footage. `fill` fits footage
proportionally; `contain` protects diagrams/text. `zoom` is relative to the fitted size;
optional `focal_point` uses normalized coordinates in the displayed frame.

Captions remain opt-in and share one preview/export renderer. English metrics do not
inherit Urdu fallback glyph height; Urdu text retains calligraphy clearance.

Provider defaults can live in `<brand>/AI Automation/brand.editflow.json` or
`<brand>/AI Workflow/brand.editflow.json`; `<project>/editflow.project.json` overrides
them. The optional `voice` object accepts `speaker`, `model`, `speed`, `volume`,
`emotion`, and `dict_id`. Credentials remain in the existing provider configuration.
MCP narration requires `project_folder` and saves inside the project's `Voice/Generated`.
A brand without a configured voice must name its voice explicitly. Named voices use
the existing `voice_studio.py` controller; `EDITFLOW_CARTESIA_CONTROLLER` can relocate it.
Magnific keeps its existing host OAuth flow. Set `MAGNIFIC_TOKEN_PATH` when relocating
its token file; it must never choose an arbitrary token belonging to another service.

Disconnected edits fail immediately. Read bridge status and the actual sequence after
a timeout before retrying. The RPC API accepts an optional `request_id` to deduplicate
retries and `target_client_id` when several CEP sessions are connected. A timeout is
an unknown outcome, not permission to replay a mutation automatically.
