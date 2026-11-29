# -*- coding: utf-8 -*-
"""Tests for built-in and user-defined analysis visual presets."""

import base64
from unittest.mock import patch

import pytest

import app as app_module
from services import analysis_presets


SAMPLE_B64 = base64.b64encode(b"fake-image-bytes").decode("ascii")


def test_builtin_and_custom_preset_crud(tmp_path, monkeypatch):
    store = tmp_path / "analysis_presets.json"
    monkeypatch.setattr(analysis_presets, "ANALYSIS_PRESETS_PATH", str(store))

    client = app_module.app.test_client()
    resp = client.get("/api/analysis-presets")
    assert resp.status_code == 200
    data = resp.get_json()
    assert len(data["builtin"]) >= 6
    assert data["custom"] == []
    assert "background_lighting" in data["dimensions"]

    created = client.post("/api/analysis-presets", json={
        "name": "北欧木纹家居",
        "style_prompt": "原木色系，柔和晨光，极简高级感",
        "background_lighting": "material_surface",
        "selling_focus": ["material_craft", "usage_scene"],
        "copy_density": "minimal",
        "creativity": "creative",
        "extra_rules": "不加促销爆炸贴",
    })
    assert created.status_code == 201
    item = created.get_json()["item"]
    assert item["id"].startswith("custom_")
    assert item["name"] == "北欧木纹家居"

    updated = client.put("/api/analysis-presets/{0}".format(item["id"]), json={
        "name": "北欧原木极简",
        "style_prompt": "原木暖光极简风格",
        "creativity": "balanced",
    })
    assert updated.status_code == 200
    assert updated.get_json()["item"]["name"] == "北欧原木极简"

    # Builtin presets are immutable
    bad_edit = client.put("/api/analysis-presets/builtin_minimal_premium", json={"name": "hack"})
    assert bad_edit.status_code == 400
    bad_del = client.delete("/api/analysis-presets/builtin_minimal_premium")
    assert bad_del.status_code == 400

    deleted = client.delete("/api/analysis-presets/{0}".format(item["id"]))
    assert deleted.status_code == 200
    assert client.get("/api/analysis-presets").get_json()["custom"] == []


def test_compile_analysis_preferences_merges_preset_and_overrides(tmp_path):
    store = tmp_path / "analysis_presets.json"
    custom = analysis_presets.create_custom_preset({
        "name": "深色灯具质感",
        "style_prompt": "深灰背景，精准轮廓光",
        "background_lighting": "dark_luxury",
        "selling_focus": ["material_craft"],
        "copy_density": "minimal",
        "creativity": "creative",
        "extra_rules": "强调金属拉丝纹理",
    }, path=str(store))

    directive, temp = analysis_presets.compile_analysis_preferences({
        "preset_id": custom["id"],
        "copy_density": "rich",
    }, path=str(store))
    assert "深色灯具质感" in directive
    assert "深灰背景，精准轮廓光" in directive
    assert "强调金属拉丝纹理" in directive
    assert "电商信息卡片" in directive
    assert temp == 0.7


def test_prompts_and_design_plan_routes_forward_analysis_preferences():
    client = app_module.app.test_client()
    captured_quick = {}
    captured_prof = {}

    def fake_analyze(**kwargs):
        captured_quick.update(kwargs)
        return ["prompt 1"]

    def fake_listing(**kwargs):
        return {"zh": {"title": "", "description": ""}, "target": {"title": "", "description": ""}}

    with patch.object(app_module, "_analysis_backend", return_value={
        "name": "doubao_cp",
        "api_key": "k",
        "base_url": "http://x",
        "model": "m",
        "analyze": fake_analyze,
        "listing": fake_listing,
    }):
        res = client.post("/api/prompts", json={
            "base64": SAMPLE_B64,
            "image_count": 1,
            "extra_info": "铝合金 12W",
            "analysis_preferences": {
                "preset_id": "builtin_minimal_premium",
                "creativity": "creative",
            },
        })
        assert res.status_code == 200
        assert "铝合金 12W" in captured_quick["extra_info"]
        assert "极简高级棚拍" in captured_quick["extra_info"]
        assert captured_quick["temperature"] == 0.7

    def fake_plan(**kwargs):
        captured_prof.update(kwargs)
        return {"design_specs": "ok", "images": []}

    with patch("professional_routes._professional_backend", return_value={
        "name": "doubao_cp",
        "api_key": "k",
        "base_url": "http://x",
        "model": "m",
        "analyze_design_plan": fake_plan,
    }):
        res = client.post("/api/professional/design-plan", json={
            "base64": SAMPLE_B64,
            "extra_info": "防水 IP65",
            "analysis_preferences": {
                "preset_id": "builtin_tech_industrial",
                "creativity": "balanced",
            },
        })
        assert res.status_code == 200
        assert "防水 IP65" in captured_prof["extra_info"]
        assert "科技工业质感" in captured_prof["extra_info"]
        assert captured_prof["temperature"] == 0.45


def test_professional_rewrite_image_endpoint():
    client = app_module.app.test_client()
    plan = {
        "design_specs": "极简棚拍",
        "images": [
            {"title": "主图", "image_type": "main", "description": "首屏", "design_content": "原方案"},
            {"title": "卖点图", "image_type": "selling_point", "description": "卖点", "design_content": "原卖点"},
        ],
    }
    rewritten_json = '{"title":"主图-新构图","image_type":"main","description":"首屏","design_content":"45度俯拍，大理石台面自然侧光"}'
    with patch("professional_routes._professional_backend", return_value={
        "name": "doubao_cp",
        "api_key": "k",
        "base_url": "http://x",
        "model": "m",
    }), patch("services.doubao_cp._post_chat", return_value=rewritten_json):
        res = client.post("/api/professional/rewrite-image", json={
            "design_plan": plan,
            "image_index": 0,
            "direction": "换45度俯拍大理石台面",
            "analyzer": "doubao_cp",
        })
        assert res.status_code == 200
        body = res.get_json()
        assert body["ok"] is True
        assert body["image"]["title"] == "主图-新构图"
        assert "大理石台面" in body["image"]["design_content"]
        assert len(body["design_plan"]["images"]) == 2

