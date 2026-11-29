# -*- coding: utf-8 -*-
"""SPU-mode design plan profile and SKU metadata normalization."""

from __future__ import unicode_literals

import re

from services.design_plan_core import (
    DesignPlanParseError,
    IMAGE_ROLE_RULES,
    IMAGE_TYPE_LABELS,
    IMAGE_TYPE_ORDER,
    _to_text,
    build_design_plan_system_prompt_core,
    normalize_design_plan_core,
    parse_design_plan,
)

_CHINESE_NUMBER_MAP = {
    "一": 1,
    "单": 1,
    "二": 2,
    "两": 2,
    "双": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
    "十": 10,
}

_SPU_SPECS_SUFFIX = (
    " 参数真实性要求：尺寸、规格、重量、材质、认证、性能、适配、保修、价格等数字和事实信息只能来自用户输入、商品图可见文字或明确资料；"
    "用户已经给出的参数值必须在同一 SPU 的所有 SKU 中保持一致，不得换算、猜测、近似或生成其他数字。"
)
_DEFAULT_ANCHORING = (
    "Preserve the current product's visible core identifying features, outer silhouette, structural proportions, "
    "key functional parts, visible text/marks, material texture, color relationships, visible assembly relationships, "
    "and SKU-specific differences; do not add or remove components that are not present in the references."
)
_DEFAULT_SPU_VISUAL_MASTER = (
    "Shared visual master for this SPU: fixed subject relationship, composition logic, lighting direction, "
    "camera distance, background material, and layout order. Only SKU-level differences may vary."
)
_DEFAULT_SKU_DELTA_RULES = (
    "Only SKU-specific differences may change, such as color, style, size, local texture, package quantity, "
    "included items, accessory set, or packaging version; do not change background, angle, composition, lighting, "
    "scale, depth of field, or overall style."
)
_DEFAULT_CATEGORY_STRATEGY = (
    "Use a category-appropriate visual strategy instead of a fixed template; "
    "different SPUs may use different looks, but each SPU must stay internally consistent."
)

_ANCHORING_SCHEMA_DESC = (
    "当前商品可见核心识别特征、外轮廓、结构比例、关键功能部件、可见文字/标识、材质纹理、颜色关系、连接/开合/安装等可见结构关系和 SKU 差异特征必须保持一致的描述"
)
_EXTRA_SCHEMA_FIELDS = (
    '\n  "spu_visual_master": "Shared visual master for this SPU",'
    '\n  "sku_delta_rules": "Allowed SKU-level variation rules",'
    '\n  "category_visual_strategy": "Category-adaptive visual strategy",'
)
_EXTRA_GLOBAL_RULES_TOP = (
    "\n- 这是 SPU 模式，不是快速模式，也不是专业模式的单 SKU 套图。目标是为同一个 SPU 下多个 SKU 建立同一套视觉母版，让不同 SKU 之间看起来属于同一个商品系列。"
    "\n- 不要输出全平台固定模板。必须根据商品类型、材质、用途、目标平台、目标市场和参考图，生成适合当前 SPU 的 category_visual_strategy；灯具、首饰、户外用品、收纳用品、家居用品等不同品类应有不同视觉策略。"
    "\n- spu_visual_master 必须锁定同一 SPU 内所有 SKU 共享的画面规则：背景/场景、构图网格、镜头角度、产品比例、光源方向、光影强度、材质氛围、留白关系、道具语言和版式秩序。"
    "\n- sku_delta_rules 必须明确只允许 SKU 本身差异变化：颜色、款式、规格、局部纹理、配件版本或包装版本；禁止因 SKU 不同而改变背景、角度、构图、光影、商品比例、景深、整体风格和商业信息层级。"
    "\n- SKU 数量/套装内容锁定：如果 SKU 列表、SKU 名称、SKU 差异、用户补充信息或 SKU 专属图中出现“单只/单支/1件/两只/双支/2件/套装/pair/pack/set”等包装数量或 included items 信息，必须把它当作 SKU 级硬约束写入 sku_delta_rules；同一 SPU 的视觉母版只能统一背景、构图、光影和版式，不得统一或混淆不同 SKU 的件数、套装内容、配件组合和包装数量。"
)
_RESTORE_RULE = (
    "必须明确品类自适应产品还原要求：先从当前商品参考图中识别该品类的核心可识别特征，再保持产品主体的外轮廓、结构比例、关键功能部件、可见文字/标识、材质纹理、颜色关系、连接/开合/安装等可见结构关系和 SKU 差异特征；不得凭空添加当前商品不存在的部件、文字、标识、认证、参数或功能。"
)
_BACKGROUND_RULE = (
    "背景策略：参考图仅用于判断当前商品的主体外观、核心结构、材质纹理、颜色关系、比例和可见信息；最终背景由 design_specs 和每张图的场景规划生成，体现品牌色块、材质表面、真实光影、空间层次和商业完成度。"
)
_EXTRA_GLOBAL_RULES_BOTTOM = (
    "\n- 参数真实性锁定：尺寸、规格、重量、材质、认证、性能、适配、保修、价格等数字和事实信息，只能来自用户输入、商品图可见文字、包装/标签可见文字或已有资料。用户已经给出的参数值必须原样复用到同一 SPU 的所有 SKU 和同图型版式中，禁止自动换算、猜测、近似、扩大卖点或生成其他数字；如果没有明确证据，不要写具体数值。"
    "\n- 同图型版式绑定：images[] 的第 N 张图就是该 SPU 下所有 SKU 的第 N 个版式槽位。规划每个 images[] 时必须说明该槽位固定的构图网格、商品位置、商品比例、镜头角度、光线方向、背景/场景、文字区、标注区、图标/徽章/参数区位置；后续不同 SKU 只能替换 SKU 本身差异，不能改变该槽位的版式。"
)


