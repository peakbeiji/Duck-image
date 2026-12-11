# -*- coding: utf-8 -*-
"""Tests for separating LLM and Image models in open-source custom_providers."""

import app as app_module
from services.custom_providers import infer_model_kind, list_models_for_kind


def test_infer_model_kind_and_list_models_for_kind(monkeypatch):
    sample_ids = [
        "codex-auto-review",
        "gpt-5.6-sol",
        "gpt-6-sol",
        "gpt-6.2-astra",
        "gpt-image-2",
        "gpt-image-2-5-flare",
        "gpt-image-2.5-sunburst",
        "nano-banana-2",
        "flux-pro",
        "whisper-1",
        "text-embedding-3-large",
    ]
    assert {mid for mid in sample_ids if infer_model_kind(mid) == "llm"} == {
        "codex-auto-review", "gpt-5.6-sol", "gpt-6-sol", "gpt-6.2-astra",
    }
    assert {mid for mid in sample_ids if infer_model_kind(mid) == "image"} == {
        "gpt-image-2", "gpt-image-2-5-flare", "gpt-image-2.5-sunburst", "nano-banana-2", "flux-pro",
    }

    class FakeResp:
        ok = True
        status_code = 200

        def json(self):
            return {"data": [{"id": mid} for mid in sample_ids]}

    monkeypatch.setattr("services.custom_providers.request_without_env_proxy", lambda *a, **kw: FakeResp())

    llm_res = list_models_for_kind("https://example.com/v1", "test-key", "llm")
    assert {m["id"] for m in llm_res["models"]} == {"codex-auto-review", "gpt-5.6-sol", "gpt-6-sol", "gpt-6.2-astra"}
    assert llm_res["filtered_count"] == 7

    img_res = list_models_for_kind("https://example.com/v1", "test-key", "image")
    assert {m["id"] for m in img_res["models"]} == {
        "gpt-image-2", "gpt-image-2-5-flare", "gpt-image-2.5-sunburst", "nano-banana-2", "flux-pro",
    }
    assert img_res["filtered_count"] == 6


def test_api_custom_provider_models_filters_by_kind(monkeypatch):
    class FakeResp:
        ok = True
        status_code = 200

        def json(self):
            return {
                "data": [
                    {"id": "gpt-6-sol"},
                    {"id": "gpt-image-2"},
                    {"id": "gpt-image-2.5-sunburst"},
                    {"id": "whisper-1"},
                ]
            }

    monkeypatch.setattr("services.custom_providers.request_without_env_proxy", lambda *a, **kw: FakeResp())
    client = app_module.app.test_client()

    r_llm = client.post("/api/custom-providers/models", json={
        "id": "custom_1",
        "kind": "llm",
        "base_url": "https://example.com/v1",
        "api_key": "test-key",
    })
    assert r_llm.status_code == 200
    d_llm = r_llm.get_json()
    assert [m["id"] for m in d_llm["models"]] == ["gpt-6-sol"]
    assert d_llm["filtered_count"] == 3
    assert len(d_llm["all_models"]) == 4

    r_img = client.post("/api/custom-providers/models", json={
        "id": "custom_2",
        "kind": "image",
        "base_url": "https://example.com/v1",
        "api_key": "test-key",
    })
    assert r_img.status_code == 200
    d_img = r_img.get_json()
    assert [m["id"] for m in d_img["models"]] == ["gpt-image-2", "gpt-image-2.5-sunburst"]
    assert d_img["filtered_count"] == 2
