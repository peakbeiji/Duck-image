# -*- coding: utf-8 -*-
"""Built-in and user-defined visual direction presets for AI image analysis."""

from __future__ import unicode_literals

import copy
import json
import os
import tempfile
import threading
import time
import uuid

import config


ANALYSIS_PRESETS_PATH = os.path.join(config.WRITABLE_DIR, "storage", "analysis_presets.json")
_PRESETS_LOCK = threading.Lock()

CREATIVITY_TEMPERATURE = {
    "conservative": 0.2,
    "balanced": 0.45,
    "creative": 0.7,
}

DIMENSION_OPTIONS = {
    "background_lighting": [
        {"id": "clean_studio", "label": "干净棚拍", "directive": "使用干净高质感棚拍背景、柔和自然阴影与清晰产品轮廓光"},
        {"id": "material_surface", "label": "材质台面", "directive": "使用石材/木纹/金属等与商品调性匹配的材质展示台面与柔和景深"},
        {"id": "real_lifestyle", "label": "真实生活场景", "directive": "融入真实居家或日常使用空间，前后景层次分明、比例与光影真实"},
        {"id": "dark_luxury", "label": "深色高质感", "directive": "采用深色质感背景、精准侧逆轮廓光与高反差材质高光"},
        {"id": "bright_daylight", "label": "明亮自然光", "directive": "模拟通透明亮的自然日光与柔和投影，整体清爽轻盈"},
    ],
    "selling_focus": [
        {"id": "material_craft", "label": "材质工艺", "directive": "重点放大并呈现材质纹理、表面工艺、接缝与做工细节"},
        {"id": "key_specs", "label": "核心参数", "directive": "用简洁参数卡、刻度线或图标化信息层突出核心规格与实用性能"},
        {"id": "usage_scene", "label": "使用场景", "directive": "直观展现产品在真实生活/工作场景中的使用状态与空间效果"},
        {"id": "pain_point", "label": "痛点对比", "directive": "通过清晰视觉引导与对比式构图直观传达功能优势与解决的痛点"},
    ],
    "copy_density": [
        {"id": "minimal", "label": "极简标题", "directive": "文字极度克制，仅保留1句短主标题或极轻量化标签，大面积留白"},
        {"id": "balanced", "label": "适中标注", "directive": "主标题配1-2处精炼卖点标注或图标，信息清晰且不遮挡主体"},
        {"id": "rich", "label": "丰富信息卡", "directive": "采用清晰的电商信息卡片、参数徽章与结构化卖点标注，强化首屏转化"},
    ],
    "creativity": [
        {"id": "conservative", "label": "稳健", "directive": "优先稳定、保守、严谨贴合参考图与平台常规构图"},
        {"id": "balanced", "label": "均衡", "directive": "在保证商品真实还原的前提下，适度丰富布景道具与视觉层次"},
        {"id": "creative", "label": "创意", "directive": "在严格锁定商品本体的前提下，尝试更有记忆点的商业构图、光影氛围与艺术化布景"},
    ],
}

