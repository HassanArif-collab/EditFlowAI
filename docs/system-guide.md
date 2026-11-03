# How EditFlow works

EditFlow helps turn a brand's existing footage, transcripts and script into an
editable Premiere sequence. The panel is the editor's interface. The backend
finds files, checks timing and prepares operations. An external agent makes
editorial choices and uses the tools; Premiere performs the timeline edits.

## The parts and their jobs

| Part | What it does |
|---|---|
| Premiere Pro | Holds bins, sequences, linked clips, effects and the saved `.prproj` file. |
| EditFlow panel | Provides Story Cut, visual-source selection, review and captions controls inside Premiere. |
| Local backend | Resolves sources, runs transcription, reuses caches, compiles plans and connects tools to the panel. |
| Antigravity | Directs the current agent-assisted edit: script, shots, graphics brief and final review. |
| OpenCode | Handles scoped delegated work such as rendering motion graphics. |
| Whisper | Recognizes speech and supplies timestamps. It does not describe what a silent shot shows. |
| Vision indexing | Uses screen content/visual descriptions, including existing Gemma/Ollama-derived annotations, to help find B-roll. |
| Cartesia / Magnific | Existing voice/image-generation integrations used when a production requires them. Their configuration remains separate. |

MCP is the structured tool interface an agent uses. The CLI exposes the same
maintained production services as shell commands. Neither requires rebuilding a
timeline clip-by-clip in a conversation.

## Brand, project and library are different

A **brand** owns its identity, voice defaults, historical scripts and reusable
media. A **project** is a particular production/campaign, usually an existing dated
folder. Its **library** can include approved media recorded in other folders for
the same brand. A project can reuse footage without moving it.

```text
MARKETING/
  Brand name/
    AI Workflow/                       # or the existing AI Automation folder
      brand.editflow.json              # optional defaults/reference setup
    Raw Data/                          # example shared media location
    Existing transcript/visual banks/   # retain their existing locations
    2026-11-03 Campaign/
      editflow.project.json            # optional overrides and explicit links
      Scripts/
        Campaign.md                    # editable production script
        Campaign.editflow.json         # exact execution links/revision
      Voice/Generated/                 # generated narration destination
      Visuals/                         # project assets, where needed
      Finals/
        Edit.prproj
      .editflow/prepared/               # default saved preparation artifacts
```

The names above illustrate responsibilities. Existing dated folder names, shared
media paths and legacy layouts do not need a bulk rename. Use the Scripts path
returned by project context rather than inventing another destination.

## Where scripts belong

New scripts go in the selected project's `Scripts` folder. The Markdown contains
the readable editorial intent. Its adjacent `.editflow.json` package links exact
sources and ranges to that Markdown revision. If the words change, the old package
must be regenerated/reviewed before execution. The package writer calculates the
revision automatically.

Previous scripts stay available through the same-brand **All Scripts** catalog.
An agent can read them to avoid repeated ideas or follow a style. That access does
not make an old script part of the current project or prove its quotes match raw
footage. A legacy script can be explicitly linked to a project without copying it.

| Label or control | Meaning |
|---|---|
| General | A script at the local script-list root, without a category subfolder. |
| Linked | An existing file explicitly assigned through `linked_scripts`; it can remain outside the project's Scripts folder. |
| A category name | A script's category subfolder. |
| All Scripts | Same-brand reference browsing, separate from the project's assembly list. |
| Show empty | Reveals project folders that currently contain no listed scripts. |

Tracked compatibility copies exist for some earlier migrations. Single-sided
changes reconcile with backups; conflicting changes are blocked and preserved.
They are not a general synchronization system for every duplicated script. Check
the selected full path and revision when wording appears old. Details:
[project scripts](project-scripts.md).

## Choosing footage and visuals

Talking-head speech needs a transcript tied to the actual raw source. Edited
finals may already contain text, B-roll or shortened dialogue and should not be
assumed suitable as clean talking-head sources.

B-roll needs visual evidence. A transcript can tell you what someone said; it
cannot establish whether a drone interval shows the construction pit or the roof
next door. Review the selected range at its beginning, middle and end and record
its editorial purpose.

In Story Cut's settings drawer, **Visual sources for this project** supports
**Link folder** and **Choose Premiere bin** → **Link bin and sub-bins**. Files
remain at their original paths. You can inspect paths, disable or remove a source,
and re-link it to refresh membership after its files change. Removal unlinks the
selection; it does not delete source files.

Before any explicit selection, the existing visual library remains the fallback.
After a selection is configured, disabling/removing all sources leaves an empty
selection. It does not silently restore unrelated footage. Existing annotations
are reused; linking unindexed files supplies filename metadata and does not start
transcription or a new vision-indexing job.

This basic selector is implemented. Full controls for excluding folders from
**script-writing speech sources**, with raw/visual/reference roles enforced across
every consumer, are not complete. The source-policy registry and migration
previews are groundwork, not proof of that larger feature. See
[current status](current-status.md).

## A production from start to finish

1. Open the intended saved Premiere project and the EditFlow panel. Run `doctor`.
2. Select the brand and production project. Read its context, references and script.
3. Match each spoken phrase to its exact source and word range. Reuse unchanged
   evidence; align only missing/disputed short excerpts.
4. Review B-roll ranges and graphics over real footage. Antigravity delegates new
   graphics to OpenCode when needed. Save the current script package.
5. Run `prepare-edit`. It saves a production manifest and immutable compiler
   operations. Resolve blocking validation errors before execution.
6. Run `execute-plan` once. It creates a new review sequence from that saved plan.
   Camera footage retains linked V1/A1 audio; narration uses A2 and music a separate
   track. Add an explicit visual ending instead of stretching a spoken OUT.
7. Validate structure, inspect actual Premiere PNGs, compare crops/colors/graphics,
   and listen to the joins. These are different checks.
8. Save and export through an available route. Verify the actual output file.

Captions are a separate, opt-in stage. Caption preview/export share rendering
code, but text, layout, timing and the actual final output still need review.

An export queued in an encoder is pending. A timed-out edit has an **unknown
outcome**: inspect its receipt and live sequence before doing anything that might
repeat it. A successful tool call alone never means the film is ready.

For commands, see [setup and operations](setup-and-operations.md). For exact
evidence/package contracts, see [agent workflow](agent-workflow.md).

## Terms used in reports

| Term | Plain meaning |
|---|---|
| Manifest | Saved information about what will be used and what was checked. |
| Revision / fingerprint | A way to detect that a script, source or evidence file changed. |
| Sidecar | A companion file, such as the script's execution JSON. |
| EDL / operations | The compiler's ordered instructions for building the sequence. |
| CEP bridge | The panel connection that carries commands into Premiere. |
| Native frame | A PNG captured from Premiere's actual sequence output. |
| Receipt | The durable record of a dispatched edit, generation or export. |
