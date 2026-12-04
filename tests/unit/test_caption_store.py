from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routes import captions
from backend.services.subtitles.caption_store import (
    CaptionProjectStore,
    read_overlay_sidecar,
    sidecar_path_for_overlay,
)


def _sample_words():
    return [
        {"id": 0, "text": "Welcome", "start": 0.1, "end": 0.5, "emphasis": True},
        {"id": 1, "text": "to", "start": 0.5, "end": 0.7},
        {"id": 2, "text": "Jamia", "start": 0.7, "end": 1.1, "emphasis": True},
        {"id": 3, "text": "Masjid", "start": 1.1, "end": 1.6, "emphasis": True},
    ]


def _sample_settings():
    return {
        "preset": "user_jamia",
        "style": {"fontFamily": "Inter", "fontSize": 60, "color": "#ffffff", "emphasisColor": "#ffd84d"},
        "motion": {"preset": "pop", "duration": 0.22, "highlight": "box", "spokenDim": False},
        "layout": {"posX": 50, "posY": 74, "boxWidth": 62},
        "grouping": {"maxWords": 3, "maxLines": 2},
        "timing": {"exit": "fade", "exitDuration": 0.08},
    }


def test_render_snapshot_creates_sidecar_and_hydrates_duplicated_sequence(tmp_path):
    store = CaptionProjectStore(tmp_path / "caption_projects.sqlite3")
    mov_path = tmp_path / "EditFlow Captions - Reel 01 - 20261204-120000-abcdef.mov"
    mov_path.write_bytes(b"fake-mov")

    saved = store.save_render_snapshot(
        overlay_path=str(mov_path),
        sequence_id="seq-original-111",
        project_path="D:/Projects/Jamia/Main.prproj",
        sequence_name="Reel 01",
        state={
            "words": _sample_words(),
            "settings": _sample_settings(),
            "preset_name": "Jamia Masjid",
            "audio_url": "/api/captions/file/seq-abc.wav",
            "t_start": 0.0,
            "duration": 1.6,
        },
    )
    assert saved["saved"] is True
    sidecar = sidecar_path_for_overlay(mov_path)
    assert sidecar.is_file()
    parsed = read_overlay_sidecar(mov_path)
    assert parsed is not None
    assert len(parsed["words"]) == 4
    assert parsed["settings"]["motion"]["preset"] == "pop"

    # Simulate duplicating the sequence in Premiere (brand-new sequence_id, same .mov on V2)
    resolved = store.resolve_sequence_state(
        sequence_id="seq-duplicate-999",
        project_path="D:/Projects/Jamia/Main.prproj",
        sequence_name="Reel 01 Copy",
        overlay_clips=[
            {"path": str(mov_path), "name": mov_path.name, "track": 1, "trackName": "V2", "start": 0.0, "end": 1.6}
        ],
        playhead=0.8,
    )
    assert resolved["found"] is True
    assert resolved["source"] == "timeline_overlay"
    assert resolved["summary"]["word_count"] == 4
    assert resolved["summary"]["emphasis_count"] == 3
    assert resolved["summary"]["motion_preset"] == "pop"
    assert resolved["state"]["settings"]["motion"]["highlight"] == "box"
    assert resolved["state"]["words"][2]["emphasis"] is True


def test_legacy_overlay_detected_honestly_when_no_sidecar_exists(tmp_path):
    store = CaptionProjectStore(tmp_path / "caption_projects.sqlite3")
    old_mov = tmp_path / "EditFlow Captions - Old Reel - 20261201-101010-123456.mov"
    old_mov.write_bytes(b"legacy-pixels-only")

    resolved = store.resolve_sequence_state(
        sequence_id="seq-old-1",
        project_path="D:/Projects/Old.prproj",
        sequence_name="Old Reel",
        overlay_clips=[
            {"path": str(old_mov), "name": old_mov.name, "track": 2, "trackName": "V3", "start": 0.0, "end": 12.0}
        ],
        playhead=2.0,
    )
    assert resolved["found"] is False
    assert resolved["source"] == "none"
    assert len(resolved["legacy_overlays"]) == 1
    assert resolved["legacy_overlays"][0]["track_name"] == "V3"


