# -*- coding: utf-8 -*-
"""Tests for separating LLM and Image models in open-source custom_providers."""

import app as app_module
from services.custom_providers import classify_model_kind, filter_models_by_kind


def test_classify_model_kind_and_filter_llm_vs_image():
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
    models = [{"id": mid, "name": mid, "input_modalities": [], "kind": classify_model_kind(mid)} for mid in sample_ids]

    llm_models, llm_filtered = filter_models_by_kind(models, "llm")
    llm_ids = {m["id"] for m in llm_models}
    assert llm_ids == {"codex-auto-review", "gpt-5.6-sol", "gpt-6-sol", "gpt-6.2-astra"}
    assert llm_filtered == 7

    img_models, img_filtered = filter_models_by_kind(models, "image")
    img_ids = {m["id"] for m in img_models}
    assert img_ids == {"gpt-image-2", "gpt-image-2-5-flare", "gpt-image-2.5-sunburst", "nano-banana-2", "flux-pro"}
    assert img_filtered == 6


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
        "api_key": "sk-test",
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
        "api_key": "sk-test",
    })
    assert r_img.status_code == 200
    d_img = r_img.get_json()
    assert [m["id"] for m in d_img["models"]] == ["gpt-image-2", "gpt-image-2.5-sunburst"]
    assert d_img["filtered_count"] == 2
