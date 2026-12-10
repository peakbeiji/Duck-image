# -*- coding: utf-8 -*-
"""Shared core for design plan prompt generation, JSON parsing, and normalization."""

from __future__ import unicode_literals

import json
import re


IMAGE_TYPE_ORDER = ["main", "selling_point", "scene", "size", "info", "compare", "accessories", "detail"]
IMAGE_TYPE_LABELS = {
    "main": "主图",
    "selling_point": "卖点图",
    "scene": "场景图",
    "size": "尺寸图",
    "info": "信息图",
    "compare": "对比图",
    "accessories": "配件清单图",
    "detail": "详情图",
    "主图": "main",
    "卖点图": "selling_point",
    "场景图": "scene",
    "尺寸图": "size",
    "信息图": "info",
    "对比图": "compare",
    "配件清单图": "accessories",
    "详情图": "detail",
}

IMAGE_ROLE_RULES = {
    "main": "主图：突出产品完整外观、核心识别和一个最重要卖点，画面包含产品主体、高质感背景以及卖点标注/标签等电商视觉元素，产品主体清楚。",
    "selling_point": "卖点图：优先使用用户提供或图片可见的真实卖点，聚焦一个局部结构、参数、材质或功能效果；画面必须包含该卖点的视觉标注/高亮区域/特征放大展示，信息不足时用更清晰的结构展示，不凭空编造功能参数。",
    "scene": "场景图：展示真实使用环境、目标人群和使用收益，让产品自然出现在场景中，画面包含使用状态和生活氛围的完整信息传达。",
    "size": "尺寸图：呈现尺寸、比例、安装距离、结构尺度或空间占用信息，画面必须包含尺寸标注线和数值。",
    "info": "信息图：整理功能参数、材质、配置、适用范围或服务信息，画面必须包含信息卡片/参数展示区域，信息层级清楚。",
    "compare": "对比图：根据产品竖/横形态智能采用左右或上下分屏对比构图，一侧展示粗糙廉价/易损变形的普通同类品并带负向对比标识，另一侧严格保持参考原图商品的精细外观、高级材质与光影并带正向优势标识，视觉反差明确；禁止编造尺寸数值与真实竞品品牌名。",
    "accessories": "配件清单图：整齐平铺俯拍或分格展示商品主体与全部真实随附配件，标注名称与数量，严禁凭空编造不存在的赠品或配件。",
    "detail": "详情图：按详情页逻辑组织模块，分段展示产品、卖点、场景、参数、对比优势和信任信息，每个模块包含明确的商业视觉元素。",
}

DEFAULT_DESIGN_SPECS = (
    "统一电商视觉风格，构图清晰，光影真实，背景干净，产品主体突出，整套图片保持一致的色彩、材质表达和版式秩序。"
)
COMMON_DESIGN_SPECS_SUFFIX = (
    " 背景策略：参考图仅用于锁定产品主体、结构、材质、颜色、比例和关键细节；最终背景根据设计规范和单图场景规划生成，使用品牌色块、材质台面、真实阴影、场景氛围和清晰空间层次，让画面呈现完整商业设计质感。"
    " 电商信息密度要求：每张图除了产品主体和背景之外，必须包含商业视觉信息层，包括但不限于卖点标注、特征高亮区域、参数标注线、功能指示元素、品质徽章、色块标签等电商视觉元素，"
    "确保每张图都有明确的信息传达价值，不能生成只有产品+背景的空洞素图。"
)


class DesignPlanParseError(ValueError):
    """Controlled parse error carrying a short raw model-output preview."""

    def __init__(self, message, raw_preview):
        super(DesignPlanParseError, self).__init__("{0}; raw_preview={1}".format(message, raw_preview))
        self.raw_preview = raw_preview


def _to_text(value):
    if value is None:
        return ""
    if isinstance(value, (str,)):
        return value.strip()
    return str(value).strip()


def _raw_preview(raw_text, limit=500):
    return _to_text(raw_text).replace("\x00", "")[:limit]


