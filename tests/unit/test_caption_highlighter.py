import json
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routes import captions
from backend.services.subtitles.caption_highlighter import (
    filter_and_apply_highlights,
    parse_highlights,
)
from backend.services.subtitles.caption_store import CaptionProjectStore


def test_filter_rejects_stopwords_and_caps_density_and_consecutive_runs():
    words = [
        {"text": "The", "start": 0.0, "end": 0.2},
        {"text": "urgent", "start": 0.2, "end": 0.5},
        {"text": "crisis", "start": 0.5, "end": 0.8},
        {"text": "at", "start": 0.8, "end": 0.9},
        {"text": "Jamia", "start": 0.9, "end": 1.2},
        {"text": "Masjid", "start": 1.2, "end": 1.5},
        {"text": "Chicago", "start": 1.5, "end": 1.9},
        {"text": "needs", "start": 1.9, "end": 2.2},
        {"text": "$700,000", "start": 2.2, "end": 2.7},
        {"text": "today", "start": 2.7, "end": 3.0},
        {"text": "and", "start": 3.0, "end": 3.2},
        {"text": "we", "start": 3.2, "end": 3.4},
    ]
    # Model over-suggests stopwords (0, 3, 10, 11) and 6 consecutive words (4..9)
    picks = [{"i": i, "score": 3} for i in range(len(words))]
    res = filter_and_apply_highlights(words, picks, intensity="balanced", mode="replace", vocab="Jamia Masjid, Chicago")
    indices = set(res["indices"])

    # Stopwords must never be highlighted
    assert 0 not in indices
    assert 3 not in indices
    assert 10 not in indices
    assert 11 not in indices

    # Density cap for 12 words at balanced (0.28) -> at most 4 words
    assert 1 <= len(indices) <= 4
    # Must prioritize vocab / numeric tokens ($700,000, Jamia, Masjid, Chicago)
    assert 8 in indices


def test_merge_mode_preserves_existing_manual_highlights():
    words = [
        {"text": "Donate", "start": 0.0, "end": 0.4, "emphasis": True},
        {"text": "to", "start": 0.4, "end": 0.6},
        {"text": "Chicago", "start": 0.6, "end": 1.0},
        {"text": "Masjid", "start": 1.0, "end": 1.4},
    ]
    res = filter_and_apply_highlights(words, [{"i": 2, "score": 3}], intensity="balanced", mode="merge")
    assert set(res["indices"]) == {0, 2}


def test_auto_highlight_route_end_to_end_with_mocked_ollama_cloud(tmp_path, monkeypatch):
    store = CaptionProjectStore(tmp_path / "caption_projects.sqlite3")
    monkeypatch.setattr(captions, "_caption_store", lambda: store)

    async def fake_chat(messages, **kwargs):
        return {
            "response": json.dumps({
                "highlights": [
                    {"i": 0, "score": 2},   # "We" -> filtered stopword
                    {"i": 2, "score": 3},   # "Jamia"
                    {"i": 3, "score": 3},   # "Masjid"
                    {"i": 5, "score": 3},   # "Chicago"
                    {"i": 8, "score": 3},   # "$700,000"
                ]
            }),
            "source": "ollama-cloud",
            "provider_id": "ollama-local",
            "model": "deepseek-v4.1-flash:cloud",
            "is_cloud": True,
            "error": None,
        }

    from backend.services import provider_service as ps_mod
    monkeypatch.setattr(ps_mod.provider_service, "chat", fake_chat)

    words = [
        {"text": "We", "start": 0.0, "end": 0.2},
        {"text": "support", "start": 0.2, "end": 0.5},
        {"text": "Jamia", "start": 0.5, "end": 0.8},
        {"text": "Masjid", "start": 0.8, "end": 1.1},
        {"text": "in", "start": 1.1, "end": 1.2},
        {"text": "Chicago", "start": 1.2, "end": 1.6},
        {"text": "to", "start": 1.6, "end": 1.7},
        {"text": "raise", "start": 1.7, "end": 2.0},
        {"text": "$700,000", "start": 2.0, "end": 2.5},
        {"text": "for", "start": 2.5, "end": 2.7},
        {"text": "our", "start": 2.7, "end": 2.9},
        {"text": "community", "start": 2.9, "end": 3.3},
    ]

    app = FastAPI()
    app.include_router(captions.router)
    with TestClient(app) as client:
        resp = client.post(
            "/captions/auto-highlight",
            json={"words": words, "intensity": "balanced", "mode": "replace", "model": "deepseek-v4.1-flash:cloud"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["is_cloud"] is True
        assert 0 not in body["indices"]
        assert 8 in body["indices"]
        assert 2 in body["indices"]
        assert parse_highlights('{"highlights":[{"i":1,"score":3}]}', 5) == [{"i": 1, "score": 3}]
