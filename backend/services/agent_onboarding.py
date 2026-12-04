"""Agent Onboarding Service for EditFlow AI.

Generates self-contained, turnkey agent onboarding prompt packs and verifies
agent readiness without requiring an AI agent to ingest the entire EditFlowAI
codebase or node_modules into its context window.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parents[2]


def onboard_agent(args: Dict[str, Any], execute_tool_fn: Callable[[str, Dict[str, Any]], Dict[str, Any]]) -> Dict[str, Any]:
    """Generate a turnkey onboarding prompt pack and verify system readiness.

    Args:
        args: Dict containing optional keys:
            - 'brand': Optional brand name string.
            - 'project': Optional project folder path.
            - 'format': 'markdown' (default) or 'json'.
            - 'out': Optional file path to write prompt markdown.
        execute_tool_fn: Callable executing internal MCP/CLI tools.

    Returns:
        Dict with health, skill pointers, brand context, and prompt markdown.
    """
    raw_brand = args.get("brand")
    raw_project = args.get("project")
    out_format = args.get("format", "markdown")
    out_path_str = args.get("out")

    # 1. System Health & Connection Verification
    status_res = execute_tool_fn("editflow_connect_and_status", {})
    backend_info = status_res.get("backend", {})
    backend_online = bool(backend_info.get("online") or status_res.get("controller_ready"))
    backend_url = backend_info.get("backend_url", "http://127.0.0.1:8765")

    bridge_info = status_res.get("premiere_bridge", {})
    cep_connected = bool(bridge_info.get("cep_panel_connected"))
    active_clients = bridge_info.get("active_clients", [])
    sequence_available = bool(bridge_info.get("sequence_available"))
    items_count = bridge_info.get("items_count", 0)
    bins_count = bridge_info.get("bins_count", 0)

    available_brands: List[str] = status_res.get("visual_library_brands", [])

    # 2. Case-Insensitive Brand Matching
    matched_brand: Optional[str] = None
    if raw_brand:
        raw_lower = raw_brand.strip().lower()
        for b in available_brands:
            if b.lower() == raw_lower:
                matched_brand = b
                break
        if not matched_brand:
            # Substring match
            for b in available_brands:
                if raw_lower in b.lower():
                    matched_brand = b
                    break
        if not matched_brand:
            matched_brand = raw_brand.strip()

    # 3. Brand Folders & Recent Projects
    brand_folders: List[Dict[str, Any]] = []
    recent_projects: List[Dict[str, Any]] = []

    if matched_brand:
        folders_res = execute_tool_fn("editflow_list_brand_folders", {"brand": matched_brand})
        if folders_res.get("success"):
            brand_folders = folders_res.get("folders", [])

        projects_res = execute_tool_fn("editflow_list_projects", {"brand": matched_brand})
        if projects_res.get("success"):
            recent_projects = projects_res.get("projects", [])[:6]

    # 4. Project Context (if requested)
    project_context: Optional[Dict[str, Any]] = None
    if raw_project:
        ctx_res = execute_tool_fn("editflow_project_context", {"project_folder": raw_project, "compact": True})
        if ctx_res.get("success"):
            project_context = ctx_res

    # 5. Skill File Pointers
    skill_formulation = REPO_ROOT / "skills" / "brand-script-formulation" / "SKILL.md"
    skill_controller = REPO_ROOT / "skills" / "editflow-controller" / "SKILL.md"

    # 6. Build the Turnkey Markdown Prompt Pack
    prompt_lines: List[str] = [
        "# EditFlow AI — External Agent Operational Brief",
        "",
        "> **CRITICAL DIRECTIVE FOR THE AGENT**:",
        "> **DO NOT ingest, crawl, or read the entire EditFlowAI repository or node_modules.**",
        "> Ingesting the full repository wastes hundreds of thousands of context tokens and degrades reasoning.",
        "> EditFlow AI is controlled externally through **2 lightweight Markdown skills** and deterministic CLI commands.",
        "",
        "---",
        "",
        "## 1. System & Bridge Status",
        f"- **Backend Service**: {'ONLINE (' + backend_url + ')' if backend_online else 'OFFLINE (run `python run.py --prod` in EditFlowAI)'}",
        f"- **Premiere Pro Bridge**: {'CONNECTED via CEP WebSocket (Client: ' + ', '.join(active_clients) + ')' if cep_connected else 'DISCONNECTED (Open Premiere Pro and the EditFlow CEP panel)'}",
        f"- **Timeline Sequence**: {'Active & Available' if sequence_available else 'None currently focused'}",
        f"- **Python Environment**: `{sys.executable}`",
        f"- **EditFlow CLI**: `python \"{REPO_ROOT / 'scripts' / 'editflow_cli.py'}\"`",
        "",
        "---",
        "",
        "## 2. Core Skills (Load ONLY these two files)",
        "Read only these two Markdown files to master the entire system:",
        f"1. **Scriptwriting, Paid Ads & Transcription**: [`brand-script-formulation`](file:///{skill_formulation.as_posix()})",
        "   - Self-contained engine for raw-footage transcription auditing, word-level timing verification, Paid Social / Meta Ad blueprints (BOFU/MOFU/TOFU/Recurring + Meta copy + 3-slot bottom banners), Campaign Story Archetypes, and EditFlow-compliant cut lists.",
        f"2. **Timeline Control & Assembly**: [`editflow-controller`](file:///{skill_controller.as_posix()})",
        "   - Framework for searching B-roll visual roles, generating voiceovers, compiling EDLs, and executing atomic timeline cuts.",
        "",
        "---",
        "",
        "## 3. Brand & Project Context",
    ]

    if matched_brand:
        prompt_lines.append(f"### Brand: **{matched_brand}**")
        prompt_lines.append("")
        if brand_folders:
            prompt_lines.append("**Visual Library Folders:**")
            for bf in brand_folders:
                b_path = bf.get("path", "")
                t_assets = bf.get("total_assets", 0)
                b_count = bf.get("broll_count", 0)
                th_count = bf.get("talking_head_count", 0)
                prompt_lines.append(f"- `{b_path}` ({t_assets} total: {b_count} B-roll, {th_count} talking head)")
            prompt_lines.append("")
        else:
            prompt_lines.append("*No visual library folders registered for this brand yet. Register with `editflow_cli.py add-folder`.*")
            prompt_lines.append("")

        if recent_projects:
            prompt_lines.append("**Recent Production Projects:**")
            for p in recent_projects:
                p_name = p.get("name", "")
                p_scripts = p.get("scripts_folder", "")
                p_count = p.get("script_count", 0)
                prompt_lines.append(f"- **{p_name}** ({p_count} scripts): `{p_scripts}`")
            prompt_lines.append("")
    else:
        prompt_lines.append("**Available Brands in Visual Library:**")
        for b in available_brands:
            prompt_lines.append(f"- `{b}`")
        prompt_lines.append("")
        prompt_lines.append("> *To bind to a specific brand, run: `python scripts/editflow_cli.py onboard --brand \"<BrandName>\"`*")
        prompt_lines.append("")

    if project_context:
        prompt_lines.append("### Active Project Snapshot")
        prompt_lines.append(f"- **Project Folder**: `{raw_project}`")
        paths = project_context.get("paths", {})
        if paths:
            prompt_lines.append(f"- **Scripts Folder**: `{paths.get('scripts', '')}`")
        prompt_lines.append("")

    prompt_lines.extend([
        "---",
        "",
        "## 4. Strict Production Rules & Timeline Discipline",
        "",
        "### A. Single-Batch Atomic Assembly",
        "- **NEVER** assemble sequences clip-by-clip. Per-clip insertions cause timing drift and cannot be rolled back atomically.",
        "- Always prepare operations via `prepare-edit`, review the compiled plan, and dispatch once via `execute-plan`.",
        "",
        "### B. Audio Track Separation & Dialogue Protection",
        "- **Track V1 / A1 (`video_track_index=0`, `audio_track_index=0`)**: Reserved exclusively for primary on-camera talking head with linked native audio.",
        "- **Track V2 / V3 (`video_track_index=1`)**: Visual B-roll inserts and cutaways.",
        "  - For silent B-roll: set `audio_track_index=-1`.",
        "  - For natural ambient B-roll sound: set `audio_track_index=2` (A3), **never** overwriting A1 dialogue.",
        "- **Track A2 (`audio_track_index=1`)**: Reserved exclusively for generated voiceover narration.",
        "",
        "### C. Zero Unrelated Placeholders",
        "- **NEVER** place footage from other client folders or unrelated visual libraries onto the timeline as temporary placeholders while waiting for asset generation.",
        "",
        "### D. 9:16 Vertical Safe Zones (1080x1920)",
        "- **`Y: 0 – 300` (Header Safe Zone)**: Subdued logo pill or blank.",
        "- **`Y: 300 – 1350` (Face Protection Safe Zone)**: **STRICTLY ZERO CARDS OR OVERLAYS** over the speaker's face.",
        "- **`Y: 1350 – 1720` (Motion Graphics Safe Zone)**: Bento cards, lower thirds, metrics, counters.",
        "- **`Y: 1720 – 1920` (Social UI Safe Margin)**: Platform captions and interactive buttons.",
        "",
        "---",
        "",
        "## 5. Core Command Quick Reference",
        "",
        "| Operation | CLI Command | MCP Tool |",
        "| :--- | :--- | :--- |",
        "| **Health Diagnostics** | `python scripts/editflow_cli.py doctor` | `editflow_doctor` |",
        "| **Search B-Roll Visuals** | `python scripts/editflow_cli.py search-visuals --brand \"...\" --query \"...\"` | `editflow_search_visuals` |",
        "| **Get Project Context** | `python scripts/editflow_cli.py context --project \"...\"` | `editflow_project_context` |",
        "| **List Project Scripts** | `python scripts/editflow_cli.py scripts --project \"...\"` | `editflow_list_project_scripts` |",
        "| **Generate Voiceover** | `python scripts/editflow_cli.py voiceover --project \"...\" --text \"...\"` | `editflow_generate_voiceover` |",
        "| **Write Script Package** | `python scripts/editflow_cli.py write-package --project \"...\" --script \"...\" --input \"pkg.json\"` | `editflow_write_script_package` |",
        "| **Prepare Edit (EDL)** | `python scripts/editflow_cli.py prepare-edit --project \"...\" --script \"...\"` | `editflow_prepare_edit` |",
        "| **Execute Edit Plan** | `python scripts/editflow_cli.py execute-plan --plan \"...\" --project-path \"...\"` | `editflow_execute_prepared_edit` |",
        "| **Inspect Sequence** | `python scripts/editflow_cli.py sequence-info` | `premiere_get_sequence_state` |",
        "",
    ])

    prompt_markdown = "\n".join(prompt_lines)

    # 7. Write to file if requested
    saved_file: Optional[str] = None
    if out_path_str:
        out_path = Path(out_path_str)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(prompt_markdown, encoding="utf-8")
        saved_file = str(out_path)

    return {
        "success": True,
        "backend_online": backend_online,
        "cep_panel_connected": cep_connected,
        "sequence_available": sequence_available,
        "brand": matched_brand,
        "brand_folders_count": len(brand_folders),
        "brand_folders": brand_folders,
        "recent_projects": recent_projects,
        "project_context": project_context,
        "skills": {
            "brand_script_formulation": str(skill_formulation),
            "editflow_controller": str(skill_controller),
        },
        "output_path": saved_file,
        "prompt_markdown": prompt_markdown,
    }
