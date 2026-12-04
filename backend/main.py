"""
EditFlow AI - FastAPI Application
Simplified video editing pipeline: analyze, cut, place visuals.
"""
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .config import init_dirs
from .routes import agent, captions, chat, edit, external_plan, media, media_resolver_routes, models_routes, pipeline, preflight, premiere, providers, review, script_assembly_routes, script_extract, timeline_visual_routes, visual_library_routes, whisper_admin

import os

from .routes import source_policy_routes


def _dev_watch_enabled() -> bool:
    """Panel live-reload watcher is opt-in: only EditFlowAI.bat sets it."""
    return os.environ.get("EDITFLOW_DEV_WATCH") == "1"

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup/shutdown."""
    logger.info("EditFlow AI starting up...")
    init_dirs()

    from .models.sqlite_registry import sqlite_registry
    sqlite_registry.initialize()
    logger.info("SQLite registry initialized")

    # Initialize the multi-provider service
    from .services.provider_service import provider_service
    await provider_service.initialize()
    logger.info("Provider service initialized")

    # Non-blocking background health check and model discovery:
    # keeps startup under 10ms so /api/ping responds immediately.
    import asyncio
    discovery_task = asyncio.create_task(_background_provider_startup())
    app.state.discovery_task = discovery_task

    # Background media resolver indexing
    from .services.media_resolver import media_resolver
    asyncio.create_task(asyncio.to_thread(media_resolver.index_directory))

    # Dev-only live reload: file watcher pushing dev_reload to the panel.
    watch_task = None
    if _dev_watch_enabled():
        from .services.dev_watch import watch_panel_files
        watch_task = asyncio.create_task(
            watch_panel_files(Path(__file__).parent.parent)
        )
        app.state.dev_watch_task = watch_task
        logger.info("dev_watch enabled: cep-panel edits push dev_reload to the panel")

    yield

    for task in (discovery_task, watch_task):
        if task and not task.done():
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):
                pass

    try:
        from .services.subtitles import encoder
        encoder.cancel_all()
    except Exception as e:
        logger.debug(f"Encoder shutdown cleanup: {e}")

    try:
        from .services.whisper_service import whisper_service
        whisper_service.unload_model()
    except Exception as e:
        logger.debug(f"Whisper shutdown cleanup: {e}")

    try:
        await provider_service.shutdown()
    except Exception as e:
        logger.warning(f"Provider service shutdown error: {e}")

    logger.info("EditFlow AI shutting down...")


async def _background_provider_startup():
    """Run provider health check and discovery asynchronously in background."""
    try:
        from .services.provider_service import provider_service
        health = await provider_service.health_check()
        for pid, info in health.items():
            status = "connected" if info.get("connected") else f"unavailable ({info.get('error', 'unknown')})"
            logger.info(f"Provider '{pid}': {status}")
        await _background_discover()
    except Exception as e:
        logger.warning(f"Background provider startup check failed: {e}")


async def _background_discover():
    """Discover models from all providers in the background."""
    try:
        from .services.provider_service import provider_service
        results = await provider_service.discover_all_models()
        total = sum(len(models) for models in results.values())
        logger.info(f"Background model discovery complete: {total} models found across {len(results)} provider(s)")
    except Exception as e:
        logger.warning(f"Background model discovery failed: {e}")


# Create FastAPI app
app = FastAPI(
    title="EditFlow AI",
    description="AI-powered video editing: analyze, cut, and place visuals",
    version="3.0.0",
    lifespan=lifespan,
)

# CORS — allow local browser tooling and Adobe CEP's local-file origin.
# CEP loads the panel from the extension folder, so fetch() requests can arrive
# with Origin: null. Without this, the Scan Project button can fail at /api/ping
# before it ever reaches the Premiere project scanner.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8765", "http://127.0.0.1:8765", "null"],
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Client-Id"],
)

# Register routes
app.include_router(chat.router, prefix="/api")
app.include_router(models_routes.router, prefix="/api")
app.include_router(media.router, prefix="/api")
app.include_router(providers.router, prefix="/api")
app.include_router(pipeline.router, prefix="/api")
app.include_router(premiere.router, prefix="/api")
app.include_router(preflight.router, prefix="/api")
app.include_router(edit.router, prefix="/api")
app.include_router(agent.router, prefix="/api")
app.include_router(external_plan.router, prefix="/api")
app.include_router(review.router, prefix="/api")
app.include_router(captions.router, prefix="/api")
app.include_router(captions.colors_router, prefix="/api")
app.include_router(script_extract.router)
app.include_router(whisper_admin.router, prefix="/api")
app.include_router(media_resolver_routes.router, prefix="/api")
app.include_router(script_assembly_routes.router, prefix="/api")
app.include_router(visual_library_routes.router, prefix="/api")
app.include_router(source_policy_routes.router, prefix="/api")
app.include_router(timeline_visual_routes.router, prefix="/api")

panel_dir = Path(__file__).parent.parent / "cep-panel" / "client"
if panel_dir.exists():
    # Subclass StaticFiles to set no-cache headers on panel assets.
    # The CEP runtime (CEF/Chromium) caches ES module imports aggressively —
    # `import { foo } from './bar.js'` has no version query, so once bar.js
    # is fetched it's reused indefinitely. That meant every backend code
    # fix that touched a non-main.js module silently failed to reach the
    # panel until users blew away CEF cache manually. With no-store +
    # must-revalidate, a panel close+reopen always pulls the latest code.
    class _NoCacheStatic(StaticFiles):
        async def get_response(self, path, scope):
            response = await super().get_response(path, scope)
            # Set on 200/206 responses; let 304/404 etc. pass through unchanged.
            if response.status_code in (200, 206):
                response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
                response.headers["Pragma"] = "no-cache"
                response.headers["Expires"] = "0"
            return response
    app.mount("/panel", _NoCacheStatic(directory=panel_dir, html=True), name="panel")


@app.get("/")
async def root():
    return {
        "name": "EditFlow AI",
        "version": "2.0.0",
        "description": "AI-powered video editing pipeline",
        "features": [
            "Video analysis (transcription, filler detection)",
            "Script-based auto-cutting (Urdu video + English script)",
            "Visual placement from mapping documents",
            "Multi-provider LLM management",
            "AI chat for editing decisions",
            "Premiere Pro CEP panel integration",
        ],
        "docs": "/docs",
    }


@app.get("/api/ping")
async def ping():
    """Cheap liveness check."""
    return {
        "server": "running",
        "version": "3.0.0",
    }


@app.get("/api/status")
async def status():
    """Full system status check."""
    from .services.provider_service import provider_service
    from .services.whisper_service import whisper_service

    provider_health = await provider_service.health_check()
    any_connected = any(h.get("connected") for h in provider_health.values())

    active_chat = provider_service.get_active_chat()
    active_vision = provider_service.get_active_vision()

    providers_summary = {}
    for pid, info in provider_health.items():
        p = await provider_service.get_provider(pid)
        providers_summary[pid] = {
            "name": p.get("name", pid) if p else pid,
            "type": p.get("type", "") if p else "",
            "connected": info.get("connected", False),
            "error": info.get("error"),
        }

    whisper_loaded = whisper_service._model is not None
    hw = whisper_service.get_hardware_status()

    return {
        "server": "running",
        "version": "3.0.0",
        "any_provider_connected": any_connected,
        "providers": providers_summary,
        "active_chat": active_chat,
        "active_vision": active_vision,
        "whisper_loaded": whisper_loaded,
        "whisper_hardware": hw,
    }


def run_server():
    """Run the development server."""
    import uvicorn
    from .config import get_settings
    settings = get_settings()
    uvicorn.run(
        "backend.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
        reload_dirs=["backend"] if settings.DEBUG else None,
        reload_excludes=["data/*", "data/**", "*.json"] if settings.DEBUG else None,
    )


if __name__ == "__main__":
    run_server()
