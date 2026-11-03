# EditFlow architecture

This describes the maintained production path as of 2026-11-03. Start with the
[system guide](docs/system-guide.md) for the user-facing explanation and
[current status](docs/current-status.md) for implemented versus preview behavior.
The built-in chat remains available where configured; it is not required for the
external-agent production workflow described here.

## Components and communication

```mermaid
flowchart TD
    Editor[Editor in Premiere] --> Panel[EditFlow CEP panel]
    Agent[Antigravity or another external agent] --> MCP[MCP tools / maintained CLI]
    Agent --> OpenCode[OpenCode graphics delegation]
    MCP --> Services[Shared production services]
    Panel <--> Backend[Local FastAPI backend]
    Services <--> Backend
    Backend <--> Bridge[CEP WebSocket / RPC bridge]
    Bridge <--> JSX[ExtendScript dispatcher and modules]
    JSX <--> Premiere[Premiere project and sequence DOM]
    Services --> Disk[Project artifacts, receipts and media]
    Backend --> Index[Registry, transcript cache and visual index]
    Backend --> Whisper[Local speech transcription]
    Backend --> Vision[Configured visual analysis / existing annotations]
```

The server defaults to `127.0.0.1:8765`. The CEP client uses HTTP/WebSocket for
backend communication and Adobe CSInterface for ExtendScript. External native
operations use the existing backend-to-panel RPC route, not direct Python access
to Premiere's DOM. Backend availability and CEP connectivity are separate checks.

## Entry points

| Entry | Responsibility |
|---|---|
| `EditFlowAI.bat`, `run.py` | Installation/startup and repository virtual environment. |
| `backend/main.py` | FastAPI routers, lifecycle and no-cache panel asset serving. |
| `cep-panel/client/src/main.js` | Panel views, session/client identity and RPC handling. |
| `cep-panel/client/src/story-cut-view.js` | Selected brand/project/scripts, visual-source controls and plan freshness. |
| `backend/mcp_server.py` | Structured tool definitions, shared service dispatch and Premiere RPC client. |
| `scripts/editflow_cli.py` | Maintained shell interface to the same tools/services. |
| `skills/editflow-controller/SKILL.md` | Production instructions for agent hosts. |
| `scripts/deploy_agent_tools.py` | Backs up and updates existing installed skill/helper wrappers. |

Installed wrappers under supported Codex, Antigravity skills/plugins and OpenCode
locations load repository logic. Host metadata/configuration stays separate. The
`EDITFLOW_REPO_ROOT` environment variable can relocate wrapper resolution. Existing
MCP sessions need reconnection to discover changed tool definitions; each CLI
invocation imports current code.

## Domain ownership

| Domain | Maintained services |
|---|---|
| Project ownership and previous-script access | `project_scripts.py`, `script_catalog.py`, `brand_context.py` |
| Media identity, exact path resolution and framing | `media_fingerprint.py`, `media_resolver.py`, `media_framing.py` |
| Transcript reuse and speech recognition | `whisper_service.py`, `transcribe/`, `models/sqlite_registry.py` |
| Existing visual metadata and matching | `visual_library_service.py`, `broll_placement_engine.py`, `timeline_visual_service.py` |
| Small active folder/bin visual selection | `basic_visual_sources.py`, `source_registry.py` |
| Larger policy foundation and migration previews | `source_registry.py`, `source_migration.py` |
| Script packages, evidence and immutable production artifacts | `agent_script_package.py`, `edit_preparation.py` |
| Compiler operations and batch policy | `script_assembly_service.py`, `edl_policy.py` |
| Guarded prepared execution and diagnostic coordination | `production_execution.py` |
| Native inspection/save/export and completion verification | `premiere_production.py` |
| Installation facts and authenticated OpenCode calls | `agent_environment.py`, `scripts/opencode_dispatch.py` |
| Caption models, drawing and overlay export | `cep-panel/client/src/captions/`, `backend/services/subtitles/` |

Python service names in this table are relative to `backend/services/`, except
`models/sqlite_registry.py`, which is under `backend/`. Panel code has no bundler:
ES modules load directly in Premiere's CEF. ExtendScript runs in a separate older
JavaScript environment; its modules live in `cep-panel/extendscript/`.

## Script-to-sequence data flow

1. Project context resolves the selected dated production project, current scripts,
   same-brand references and profile defaults. An explicit link supplies ownership
   for a legacy script; a shared folder name does not infer it.
2. Markdown is the current readable intent. Its adjacent execution package has a
   matching normalized-text SHA-256 revision and exact cut links/ranges. Stale
   packages cannot silently override current words.
3. `prepare_edit()` calls the existing compiler, checks source-specific word
   evidence and reviewed placements, validates frame-aligned ranges/coverage, and
   saves a manifest, immutable prepared plan and operation list.
4. `execute_prepared_edit()` revalidates artifact integrity/source revisions and
   reads the live project. It reserves an execution receipt before sending the
   compiler's operations in one `processEDL` request. It creates a new review
   sequence rather than changing a user's existing sequence by inference.
