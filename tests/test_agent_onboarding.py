"""Tests for the EditFlow AI Agent Onboarding feature."""
import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from backend.services.agent_onboarding import onboard_agent
from backend import mcp_server as mcp
from scripts import editflow_cli as cli


def test_onboard_agent_without_brand():
    mock_execute = MagicMock()
    mock_execute.side_effect = lambda tool, args: {
        "editflow_connect_and_status": {
            "success": True,
            "controller_ready": True,
            "backend": {"online": True, "backend_url": "http://127.0.0.1:8765"},
            "premiere_bridge": {
                "cep_panel_connected": True,
                "active_clients": ["cep-test"],
                "sequence_available": True,
                "items_count": 10,
                "bins_count": 2,
            },
            "visual_library_brands": ["Brand A", "Brand B"],
        }
    }.get(tool, {"success": False})

    res = onboard_agent({"format": "json"}, execute_tool_fn=mock_execute)
    assert res["success"] is True
    assert res["backend_online"] is True
    assert res["cep_panel_connected"] is True
    assert res["brand"] is None
    assert "DO NOT ingest, crawl, or read the entire EditFlowAI repository" in res["prompt_markdown"]
    assert "Brand A" in res["prompt_markdown"]


def test_onboard_agent_with_brand_and_file_output(tmp_path):
    mock_execute = MagicMock()
    def mock_tools(tool, args):
        if tool == "editflow_connect_and_status":
            return {
                "success": True,
                "controller_ready": True,
                "backend": {"online": True, "backend_url": "http://127.0.0.1:8765"},
                "premiere_bridge": {"cep_panel_connected": True, "active_clients": ["cep-test"], "sequence_available": True},
                "visual_library_brands": ["Jamia Masjid Chicago"],
            }
        if tool == "editflow_list_brand_folders":
            return {
                "success": True,
                "folders": [{"path": "D:/MARKETING/Raw", "total_assets": 100, "broll_count": 80, "talking_head_count": 20}],
            }
        if tool == "editflow_list_projects":
            return {
                "success": True,
                "projects": [{"name": "2026-11-17 Skokie", "scripts_folder": "D:/MARKETING/Scripts", "script_count": 2}],
            }
        return {"success": False}

    mock_execute.side_effect = mock_tools
    out_file = tmp_path / "AGENT_BRIEF.md"

    res = onboard_agent(
        {"brand": "Jamia Masjid Chicago", "format": "markdown", "out": str(out_file)},
        execute_tool_fn=mock_execute,
    )

    assert res["success"] is True
    assert res["brand"] == "Jamia Masjid Chicago"
    assert res["brand_folders_count"] == 1
    assert len(res["recent_projects"]) == 1
    assert out_file.is_file()

    saved_text = out_file.read_text(encoding="utf-8")
    assert "Jamia Masjid Chicago" in saved_text
    assert "D:/MARKETING/Raw" in saved_text
    assert "2026-11-17 Skokie" in saved_text


def test_mcp_tool_registration():
    tool_names = [t["name"] for t in mcp.TOOLS]
    assert "editflow_onboard_agent" in tool_names


def test_cli_onboard_parser():
    parser = cli.build_parser()
    args = parser.parse_args(["onboard", "--brand", "Jamia Masjid Chicago", "--format", "json"])
    assert args.command == "onboard"
    assert args.brand == "Jamia Masjid Chicago"
    assert args.format == "json"
