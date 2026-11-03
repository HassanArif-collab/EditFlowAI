# Developer entry points

Read [the system guide](system-guide.md) and [architecture](../ARCHITECTURE.md)
before changing behavior. Use [current status](current-status.md) to distinguish
active integration from a preview or a preserved plan.

## Find the owning layer

| Change | Start here | Existing checks to inspect |
|---|---|---|
| Project paths and script ownership | `backend/services/project_scripts.py`, `script_catalog.py`, `brand_context.py` | Project/script/catalog tests under `tests/` |
| Story Cut display and freshness | `cep-panel/client/src/story-cut-view.js` | Corresponding panel JavaScript tests |
| Folder/bin visual selection | `basic_visual_sources.py`, `source_registry.py`, `backend/routes/source_policy_routes.py` | Basic visual/source-registry tests |
| Speech evidence, preparation and packages | `edit_preparation.py`, `agent_script_package.py` | `tests/unit/test_edit_preparation.py` |
| Compiler operations and framing | `script_assembly_service.py`, `media_framing.py`, `edl_policy.py` | `tests/test_script_assembly.py`, `tests/test_edl_policy.py`, `tests/unit/test_plan_to_edl_ops.py` |
| One prepared execution and receipts | `production_execution.py` | `tests/test_production_integration.py` |
| Native inspection/save/export | `premiere_production.py`, `cep-panel/extendscript/captions_manager.jsx` | `tests/unit/test_premiere_production.py`, `tests/jsx/premiere_production.test.js` |
| CLI/MCP contract | `scripts/editflow_cli.py`, `backend/mcp_server.py` | Production integration and agent-efficiency tests |
| OpenCode and diagnostics | `scripts/opencode_dispatch.py`, `agent_environment.py` | `tests/unit/test_opencode_dispatch.py` |
| Installed entrypoints | `scripts/deploy_agent_tools.py`, `skills/editflow-controller/SKILL.md` | Deployer check and installed helper `--help` |
| Captions | `cep-panel/client/src/captions/`, `backend/services/subtitles/`, `backend/routes/captions.py` | Caption model/render/native tests |

Service names without a directory in this table are under `backend/services/`.
Search with `rg --files tests` for the existing tests relevant to a change; older
and newer tests use several directories. Do not assume all tests live in one tier.

## Working rules

- Change maintained repository logic. Installed Codex/Antigravity/OpenCode helper
  copies are wrappers; deploy them rather than creating a second implementation.
- Keep host-specific metadata, credential handling and tool namespaces intact.
  Existing Cartesia/Magnific integration setup is separate from helper deployment.
- Keep production decisions in reviewed scripts/evidence, deterministic assembly
  in the compiler, and native mutations in the existing CEP bridge.
- Reuse source identity/revision evidence. A basename match cannot authorize a
  transcript, and an old script is not raw-source speech evidence.
- Preserve camera V1/A1 links and frame continuity. Reviewed visuals, graphics and
  music must use the same operation builder as the speech assembly.
- Treat a timeout as unknown. Record before dispatch; inspect before any repeat.
  Native Premiere operations are not a transactional rollback API.
- Keep responses bounded and save detailed artifacts. Never turn unknown picture,
  listening or export status into an approval based on success booleans alone.

## Focused verification

For a production-tool change, choose the relevant subset from:

```powershell
& '.\.venv\Scripts\python.exe' -m pytest -q tests/test_production_integration.py tests/test_agent_efficiency.py tests/unit/test_opencode_dispatch.py tests/unit/test_edit_preparation.py tests/unit/test_premiere_production.py tests/test_agent_tool_metrics.py tests/test_script_assembly.py tests/test_edl_policy.py
node --test tests/jsx/captions.test.js tests/native-assembly.test.js tests/jsx/premiere_production.test.js
```

These focused suites do not run a paid production. Live verification is a separate
explicit step: isolate a review project/sequence, keep originals, prepare once,
dispatch once, capture actual native frames and record independent review statuses.
The benchmark utilities are explicit commands, not background services:

| Utility | Purpose |
|---|---|
| `scripts/prepare_script53_benchmark.py` | Client-specific fixture recovery/preparation; can align its missing short narration locally. Not a generic new-brand setup utility. |
| `scripts/benchmark_antigravity.py` | Starts one scoped agent task with a dispatch receipt. Agent credits may be consumed. It does not edit Premiere itself. |
| `scripts/measure_antigravity_tools.py` | Reads a known CLI trace format and counts tool records without returning reasoning/command bodies. Unknown formats remain unverified. |

For docs-only changes, check referenced files, relative links/anchors and CLI help.
Do not assemble, transcribe or launch an agent merely to validate prose.

## Documentation maintenance

| Changed behavior | Update |
|---|---|
| New user-visible workflow or limit | `docs/system-guide.md` and `docs/current-status.md` |
| Command/schema/agent contract | Detailed agent workflow or adapter reference and controller skill |
| Setup, deployment or recovery | `docs/setup-and-operations.md` |
| Service boundaries or durable state | `ARCHITECTURE.md` |
| Measured live run | A dated report with target IDs, artifact paths, scope and pending statuses |

Keep old plans and milestone reports intact as historical evidence. New status
pages may explain which findings were superseded. Avoid duplicating full schemas
across documents; link to their maintained definitions. Describe observed native
behavior separately from editorial approval and claims reported by another agent.