BUILTIN_ANALYSIS_PRESETS = [
    {
        "id": "builtin_minimal_premium",
        "name": "极简高级棚拍",
        "builtin": True,
        "summary": "干净材质台面 + 克制留白 + 高级光影",
        "style_prompt": "极简高级商业棚拍风格，低饱和中性色调配克制品牌点缀色，干净利落的大面积留白与细腻材质质感",
        "background_lighting": "material_surface",
        "selling_focus": ["material_craft"],
        "copy_density": "minimal",
        "creativity": "conservative",
        "extra_rules": "",
    },
    {
        "id": "builtin_warm_lifestyle",
        "name": "温暖家居场景",
        "builtin": True,
        "summary": "真实自然光 + 居家代入感 + 柔和氛围",
        "style_prompt": "温暖自然的生活方式摄影风格，模拟真实家居空间与午后自然光，突出舒适氛围与日常使用代入感",
        "background_lighting": "real_lifestyle",
        "selling_focus": ["usage_scene"],
        "copy_density": "balanced",
        "creativity": "balanced",
        "extra_rules": "",
    },
    {
        "id": "builtin_tech_industrial",
        "name": "科技工业质感",
        "builtin": True,
        "summary": "深色质感 + 轮廓光 + 清晰参数标注",
        "style_prompt": "现代科技工业设计风格，冷灰或深邃暗调空间配精准轮廓光，结合工程线框与简洁参数信息层",
        "background_lighting": "dark_luxury",
        "selling_focus": ["key_specs", "material_craft"],
        "copy_density": "balanced",
        "creativity": "conservative",
        "extra_rules": "",
    },
    {
        "id": "builtin_promo_high_ctr",
        "name": "高转化大促吸睛",
        "builtin": True,
        "summary": "强首屏冲击 + 醒目卖点卡 + 高点击率",
        "style_prompt": "高转化跨境电商爆款视觉风格，主体突出、色彩明快有层次，善用醒目卖点徽章与结构化信息卡提升点击率",
        "background_lighting": "bright_daylight",
        "selling_focus": ["key_specs", "pain_point"],
        "copy_density": "rich",
        "creativity": "balanced",
        "extra_rules": "",
    },
    {
        "id": "builtin_editorial_magazine",
        "name": "时尚杂志画报",
        "builtin": True,
        "summary": "柔和低对比 + 优雅排版 + 品牌调性",
        "style_prompt": "时尚杂志画报质感，柔和低对比光影与讲究的空间构图，文字纤细克制地融入画面，高级感优先于参数堆砌",
        "background_lighting": "bright_daylight",
        "selling_focus": ["usage_scene", "material_craft"],
        "copy_density": "minimal",
        "creativity": "creative",
        "extra_rules": "",
    },
    {
        "id": "builtin_outdoor_nature",
        "name": "自然户外实景",
        "builtin": True,
        "summary": "真实户外日光 + 强空间纵深 + 耐用质感",
        "style_prompt": "真实户外实景摄影风格，自然日光与真实环境肌理，呈现产品在户外场景中的可靠质感与清晰结构",
        "background_lighting": "real_lifestyle",
        "selling_focus": ["usage_scene", "pain_point"],
        "copy_density": "balanced",
        "creativity": "balanced",
        "extra_rules": "",
    },
]


def _text(value):
    if value is None:
        return ""
    return str(value).strip()


def _valid_ids(group_name):
    return {item["id"] for item in DIMENSION_OPTIONS.get(group_name, [])}


def _directive_for(group_name, item_id):
    for item in DIMENSION_OPTIONS.get(group_name, []):
        if item["id"] == item_id:
            return item["directive"]
    return ""


def _read_custom_presets(path=None):
    target = path or ANALYSIS_PRESETS_PATH
    try:
        with open(target, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)]
    except FileNotFoundError:
        return []
    except Exception:
        return []
    return []


def _write_custom_presets(items, path=None):
    target = path or ANALYSIS_PRESETS_PATH
    directory = os.path.dirname(target)
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix="analysis_presets_", suffix=".json", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, target)
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def normalize_custom_preset(payload, existing_id=None):
    if not isinstance(payload, dict):
        raise ValueError("预设配置必须是对象")

    name = _text(payload.get("name"))
    if not name:
        raise ValueError("预设名称不能为空")
    if len(name) > 40:
        raise ValueError("预设名称不能超过 40 个字符")

    style_prompt = _text(payload.get("style_prompt"))
    extra_rules = _text(payload.get("extra_rules"))
    summary = _text(payload.get("summary"))
    background_lighting = _text(payload.get("background_lighting"))
    if background_lighting and background_lighting not in _valid_ids("background_lighting"):
        background_lighting = ""

    raw_focus = payload.get("selling_focus") or []
    if isinstance(raw_focus, str):
        raw_focus = [raw_focus]
    valid_focus = _valid_ids("selling_focus")
    selling_focus = []
    if isinstance(raw_focus, list):
        for item in raw_focus:
            key = _text(item)
            if key in valid_focus and key not in selling_focus:
                selling_focus.append(key)

    copy_density = _text(payload.get("copy_density"))
    if copy_density and copy_density not in _valid_ids("copy_density"):
        copy_density = ""

    creativity = _text(payload.get("creativity")) or "balanced"
    if creativity not in CREATIVITY_TEMPERATURE:
        creativity = "balanced"

    if not any([style_prompt, extra_rules, background_lighting, selling_focus, copy_density]):
        raise ValueError("请至少填写风格描述、附加规则或选择一个视觉维度")

    now = time.time()
    preset_id = existing_id or "custom_{0}".format(uuid.uuid4().hex[:12])
    if not summary:
        summary = (style_prompt or extra_rules or "自定义视觉方向")[:36]

    return {
        "id": preset_id,
        "name": name,
        "builtin": False,
        "summary": summary,
        "style_prompt": style_prompt,
        "background_lighting": background_lighting,
        "selling_focus": selling_focus,
        "copy_density": copy_density,
        "creativity": creativity,
        "extra_rules": extra_rules,
        "updated_at": now,
    }


