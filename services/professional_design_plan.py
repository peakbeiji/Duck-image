# -*- coding: utf-8 -*-
"""Professional-mode design plan profile built on services.design_plan_core."""

from __future__ import unicode_literals

from services.design_plan_core import (
    DesignPlanParseError,
    IMAGE_ROLE_RULES,
    IMAGE_TYPE_LABELS,
    IMAGE_TYPE_ORDER,
    build_design_plan_system_prompt_core,
    normalize_design_plan_core,
    parse_design_plan,
)

_DEFAULT_ANCHORING = (
    "严格保持参考图中产品主体的形状、结构、材质、颜色、Logo、文字、接口、比例和关键细节，不得凭空增删产品组件。"
)
_ANCHORING_SCHEMA_DESC = "产品关键结构、材质、Logo、文字、接口、比例等必须保持一致的描述"
_RESTORE_RULE = (
    "必须明确产品还原要求：保持参考图中产品主体的形状、结构、材质、颜色、Logo、文字、接口、比例和关键细节，不得凭空增删产品组件。"
)
_BACKGROUND_RULE = (
    "背景策略：参考图仅用于判断产品主体、结构、材质、颜色、比例和关键细节；最终背景由 design_specs 和每张图的场景规划生成，体现品牌色块、材质表面、真实光影、空间层次和商业完成度。"
)


def normalize_design_plan(plan, image_count=6, type_counts=None, text_enabled=True, mode="set"):
    """Normalize a parsed design_plan into the minimum stable service contract."""
    return normalize_design_plan_core(
        plan,
        image_count=image_count,
        type_counts=type_counts,
        text_enabled=text_enabled,
        mode=mode,
        default_anchoring=_DEFAULT_ANCHORING,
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
    """Build the professional-mode system prompt that asks the VL model for JSON only."""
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
        restore_rule=_RESTORE_RULE,
        background_rule=_BACKGROUND_RULE,
    )