def _normalize_sku_attributes(value):
    if not isinstance(value, dict):
        return {}
    result = {}
    for key, item in value.items():
        key_text = _to_text(key)
        item_text = _to_text(item)
        if key_text and item_text:
            result[key_text] = item_text
    return result


def _sku_label_from_attributes(attributes):
    if not attributes:
        return ""
    preferred_keys = ["color", "colour", "size", "style", "model", "规格", "颜色", "尺码", "款式", "型号"]
    parts = [attributes[key] for key in preferred_keys if key in attributes and attributes[key]]
    if not parts:
        parts = ["{0}: {1}".format(key, value) for key, value in attributes.items()]
    return " / ".join(parts)


def _number_from_text(value):
    text = _to_text(value)
    if not text:
        return None
    if text.isdigit():
        return int(text)
    return _CHINESE_NUMBER_MAP.get(text)


def _detect_package_quantity(text):
    text = _to_text(text)
    if not text:
        return None
    lower = text.lower()

    direct_patterns = [
        r"(\d+)\s*(?:只|支|个|件|把|套|pcs?|pieces?|pack|packs?)",
        r"(\d+)\s*[- ]?pack",
        r"set\s+of\s+(\d+)",
    ]
    for pattern in direct_patterns:
        match = re.search(pattern, lower)
        if match:
            try:
                return int(match.group(1))
            except (TypeError, ValueError):
                pass

    cn_match = re.search(r"([一二两三四五六七八九十单双])\s*(?:只|支|个|件|把|套)", text)
    if cn_match:
        return _number_from_text(cn_match.group(1))

    one_markers = ["单只", "单支", "单个", "单件", "单把", "一只", "一支", "one piece", "single", "1pc", "1 pc"]
    two_markers = ["双只", "双支", "两个", "两只", "两支", "一对", "pair", "2pc", "2 pc", "two pack", "2-pack"]
    if any(marker in lower for marker in one_markers):
        return 1
    if any(marker in lower for marker in two_markers):
        return 2
    return None


def _detect_sku_critical_facts(sku_label, sku_delta, attributes):
    texts = [sku_label, sku_delta]
    if isinstance(attributes, dict):
        texts.extend(["{0}: {1}".format(key, value) for key, value in attributes.items()])
    joined = "；".join(_to_text(item) for item in texts if _to_text(item))
    quantity = _detect_package_quantity(joined)
    if not quantity:
        return {}
    return {
        "package_quantity": str(quantity),
        "package_content": "exactly {0} product unit(s) for the current SKU".format(quantity),
    }


