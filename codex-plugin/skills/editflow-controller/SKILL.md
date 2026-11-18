---
name: editflow-controller
description: Work with EditFlow projects, transcripts, brand visual libraries, script packages, and Premiere sequences. Use alongside brand-script-formulation for transcription and scriptwriting; use this controller for project discovery, media, packaging, and requested production actions.
---

# EditFlow Controller

This repository's `skills/` directory is the source of truth for Codex and Antigravity instructions. Pair this skill with `../brand-script-formulation/SKILL.md` whenever the task includes transcription or creative scripting.

## Project setup and context

Use `D:/AI_VIDEO_AUTOMATION/EditFlowAI/.venv/Scripts/python.exe D:/AI_VIDEO_AUTOMATION/EditFlowAI/scripts/editflow_cli.py` or the installed EditFlow MCP tools.

1. Run `doctor` once to confirm the maintained tools and live bridge. Check project/sequence identity again immediately before any Premiere operation.
2. Identify the brand and dated project. Use project listing/context tools (`projects`, `context --project ... --compact`; MCP equivalents `editflow_list_projects`, `editflow_project_context`). Read the active brand's `AGENTS.md`, workflow/profile, campaign brief, and relevant script instructions. Brand and campaign rules override generic examples.
3. Use context paths and the same-brand script catalog. Read only relevant previous scripts; they are references, never evidence for new dialogue. Keep new work in the selected project's returned `paths.scripts` folder.
4. Inspect project transcripts and source media. Prefer current, revision-matched transcripts and raw/project-owned footage. Check registered brand Visual Library folders and verified shot metadata before proposing visuals. Separate existing assets from generated media and unmade concepts. Do not assert a library asset exists based on its name alone.
5. If a user names a transcription tool, try that supported route. Otherwise use the configured local EditFlow route. Record actual model/engine and source. Preserve raw transcription separately from reviewed text; follow `brand-script-formulation` for verification and writing.

## Script files and packages

- Markdown is the readable, editable script. Use the established cut-list: source path, source-relative IN/OUT, measured duration, cumulative timeline, speaker, verbatim line or labeled generated VO, and edit notes. Keep all ranges traceable to real source media and transcript evidence.
- `.editflow.json` is an execution sidecar, not a replacement for Markdown. Create it only when compilation/assembly is requested or the user asks for the package. Use `editflow_write_script_package` or `write-package`; this updates the matching Markdown revision and checks `docs/agent-script-package.schema.json`.
- For timing-sensitive phrase cuts, use word-level transcript evidence tied to source path and revision. Segment-only timing is approximate and must not be presented as verified. Keep adjacent word evidence to ensure an OUT does not clip a phrase or enter the next sentence.
- Previous scripts stay references unless explicitly assigned. Do not infer project ownership from dates or move/copy shared scripts without request.

## Respect the requested stage

Treat these as separate stages: transcribe; draft/revise scripts; write package; compile/prepare; assemble a new sequence; create narration/visual assets; save/export. Complete only stages the user requested. A request for scripts does not imply Premiere edits, sequence creation, captions, VO, or generated visuals. Never generate a fixed number of scripts, visual quota, or campaign format unless the brief asks for it.

For a requested compilation, use `prepare-edit` with the script, word evidence, and reviewed-media manifest. Review the prepared artifact, missing sources, exact ranges, and operations. When authorized, execute the prepared plan once to a new review sequence; do not rebuild the EDL clip by clip. Never modify an existing sequence by inference. A timeout is an unknown outcome: inspect its receipt and live sequence before any retry.

## Premiere safety and verification

- Keep linked native camera dialogue on V1/A1 with source handles; generated narration uses A2 and music a separate track. Do not unlink camera audio or infer J-cuts.
- Fit media proportionally and preserve focal subjects. For 1080x1920 talking heads, keep overlays in Y1350–1720 and clear of faces; full-screen interludes should be opaque footage.
- Validate and inspect the exact intended sequence. Review native frames for relevance, crop, graphics, color, and ending; listen to clause joins when requested. Structure checks do not prove audible or creative quality.
- Save/export only when asked. A queued export is not a completed export; verify the resulting file before reporting completion. Preserve exact project/sequence IDs and report unknowns plainly.
- Captions remain opt-in. Generation services retain their own provider, voice, and credential configuration; never invent a voice or silently invoke paid generation.

## References

Read `docs/agent-workflow.md` for evidence, package preparation, and the single-batch contract; `docs/agent-production-qa.md` for native inspection and QA; `docs/agent-script-package.schema.json` for sidecar fields; and `docs/project-scripts.md` for script ownership/catalog behavior. Plans and historical walkthroughs describe milestones, not necessarily current behavior. Prefer `docs/current-status.md` and live tool results for feature status.