5. The backend routes the request to the connected CEP client. The ExtendScript
   dispatcher invokes `clip_manager.jsx`; `processEDLOps()` checks the target and
   stops after the first failure. Partial created outputs are labelled incomplete.
6. Validation reads the exact native target. Inspection captures actual Premiere
   PNGs and saves full snapshots/contact sheets locally. Save/export wrappers keep
   target/job identity and separate unknown, queued, failed and completed outcomes.

Preparation and package writing do not need a live backend or mutate Premiere.
They also do not launch ASR or provider generation themselves. Missing/disputed
word evidence must be supplied from a scoped transcription/alignment step.
Native execution/review/save/export require the live connection.

## State and authority

| State | Location / authority | Why it must be preserved |
|---|---|---|
| Editable script | Selected project's `Scripts/` or explicitly linked original | Current wording and project ownership. |
| Package | Adjacent `.editflow.json` | Exact links and Markdown revision for execution. |
| Profiles | Brand `AI Workflow/brand.editflow.json`, then `AI Automation/brand.editflow.json`, then `editflow.project.json` | Optional defaults/overrides; project voice keys take precedence. |
| Media | Original raw/visual paths, including paths found in Premiere bins | Linking/indexing does not require media relocation. |
| Prepared artifacts | Default `<project>/.editflow/prepared/`, or explicit output directory | Source/evidence guards, review evidence and deterministic operations. |
| Transcript cache | Configured media cache, including `data/media_cache/transcripts/`, and SQLite | Avoid repeated recognition; cache keys depend on source/range/engine/model. |
| Source registry | Configured SQLite database | Includes memberships and policy, not just disposable caches. |
| Existing visual index/config | `data/visual_library/`, plus imported library annotations | Descriptions, configured folders and verified visual evidence. |
| Execution receipt | Beside the prepared artifact | Prevents duplicate assembly even if request ID changes. |
| OpenCode request ledger | `data/opencode_requests/` or `OPENCODE_STATE_DIR` | Prevents repeated generation after rejection/unknown outcomes. |
| Installation cache | `data/production/agent_environment_cache.json` | Cached binary/default/runtime facts; never live project identity. |
| Native QA | Explicit inspection output directory | Actual PNGs, snapshot, sample plan and remaining capture pages. |
| Export receipt | `<output>.editflow-export.json` | Route/preset/job/output identity and completion reconciliation. |
| Premiere edits | Active project/session until saved to `.prproj` | Backend success does not itself establish a saved or exported production. |

Configuration paths are defined by `backend/config.py`; the configured brands
root defaults to `D:/MARKETING`. Do not delete all `data/` as a cache reset.
Provider credentials and local agent permissions are separate configuration;
helper deployment does not rewrite them.

## Visual selection versus full policy

The basic project visual selector stores exact folder/bin membership in the source
registry and constrains existing visual matching/context. No explicit sources means
the existing library is used. Explicit sources with no eligible enabled members
mean an empty selection. The `None` versus empty-list distinction is intentional.

The broader raw-dialogue/visual/reference resolver and migration-preview APIs are
foundation work. They are not yet enforcement across all consumers. A visible
registry table or preview result does not establish a completed transcript-bank
migration or a production-wide folder exclusion control.

## Tool and route boundaries

Relevant route groups include `/api/premiere`, `/api/script-assembly`,
`/api/visual-library`, `/api/library-sources`, `/api/captions` and `/api/whisper`.
Use the maintained MCP/CLI contracts for routine production; inspect actual router
files when developing an API change rather than guessing endpoints.

The older `backend/services/agent/` loop, `/api/agent` route and panel agent mode
remain internal-chat functionality. The mode is selected through panel state.
External production agents call `backend/mcp_server.py` or the CLI directly and do
not require that loop or its provider configuration.

## Invariants for changes

- Source identity and revision matter; a basename, script history or vision tag
  cannot establish exact spoken words/timing.
- Retain linked camera V1/A1 audio and handles. Narration is separate on A2;
  reviewed graphics/music use the same batch builder as the dialogue.
- Preserve the full intended phrase. A visual/music ending must not be created by
  extending camera OUT into another sentence.
- Transparent talking-head overlays respect the face-safe band. Opaque graphic
  interludes without a speaker have a different layout rule.
- Check the exact live target before mutations; never substitute cached identity.
- Record before dispatch. An uncertain mutation is not safe to replay. Native
  batch execution is not a rollback transaction.
- Structure, picture, listening and export are independent verdicts. A file/link
  check or successful tool response does not certify the other stages.
- Use native pixels for final picture review and actual audio for listening.
  Probe/decode a recorded export before calling it completed.

Detailed contracts: [agent workflow](docs/agent-workflow.md),
[production QA](docs/agent-production-qa.md), [OpenCode](docs/opencode_adapter.md).
Implementation/test entry points: [developer guide](docs/developer-guide.md).
