---
name: editflow-controller
description: Edit project-specific videos through the existing EditFlow Premiere MCP, verified source packages and native picture inspection. Use for production and troubleshooting across brands.
---

# Maintained EditFlow production controller

Use `EDITFLOW_REPO_ROOT` or `D:/AI_VIDEO_AUTOMATION/EditFlowAI` and its
`.venv/Scripts/python.exe scripts/editflow_cli.py`. These commands and the MCP
equivalents are maintained in that repository. The host supplies the tool namespace.

1. Run `doctor` once. Read its actual capabilities and entrypoint diagnostics.
   Keep version checks cached; live project/sequence identity is checked per edit.
2. Select the dated production project and use `context --project "..." --compact`.
   Read only relevant brand rules, script, transcripts and indexed shot descriptions.
   Store scripts in that project's Scripts folder; keep legacy scripts as references.
3. Save a revision-matched package with `editflow_write_script_package` or
   `write-package --project "..." --script "..." --input "draft.json"`. The structured
   MCP writer avoids manual Windows-path quoting. Exact quotes/ranges belong to the
   actual source, not similarly named files or timecodes from an edited final.
4. Run `prepare-edit --project "..." --script "..." --evidence "speech.json"
   --reviewed-media "shots.json" --output "..."`. Retain the manifest and immutable
   compiled plan paths. Resolve errors; absent word evidence is unverified. See
   `docs/agent-workflow.md` for the evidence and reviewed-media contracts. Reuse
   fingerprint/revision-bound evidence; align only missing or disputed excerpts.
5. Antigravity directs the video and delegates requested graphics to OpenCode.
   Use `scripts/opencode_dispatch.py` with `create-session`, `dispatch`, compact
   `session-status` and bounded `wait`. Provider is `opencode`, raw default model is
   `deepseek-v4.1-flash-free`. Keep one job/request ID. Unknown outcomes require
   inspection, never redispatch. Review an animated preview over actual footage.
6. Execute the prepared artifact through `execute-plan --plan "..." --project-path
   "EXACT.prproj" --sequence-name "NEW review name"`. Use its existing operations
   and recorded request ID; never rewrite the EDL or assemble clip-by-clip. It creates
   a new review sequence. Never change an existing user's sequence by inference.
7. Run `validate-sequence` and `inspect-sequence` with exact project/sequence IDs.
   Inspect the actual native contact sheet and any remaining capture pages. Review
   full selected B-roll ranges at start/middle/end, not merely filenames or tags.
   Listen to intended clause joins. Keep structural, picture, speech and export
   verdicts separate. A successful native call is not creative or audible approval.
   Record picture observations by category (relevance, crop, graphics, color, ending)
   with actual timeline times and native frame references. Compare speakers for
   flat/log versus normalized color. A contact-sheet claim such as "zero defects"
   without those observations is insufficient. Distinguish opaque full-screen
   interludes from lower-band overlays; do not claim every graphic is lower-band.
8. Use `save-project` and `export-sequence` (or their premiere_* MCP equivalents).
   A queued export is pending. Use its recorded job/output for verification. Report
   a known unavailable route once; do not search SDK/app internals during editing.

Camera V1 retains linked native A1 audio and handles. Dedicated narration is A2;
music uses a separate track. Never strip native camera audio or unlink it for an
inferred J-cut. Preserve the full intended clause; add an explicit visual/music
ending rather than extending dialogue into the next sentence to force a duration.

Fit footage proportionally with verified focal coordinates. Over visible talking
heads, graphics including animation stay Y1350–1720 at1080x1920, excluding faces
Y300–1350 (scale proportionally for other resolutions). Full-screen interludes
without a visible speaker should be opaque clips; alpha overlays are fitted to the
lower band. Use the actual brand's palette/logo, not examples from another brand.
Captions remain opt-in. Existing Cartesia/Magnific controllers and credentials stay
in place; generation requires the user's production scope and selected brand voice.

After two failures of the same setup operation, report the exact blocker and proceed
with independent work. Use maintained commands instead of inline `python -c`, guessed
endpoints or editing helper source during production. Custom graphic renderers belong
to the scoped graphics task. Keep replies to changed facts, paths and actionable
failures. Save stage evidence immediately; avoid full logs/transcript/project dumps.

Further references: `docs/agent-workflow.md`, `docs/agent-production-qa.md` and
`docs/agent-script-package.schema.json`. Existing user authorization determines
whether a reviewed plan may be executed autonomously; do not add approval loops.
