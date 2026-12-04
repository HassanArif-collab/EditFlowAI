# Setup and day-to-day operations

Use this guide to run the existing system. Commands below use PowerShell from the
repository root. Sample brand/project paths must be replaced with real paths.

## Start the system

For the existing checkout, launch `EditFlowAI.bat`. It manages the local Python
environment, CEP setup and backend startup. Keep its server window open. When
launched outside a checkout, the installer downloads its configured branch; that
does not imply it contains unpublished changes from another branch.

Open the intended saved `.prproj` in Premiere, then **Window → Extensions →
EditFlow AI**. A running backend and an open panel are both needed for native
timeline operations. The configured CEP host range is not a guarantee that every
export API behaves identically across Premiere versions.

For an already installed environment, the explicit backend command is:

```powershell
& '.\.venv\Scripts\python.exe' run.py --prod
```

Run this diagnostic before production:

```powershell
& '.\.venv\Scripts\python.exe' scripts/editflow_cli.py doctor
```

Read `ready`, `bridge`, `entrypoints`, `installation` and `export_capabilities`.
`success: true` means the diagnostic ran; it does not imply `ready: true` or a
completed export. Installation/version probes are cached; edit commands check
live target identity separately. Use `doctor --refresh` after an installation change.

## Reuse caption looks between projects

In **Captions → Style**, use **Save Look** and wait for the confirmation. The look
appears under **Shared Looks** in other projects using the same EditFlow backend.
It stores caption styling, motion, layout, grouping, and timing settings. Your
transcript and the captions already placed in Premiere belong to their sequence.

EditFlow imports saved looks it can still read from the panel's older local
storage. Use **Back Up Look** to keep a portable JSON copy and **Restore Look** to
load it, including on another computer. The shared library file is
`caption_looks.sqlite3` in the backend data directory. While paused in a gap,
Style can show a labeled sample; that sample is excluded from the timeline and export.

## Select a project and read its context

```powershell
$brandName = 'Brand name'
$productionFolder = 'D:/MARKETING/Brand name/2026-11-03 Campaign'
& '.\.venv\Scripts\python.exe' scripts/editflow_cli.py projects --brand $brandName
& '.\.venv\Scripts\python.exe' scripts/editflow_cli.py scripts --project $productionFolder
& '.\.venv\Scripts\python.exe' scripts/editflow_cli.py context --project $productionFolder --compact
```

`scripts --prepare` can create the project's Scripts folder. The returned context
identifies the actual script destination, profiles and reference paths. Compact
context keeps large transcript/visual arrays out of the conversation. Read only
the needed references next.

For previous scripts, use **All Scripts** in the panel or `script-catalog --brand
... --query ...` followed by `read-script-reference --brand ... --path ...`.
Neither assigns a reference to a production. See [project scripts](project-scripts.md)
for explicit linking and setup utilities.

## Set up another brand or project

1. Keep the brand under the configured brands root and create/select its dated
   production folder. Use `scripts --project ... --prepare` to create its Scripts
   folder. Existing raw footage can stay in its current same-brand folders.
2. Register previous-script roots and brand reference documents once. This utility
   previews by default; its `--apply` form backs up and updates the brand profile
   and existing agent instructions:

   ```powershell
   & '.\.venv\Scripts\python.exe' scripts/setup_script_library.py --brand $brandName --previous-folder 'AI Workflow/Old Scripts' --reference 'Brand Guidelines.pdf'
   ```

   Use real paths relative to the brand root; repeat the flags for more references.
   Apply only the intended setup. No scripts or media are moved by this utility.
3. Keep the selected brand's logo, guidelines and voice defaults in its existing
   profile/instructions. `brand.editflow.json` can contain a `voice` object;
   `editflow.project.json` supplies project overrides. Configure credentials using
   the existing provider controllers rather than putting secrets in a script.
4. Select the project's visual folders/bins in Story Cut. For speech, review the
   actual raw transcript bank; visual selection alone is not full speech-bank
   exclusion control.
5. Load `context --project ... --compact` in each new agent task. Context supplies
   paths/defaults; the agent still needs to read the relevant brand PDF/instructions
   and transcripts. Merely saying a brand name does not prove those were loaded.

If an old script should belong to this production, preview
`scripts/link_existing_project_scripts.py --project ... --script ...` and use
`--apply` for the intended assignment. This is separate from reference browsing.
For a new version, save a new Markdown in the new production's Scripts folder;
automatic lineage/relocation remains planned.

## Prepare and assemble

After reviewing the Markdown, exact source links, speech evidence and pictures:

```powershell
$scriptFile = "$productionFolder/Scripts/Campaign.md"
& '.\.venv\Scripts\python.exe' scripts/editflow_cli.py write-package --project $productionFolder --script $scriptFile --input 'D:/Work/package.json'
& '.\.venv\Scripts\python.exe' scripts/editflow_cli.py prepare-edit --project $productionFolder --script $scriptFile --evidence 'D:/Work/speech.json' --reviewed-media 'D:/Work/shots.json'
```

The evidence/review input contracts are in [agent workflow](agent-workflow.md).
The structured MCP writer can accept the package object directly. Use JSON
serialization for paths; avoid manually escaped inline Python or handwritten EDLs.
Preparation is local and does not edit Premiere or start provider generation.