def normalize_spu_skus(value):
    """Normalize frontend SKU descriptions into stable SPU-mode metadata."""
    if value is None:
        return []
    if not isinstance(value, (list, tuple)):
        value = [value]

    result = []
    for index, item in enumerate(value, 1):
        if isinstance(item, dict):
            attributes = _normalize_sku_attributes(
                item.get("attributes") or item.get("attrs") or item.get("specs") or {}
            )
            sku_id = _to_text(item.get("sku_id") or item.get("id") or item.get("sku") or item.get("code"))
            sku_label = _to_text(
                item.get("sku_label")
                or item.get("label")
                or item.get("name")
                or item.get("title")
                or _sku_label_from_attributes(attributes)
            )
            sku_delta = _to_text(
                item.get("sku_delta")
                or item.get("delta")
                or item.get("variation")
                or item.get("variant")
                or item.get("difference")
            )
            reference_index = item.get("reference_index")
        else:
            attributes = {}
            sku_id = ""
            sku_label = _to_text(item)
            sku_delta = sku_label
            reference_index = None

        if not sku_label:
            sku_label = "SKU {0}".format(index)
        if not sku_id:
            sku_id = "sku_{0}".format(index)
        if not sku_delta:
            if attributes:
                sku_delta = "；".join("{0}: {1}".format(key, value) for key, value in attributes.items())
            else:
                sku_delta = sku_label

        normalized = {
            "sku_id": sku_id,
            "sku_label": sku_label,
            "sku_delta": sku_delta,
            "attributes": attributes,
            "critical_facts": _detect_sku_critical_facts(sku_label, sku_delta, attributes),
        }
        try:
            if reference_index is not None:
                normalized["reference_index"] = int(reference_index)
        except (TypeError, ValueError):
            pass
        result.append(normalized)
    return result


def _spu_extra_fields(plan):
    spu_visual_master = _to_text(
        plan.get("spu_visual_master") or plan.get("series_visual_master") or plan.get("visual_master")
    ) or _DEFAULT_SPU_VISUAL_MASTER
    sku_delta_rules = _to_text(
        plan.get("sku_delta_rules") or plan.get("sku_delta") or plan.get("variation_rules")
    ) or _DEFAULT_SKU_DELTA_RULES
    category_visual_strategy = _to_text(
        plan.get("category_visual_strategy") or plan.get("spu_category_strategy") or plan.get("category_strategy")
    ) or _DEFAULT_CATEGORY_STRATEGY
    return {
        "spu_visual_master": spu_visual_master,
        "sku_delta_rules": sku_delta_rules,
        "category_visual_strategy": category_visual_strategy,
    }


def normalize_design_plan(plan, image_count=6, type_counts=None, text_enabled=True, mode="set"):
    """Normalize a parsed design_plan into the minimum stable SPU service contract."""
    return normalize_design_plan_core(
        plan,
        image_count=image_count,
        type_counts=type_counts,
        text_enabled=text_enabled,
        mode=mode,
        default_anchoring=_DEFAULT_ANCHORING,
        extra_specs_suffix=_SPU_SPECS_SUFFIX,
        include_sku_fields=True,
        extra_fields_builder=_spu_extra_fields,
    )


def build_design_plan_system_prompt(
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
        country=""):
    """Build the SPU-mode system prompt that asks the VL model for JSON only."""
    return build_design_plan_system_prompt_core(
        ratio=ratio,
        platform=platform,
        lang=lang,
        mode=mode,
        text_enabled=text_enabled,
        product_name=product_name,
        image_count=image_count,
        type_counts=type_counts,
        platform_styles=platform_styles,
        detail_styles=detail_styles,
        extra_info=extra_info,
        custom_rules=custom_rules,
        country=country,
        anchoring_schema_desc=_ANCHORING_SCHEMA_DESC,
        extra_schema_fields=_EXTRA_SCHEMA_FIELDS,
        extra_global_rules_top=_EXTRA_GLOBAL_RULES_TOP,
        restore_rule=_RESTORE_RULE,
        background_rule=_BACKGROUND_RULE,
        extra_global_rules_bottom=_EXTRA_GLOBAL_RULES_BOTTOM,
    )
