# EditFlow AI & Adobe Premiere Pro Plugin Rules

Whenever the user asks to write or revise video scripts/ads, transcribe footage, manage brand visuals/B-roll, assemble a Story Cut, generate Captions, or control **Adobe Premiere Pro** via **EditFlow AI** ("Edit Flow" / "Maded Flow"), adhere to this workflow immediately without asking the user to re-explain it.

---

## 1. Golden Externalization & Architecture Rules

- **Never crawl or ingest the `EditFlowAI` repository or `node_modules`.** EditFlow is strictly externalized: operate exclusively through its native MCP tools (`editflow_*`, `premiere_*`), its CLI, and its two bundled skills (`brand-script-formulation` and `editflow-controller`).
- **Zero 3rd-Party Bridge:** Never install or use `premiere-pro-mcp` or external bridges. Route all Premiere Pro operations through EditFlow's native FastAPI backend and CEP WebSocket RPC bridge.
- **Canonical Locations:**
  - Repo: `D:/AI_VIDEO_AUTOMATION/EditFlowAI` (Branch: `captions-3.0`)
  - Python: `D:/AI_VIDEO_AUTOMATION/EditFlowAI/.venv/Scripts/python.exe`
  - CLI: `D:/AI_VIDEO_AUTOMATION/EditFlowAI/scripts/editflow_cli.py`
  - Backend: `http://127.0.0.1:8765`
  - Native MCP Server: `D:/AI_VIDEO_AUTOMATION/EditFlowAI/backend/mcp_server.py`

---

## 2. Automatic New-Chat Onboarding Protocol

On the first EditFlow, brand-script, transcription, visual-library, or Premiere Pro request in a new conversation:

1. **Bootstrap & Health Check:**
   - If the target brand is known, call `editflow_onboard_agent(brand="<BrandName>")` (or `editflow_connect_and_status` when no brand is specified yet).
   - This auto-verifies/starts `http://127.0.0.1:8765`, checks the Premiere CEP WebSocket bridge (`cep_panel_connected`), and returns registered brands, Visual Library folders, and recent dated production projects.
2. **Load Project Context:**
   - Call `editflow_project_context(project_folder="<DatedProject>", compact=True)` (and read the brand's `AGENTS.md` / brief) before writing scripts or proposing edits.
3. **Mandatory Skill Routing (Read Immediately When Relevant):**
   - **Scripts, paid social ads (Meta/Reels/Shorts), hooks, CTAs, Meta Ads copy, bottom banners, or transcribing footage** → **MUST read `brand-script-formulation/SKILL.md` first** before drafting.
   - **Project/media discovery, Visual Library search, `.editflow.json` packages, compiling, or Premiere timeline editing** → **MUST read `editflow-controller/SKILL.md` first**.

---

## 3. Project Script & Stage Discipline

- **Project-Scoped Script Location:** Save all new Markdown scripts inside the active dated project's canonical `<Brand>/<YYYY-M-D Project>/Scripts/` folder returned by `editflow_project_context`. Never move or reassign legacy shared scripts unless asked.
- **Respect the Requested Stage:** Treat `transcribe`, `write/revise scripts`, `write package`, `compile/prepare`, `assemble sequence`, `add B-roll/visuals`, `generate VO/captions`, and `export` as separate stages. Never create sequences, edit Premiere timelines, or invoke paid generation unless explicitly requested.
- **Zero Unrelated Footage:** Never place another client's footage or unrelated placeholder clips onto a sequence.

---

## 4. Premiere Pro Timeline & Visual Standards

- **Single-Batch Atomic Assembly:** Never assemble sequences clip-by-clip. Compile/prepare first (`prepare-edit` / `compile-script`), review the plan, and execute in one batch (`execute-plan` / `premiere_execute_edl`).
- **Mandatory Active-Sequence Guard:** Because `processEDL` writes to Premiere's `activeSequence`, always call `premiere_open_sequence` for the intended target sequence and verify with `premiere_get_sequence_state` immediately before dispatching any EDL batch.
- **Track Discipline:**
  - `V1 / A1` (`video_track_index=0`, `audio_track_index=0`): Primary talking-head A-roll with linked native audio and source handles. Never unlink camera audio or infer J-cuts.
  - `V2` (`video_track_index=1`): B-roll overlays (**100% original raw source clips** with native fit/scale — never pre-exported/remapped intermediate renders unless explicitly requested; use `audio_track_index=-1` for silent B-roll or `2`/A3 for ambient sound).
  - `A2` (`audio_track_index=1`): Generated voiceover / narration only.
  - `A4` (`audio_track_index=3`): Background music / nasheed bed.
- **9:16 Vertical Safe Zones (`1080x1920`, `30fps`):**
  - `Y: 0–300`: Header safe zone (subdued logo or clean).
  - `Y: 300–1350`: **Speaker Face Protection Zone — STRICTLY ZERO cards or overlays.**
  - `Y: 1350–1720`: Motion graphics, hook badges, stat cards, and persistent bottom banners.
  - `Y: 1720–1920`: Social UI safe margin (platform controls).
- **Captions (Opt-In):** Keep spoken words 100% verbatim (zero dropped words). When Arabic/Urdu text appears, verify proper right-to-left HarfBuzz/DirectWrite glyph shaping before timeline delivery.
- **Windows Path Safety:** Always use forward slashes (`/`) or double backslashes (`\\`) in paths and JSON/ExtendScript payloads — never raw `\2026-...` sequences that JS parses as octal escapes.