Check `executable`, `validation` and `verification`. Use the returned
`compiled_plan_path` without changing its operations:

```powershell
$preparedPlan = 'D:/Work/RETURNED.prepared.json'
$premiereProject = "$productionFolder/Finals/Edit.prproj"
& '.\.venv\Scripts\python.exe' scripts/editflow_cli.py execute-plan --plan $preparedPlan --project-path $premiereProject --sequence-name 'Campaign - Review'
```

This is a mutation: it creates the review sequence. Record its sequence ID and
receipt path. Do not repeat it to fix a timeout or change the request ID to bypass
the receipt. A changed script/source needs a new reviewed preparation artifact.

## Inspect, save and export

Use the exact ID returned by assembly and leave that sequence active:

```powershell
$reviewSequenceId = 'RETURNED-SEQUENCE-ID'
& '.\.venv\Scripts\python.exe' scripts/editflow_cli.py validate-sequence --project-path $premiereProject --sequence-id $reviewSequenceId --max-problems 20
& '.\.venv\Scripts\python.exe' scripts/editflow_cli.py inspect-sequence --project-path $premiereProject --sequence-id $reviewSequenceId --output "$productionFolder/QA/Native"
& '.\.venv\Scripts\python.exe' scripts/editflow_cli.py save-project --project-path $premiereProject --sequence-id $reviewSequenceId
```

Open the returned contact sheet. Follow `next_cursor` using the same capture
arguments/output until no samples remain. Picture approval needs actual frames;
listening approval needs actual audio. Compare structure, picture, speech and
export as independent statuses. Detailed checks: [production QA](agent-production-qa.md).

When the chosen export route and preset are available:

```powershell
& '.\.venv\Scripts\python.exe' scripts/editflow_cli.py export-sequence --project-path $premiereProject --sequence-id $reviewSequenceId --output "$productionFolder/Finals/Campaign.mp4" --preset 'D:/Presets/Reviewed.epr' --route ame
```

Use a new output path and existing compatible `.epr`. For a recorded job, use the
same target/output/preset with `--route verify`; that reconciles its receipt/file
without dispatching another export. `queued` and `unknown` are not `completed`.
If AME is not detected, resolve the encoder or use a working reviewed UI route;
do not keep queueing or repeat a known direct-export error.

## Keep installed agent tools current

Maintained logic lives in this repository. Installed skills/helpers load it:

```powershell
& '.\.venv\Scripts\python.exe' scripts/deploy_agent_tools.py
& '.\.venv\Scripts\python.exe' scripts/deploy_agent_tools.py --install
```

The first command checks. `--install` backs up changed entrypoints and updates
existing Codex, Antigravity skill/plugin and OpenCode entrypoints. It preserves
host configuration and credentials; it does not install missing agent apps or
invent missing skill directories. `EDITFLOW_REPO_ROOT` can override the repository
path used by installed wrappers. Reconnect an existing MCP host to discover new
tool definitions after a code update; the CLI imports current code on each run.

For OpenCode use the authenticated [adapter](opencode_adapter.md), compact
`session-status` and bounded `wait`. Keep the session/request IDs. Model names may
include one matching provider prefix; the adapter normalizes it centrally.
Keep graphics scoped to one brief and reuse existing approved assets.

## Common problems

| Symptom | Check and next action |
|---|---|
| Backend online, bridge disconnected | Open Premiere and the EditFlow panel; inspect `doctor`. Cached project data is not a live connection. |
| Old script wording | Read the selected full path/revision. Check canonical versus legacy copies and conflicts. Refresh the script, not the media transcription. |
| Script absent from project | Check its actual project Scripts path or explicit `linked_scripts`. All Scripts reference access does not assign ownership. |
| Execution links ignored after editing | Regenerate/review the package for the current Markdown; don't force an old revision through. |
| Missing/ambiguous media | Link the exact real path. A matching filename or unrelated clip is insufficient. |
| Narration words differ | Link or generate audio for the current text using the selected brand's voice. Existing different narration cannot fill the slot. |
| Phrase missing its beginning/end | Compare exact word evidence and excerpt offset with the selected range; align the disputed short excerpt if needed. |
| Newly linked visuals have weak matches | Linking does not index them. Existing verified descriptions are reused; unindexed files have filename metadata only. |
| Bin files changed since linking | Re-link the source to refresh its membership snapshot. Skip unsupported subclips/offline items. |
| All visual sources disabled | An empty selection is intentional once explicit sources exist. Re-enable or link the intended source. |
| A mutation timed out | Preserve unknown status and inspect receipt/session/live target before continuing. No automatic replay. |
| Export accepted but no finished file | Inspect the recorded job/route and verify the actual file. A job ID is not media completion. |

## Preserve state when handing work over

Keep the Markdown/package, evidence, immutable plan, request receipt, exact target
IDs and review/export paths together. An agent should resume unfinished work from
these artifacts instead of repeating setup, transcription, rendering or assembly.

Back up client project folders and local configuration. The SQLite database now
contains source memberships/policy as well as cached data; deleting all `data/`
is not a harmless cache reset. Preserve generation/export/execution receipts so
uncertain work cannot be duplicated. Keep generated media referenced by Premiere
online. Configuration and credential files are not for Git commits.
