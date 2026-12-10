# -*- coding: utf-8 -*-
"""SPU-mode deterministic prompt builder powered by services.prompt_compiler."""

from __future__ import unicode_literals

from services.prompt_compiler import compile_image_prompt, text_str as _text
from services.spu_design_plan import normalize_design_plan, normalize_spu_skus

_SPU_RESTORE_SECTION = (
    "【品类自适应产品还原】先从当前商品参考图中识别该品类的核心可识别特征，再严格保持产品主体的外轮廓、结构比例、"
    "关键功能部件、可见文字/标识、材质纹理、颜色关系、连接/开合/安装等可见结构关系和 SKU 差异特征；"
    "不得凭空增删当前商品不存在的部件、文字、标识、认证、参数或功能，不得改变产品类别和核心外观。"
)


def _high_conversion_rule():
    return (
        "本图需要达到电商平台可直接上架的高转化商业成片效果，而不是普通产品渲染图。"
        "画面必须同时具备：清晰商品主体、明确卖点传达、稳定版式秩序、符合目标市场审美的背景氛围、适度信息密度和高完成度视觉层级。"
        "可以使用电商常见的标签、图标、参数卡、局部放大、场景道具、柔和光影、品牌色块或空间层次，"
        "但所有元素必须围绕当前商品真实特征展开，不得虚构不存在的部件、功能、参数、认证、材质或使用效果。"
    )


def _type_conversion_rule(image_type):
    image_type = _text(image_type)
    rules = {
        "main": (
            "主图需要有明确首屏吸引力。保持商品完整清晰，构图干净但不能空洞；"
            "允许使用高质感背景、柔和投影、品牌色块、轻量卖点徽章或短句标题来增强商品存在感，"
            "但商品主体必须是绝对视觉中心，新增元素不得遮挡或改变当前商品真实外观。"
        ),
        "selling_point": (
            "卖点图必须体现信息价值，不要只生成商品摆拍。画面应包含清晰的信息卡片、图标、局部指示线、"
            "功能/材质/使用优势标注和可视化层级；所有卖点必须来自用户输入、商品图可见信息或设计方案明确证据，"
            "信息层位置要稳定、整洁，不能压住当前商品关键结构。"
        ),
        "scene": (
            "场景图需要呈现真实使用语境。根据商品品类自动选择合理场景，但同一 SPU 下所有 SKU 的场景布局、"
            "机位、光线和商品位置必须一致；场景应提升质感和购买联想，不得喧宾夺主，不能改变商品数量、颜色、款式或结构。"
        ),
        "size": (
            "尺寸图必须有明确参数展示价值。使用最能说明尺寸和比例的展示角度，加入尺寸标注线、比例辅助元素和参数信息块；"
            "尺寸、规格和数字信息只能来自用户输入、图片可见信息或已确认资料，不得换算、猜测或新增不存在的数值。"
        ),
        "info": (
            "信息图需要把真实参数、材质、适用场景、配置或服务信息组织成清晰的信息层。"
            "使用信息卡、图标组、分栏、对比区或参数矩阵提升可读性，但不得生成未被证实的性能、认证、保修、价格或适配结论。"
        ),
        "compare": (
            "对比图必须根据商品竖/横形态智能采用左右或上下分屏对比构图："
            "一侧展示粗糙老旧/易损变形的普通同类品并带负向对比标识，另一侧严格保持当前商品参考图的精细外观、高级材质与光影并带正向优势标识；"
            "不得编造尺寸数值或真实竞品品牌名。"
        ),
        "accessories": (
            "配件清单图必须整齐平铺俯拍或分格展示当前商品主体与全部真实随附配件，清晰标注名称与数量，"
            "严禁凭空编造未提供的赠品或配件。"
        ),
        "detail": (
            "细节/详情图应突出当前商品真实存在的材质纹理、结构连接、功能区域、工艺细节或使用价值。"
            "允许局部放大、放大镜、指示线、切片式布局和分段式信息模块，但不得虚构商品不存在的零件、功能、材质或效果。"
        ),
    }
    return rules.get(image_type, (
        "本图需要在真实还原当前商品的前提下提升商业设计强度。画面应包含清晰视觉焦点、适度信息层、"
        "有质感的空间或背景处理，并围绕当前商品真实特征组织版式，不得编造商品不存在的信息。"
    ))


def _layout_slot_lock_rule(image, index):
    image_type = _text(image.get("image_type")) or "unknown"
    title = _text(image.get("title")) or "image"
    return (
        "[LAYOUT SLOT LOCK] slot {0}; image type: {1}; title: {2}. "
        "All SKUs for this same image slot must reuse the exact same composition grid, camera angle, product position, product scale, lighting direction, background scene/material, whitespace, text-card positions, callout count/order, icon positions, badge positions, dimension annotation area, and information hierarchy. "
        "Only the current SKU's own product appearance and verified SKU-specific text may change."
    ).format(index, image_type, title)


