# EditFlow documentation

Start with the [system guide](system-guide.md). It explains what the parts do and
how a brand's footage becomes a project-specific Premiere edit.

## Reading paths

| Reader | Suggested order |
|---|---|
| Editor or new team member | [System guide](system-guide.md) → [setup and operations](setup-and-operations.md) → [current status](current-status.md) |
| Production agent | [Controller skill](../skills/editflow-controller/SKILL.md) → [agent workflow](agent-workflow.md) → [native review](agent-production-qa.md) |
| Developer | [Architecture](../ARCHITECTURE.md) → [developer guide](developer-guide.md) → relevant service, tests and detailed contract |

## Detailed references

| Subject | Maintained reference |
|---|---|
| Script ownership, previous scripts and explicit links | [Project scripts](project-scripts.md) |
| Speech evidence, preparation, packages and one-batch execution | [Agent workflow](agent-workflow.md) |
| Package JSON fields | [Package schema](agent-script-package.schema.json) |
| Native PNG review, listening, save and export | [Production QA](agent-production-qa.md) |
| OpenCode authentication, models, status and uncertain requests | [OpenCode adapter](opencode_adapter.md) |
| Small working folder/bin visual selector | [Basic visual library scope](plans/basic-visual-library.md) |
| Source roles and migration previews | [Source-policy foundation](source-policy-phase1.md) |
| Four recent workflow releases and measured Script 53 run | [Workflow release report](antigravity-workflow-releases.md) |
| Premiere/CEF engineering constraints | [Platform notes](../PLATFORM.md) |
| Wider test organization | [Testing](../TESTING.md) |

## Status, plans and historical evidence

[Current status](current-status.md) is the entry point for what is implemented.
Detailed plans remain preserved in [plans/](plans/):

- [Script-management plan](plans/script-management-and-brand-context.md) and
  [progress](plans/script-management-progress.md).
- [Preserved source-library plan](plans/library-source-management-preserved.md),
  [implementation phases](plans/visual-library-implementation-phases.md) and
  [progress](plans/visual-library-implementation-progress.md).
- [Earlier cutting-quality experiments](plans/README.md).

Plans describe intended work; they are not proof that a feature is active.
[Repair status](repair-status.md), [single-chat notes](single-chat-walkthrough-notes.md),
[PROJECT.md](../PROJECT.md) and older test totals describe particular milestones.
Their dated findings should be read alongside the current status and later reports.

## Keeping these documents useful

Behavioral changes should update their detailed contract and the status page.
Update this index when adding a guide. Keep credentials, customer transcripts,
generated media and full agent logs out of documentation commits. Runtime evidence
lives under `data/output/` or inside the relevant client's project; it is not
bundled with a fresh checkout. See the [developer guide](developer-guide.md).