def list_analysis_presets(path=None):
    with _PRESETS_LOCK:
        custom = _read_custom_presets(path=path)
    return {
        "builtin": copy.deepcopy(BUILTIN_ANALYSIS_PRESETS),
        "custom": custom,
        "dimensions": copy.deepcopy(DIMENSION_OPTIONS),
    }


def get_analysis_preset(preset_id, path=None):
    target_id = _text(preset_id)
    if not target_id:
        return None
    for item in BUILTIN_ANALYSIS_PRESETS:
        if item["id"] == target_id:
            return copy.deepcopy(item)
    with _PRESETS_LOCK:
        for item in _read_custom_presets(path=path):
            if item.get("id") == target_id:
                return copy.deepcopy(item)
    return None


def create_custom_preset(payload, path=None):
    item = normalize_custom_preset(payload)
    item["created_at"] = item["updated_at"]
    with _PRESETS_LOCK:
        items = _read_custom_presets(path=path)
        items.insert(0, item)
        _write_custom_presets(items, path=path)
    return item


def update_custom_preset(preset_id, payload, path=None):
    target_id = _text(preset_id)
    if any(item["id"] == target_id for item in BUILTIN_ANALYSIS_PRESETS):
        raise ValueError("内置固定预设不可修改，请另存为自定义预设")
    with _PRESETS_LOCK:
        items = _read_custom_presets(path=path)
        for idx, existing in enumerate(items):
            if existing.get("id") == target_id:
                updated = normalize_custom_preset(payload, existing_id=target_id)
                updated["created_at"] = existing.get("created_at", updated["updated_at"])
                items[idx] = updated
                _write_custom_presets(items, path=path)
                return updated
    return None


def delete_custom_preset(preset_id, path=None):
    target_id = _text(preset_id)
    if any(item["id"] == target_id for item in BUILTIN_ANALYSIS_PRESETS):
        raise ValueError("内置固定预设不可删除")
    with _PRESETS_LOCK:
        items = _read_custom_presets(path=path)
        kept = [item for item in items if item.get("id") != target_id]
        if len(kept) == len(items):
            return False
        _write_custom_presets(kept, path=path)
        return True


_PER_IMAGE_TEXT_MAP = {
    # 主图背景 & 文案
    "bg_white": "纯白棚拍背景",
    "bg_solid": "质感纯色背景",
    "bg_table": "微场景台面",
    "bg_dark": "高级暗调背景",
    "copy_none": "不要文字（纯视觉无任何文字）",
    "copy_headline": "极简大标题",
    "copy_badge": "标题+卖点徽章",
    # 场景图装修风格 & 文字
    "deco_nordic": "北欧极简装修/环境风格",
    "deco_cream": "奶油温馨装修/环境风格",
    "deco_wood": "原木日系装修/环境风格",
    "deco_luxury": "现代轻奢装修/环境风格",
    "deco_industrial": "工业科技装修/环境风格",
    "deco_outdoor": "户外自然实景",
    "scene_no_text": "画面绝对不要出现任何文字、标签或水印（纯视觉场景）",
    "scene_light_text": "允许少量氛围文字",
    # 尺寸图
    "size_outline": "外轮廓尺寸标注线",
    "size_multi_view": "多视角三视图尺寸",
    "size_ref_prop": "实物比例参照对比（如手拿或桌面参照）",
    "size_core_only": "仅标注核心长宽高",
    "size_full_detail": "含细节与配件尺寸",
    # 信息图
    "info_material": "材质用料",
    "info_specs": "规格参数",
    "info_steps": "使用步骤",
    "info_accessories": "配件清单",
    "info_light": "轻量信息卡排版",
    "info_matrix": "丰富参数矩阵排版",
    # 对比图
    "cmp_material": "对比材质用料落差",
    "cmp_craft": "对比做工细节落差",
    "cmp_experience": "对比使用体验落差",
    "cmp_durability": "对比耐用度落差",
    "split_lr": "固定采用左右分屏对比",
    "split_tb": "固定采用上下分屏对比",
    "cmp_badge_only": "仅用简洁 ❌ vs ✓ 对比标识",
    "cmp_badge_short": "使用 ❌ vs ✓ 配合短句对比说明",
    # 配件清单图
    "acc_flatlay": "整齐平铺俯拍全家福",
    "acc_grid": "分格编号卡片展示",
    "acc_with_main": "展示主体+全部随附配件",
    "acc_only": "仅展示随附配件",
    "acc_qty_name": "标清配件名称与数量",
    "acc_name_only": "仅标配件名称",
}