def _parameter_truth_lock_rule():
    return (
        "【参数真实性锁定】尺寸、规格、重量、材质、认证、性能、适配、保修、价格等数字和事实信息，只能来自用户输入、商品图可见文字或 design_plan 中明确给出的 evidence_source/text_content。"
        "如果用户已经提供某个参数值，同一 SPU 的所有 SKU 和所有同图型版式必须复用这个原始值，不得自动换算、猜测、近似或生成其他数字；未提供的参数不要写具体数值。"
    )


def _apply_sku_to_image(image, sku):
    if not sku:
        return image
    current = dict(image)
    current["sku_id"] = _text(sku.get("sku_id"))
    current["sku_label"] = _text(sku.get("sku_label"))
    current["sku_delta"] = _text(sku.get("sku_delta"))
    current["critical_facts"] = sku.get("critical_facts") or {}
    return current


def _sku_attributes_rule(sku):
    if not sku or not isinstance(sku.get("attributes"), dict) or not sku.get("attributes"):
        return ""
    parts = [
        "{0}: {1}".format(_text(key), _text(value))
        for key, value in sku.get("attributes").items()
        if _text(key) and _text(value)
    ]
    if not parts:
        return ""
    return "SKU 属性：{0}".format("；".join(parts))


def _sku_content_lock_rule(sku):
    if not sku:
        return ""
    label = _text(sku.get("sku_label")) or _text(sku.get("sku_id")) or "default SKU"
    delta = _text(sku.get("sku_delta")) or "no SKU difference specified"
    facts = sku.get("critical_facts") if isinstance(sku.get("critical_facts"), dict) else {}
    quantity = _text(facts.get("package_quantity"))

    lines = [
        "[CURRENT SKU PROMPT SET]",
        "This prompt is written for one SKU only. Use the SPU visual master for shared style, layout, lighting, camera, background, and information hierarchy; use the current SKU delta for the actual product content.",
        "Current SKU: {0}".format(label),
        "Current SKU delta: {0}".format(delta),
        "Do not merge product quantity, package content, included items, accessories, color, style, or structure from other SKUs or public SPU references into this SKU.",
    ]
    if quantity:
        lines.extend([
            "[SKU CONTENT LOCK]",
            "Current SKU locked package quantity: exactly {0} product unit(s).".format(quantity),
            "The generated image must show exactly {0} product unit(s) for the current SKU. Do not add extra units, remove units, duplicate the product, convert a single-pack into a multi-pack, convert a multi-pack into a single-pack, or borrow package quantity from public SPU references.",
        ])
    else:
        lines.extend([
            "[SKU CONTENT LOCK]",
            "If the current SKU delta or SKU-specific reference implies package content, included items, accessories, or quantity, treat that as a hard constraint. Do not infer package quantity from public SPU references when it conflicts with the current SKU.",
        ])
    return "\n".join(lines)


def _spu_request_context_rule(spu_id="", sku_image_policy="", sku_reference_note=""):
    lines = []
    spu_id_text = _text(spu_id)
    policy_text = _text(sku_image_policy)
    note_text = _text(sku_reference_note)
    if spu_id_text:
        lines.append("[SPU ID] {0}".format(spu_id_text))
    if policy_text:
        lines.append("[SKU IMAGE POLICY] {0}".format(policy_text))
    if note_text:
        lines.append("[SKU REFERENCE NOTE] {0}".format(note_text))
    return "\n".join(lines)


