# -*- coding: utf-8 -*-
"""Professional-mode deterministic prompt builder powered by services.prompt_compiler."""

from __future__ import unicode_literals

from services.professional_design_plan import normalize_design_plan
from services.prompt_compiler import compile_image_prompt

_RESTORE_SECTION = (
    "【产品还原硬性要求】严格保持参考图中产品主体的形状、结构、材质、颜色、Logo、文字、接口、比例和关键细节；"
    "不得凭空增删产品组件，不得改变产品类别和核心外观。"
)


def build_generation_prompts_from_plan(
        plan,
        ratio="3:4",
        size="1024x1360",
        model="",
        text_enabled=True,
        product_name="",
        platform="",
        lang="",
        mode="set",
        type_counts=None):
    """Return final prompts by deterministic string assembly; no model calls."""
    image_count = len(plan.get("images", [])) if isinstance(plan, dict) and isinstance(plan.get("images"), list) else 0
    normalized = normalize_design_plan(
        plan,
        image_count=image_count or 1,
        type_counts=type_counts,
        text_enabled=text_enabled,
        mode=mode,
    )
    total = len(normalized["images"])
    return [
        compile_image_prompt(
            normalized=normalized,
            image=image,
            index=index,
            total=total,
            ratio=ratio,
            size=size,
            model=model,
            text_enabled=text_enabled,
            product_name=product_name,
            platform=platform,
            lang=lang,
            restore_section=_RESTORE_SECTION,
        )
        for index, image in enumerate(normalized["images"], 1)
    ]