def compile_analysis_preferences(preferences, path=None):
    """Compile selected preset + dimension overrides into (directive_text, temperature)."""
    if not isinstance(preferences, dict) or not preferences:
        return "", None

    preset = get_analysis_preset(preferences.get("preset_id"), path=path)
    style_prompt = _text(preferences.get("style_prompt")) or (preset.get("style_prompt", "") if preset else "")
    extra_rules = _text(preferences.get("extra_rules")) or (preset.get("extra_rules", "") if preset else "")
    background_lighting = _text(preferences.get("background_lighting")) or (preset.get("background_lighting", "") if preset else "")
    copy_density = _text(preferences.get("copy_density")) or (preset.get("copy_density", "") if preset else "")

    raw_focus = preferences.get("selling_focus")
    if raw_focus is None and preset:
        raw_focus = preset.get("selling_focus") or []
    if isinstance(raw_focus, str):
        raw_focus = [raw_focus]
    selling_focus = [
        _text(item) for item in (raw_focus or [])
        if _text(item) in _valid_ids("selling_focus")
    ]

    creativity = _text(preferences.get("creativity")) or (preset.get("creativity", "") if preset else "")
    temperature = CREATIVITY_TEMPERATURE.get(creativity)

    lines = []
    if preset and preset.get("name"):
        lines.append("已选视觉预设：{0}".format(preset["name"]))
    if style_prompt:
        lines.append("视觉风格方向：{0}".format(style_prompt))
    bg_directive = _directive_for("background_lighting", background_lighting)
    if bg_directive:
        lines.append("背景与光影要求：{0}".format(bg_directive))
    if selling_focus:
        focus_directives = [_directive_for("selling_focus", key) for key in selling_focus]
        focus_directives = [item for item in focus_directives if item]
        if focus_directives:
            lines.append("卖点呈现侧重：{0}".format("；".join(focus_directives)))
    density_directive = _directive_for("copy_density", copy_density)
    if density_directive:
        lines.append("画面文案密度：{0}".format(density_directive))
    creativity_directive = _directive_for("creativity", creativity)
    if creativity_directive:
        lines.append("创意发散度：{0}".format(creativity_directive))
    if extra_rules:
        lines.append("用户自定义附加规则：{0}".format(extra_rules))

    per_items = preferences.get("per_image_preferences")
    per_lines = []
    if isinstance(per_items, list):
        for item in per_items[:24]:
            if not isinstance(item, dict):
                continue
            slot_label = _text(item.get("slot_label") or item.get("label") or item.get("image_type"))
            if not slot_label:
                continue
            parts = []
            raw_item_focus = item.get("selling_focus")
            if isinstance(raw_item_focus, str):
                raw_item_focus = [raw_item_focus]
            item_focus = [
                _directive_for("selling_focus", _text(k))
                for k in (raw_item_focus or [])
                if _text(k) in _valid_ids("selling_focus")
            ]
            item_focus = [d for d in item_focus if d]
            if item_focus:
                parts.append("侧重：" + "；".join(item_focus))
            d_dir = _directive_for("copy_density", _text(item.get("copy_density")))
            if d_dir:
                parts.append("文案密度：" + d_dir)
            c_dir = _directive_for("creativity", _text(item.get("creativity")))
            if c_dir:
                parts.append("创意度：" + c_dir)
            extra_fields = item.get("custom_options")
            if isinstance(extra_fields, dict):
                for fk, fv in extra_fields.items():
                    vals = fv if isinstance(fv, list) else [fv]
                    mapped = [_PER_IMAGE_TEXT_MAP.get(_text(v)) for v in vals if _PER_IMAGE_TEXT_MAP.get(_text(v))]
                    if mapped:
                        parts.append("、".join(mapped))
            if parts:
                per_lines.append("- 【{0}】：{1}".format(slot_label, " | ".join(parts)))

    if not lines and not per_lines:
        return "", temperature
    out = []
    if lines:
        out.append("【用户选定视觉方向预设】\n" + "\n".join("- " + line for line in lines))
    if per_lines:
        out.append("【逐图/逐模块独立微调要求（必须严格一一对应落实到对应图片或模块中）】\n" + "\n".join(per_lines))
    return "\n\n".join(out), temperature


def merge_extra_info_with_preferences(extra_info, preferences, path=None):
    """Merge compiled preset directives cleanly with existing extra_info."""
    directive, temperature = compile_analysis_preferences(preferences, path=path)
    base = _text(extra_info)
    if directive and base:
        return base + "\n\n" + directive, temperature
    return directive or base, temperature