def _reference_role_rule():
    return (
        "[REFERENCE ROLE SEPARATION]\n"
        "Public SPU reference images are style and series references: use them for shared material mood, background direction, lighting atmosphere, product-family consistency, and broad commercial information hierarchy.\n"
        "Current SKU reference images are subject-truth references: use them to preserve the current SKU's actual product identity, shape, color, material, structure, package quantity, included items, accessories, visible marks, and SKU-specific details.\n"
        "A SKU reference image is not automatically a layout template. Do not copy its exact poster layout, typography positions, icon bar, prop placement, crop, or text-card arrangement unless the current design_plan or layout slot explicitly requires it.\n"
        "The final layout must come from the SPU visual master, the current image slot lock, and the current image design_content. If any reference roles conflict, current SKU subject truth wins for product content, and the layout slot wins for composition."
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
        type_counts=None,
        sku=None,
        extra_info="",
        spu_id="",
        sku_image_policy="",
        sku_reference_note=""):
    """Return final prompts by deterministic string assembly; no model calls."""
    image_count = len(plan.get("images", [])) if isinstance(plan, dict) and isinstance(plan.get("images"), list) else 0
    normalized = normalize_design_plan(
        plan,
        image_count=image_count or 1,
        type_counts=type_counts,
        text_enabled=text_enabled,
        mode=mode,
    )
    prompts = []

    sku_items = normalize_spu_skus([sku]) if sku else []
    sku_meta = sku_items[0] if sku_items else None
    total = len(normalized["images"])

    for index, original_image in enumerate(normalized["images"], 1):
        image = _apply_sku_to_image(original_image, sku_meta)
        after_restore = [
            "[SPU VISUAL MASTER] {0}".format(_text(normalized.get("spu_visual_master"))),
            "[SKU DELTA RULES] {0}".format(_text(normalized.get("sku_delta_rules"))),
            "[CATEGORY STRATEGY] {0}".format(_text(normalized.get("category_visual_strategy"))),
            "[SPU CONSISTENCY LOCK] All SKUs under this SPU must reuse the same background, composition, camera angle, lighting direction, product scale, material atmosphere, and layout system. Only the current SKU delta may change.",
            "[REFERENCE PRIORITY] Public SPU references support the shared series look. Current SKU references are the product-content authority. If public references conflict with current SKU references, follow the current SKU references for product content.",
            _reference_role_rule(),
            _spu_request_context_rule(spu_id=spu_id, sku_image_policy=sku_image_policy, sku_reference_note=sku_reference_note),
            _sku_content_lock_rule(sku_meta),
            "[USER / AI WRITE OPTION] {0}".format(_text(extra_info)) if _text(extra_info) else "",
            _layout_slot_lock_rule(image, index),
            "【高转化电商设计方向】{0}".format(_high_conversion_rule()),
            "【图型高转化强化】{0}".format(_type_conversion_rule(image.get("image_type"))),
        ]
        sku_attrs = _sku_attributes_rule(sku_meta)
        after_design = [
            "[SKU DELTA INFO] current SKU: {0}; SKU delta: {1}{2}".format(
                _text(image.get("sku_label")) or "default SKU",
                _text(image.get("sku_delta")) or "no SKU difference specified",
                "\n" + sku_attrs if sku_attrs else "",
            ),
        ]
        prompts.append(compile_image_prompt(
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
            restore_section=_SPU_RESTORE_SECTION,
            after_restore_sections=after_restore,
            after_design_sections=after_design,
            after_truth_sections=[_parameter_truth_lock_rule()],
        ))

    return prompts


def build_spu_prompt_groups_from_plan(
        plan,
        skus,
        ratio="3:4",
        size="1024x1360",
        model="",
        text_enabled=True,
        product_name="",
        platform="",
        lang="",
        mode="set",
        type_counts=None,
        extra_info="",
        spu_id="",
        sku_image_policy="",
        sku_reference_note=""):
    """Build a flat prompt list plus SKU grouping metadata for SPU batches."""
    sku_items = normalize_spu_skus(skus)
    prompts = []
    groups = []

    for sku in sku_items:
        start = len(prompts)
        sku_prompts = build_generation_prompts_from_plan(
            plan,
            ratio=ratio,
            size=size,
            model=model,
            text_enabled=text_enabled,
            product_name=product_name,
            platform=platform,
            lang=lang,
            mode=mode,
            type_counts=type_counts,
            sku=sku,
            extra_info=extra_info,
            spu_id=spu_id,
            sku_image_policy=sku_image_policy,
            sku_reference_note=sku_reference_note,
        )
        prompts.extend(sku_prompts)
        groups.append({
            "sku_id": sku.get("sku_id", ""),
            "sku_label": sku.get("sku_label", ""),
            "sku_delta": sku.get("sku_delta", ""),
            "attributes": sku.get("attributes") or {},
            "prompt_start": start,
            "prompt_count": len(sku_prompts),
            "prompt_indexes": list(range(start, start + len(sku_prompts))),
            "prompts": sku_prompts,
        })

    return {
        "prompts": prompts,
        "prompt_groups": groups,
        "spu_context": {
            "spu_id": _text(spu_id),
            "sku_image_policy": _text(sku_image_policy),
            "sku_reference_note": _text(sku_reference_note),
            "sku_count": len(sku_items),
            "image_count_per_sku": len(groups[0]["prompts"]) if groups else 0,
            "total_prompt_count": len(prompts),
            "layout_slots": [
                {
                    "slot": index + 1,
                    "title": _text(image.get("title")),
                    "image_type": _text(image.get("image_type")),
                }
                for index, image in enumerate(plan.get("images") or [])
            ] if isinstance(plan, dict) else [],
        },
        "skus": sku_items,
    }
