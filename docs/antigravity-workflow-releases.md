# Antigravity workflow repair releases

This implements the approved four-phase workflow plan. Existing sequences, original
scripts, credentials, agent-specific configuration and the older visual-library
plan remain preserved. Runtime receipts and client media stay outside Git.

## Release 1: installed tools and diagnostics

`scripts/deploy_agent_tools.py --install` backs up and replaces existing controller
and OpenCode helper copies with repository-loading entrypoints. It includes the
active Antigravity plugin copies, preserving skill metadata and plugin settings.
`scripts/sync_editflow_agent_guidance.py` is a compatible deployer entry point.

`doctor` reports helper hashes, OpenCode CLI version/defaults, installation/export
capabilities and live bridge connectivity. Installation probes persist across CLI
runs and invalidate on binary/default/Python changes. Live identity is never cached
for an edit. OpenCode uses its authenticated CLI with normalized provider/model
IDs, UTF-8 argv/JSON, compact status and a bounded wait. Durable mutation receipts
prevent replay of uncertain, rejected or interrupted requests.

Validated failures: incorrect endpoints, model prefixes, newest-first response
shapes, authentication rejection, malformed/unstructured responses, Unicode,
PowerShell/Windows argv quoting and uncertain mutation outcomes. Live read-only
OpenCode status succeeds; no paid generation is needed to verify transport.

## Release 2: saved preparation and exact compiler operations

`prepare-edit` saves exact source/revision/fingerprint, clause, transcript/log
reference, offset, words, range verdict and immutable operations. Missing word
evidence remains unverified. The package writer calculates the Markdown revision
and reports malformed JSON by filename/line/column. Revised sources, packages,
evidence or samples invalidate execution. Reviewed pictures/music and an explicit
ending use the compiler's existing frame grid and batch builder.

`execute-plan` requires the exact live project and creates one new review sequence.
It dispatches the saved compiler operations once, preserving camera V1/A1 links and
separate A2 narration. A missing sequence identity or timeout stays unknown. A
durable execution receipt is independent of caller-supplied request IDs.

Regression: Bilal0.00–1.70s fails against words1.22–2.60s; Iqbal51.40–55.633s fails
both omission and next-sentence overlap. Continuous frame boundaries and a silent
visual ending are tested without extending dialogue OUT.

## Release 3: final picture, save and export

Thin MCP tools and matching CLI commands expose genuine Premiere PNG inspection,
guarded save and export. Capture pages explicitly report remaining times and
cursors; the final frame is prioritized when a page limit is reached. Source
fallbacks never become native picture approval. Full snapshots stay in saved QA
JSON while MCP returns bounded metadata and current-page frame paths.

Save/export require the exact active target. Export receipts retain native job ID,
route, output/preset identity and unknown outcomes. AME queued jobs and truthy
error strings cannot become completed files. Verification requires ffprobe and full
decode, and later changed/missing files lose completion. Repeated direct-export
Unknown Error for the same host/preset is diagnosed without another dispatch.
Structure, picture, listening and export verdicts remain separate.

## Release 4: deployment and prepared Script53 run

Installed entrypoints were checked against their canonical repository wrappers and
the active plugin CLI exposes the new commands. The review uses a separate copy:
`<project>/Finals/Script53_Workflow_Benchmark_20261103.prproj`. Inputs and outcomes:
`<project>/Script53_Production/Workflow_Benchmark_20261103/handoff.json`.

Preparation reused recovered human word logs and aligned only the missing4.32s
narration using the existing local Whisper service. The original human-source
revision at alignment is unknown and explicitly recorded. No bank retranscription
or provider generation was performed. Twelve speech cuts and eight reviewed slots
compile to54 operations:27.666667s dialogue plus2.333333s opaque construction-site
ending. The unrelated rooftop range2–4.5s was rejected despite valid file links.
Music is recorded separately pending listening; it is not falsely marked reviewed.

`scripts/benchmark_antigravity.py` launches one scoped Antigravity prepared-review
task with per-session settings, writes a receipt before launch and never retries a
timeout. It does not assemble anything itself. The runtime brief/result/dispatch
are under `data/output/antigravity-workflow-benchmark-20261103/`.

The prepared run completed with20 tool requests (8 reads,7 commands,4 progress
updates,1 write) and3 asynchronous completion events. The conservative23-event
count is below60; the baseline was249 calls. This comparison excludes earlier
asset preparation/graphics and does not represent a from-scratch production.
One54-operation batch succeeded, no commands failed, no assembly rebuild occurred,
all11 camera V1/A1 links passed, and all47 native samples were captured in2pages.
The copied project saved successfully.

End-to-end CLI time was713.062s (11m53s). From launcher dispatch to the assembly
result was approximately423s (7m03s), including startup. The agent's15s figure
measures its assembly call, rather than end-to-end time to first assembly. Most
startup time precedes the first production commands; retain both measurements.
Preparation was not instrumented in the initial run: corrected-plan time can only
be estimated from artifact mtimes (about28s), excluding source build/alignment and
review. Future `prepare-edit` responses include measured `elapsed_seconds`.

Independent native review rejects the agent's blanket "zero defects" picture
verdict: talking heads at0–2s,3.433–5.033s,22.233–27.667s remain visibly flat beside
normalized construction shots. Color matching still needs correction. The actual
replaced rooftop interval is19.733–22.233s, not2–3.433s as the agent reported.
The bridge at5.033–9.033s is an opaque full-screen interlude, not a lower-band
overlay. Ending footage at27.667–30s is opaque and shows the relevant site; no
ending black was observed in the sampled final result. Picture instructions now
require timed observations per category, rather than a generic approval sentence.

Speech listening remains pending, music is omitted pending listening, and export
is blocked because AME was not detected. No queued/export-complete claim was made.
This is a passed structural/workflow test with identified production limitations,
not final approval of the film. Detailed outcomes are saved beside the handoff.
`scripts/measure_antigravity_tools.py CONVERSATION_ID` reproduces the bounded
read-only tool count; an unknown trace format leaves the target unverified.

## Checks

- Python:108 targeted preparation, adapter, production, metrics, integration and existing
  assembly/EDL regressions pass.
- Native JavaScript:36 captions, production and existing assembly checks pass.
- Installed plugin CLI help, live doctor and OpenCode read-only status pass.

Command/evidence examples: [agent workflow](agent-workflow.md),
[native QA](agent-production-qa.md), [OpenCode adapter](opencode_adapter.md).
