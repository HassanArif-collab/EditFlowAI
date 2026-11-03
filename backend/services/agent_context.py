"""Small, dependency-free authoring references shared by the API and MCP client."""
from pathlib import Path
from typing import Any


def compact_authoring_context(context: dict[str, Any], metadata_paths: list[str] | None = None) -> dict[str, Any]:
    """Bound agent output without losing the paths needed for focused follow-up reads."""
    limit = 20
    library = context.get("script_library") or {}
    if metadata_paths is None:
        # Compatibility with a backend that predates compact=true. Inspect only
        # known artifact locations, never recursively scan production media.
        root = Path(context.get("brand_root") or context.get("project_folder") or ".")
        folders = [root / "Visual_Library", root / "AI Automation" / "Visual_Library", root / "AI Workflow" / "Visual_Library"]
        metadata_paths = [str(folder / name) for folder in folders for name in
                          ("visual_library_manifest.json", "shot_log.jsonl", "ground_truth.json")
                          if (folder / name).is_file()]
    groups = {
        "script_paths": [row["full_path"] for row in context.get("scripts", [])],
        "transcript_paths": [row["path"] for row in context.get("transcripts", [])],
        "media_paths": [row["path"] for row in context.get("assets", [])],
        "visual_paths": [row["path"] for row in context.get("visuals", [])],
        "reference_paths": list(library.get("reference_files", [])),
        "profile_paths": list(context.get("profiles", [])),
        "visual_metadata_paths": metadata_paths,
    }
    return {"success": True, "compact": True,
            **{key: context.get(key) for key in ("brand", "brand_root", "project_folder", "project_name", "scripts_folder", "paths", "media_root", "execution_schema")},
            "counts": {"scripts": len(context.get("scripts", [])), "transcripts": len(context.get("transcripts", [])),
                       "assets": len(context.get("assets", [])), "visuals": len(context.get("visuals", [])),
                       "reference_scripts": library.get("total", 0)},
            "source_artifact_paths": {key: values[:limit] for key, values in groups.items()},
            "omitted_counts": {key: max(0, len(values) - limit) for key, values in groups.items()},
            "reference_limit": limit,
            "full_context_endpoint": "/api/script-assembly/authoring-context",
            "follow_up": "Read only relevant source paths; request full context with the same project_folder only when needed."}
