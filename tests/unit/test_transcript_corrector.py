import json
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routes import captions
from backend.services.subtitles.caption_store import CaptionProjectStore
from backend.services.subtitles.transcript_corrector import (
    apply_corrections,
    apply_glossary_phrases,
    is_plausible_correction,
    parse_corrections,
)


def test_glossary_phrases_capitalize_multiword_proper_nouns_and_keep_punctuation():
    words = [
        {"word": "we", "start": 0.0, "end": 0.2},
        {"word": "visited", "start": 0.2, "end": 0.5},
        {"word": "jamia", "start": 0.5, "end": 0.9},
        {"word": "masjid,", "start": 0.9, "end": 1.3},
        {"word": "in", "start": 1.3, "end": 1.5},
        {"word": "chicago.", "start": 1.5, "end": 2.0},
        {"word": "jamya", "start": 2.0, "end": 2.4},
    ]
    res = apply_glossary_phrases(words, "Jamia Masjid, Chicago, jamya => Jamia")
    out = [w["word"] for w in res["words"]]
    assert out == ["we", "visited", "Jamia", "Masjid,", "in", "Chicago.", "Jamia"]
    # Timestamps untouched
    assert [(w["start"], w["end"]) for w in res["words"]] == [(w["start"], w["end"]) for w in words]


def test_plausibility_accepts_case_and_punct_but_blocks_hallucinations():
    assert is_plausible_correction("i", "I,") is True
    assert is_plausible_correction("dr", "Dr.") is True
    assert is_plausible_correction("chicago", "Chicago.") is True
    assert is_plausible_correction("dont", "don't") is True
    assert is_plausible_correction("jamya", "Jamia,", vocab={"Jamia", "jamia"}) is True

    # Real hallucinations & word splits remain blocked
    assert is_plausible_correction("thousand", "million") is False
    assert is_plausible_correction("jamia", "Jamia Masjid") is False
    assert is_plausible_correction("hello", "hello!!!!!!") is False


def test_parse_corrections_handles_schema_object_and_legacy_array():
    obj_raw = json.dumps({"corrections": [{"i": 0, "to": "We"}, {"i": 2, "to": "Chicago."}]})
    assert parse_corrections(obj_raw, 5) == [{"i": 0, "to": "We"}, {"i": 2, "to": "Chicago."}]

    arr_raw = 'Here you go:\n```json\n[{"i": 1, "to": "Masjid,"}]\n```'
    assert parse_corrections(arr_raw, 5) == [{"i": 1, "to": "Masjid,"}]


def test_correct_route_preserves_every_timestamp_with_mocked_ollama_cloud(tmp_path, monkeypatch):
    store = CaptionProjectStore(tmp_path / "caption_projects.sqlite3")
    store.save_glossary("Jamia Masjid, Chicago, Rahima Aziz", scope="global")
    monkeypatch.setattr(captions, "_caption_store", lambda: store)

    captured_calls = []

    async def fake_chat(messages, **kwargs):
        captured_calls.append(kwargs)
        return {
            "response": json.dumps({
                "corrections": [
                    {"i": 0, "to": "We"},
                    {"i": 5, "to": "Chicago,"},
                    {"i": 7, "to": "I"},
                    {"i": 8, "to": "don't"},
                    {"i": 9, "to": "forget."},
                    {"i": 1, "to": "COMPLETELY_HALLUCINATED"},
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
        {"text": "we", "start": 0.12, "end": 0.31},
        {"text": "visited", "start": 0.31, "end": 0.72},
        {"text": "jamia", "start": 0.72, "end": 1.15},
        {"text": "masjid", "start": 1.15, "end": 1.58},
        {"text": "in", "start": 1.58, "end": 1.70},
        {"text": "chicago", "start": 1.70, "end": 2.25},
        {"text": "and", "start": 2.25, "end": 2.40},
        {"text": "i", "start": 2.40, "end": 2.52},
        {"text": "dont", "start": 2.52, "end": 2.84},
        {"text": "forget", "start": 2.84, "end": 3.30},
    ]

    app = FastAPI()
    app.include_router(captions.router)
    with TestClient(app) as client:
        resp = client.post(
            "/captions/correct",
            json={"words": words, "language": "en", "model": "deepseek-v4.1-flash:cloud"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["is_cloud"] is True
        assert body["model"] == "deepseek-v4.1-flash:cloud"
        assert [w["text"] for w in body["words"]] == [
            "We", "visited", "Jamia", "Masjid", "in", "Chicago,", "and", "I", "don't", "forget."
        ]
        # Exact bit-identical timestamp preservation
        assert [(w["start"], w["end"]) for w in body["words"]] == [(w["start"], w["end"]) for w in words]
        assert len(body["rejected"]) == 1
        assert captured_calls[0]["think"] is False
        assert isinstance(captured_calls[0]["response_format"], dict)
