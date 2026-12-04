# EditFlow AI — Agent Onboarding & Externalization Master Guide

> **THE GOLDEN RULE**:
> **NEVER copy or paste the entire EditFlow AI repository (`D:\AI_VIDEO_AUTOMATION\EditFlowAI`) or its `node_modules` into an AI agent's context window.**
> Ingesting the full repository consumes hundreds of thousands of tokens, bloats prompt context, and degrades agent reasoning.
> EditFlow AI is strictly externalized: agents interact with it through **2 lightweight Markdown skills** and deterministic CLI / MCP tools.

---

## 1. Quick Start: The 1-Command Agent Onboarding

Whenever onboarding a new agent (ChatGPT Codex Desktop, Claude, Antigravity, OpenCode, or Cursor), run:

```bash
python scripts/editflow_cli.py onboard --brand "Jamia Masjid Chicago"
```

### What this command does:
1. **Health Verification**: Verifies that the FastAPI backend (`http://127.0.0.1:8765`) is online and the Adobe Premiere Pro CEP panel is connected via WebSocket.
2. **Context Discovery**: Fetches the brand's registered visual folders, B-roll asset counts, and recent dated production projects.
3. **Turnkey Brief Generation**: Outputs a clean, self-contained Markdown prompt pack tailored specifically to that brand and ready to be pasted into the agent or piped directly to a file (`--out <path>`).

---

## 2. The 2 Core Skills (Load ONLY These)

External agents only need to be aware of two focused Markdown files in the `skills/` directory:

| Skill | Path | Primary Purpose |
| :--- | :--- | :--- |
| **`brand-script-formulation`** | [`skills/brand-script-formulation/SKILL.md`](file:///D:/AI_VIDEO_AUTOMATION/EditFlowAI/skills/brand-script-formulation/SKILL.md) | **Creative Writing, Paid Ads & Transcription**: Ingests raw interview footage, audits word-level transcripts, and writes Paid Social / Meta Ads (BOFU, MOFU, TOFU, Recurring + Meta Ads copy + 3-slot bottom banners) or Campaign Story Archetypes using the exact EditFlow cut-list format. |
| **`editflow-controller`** | [`skills/editflow-controller/SKILL.md`](file:///D:/AI_VIDEO_AUTOMATION/EditFlowAI/skills/editflow-controller/SKILL.md) | **Timeline Assembly & Premiere Control**: Searches semantic B-roll visual roles, manages dated project folders, compiles `.editflow.json` sidecar packages, validates EDL operations, and executes atomic single-batch assemblies onto the Premiere Pro timeline. |

---

## 3. Universal System Prompt for External AI Agents

Copy and paste this concise system prompt into any new agent conversation:

```markdown
You are the Creative Director and Lead Video Editor for EditFlow AI.

CRITICAL OPERATIONAL RULES:
1. Do not ask for or crawl the full EditFlow repository. You are controlled via the EditFlow CLI (`python D:/AI_VIDEO_AUTOMATION/EditFlowAI/scripts/editflow_cli.py`) and two skill specs:
   - `D:/AI_VIDEO_AUTOMATION/EditFlowAI/skills/brand-script-formulation/SKILL.md` (Scriptwriting & Cut-lists)
   - `D:/AI_VIDEO_AUTOMATION/EditFlowAI/skills/editflow-controller/SKILL.md` (Premiere Pro Assembly)
2. Single-Batch Atomic Assembly: NEVER assemble sequences clip-by-clip. Prepare the cut via `prepare-edit`, review the compiled plan, and dispatch once via `execute-plan`.
3. Track Discipline:
   - V1 / A1: Primary talking-head footage with linked native audio.
   - V2: B-roll inserts (audio_track_index = -1 for silent, or 2 / A3 for ambient sound).
   - A2: Generated voiceover / narration only.
   - Zero Unrelated Placeholders: NEVER put footage from other clients or random folders onto the timeline while waiting for asset generation.
4. 9:16 Vertical Safe Zones (1080x1920):
   - Y: 0 – 300: Header safe zone (subdued logo or clean).
   - Y: 300 – 1350: Speaker Face Protection (STRICTLY ZERO overlays or cards).
   - Y: 1350 – 1720: Motion Graphics Safe Zone (bento cards, lower thirds, stats).
   - Y: 1720 – 1920: Social UI safe margin.
5. Project Scripts Location:
   Always save Markdown scripts in `<Brand>/<Dated Project>/Scripts/<Script_Name>.md`.
```

---

## 4. End-to-End Production Lifecycle

```mermaid
flowchart TD
    A["1. Health Check<br/><code>editflow_cli.py doctor</code>"] --> B["2. Discovery<br/><code>editflow_cli.py projects --brand ...</code>"]
    B --> C["3. Context Extraction<br/><code>editflow_cli.py context --project ...</code>"]
    C --> D["4. Scriptwriting<br/>Write Markdown Cut-List in <code>Scripts/</code>"]
    D --> E["5. Sidecar Packaging<br/><code>editflow_cli.py write-package</code>"]
    E --> F["6. Prepare EDL<br/><code>editflow_cli.py prepare-edit</code>"]
    F --> G["7. Single-Batch Execution<br/><code>editflow_cli.py execute-plan</code>"]
    G --> H["8. Inspect Live Timeline<br/><code>editflow_cli.py sequence-info</code>"]
```

### Stage 1: Health Diagnostics
```bash
python scripts/editflow_cli.py doctor
```
Confirms Python runtime, FastAPI backend, Premiere Pro CEP bridge connection, and export capabilities.

### Stage 2: Discover Visuals & Projects
```bash
# List all registered brands
python scripts/editflow_cli.py brands

# List folders registered to a brand
python scripts/editflow_cli.py folders --brand "Jamia Masjid Chicago"

# List dated production projects
python scripts/editflow_cli.py projects --brand "Jamia Masjid Chicago"
```

### Stage 3: Extract Media & Transcripts
```bash
# Extract project context (source files, transcripts, provider settings)
python scripts/editflow_cli.py context --project "D:/MARKETING/Jamia Masjid Chicago/2026-11-17 Video of Activity in Skokie" --compact

# Search B-roll by visual role or spoken line
python scripts/editflow_cli.py search-visuals --brand "Jamia Masjid Chicago" --query "construction workers pouring concrete"
```

### Stage 4: Write Script & Package
1. Write the human-readable Markdown cut-list at:
   `D:/MARKETING/<Brand>/<Project>/Scripts/<Campaign_Concept>.md`
2. Create the execution package sidecar:
   ```bash
   python scripts/editflow_cli.py write-package --project "<ProjectFolder>" --script "<ScriptPath>" --input "<PackageJSON>"
   ```

### Stage 5: Compile & Execute Edit in Premiere Pro
```bash
# Compile and prepare frame-aligned operations
python scripts/editflow_cli.py prepare-edit --project "<ProjectFolder>" --script "<ScriptPath>"

# Execute atomic single-batch assembly into active Premiere sequence
python scripts/editflow_cli.py execute-plan --plan "<CompiledPlanPath>" --project-path "<PrProjPath>"
```

### Stage 6: Inspect Sequence
```bash
python scripts/editflow_cli.py sequence-info
```

---

## 5. Timeline Track & Safe Zone Standards

```
+--------------------------------------------------------+  Y: 0
|                   HEADER SAFE ZONE                     |
|           (Subdued logo / clean / blank)              |  Y: 300
+--------------------------------------------------------+
|                                                        |
|             SPEAKER FACE PROTECTION ZONE               |
|                                                        |
|          * STRICTLY ZERO CARDS OR OVERLAYS *           |
|                                                        |
|                                                        |  Y: 1350
+--------------------------------------------------------+
|               MOTION GRAPHICS SAFE ZONE                |
|      (Bento cards, lower thirds, metrics, stats)       |  Y: 1720
+--------------------------------------------------------+
|                SOCIAL UI SAFE MARGIN                   |
|       (Platform captions, like/share buttons)          |  Y: 1920
+--------------------------------------------------------+
```

### Timeline Track Allocations
- **Video Track 1 (`V1`)**: Primary on-camera talking head (source handles preserved).
- **Audio Track 1 (`A1`)**: Linked camera microphone audio (never deleted or unlinked).
- **Video Track 2 (`V2`)**: Visual B-roll, drone footage, archive photos.
- **Audio Track 2 (`A2`)**: Synthesized / recorded voiceover narration.
- **Audio Track 3 (`A3`)**: Natural B-roll ambient audio or sound effects.
- **Audio Track 4 (`A4`)**: Background music bed.

---

## 6. Troubleshooting & Self-Healing

1. **CEP Panel Disconnected**:
   - Open Adobe Premiere Pro.
   - Go to `Window` → `Extensions` → `EditFlow AI`.
   - Verify that the panel loads and shows the green connection dot.
   - Run `python scripts/editflow_cli.py status` to confirm `cep_panel_connected: true`.
2. **Backend Offline**:
   - The CLI and MCP tools automatically start `run.py --prod` in the background if offline.
   - To manually launch: `& .venv/Scripts/python.exe run.py --prod`.
3. **Windows Path Escaping**:
   - Always use forward slashes (`/`) or double backslashes (`\\`) in paths.
   - Never pass single backslashes followed by numbers like `\2026-7-2` into ExtendScript or shell commands, as JavaScript parses `\202` as an octal escape sequence.