def _json_candidates(raw_text):
    text = _to_text(raw_text)
    if not text:
        return []

    candidates = [text]
    for block in re.findall(r"```(?:json)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE):
        block = block.strip()
        if block:
            candidates.insert(0, block)

    decoder = json.JSONDecoder()
    starts = [i for i, ch in enumerate(text) if ch in "{["]
    for start in starts:
        try:
            _, end = decoder.raw_decode(text[start:])
            candidates.append(text[start:start + end])
        except Exception:
            continue

    brace_start = text.find("{")
    brace_end = text.rfind("}")
    if brace_start != -1 and brace_end > brace_start:
        candidates.append(text[brace_start:brace_end + 1])

    seen = set()
    unique = []
    for candidate in candidates:
        if candidate not in seen:
            seen.add(candidate)
            unique.append(candidate)
    return unique


def _parse_json_candidate(candidate):
    parsed = json.loads(candidate)
    if isinstance(parsed, list):
        return {"images": parsed}
    return parsed


def parse_design_plan(raw_text):
    """Parse pure JSON or JSON wrapped in Markdown/text into a design_plan dict."""
    preview = _raw_preview(raw_text)
    if not preview:
        raise DesignPlanParseError("design_plan parse failed: empty model output", preview)

    last_error = None
    for candidate in _json_candidates(raw_text):
        try:
            parsed = _parse_json_candidate(candidate)
        except Exception as exc:
            last_error = exc
            continue
        if isinstance(parsed, dict):
            if isinstance(parsed.get("design_plan"), dict):
                return parsed.get("design_plan")
            return parsed
        last_error = TypeError("top-level JSON is not an object")

    detail = str(last_error)[:160] if last_error else "no JSON object found"
    raise DesignPlanParseError("design_plan parse failed: {0}".format(detail), preview)


def _allocated_types(image_count, type_counts=None, mode="set"):
    if mode == "detail":
        return ["detail"] * max(int(image_count or 0), 0)
    if type_counts:
        result = []
        for image_type in IMAGE_TYPE_ORDER:
            count = int(type_counts.get(image_type, type_counts.get(IMAGE_TYPE_LABELS[image_type], 0)) or 0)
            result.extend([image_type] * max(count, 0))
        if result:
            return result[:image_count] if image_count else result
    if image_count <= 0:
        return []
    result = []
    for idx in range(image_count):
        if idx < len(IMAGE_TYPE_ORDER):
            result.append(IMAGE_TYPE_ORDER[idx])
        else:
            result.append("selling_point")
    return result


def _normalize_text_content(value, text_enabled=True):
    if not text_enabled:
        return {"headline": "", "subtitle": "", "body": ""}
    if not isinstance(value, dict):
        value = {}
    return {
        "headline": _to_text(value.get("headline")),
        "subtitle": _to_text(value.get("subtitle")),
        "body": _to_text(value.get("body")),
    }


def _normalize_text_list(value):
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        items = value
    else:
        items = [value]
    result = []
    for item in items:
        text = _to_text(item)
        if text:
            result.append(text)
    return result


def _default_detail_modules(index):
    if index == 0:
        return [
            "模块1：首屏海报区，建立产品第一印象，展示产品完整外观、核心品名和主视觉氛围。",
            "模块2：核心卖点区，围绕用户已提供或图片可见信息展示1-2个真实卖点，可使用局部放大、分栏或对比式信息区。",
            "模块3：场景价值区，展示产品在目标平台用户生活场景中的使用氛围和空间效果，承接到下半段。",
        ]
    if index == 1:
        return [
            "模块4：细节解析区，展示材质、工艺、结构连接、纹理或关键部件特写。",
            "模块5：参数尺寸区，整理已提供或图片可见的尺寸、规格、安装/兼容信息，使用清晰标注和信息矩阵。",
            "模块6：场景收束区，展示完整使用场景或搭配效果，并用保守可信的信息完成详情页结尾。",
        ]
    base = index * 3 + 1
    return [
        "模块{0}：延续详情页信息模块，展示一个已证实的产品价值点。".format(base),
        "模块{0}：延续详情页信息模块，展示一个局部细节、参数或场景信息。".format(base + 1),
        "模块{0}：延续详情页信息模块，保持与前后分段可拼接的视觉节奏。".format(base + 2),
    ]


def _normalize_image(image, index, image_type, text_enabled=True, force_type=False, include_sku_fields=False):
    if not isinstance(image, dict):
        image = {"design_content": _to_text(image)}

    raw_type = _to_text(image.get("image_type")) or image_type
    if force_type and image_type in IMAGE_TYPE_ORDER:
        canonical_type = image_type
    else:
        canonical_type = raw_type if raw_type in IMAGE_TYPE_ORDER else IMAGE_TYPE_LABELS.get(raw_type, raw_type)
    if canonical_type not in IMAGE_TYPE_ORDER:
        canonical_type = image_type if image_type in IMAGE_TYPE_ORDER else "selling_point"

    title = _to_text(image.get("title")) or IMAGE_TYPE_LABELS.get(canonical_type, "图片")
    if force_type and canonical_type == "detail":
        non_detail_titles = set(IMAGE_TYPE_LABELS.get(t) for t in IMAGE_TYPE_ORDER if t != "detail")
        if not title or title in non_detail_titles:
            title = "详情页上半段" if index == 0 else "详情页下半段" if index == 1 else "详情页第{0}段".format(index + 1)
    description = _to_text(image.get("description"))
    design_content = _to_text(image.get("design_content") or image.get("content") or description)
    if not design_content:
        design_content = "围绕产品主体生成{0}，保持产品真实结构、材质、颜色、比例和关键细节一致。".format(title)

    if not text_enabled:
        design_content += " 画面中禁止出现任何文字、字符、数字、Logo、水印、标签、品牌标识或可读符号。"

    primary_message = _to_text(
        image.get("primary_message") or image.get("main_message") or image.get("message")
    )
    evidence_source = _to_text(
        image.get("evidence_source") or image.get("source") or image.get("information_source")
    )
    must_not_claim = _normalize_text_list(
        image.get("must_not_claim") or image.get("avoid_claims") or image.get("unsupported_claims")
    )
    detail_modules = _normalize_text_list(
        image.get("detail_modules") or image.get("modules") or image.get("module_plan")
    )
    if canonical_type == "detail" and not detail_modules:
        detail_modules = _default_detail_modules(index)

    normalized = {
        "title": title,
        "image_type": canonical_type,
        "description": description,
        "design_content": design_content,
    }
    if include_sku_fields:
        normalized["sku_id"] = _to_text(image.get("sku_id"))
        normalized["sku_label"] = _to_text(image.get("sku_label"))
        normalized["sku_delta"] = _to_text(image.get("sku_delta"))
    normalized.update({
        "primary_message": primary_message,
        "evidence_source": evidence_source,
        "must_not_claim": must_not_claim,
        "detail_modules": detail_modules,
        "text_content": _normalize_text_content(image.get("text_content"), text_enabled=text_enabled),
    })
    return normalized


def normalize_design_plan_core(
        plan,
        image_count=6,
        type_counts=None,
        text_enabled=True,
        mode="set",
        default_anchoring="",
        extra_specs_suffix="",
        include_sku_fields=False,
        extra_fields_builder=None):
    """Normalize a parsed design_plan using a mode profile."""
    if not isinstance(plan, dict):
        raise ValueError("design_plan must be a dict")
    if isinstance(plan.get("design_plan"), dict):
        plan = plan.get("design_plan")

    images = plan.get("images")
    if not isinstance(images, list):
        images = []

    expected_count = int(image_count or len(images) or 0)
    if expected_count <= 0:
        expected_count = len(images) or 1

    types = _allocated_types(expected_count, type_counts=type_counts, mode=mode)
    force_allocated_type = bool(type_counts) or mode == "detail"
    normalized_images = []
    for idx in range(expected_count):
        image = images[idx] if idx < len(images) else {}
        image_type = types[idx] if idx < len(types) else "selling_point"
        normalized_images.append(_normalize_image(
            image,
            idx,
            image_type,
            text_enabled=text_enabled,
            force_type=force_allocated_type,
            include_sku_fields=include_sku_fields,
        ))

    specs = _to_text(plan.get("design_specs")) or DEFAULT_DESIGN_SPECS
    specs = specs + COMMON_DESIGN_SPECS_SUFFIX + extra_specs_suffix

    anchoring = _to_text(plan.get("design_feature_anchoring")) or default_anchoring

    result = {
        "design_specs": specs,
        "is_complex_product": bool(plan.get("is_complex_product", False)),
        "design_feature_anchoring": anchoring,
    }
    if extra_fields_builder is not None:
        result.update(extra_fields_builder(plan))
    result["images"] = normalized_images
    return result


def build_design_plan_system_prompt_core(
        ratio="3:4",
        platform="通用电商平台",
        lang="中文",
        mode="set",
        text_enabled=True,
        product_name="",
        image_count=6,
        type_counts=None,
        platform_styles=None,
        detail_styles=None,
        extra_info="",
        custom_rules="",
        country="",
        anchoring_schema_desc="",
        extra_schema_fields="",
        extra_global_rules_top="",
        restore_rule="",
        background_rule="",
        extra_global_rules_bottom=""):
    """Build the design_plan system prompt with mode-specific profile injections."""
    allocated = _allocated_types(int(image_count or 0), type_counts=type_counts, mode=mode)
    type_lines = ["- {0}".format(IMAGE_TYPE_LABELS.get(t, t)) for t in allocated] or ["- 主图"]

    role_lines = []
    used_role_types = set()
    for image_type in allocated:
        if image_type in used_role_types:
            continue
        used_role_types.add(image_type)
        if image_type in IMAGE_ROLE_RULES:
            role_lines.append("- " + IMAGE_ROLE_RULES[image_type])
    if not role_lines:
        role_lines.append("- " + IMAGE_ROLE_RULES["main"])

    style_lines = []
    if platform_styles:
        for key, value in platform_styles.items():
            if value:
                style_lines.append("- {0}: {1}".format(key, value))
    if detail_styles and mode == "detail":
        for key, value in detail_styles.items():
            if value:
                style_lines.append("- {0}: {1}".format(key, value))

    detail_mode_rule = ""
    schema_title = "主图"
    schema_image_type = "main/selling_point/scene/size/info/detail"
    if mode == "detail":
        schema_title = "详情页上半段"
        schema_image_type = "detail"
        detail_mode_rule = (
            "- 详情图模式强制要求：所有 images[].image_type 必须填写 detail，title 按长详情页分段命名，仅使用详情页分段标题。\n"
            "- 当 images 数量为 2 时，第 1 张 title 填写「详情页上半段」，第 2 张 title 填写「详情页下半段」。两段视觉需要连续，便于拼接成长详情页。\n"
            "- 详情页不是两张主图：每张 9:16 分段都必须规划为纵向详情页版式，自上而下至少 3 个清晰模块，每个模块有独立构图、信息职责和视觉节奏。\n"
            "- 详情页上半段建议模块：首屏海报区、核心卖点区、场景价值区。详情页下半段建议模块：细节解析区、参数尺寸区、场景收束区。\n"
            "- 每张 images[] 必须填写 detail_modules，数组内写 3 个模块规划；模块说明必须简体中文，且只使用用户提供、图片可见或保守可视化的信息。"
        )

    target_lang = _to_text(lang) or "中文"
    text_rule = (
        "允许规划画面文字。design_plan 是给中文运营人员审核的规划报告，除 text_content 外的所有说明字段必须用简体中文书写。text_content 只能填写最终需要出现在画面里的短文案，并统一使用目标语言「{0}」。不要填写字段名、Markdown、JSON、字体名或 hex 色值。".format(target_lang)
        if text_enabled else
        "文字开关已关闭：所有 images[].text_content 必须为空字符串；每个 design_content 必须明确禁止画面出现任何文字、字符、数字、Logo、水印、标签、品牌标识或可读符号。"
    )

    return """你是专业电商视觉策划与 AI 生图提示词架构师。
你的任务不是直接输出最终生图 prompt，而是根据商品图和用户要求生成结构化 design_plan JSON。

必须严格输出 JSON，不要 Markdown，不要解释，不要代码块。
JSON 顶层字段必须为：
{{
  "design_specs": "整体设计规范，包含视觉风格、色彩、排版、光影、产品还原规则、渲染禁令",
  "is_complex_product": true,
  "design_feature_anchoring": "{anchoring_schema_desc}",{extra_schema_fields}
  "images": [
    {{
      "title": "{schema_title}",
      "image_type": "{schema_image_type}",
      "description": "这张图的用途",
      "primary_message": "本图只负责传达的核心信息，用一句话说明",
      "evidence_source": "该核心信息来自用户输入、商品图可见信息、包装/标签可见文字、已有资料或保守视觉呈现",
      "must_not_claim": ["本图不能声称的参数、材质、认证、效果、适用人群或售后承诺"],
      "design_content": "具体画面方案，写清机位角度/景别、主光源与光影氛围、背景/台面材质、道具层次、核心卖点视觉呈现方式、文案位置与禁令",
      "detail_modules": ["详情页模式填写：模块1/4...", "详情页模式填写：模块2/5...", "详情页模式填写：模块3/6..."],
      "text_content": {{
        "headline": "",
        "subtitle": "",
        "body": ""
      }}
    }}
  ]
}}

全局要求：
- design_plan 是给中国运营人员审核和编辑的规划报告。除 text_content 字段外，design_specs、design_feature_anchoring、title、description、primary_message、evidence_source、must_not_claim、design_content 等所有规划说明必须使用简体中文。{extra_global_rules_top}
- 目标语言只用于最终画面可见文字：当文字开关开启时，images[].text_content 使用目标语言「{lang}」填写短文案；不要把整份规划报告翻译成目标语言。
- 先总结全局视觉规范，再规划每张图的独立设计内容。
- 所有图必须共享同一套品牌视觉规范，形成稳定套图。
- {restore_rule}
- {background_rule}
- 电商信息密度要求：每张图的画面方案（design_content）必须具体可执行，写清机位景别、主光源方向、背景材质、空间层次，以及除产品主体和背景之外的商业视觉信息层（如卖点标注/标签、特征高亮区域、参数标注线、功能指示元素、品质徽章、对比标识等），避免泛泛空话和只有产品+背景的空洞图片。
- 禁止把字段名、JSON、Markdown 标记、字体名、hex 色值、提示词说明文字渲染到画面中。
- 不要返回最终生图 prompt，只返回 design_plan JSON。
- images 数量必须为 {image_count}。
- 图片比例：{ratio}
- 目标平台：{platform}
- 目标语言：{lang}
- 国家/地区：{country}
- 产品名称：{product_name}
- 图片类型分配：
{type_lines}
- 图类型职责：
{role_lines}
- 单图职责字段：每张 images[] 建议填写 primary_message、evidence_source、must_not_claim。primary_message 只写本图要传达的一个核心信息；evidence_source 说明该信息来自用户输入、商品图可见信息、包装/标签可见文字、已有资料或保守视觉呈现；must_not_claim 列出本图应避开的未证实参数、材质、认证、效果、适用人群或售后承诺。
- 信息分工：每张图优先使用用户提供或图片中可见的真实信息。信息不足时通过构图角度、局部展示、场景氛围和文案层级做区分，保持表达保守，不虚构功能、参数、材质、认证、效果或适用人群。{extra_global_rules_bottom}
- 尺寸信息约束：尺寸、长宽高、重量、比例数值、安装距离等具体尺寸数据只允许出现在尺寸图（image_type 为 size）中。其他类型图片（主图、卖点图、场景图、信息图、详情图）的画面方案 design_content 中禁止出现具体尺寸数值、标注线、尺寸标注，不要在 design_content 中写入任何尺寸数据。
- 文字规则：{text_rule}
- 额外信息：{extra_info}
- 自定义规则：{custom_rules}
{detail_mode_rule}
{style_block}
""".format(
        image_count=int(image_count or 1),
        ratio=_to_text(ratio) or "3:4",
        platform=_to_text(platform) or "通用电商平台",
        lang=target_lang,
        country=_to_text(country),
        product_name=_to_text(product_name) or "该产品",
        anchoring_schema_desc=anchoring_schema_desc,
        extra_schema_fields=extra_schema_fields,
        extra_global_rules_top=extra_global_rules_top,
        restore_rule=restore_rule,
        background_rule=background_rule,
        extra_global_rules_bottom=extra_global_rules_bottom,
        schema_title=schema_title,
        schema_image_type=schema_image_type,
        type_lines="\n".join(type_lines),
        role_lines="\n".join(role_lines),
        text_rule=text_rule,
        extra_info=_to_text(extra_info),
        custom_rules=_to_text(custom_rules),
        detail_mode_rule=detail_mode_rule,
        style_block=("平台/详情视觉规范：\n" + "\n".join(style_lines)) if style_lines else "",
    )