def test_sequence_state_api_routes_and_glossary(tmp_path, monkeypatch):
    store = CaptionProjectStore(tmp_path / "caption_projects.sqlite3")
    monkeypatch.setattr(captions, "_caption_store", lambda: store)
    app = FastAPI()
    app.include_router(captions.router)

    with TestClient(app) as client:
        # Save draft for Sequence A
        res = client.put(
            "/captions/sequence-state",
            json={
                "sequence_id": "seq-A",
                "project_path": "D:/Edit/Jamia.prproj",
                "sequence_name": "CU-07 Zafir",
                "words": _sample_words(),
                "settings": _sample_settings(),
                "preset_name": "Jamia Masjid",
            },
        )
        assert res.status_code == 200
        assert res.json()["summary"]["word_count"] == 4

        # Resolve Sequence A from another session
        r2 = client.post(
            "/captions/sequence-state/resolve",
            json={
                "sequence_id": "seq-A",
                "project_path": "D:/Edit/Jamia.prproj",
                "sequence_name": "CU-07 Zafir",
                "overlay_clips": [],
                "playhead": 0.0,
            },
        )
        assert r2.status_code == 200
        body = r2.json()
        assert body["found"] is True
        assert body["source"] == "sequence_draft"
        assert body["state"]["settings"]["motion"]["preset"] == "pop"

        # Save & read persistent glossary
        g = client.put(
            "/captions/ai/glossary",
            json={"terms": "Jamia Masjid, Chicago, Skokie, Rahima Aziz", "scope": "global"},
        )
        assert g.status_code == 200
        assert "Jamia Masjid" in store.get_glossary("global")["terms"]


def test_color_swatches_store_and_api_routes(tmp_path, monkeypatch):
    store = CaptionProjectStore(tmp_path / "caption_projects.sqlite3")
    monkeypatch.setattr(captions, "_caption_store", lambda: store)
    app = FastAPI()
    app.include_router(captions.colors_router)

    with TestClient(app) as client:
        r0 = client.get("/colors/swatches")
        assert r0.status_code == 200
        assert r0.json()["swatches"] == []

        r1 = client.post("/colors/swatches", json={"hex": "#E5B94B", "name": "Jamia Gold", "group": "Jamia Masjid"})
        assert r1.status_code == 200
        sw = r1.json()["swatch"]
        assert sw["hex"] == "#e5b94b"
        assert sw["name"] == "Jamia Gold"
        assert sw["group"] == "Jamia Masjid"
        assert "Jamia Masjid" in r1.json()["groups"]

        # Duplicate hex in same group updates in place rather than duplicating
        r2 = client.post("/colors/swatches", json={"hex": "e5b94b", "name": "Masjid Gold", "group": "Jamia Masjid"})
        assert r2.status_code == 200
        assert len(r2.json()["swatches"]) == 1
        assert r2.json()["swatch"]["name"] == "Masjid Gold"

        # Invalid hex returns 400
        r_bad = client.post("/colors/swatches", json={"hex": "not-hex"})
        assert r_bad.status_code == 400

        # Delete removes cleanly
        r_del = client.delete(f"/colors/swatches/{sw['id']}")
        assert r_del.status_code == 200
        assert r_del.json()["deleted"] == sw["id"]
        assert r_del.json()["swatches"] == []


def test_ollama_402_auto_falls_back_to_local_model():
    import asyncio
    from unittest.mock import AsyncMock, MagicMock
    from backend.services.provider_service import ProviderService

    svc = ProviderService()
    svc._model_cache["ollama-local"] = [
        {"id": "bonsai-2:9b", "size_bytes": 3_180_000_000},
        {"id": "moondream:latest", "size_bytes": 1_700_000_000},
    ]

    resp_402 = MagicMock(status_code=402)
    resp_ok = MagicMock(status_code=200)
    resp_ok.raise_for_status = MagicMock()
    resp_ok.json = MagicMock(return_value={"message": {"content": '{"highlights":[{"i":0,"score":3}]}'}})

    fake_client = MagicMock()
    fake_client.post = AsyncMock(side_effect=[resp_402, resp_ok])

    result = asyncio.run(
        svc._ollama_chat(
            fake_client,
            "ollama-local",
            "glm-5.3-flash:cloud",
            [{"role": "user", "content": "hi"}],
            temperature=0.1,
            timeout=10,
            max_tokens=512,
        )
    )
    assert result["model"] == "bonsai-2:9b"
    assert result["is_cloud"] is False
    assert result["fallback_from"] == "glm-5.3-flash:cloud"
    assert "402" in (result.get("fallback_reason") or "")
    assert fake_client.post.call_count == 2
    assert fake_client.post.call_args_list[1].kwargs["json"]["model"] == "bonsai-2:9b"
    assert fake_client.post.call_args_list[1].kwargs["json"]["options"]["num_predict"] == 512
