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
    assert len(data["builtin"]) >= 20
    assert "3C数码" in data["categories"]
    assert "家居灯具" in data["categories"]
    assert "通用风格" in data["categories"]
    assert len([item for item in data["builtin"] if item.get("category") == "3C数码"]) >= 2
    assert len([item for item in data["builtin"] if item.get("category") == "家居灯具"]) >= 2
    assert data["custom"] == []
    assert "background_lighting" in data["dimensions"]

    created = client.post("/api/analysis-presets", json={
        "name": "北欧木纹家居",
        "category": "家居灯具",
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
    assert item["category"] == "家居灯具"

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


def test_category_add_rename_delete_and_restore(tmp_path, monkeypatch):
    store = tmp_path / "analysis_presets.json"
    monkeypatch.setattr(analysis_presets, "ANALYSIS_PRESETS_PATH", str(store))
    client = app_module.app.test_client()

    # Add custom category
    r_add = client.post("/api/analysis-presets/categories", json={"name": "汽配用品"})
    assert r_add.status_code == 201
    assert "汽配用品" in r_add.get_json()["categories"]

    # Create a custom template inside it
    created = client.post("/api/analysis-presets", json={
        "name": "车载支架实拍",
        "category": "汽配用品",
        "style_prompt": "车内中控台真实日光实拍",
    })
    assert created.status_code == 201

    # Rename custom category -> migrates custom template
    r_ren = client.put("/api/analysis-presets/categories", json={"old_name": "汽配用品", "new_name": "车载汽配"})
    assert r_ren.status_code == 200
    assert "车载汽配" in r_ren.get_json()["categories"]
    assert "汽配用品" not in r_ren.get_json()["categories"]
    assert client.get("/api/analysis-presets").get_json()["custom"][0]["category"] == "车载汽配"

    # Delete a built-in category -> hides it and its builtin presets
    r_del_builtin = client.post("/api/analysis-presets/categories/delete", json={"name": "美妆个护"})
    assert r_del_builtin.status_code == 200
    listing = client.get("/api/analysis-presets").get_json()
    assert "美妆个护" not in listing["categories"]
    assert "美妆个护" in listing["hidden_categories"]
    assert all(p.get("category") != "美妆个护" for p in listing["builtin"])

    # Delete custom category -> safely moves its custom preset to 未分类
    r_del_custom = client.post("/api/analysis-presets/categories/delete", json={"name": "车载汽配"})
    assert r_del_custom.status_code == 200
    assert r_del_custom.get_json()["moved_custom_count"] == 1
    assert client.get("/api/analysis-presets").get_json()["custom"][0]["category"] == "未分类"

    # Restore default categories
    r_restore = client.post("/api/analysis-presets/categories/restore")
    assert r_restore.status_code == 200
    listing_after = client.get("/api/analysis-presets").get_json()
    assert "美妆个护" in listing_after["categories"]
    assert listing_after["hidden_categories"] == []


def test_per_image_type_rules_and_slot_custom_note(tmp_path, monkeypatch):
    store = tmp_path / "analysis_presets.json"
    monkeypatch.setattr(analysis_presets, "ANALYSIS_PRESETS_PATH", str(store))
    client = app_module.app.test_client()

    # Create a template defined purely via per-image-type rules
    resp = client.post("/api/analysis-presets", json={
        "name": "冷调场景专用模板",
        "category": "家居灯具",
        "type_rules": {
            "主图": "纯白棚拍底，不要促销贴纸",
            "场景图": "要求冷色调极简北欧客厅，不要暖黄光，不要文字",
        },
    })
    assert resp.status_code == 201
    item = resp.get_json()["item"]
    assert item["type_rules"]["场景图"].startswith("要求冷色调")

    directive, _ = analysis_presets.compile_analysis_preferences({
        "preset_id": item["id"],
        "per_image_preferences": [
            {
                "slot_label": "场景图 1",
                "image_type": "场景图",
                "custom_options": {"scene_tone": "tone_warm"},
                "custom_note": "改成傍晚暖光窗台带一杯咖啡",
            }
        ],
    }, path=str(store))
    assert "模板按图类型细分要求" in directive
    assert "【场景图】：要求冷色调极简北欧客厅" in directive
    assert "整体偏暖色调" in directive
    assert "临时补充：改成傍晚暖光窗台带一杯咖啡" in directive


def test_custom_slot_tags_crud_and_compile(tmp_path, monkeypatch):
    store = tmp_path / "analysis_presets.json"
    monkeypatch.setattr(analysis_presets, "ANALYSIS_PRESETS_PATH", str(store))
    client = app_module.app.test_client()

    # Builtin 3C template has exclusive 3C tags (no Nordic/wood conflicts) and default fallback keeps original tags
    initial = client.get("/api/analysis-presets").get_json()
    dark_3c = next(p for p in initial["builtin"] if p["id"] == "builtin_3c_dark_tech")
    scene_labels_3c = [x["label"] for x in dark_3c["slot_tags"]["场景图"]]
    assert "电竞暗黑桌面" in scene_labels_3c
    assert "奶油温馨" not in scene_labels_3c
    default_scene_labels = [x["label"] for x in initial["default_slot_tags"]["场景图"]]
    assert "北欧极简" in default_scene_labels and "奶油温馨" in default_scene_labels

    # Adding a tag under builtin_3c_dark_tech binds ONLY to builtin_3c_dark_tech (does not leak to default or home)
    r_add = client.post("/api/analysis-presets/slot-tags", json={
        "preset_id": "builtin_3c_dark_tech",
        "image_type": "场景图",
        "label": "带机械键盘",
    })
    assert r_add.status_code == 201
    after_add = r_add.get_json()
    dark_3c_after = next(p for p in after_add["builtin"] if p["id"] == "builtin_3c_dark_tech")
    home_nordic = next(p for p in after_add["builtin"] if p["id"] == "builtin_home_nordic")
    assert "带机械键盘" in [x["label"] for x in dark_3c_after["slot_tags"]["场景图"]]
    assert "带机械键盘" not in [x["label"] for x in home_nordic["slot_tags"]["场景图"]]

    # Compile selected_tags cleanly
    directive, _ = analysis_presets.compile_analysis_preferences({
        "preset_id": "builtin_3c_dark_tech",
        "per_image_preferences": [
            {
                "slot_label": "场景图 1",
                "image_type": "场景图",
                "selected_tags": ["电竞暗黑桌面", "带机械键盘", "不要文字"],
                "custom_note": "桌面放黑色鼠标",
            }
        ],
    }, path=str(store))
    assert "电竞暗黑桌面、带机械键盘、不要文字" in directive
    assert "临时补充：桌面放黑色鼠标" in directive

    # Delete tag from builtin_3c_dark_tech
    r_del = client.post("/api/analysis-presets/slot-tags/delete", json={
        "preset_id": "builtin_3c_dark_tech",
        "image_type": "场景图",
        "label": "带机械键盘",
    })
    assert r_del.status_code == 200
    dark_3c_del = next(p for p in r_del.get_json()["builtin"] if p["id"] == "builtin_3c_dark_tech")
    assert "带机械键盘" not in [x["label"] for x in dark_3c_del["slot_tags"]["场景图"]]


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



def test_builtin_template_is_editable_with_reset(tmp_path, monkeypatch):
    store = tmp_path / "analysis_presets.json"
    monkeypatch.setattr(analysis_presets, "ANALYSIS_PRESETS_PATH", str(store))
    client = app_module.app.test_client()
    pid = "builtin_3c_dark_tech"
    original = next(p for p in client.get("/api/analysis-presets").get_json()["builtin"] if p["id"] == pid)

    resp = client.put("/api/analysis-presets/" + pid, json={
        "name": "我改过的3C",
        "style_prompt": "自定义画风",
        "slot_tags": {"场景图": [{"label": "我的桌面", "default": True, "group": "装修/环境风格"}]},
    })
    assert resp.status_code == 200
    item = resp.get_json()["item"]
    assert item["builtin"] and item["edited"] and item["category"] == "3C数码"

    edited = next(p for p in client.get("/api/analysis-presets").get_json()["builtin"] if p["id"] == pid)
    assert edited["name"] == "我改过的3C"
    assert [t["label"] for t in edited["slot_tags"]["场景图"]] == ["我的桌面"]
    directive, _ = analysis_presets.compile_analysis_preferences({"preset_id": pid}, path=str(store))
    assert "自定义画风" in directive

    reset = client.post("/api/analysis-presets/" + pid + "/reset")
    assert reset.status_code == 200
    restored = next(p for p in client.get("/api/analysis-presets").get_json()["builtin"] if p["id"] == pid)
    assert restored["name"] == original["name"] and not restored.get("edited")
    assert client.delete("/api/analysis-presets/" + pid).status_code == 400
    assert client.post("/api/analysis-presets/custom_missing/reset").status_code == 400


def test_all_builtin_templates_have_clean_non_conflicting_option_rows(tmp_path, monkeypatch):
    store = tmp_path / "analysis_presets.json"
    monkeypatch.setattr(analysis_presets, "ANALYSIS_PRESETS_PATH", str(store))
    data = analysis_presets.list_analysis_presets(path=str(store))

    all_pools = [("__default__", data["default_slot_tags"])] + [
        (p["id"], p["slot_tags"]) for p in data["builtin"]
    ]
    for pid, slot_tags in all_pools:
        for img_type in analysis_presets.IMAGE_TYPE_RULE_KEYS:
            tags = slot_tags.get(img_type) or []
            assert tags, f"{pid} missing tags for {img_type}"
            by_group = {}
            for tag in tags:
                assert tag.get("group"), f"{pid}/{img_type} tag missing group: {tag}"
                by_group.setdefault((tag["group"], tag["multi"]), []).append(tag)
            for (gname, is_multi), items in by_group.items():
                assert len(items) >= 2, f"{pid}/{img_type}/{gname} needs >=2 options, got {items}"
                if not is_multi:
                    defaults = [x["label"] for x in items if x.get("default")]
                    assert len(defaults) <= 1, f"{pid}/{img_type}/{gname} multiple single defaults: {defaults}"
            expected_groups = [g["name"] for g in analysis_presets.IMAGE_TYPE_GROUPS[img_type]]
            actual_groups = [gname for (gname, _) in by_group.keys()]
            for eg in expected_groups:
                assert eg in actual_groups, f"{pid}/{img_type} missing row {eg}: {actual_groups}"


def test_builtin_edit_preserves_metadata_and_sidebar_tag_sets_edited(tmp_path, monkeypatch):
    store = tmp_path / "analysis_presets.json"
    monkeypatch.setattr(analysis_presets, "ANALYSIS_PRESETS_PATH", str(store))
    client = app_module.app.test_client()
    pid = "builtin_3c_dark_tech"

    # Editing without sending background_lighting / selling_focus preserves official defaults
    resp = client.put("/api/analysis-presets/" + pid, json={
        "name": "3C暗调微调版",
        "style_prompt": "3C数码高端发布会视觉风格，深邃冷灰/暗调质感空间配精准侧逆轮廓光，细腻呈现金属/磨砂机身线条与接口工艺",
        "slot_tags": {"主图": [{"label": "深灰轮廓光", "default": True, "group": "背景取向"}]},
    })
    assert resp.status_code == 200
    item = resp.get_json()["item"]
    assert item["background_lighting"] == "dark_luxury"
    assert item["selling_focus"] == ["material_craft", "key_specs"]
    assert item["summary"] == "深灰科技空间 + 精准轮廓光 + 机身质感"

    # Reset and verify sidebar-only tag edit ALSO flags edited=True so user can one-click restore
    assert client.post("/api/analysis-presets/" + pid + "/reset").status_code == 200
    add_tag = client.post("/api/analysis-presets/slot-tags", json={
        "preset_id": pid,
        "image_type": "场景图",
        "label": "带RGB灯带",
        "group": "装修/环境风格",
    })
    assert add_tag.status_code == 201
    dark = next(p for p in add_tag.get_json()["builtin"] if p["id"] == pid)
    assert dark.get("edited") is True
    assert client.post("/api/analysis-presets/" + pid + "/reset").status_code == 200
    restored = next(p for p in client.get("/api/analysis-presets").get_json()["builtin"] if p["id"] == pid)
    assert not restored.get("edited")


def test_compile_respects_explicit_clears_and_text_disabled(tmp_path):
    store = tmp_path / "analysis_presets.json"
    # High-CTR preset normally has background_lighting='bright_daylight', copy_density='rich', creativity='balanced'
    directive, temp = analysis_presets.compile_analysis_preferences({
        "preset_id": "builtin_promo_high_ctr",
        "background_lighting": "",
        "creativity": "",
        "per_image_preferences": [
            {
                "slot_label": "主图 1",
                "image_type": "主图",
                "selected_tags": ["明快高饱和首屏", "大标题+卖点徽章"],
            },
            {
                "slot_label": "场景图 1",
                "image_type": "场景图",
                "selected_tags": ["明亮实用生活场景", "不要文字"],
            },
        ],
    }, path=str(store), text_enabled=False)
    assert temp is None
    assert "背景与光影要求" not in directive
    assert "画面文案密度" not in directive
    assert "大标题+卖点徽章" not in directive
    assert "明快高饱和首屏" in directive
    assert "不要文字" in directive


def test_custom_provider_forwards_temperature_in_professional_and_spu():
    from services import professional_doubao_cp, spu_doubao_cp

    captured = []

    def fake_post_text(*args, **kwargs):
        captured.append(kwargs.get("temperature"))
        return '{"design_specs":"ok","images":[{"title":"主图","image_type":"main","description":"d","design_content":"c"}]}'

    with patch("services.custom_providers.post_text", side_effect=fake_post_text):
        professional_doubao_cp.analyze_design_plan(
            image_urls=["data:image/png;base64,abc"],
            api_key="k",
            base_url="http://x",
            model="m",
            protocol="chat",
            temperature=0.7,
        )
        spu_doubao_cp.analyze_design_plan(
            image_urls=["data:image/png;base64,abc"],
            api_key="k",
            base_url="http://x",
            model="m",
            protocol="chat",
            temperature=0.2,
        )
    assert captured == [0.7, 0.2]

