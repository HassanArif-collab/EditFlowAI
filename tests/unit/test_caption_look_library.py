from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routes import captions
from backend.services.subtitles.look_library import CaptionLookLibrary


def test_look_api_survives_panel_sessions_and_reports_failed_saves(tmp_path, monkeypatch):
    path = tmp_path / "looks.sqlite3"
    monkeypatch.setattr(captions, "_look_library", lambda: CaptionLookLibrary(path))
    app = FastAPI()
    app.include_router(captions.router)
    with TestClient(app) as first, TestClient(app) as second:
        look = {"id": "user_" + "a" * 32, "name": "شب", "style": {"color": "#3b82f6"},
                "motion": {"highlight": "none"}, "layout": {"posY": 74},
                "grouping": {"maxLines": 2}, "timing": {"leadMs": 25}}
        route = "/captions/looks"
        for _ in range(2):
            saved = first.post(route, json=look)
            assert saved.status_code == 200
        assert second.get(route).json() == {"looks": [{**look, "isUser": True}]}
        assert second.post(route, json={**look, "name": "collision"}).status_code == 400

        bad_path = tmp_path / "blocked"
        bad_path.mkdir()
        monkeypatch.setattr(captions, "_look_library", lambda: CaptionLookLibrary(bad_path))
        assert first.post(route, json=look).status_code == 503


def test_legacy_ids_can_collide_and_deleted_looks_only_return_on_restore(tmp_path):
    library = CaptionLookLibrary(tmp_path / "looks.sqlite3")
    original = {"id": "user_legacy", "name": "Original", "style": {"color": "#222222"}}
    other = {**original, "name": "Second", "style": {"color": "#dddddd"}}
    result = library.import_legacy([original, other, {"name": "Invalid"}])
    assert (result["imported"], result["skipped"]) == (2, 1)
    assert [item["name"] for item in result["looks"]] == ["Original", "Second"]
    assert len({item["id"] for item in result["looks"]}) == 2
    assert library.delete(original["id"])
    assert library.import_legacy([original, other])["imported"] == 0
    assert [item["name"] for item in library.list()] == ["Second"]
    assert library.import_legacy([original], restore=True)["imported"] == 1


def test_update_look_preserves_id_and_stores_full_motion_and_timing(tmp_path, monkeypatch):
    path = tmp_path / "looks.sqlite3"
    monkeypatch.setattr(captions, "_look_library", lambda: CaptionLookLibrary(path))
    app = FastAPI()
    app.include_router(captions.router)
    look_id = "user_" + "b" * 32
    initial = {
        "id": look_id,
        "name": "Jamia Masjid",
        "style": {"fontFamily": "Inter", "color": "#ffffff"},
        "motion": {"preset": "fade_up", "duration": 0.28, "highlight": "none"},
        "layout": {"posX": 50, "posY": 72},
        "grouping": {"maxWords": 4, "maxLines": 2},
        "timing": {"exit": "fade", "exitDuration": 0.08},
    }
    updated = {
        **initial,
        "motion": {"preset": "pop", "duration": 0.2, "intensity": 1.3, "highlight": "box", "spokenDim": False},
        "timing": {"exit": "cut", "exitDuration": 0.04, "minDuration": 0.5, "maxHold": 0.6, "offset": 0, "tailHold": 0.5},
    }
    with TestClient(app) as client:
        assert client.post("/captions/looks", json=initial).status_code == 200
        res = client.put(f"/captions/looks/{look_id}", json=updated)
        assert res.status_code == 200
        body = res.json()["look"]
        assert body["id"] == look_id
        assert body["motion"]["preset"] == "pop"
        assert body["motion"]["highlight"] == "box"
        assert body["timing"]["exit"] == "cut"

        # Missing or deleted look returns 404
        assert client.put("/captions/looks/user_" + "f" * 32, json=updated).status_code == 404
        assert client.post("/captions/looks/delete", json={"id": look_id}).status_code == 200
        assert client.put(f"/captions/looks/{look_id}", json=updated).status_code == 404
