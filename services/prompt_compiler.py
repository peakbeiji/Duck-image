# -*- coding: utf-8 -*-
"""Shared deterministic prompt compiler for professional and SPU modes."""

from __future__ import unicode_literals


INFO_TRUTH_SECTION = (
    "【信息真实性】只使用用户提供、商品图可见或设计方案明确给出的信息；"
    "不要编造不存在的功能、参数、材质、认证、效果、适用人群或售后承诺。"
)
RENDER_BAN_SECTION = (
    "【渲染禁令】严禁将字段名、JSON、Markdown 标记、代码块、字体名、hex 色值、提示词说明文字、参数标签、"
    "水印、乱码或不可控伪文字显示在画面中；不要生成畸形产品、错误结构、额外配件、重复主体、变形 Logo、"
    "错误材质、低清晰度、过度锐化或不真实反光。"
)


def text_str(value):
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    return str(value).strip()


def text_list(value):
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        items = value
    else:
        items = [value]
    result = []
    for item in items:
        text = text_str(item)
        if text:
            result.append(text)
    return result


def join_sections(sections):
    return "\n\n".join([section for section in sections if section])


def text_rule(image, text_enabled, lang=""):
    if not text_enabled:
        return (
            "文字开关关闭。本图不新增营销文案、标题、副标题、说明文字、价格、参数、角标、水印、伪文字或乱码；"
            "参考图中属于商品本体的品牌、结构标识和包装细节按原样保留，不扩展新的文字内容。"
        )

    lang_text = text_str(lang) or "中文"
    text_content = image.get("text_content") or {}
    headline = text_str(text_content.get("headline"))
    subtitle = text_str(text_content.get("subtitle"))
    body = text_str(text_content.get("body"))
    parts = []
    if headline:
        parts.append("主标题：{0}".format(headline))
    if subtitle:
        parts.append("副标题：{0}".format(subtitle))
    if body:
        parts.append("说明文字：{0}".format(body))
    if not parts:
        return "画面中如需要可读文字，统一使用目标语言「{0}」，并保持短句、清晰、适合电商画面。".format(lang_text)
    return (
        "画面中所有可读文字统一使用目标语言「{0}」。以下文案是运营侧语义稿，生成画面前先转换为目标语言「{0}」的自然电商短句，"
        "只呈现转换后的可读文字，不添加字段名、JSON、Markdown、字体名或 hex 色值："
    ).format(lang_text) + "；".join(parts)


def complex_rule(plan):
    if not plan.get("is_complex_product"):
        return ""
    return (
        "\n【复杂产品结构保护】该商品属于复杂结构产品。生成时必须优先保持产品结构准确，"
        "不能改变按键、接口、配件、纹理、比例、文字标识、材质和装配关系。"
    )


def background_rule(image_type):
    image_type = text_str(image_type)
    if image_type == "scene":
        focus = "使用真实生活场景、自然构图、前后景层次和能说明使用方式的光影。"
    elif image_type == "main":
        focus = "使用高质感电商布景：品牌色块、材质台面、柔和投影、真实光线衰减和适合排版的留白区域。"
    elif image_type in ("selling_point", "detail", "size", "info"):
        focus = "使用经过设计的产品展示表面、近景纵深、适合信息排版的区域和能呈现材质纹理的棚拍光。"
    else:
        focus = "使用有空间层次、材质纹理、道具和真实阴影的电商设计背景。"
    return (
        "专业视觉方向：参考图仅用于锁定产品主体、结构、材质、颜色、比例和关键细节；最终背景根据整体设计规范和本图场景规划生成。{0} 产品保持视觉主角，画面呈现完整商业设计和统一视觉系统。"
    ).format(focus)


def detail_segment_rule(image_type, index, total):
    if text_str(image_type) != "detail" or int(total or 0) < 2:
        return ""
    if index == 1:
        return "详情页分段：详情页上半段。聚焦开场构图、产品价值、核心卖点和场景引入，作为长详情页前半段。"
    if index == 2:
        return "详情页分段：详情页下半段。聚焦产品细节、规格参数、使用场景和可信信息收束，并保持可拼接的视觉连续性。"
    return "详情页分段：保持与其他详情页分段一致的视觉连续性。"


def role_rule(image_type):
    rules = {
        "main": "本图职责：主图。突出产品完整外观、核心识别和一个最重要卖点，画面包含产品主体、高质感背景以及卖点标注/标签等电商视觉元素，产品主体清楚。",
        "selling_point": "本图职责：卖点图。优先使用用户提供或图片可见的真实卖点，聚焦局部结构、参数、材质或功能效果；画面必须包含该卖点的视觉标注/高亮区域/特征放大展示，信息不足时用更清晰的结构展示，不凭空编造功能参数。",
        "scene": "本图职责：场景图。展示真实使用环境、目标人群和使用收益，让产品自然出现在场景中，画面包含使用状态和生活氛围的完整信息传达。",
        "size": "本图职责：尺寸图。呈现尺寸、比例、安装距离、结构尺度或空间占用信息，画面必须包含尺寸标注线和数值，只使用已提供或可见的尺寸信息。",
        "info": "本图职责：信息图。整理功能参数、材质、配置、适用范围或服务信息，画面必须包含信息卡片/参数展示区域，只使用已提供或可见的信息。",
        "compare": "本图职责：对比图。根据商品竖/横形态智能采用左右或上下分屏对比构图，一侧展示粗糙廉价或易损的普通同类品并带负向对比标识，另一侧严格锁定参考原图商品的精细外观、高级材质与光影并带正向优势标识；禁止编造尺寸数值与真实竞品品牌名。",
        "accessories": "本图职责：配件清单图。整齐平铺俯拍或分格展示商品主体与全部真实随附配件，标清名称与数量，严禁虚构不存在的赠品或配件。",
        "detail": "本图职责：详情图。按详情页逻辑组织模块，分段展示产品、卖点、场景、参数和信任信息，每个模块包含明确的商业视觉元素。",
    }
    return rules.get(text_str(image_type), "")


def default_detail_modules(index):
    if index == 1:
        return [
            "模块1 首屏海报区：顶部建立产品第一印象，使用完整产品主视觉、核心短标题和高完成度场景/材质背景。",
            "模块2 核心卖点区：中部展示1-2个真实卖点，使用产品局部放大、多角度小图、分栏信息区或简洁标注。",
            "模块3 场景价值区：底部展示真实使用氛围或空间效果，承接到下半段，保持同一套色彩和光影。",
        ]
    if index == 2:
        return [
            "模块4 细节解析区：顶部展示材质、工艺、纹理、连接结构或关键部件特写。",
            "模块5 参数尺寸区：中部整理已提供或图片可见的尺寸、规格、安装/兼容信息，使用标注线或信息矩阵。",
            "模块6 场景收束区：底部展示完整使用场景、搭配效果或保守可信的信息总结，形成详情页结尾。",
        ]
    base = (index - 1) * 3 + 1
    return [
        "模块{0}：展示一个已证实的产品价值点。".format(base),
        "模块{0}：展示一个局部细节、参数或场景信息。".format(base + 1),
        "模块{0}：保持与前后分段可拼接的视觉节奏。".format(base + 2),
    ]


def detail_layout_rule(image, index, total):
    if text_str(image.get("image_type")) != "detail":
        return ""
    modules = text_list(image.get("detail_modules"))
    if not modules:
        modules = default_detail_modules(index)
    if len(modules) < 3:
        modules = (modules + default_detail_modules(index))[:3]
    module_lines = "\n".join("- {0}".format(item) for item in modules[:4])
    return (
        "【详情页长图版式】本图是 9:16 详情页分段，不是单张主图或单张海报。画面必须呈现纵向长页面结构，"
        "自上而下拆成至少 3 个清晰模块，每个模块约占画面高度的三分之一，模块之间有明确过渡、分隔或背景层次；"
        "可以在不同模块重复展示同一产品的完整视角、局部特写、场景视角和参数信息，形成详情页阅读节奏。\n"
        "{0}\n"
        "上下分段拼接要求：顶部/底部边缘留出自然过渡区域，色彩、光影、字体层级和装饰元素保持同一套视觉系统；"
        "整体观感应像电商详情页长图的一段，而不是一张居中产品宣传图。"
    ).format(module_lines)


def image_responsibility_rule(image):
    primary_message = text_str(image.get("primary_message"))
    evidence_source = text_str(image.get("evidence_source"))
    must_not_claim = text_list(image.get("must_not_claim"))
    if not primary_message and not evidence_source and not must_not_claim:
        return ""

    lines = []
    if primary_message:
        lines.append("核心信息：{0}".format(primary_message))
    if evidence_source:
        lines.append("信息依据：{0}".format(evidence_source))
    if must_not_claim:
        lines.append("保守边界：本图不扩展声称 {0}".format("；".join(must_not_claim)))
    return "【本图信息职责】\n" + "\n".join(lines)


def compile_image_prompt(
        normalized,
        image,
        index,
        total,
        ratio="3:4",
        size="1024x1360",
        model="",
        text_enabled=True,
        product_name="",
        platform="",
        lang="",
        restore_section="",
        after_restore_sections=None,
        after_design_sections=None,
        after_truth_sections=None):
    """Compile one deterministic image-generation prompt from normalized plan + mode hooks."""
    anchoring = (
        "\n【产品特征锚定】" + text_str(normalized.get("design_feature_anchoring"))
        if normalized.get("design_feature_anchoring")
        else ""
    )
    sections = [
        "图片比例：{0}\n输出尺寸参考：{1}\n目标平台：{2}\n目标语言：{3}\n产品名称：{4}\n模型参考：{5}\n图片序号：{6}".format(
            text_str(ratio) or "3:4",
            text_str(size) or "1024x1360",
            text_str(platform) or "通用电商平台",
            text_str(lang) or "中文",
            text_str(product_name) or "该产品",
            text_str(model),
            index,
        ),
        "【本图设计方案】标题：{0}\n类型：{1}\n用途：{2}\n画面方案：{3}".format(
            text_str(image.get("title")),
            text_str(image.get("image_type")),
            text_str(image.get("description")),
            text_str(image.get("design_content")),
        ),
        "【专业背景与质感】{0}".format(background_rule(image.get("image_type"))),
        "【整体设计规范】{0}".format(text_str(normalized.get("design_specs"))),
        "{0}{1}".format(restore_section, anchoring),
    ]
    if after_restore_sections:
        sections.extend(after_restore_sections)

    sections.extend([
        complex_rule(normalized),
        detail_segment_rule(image.get("image_type"), index, total),
        detail_layout_rule(image, index, total),
    ])
    if after_design_sections:
        sections.extend(after_design_sections)

    sections.extend([
        image_responsibility_rule(image),
        "【图型职责】{0}".format(role_rule(image.get("image_type"))),
        INFO_TRUTH_SECTION,
    ])
    if after_truth_sections:
        sections.extend(after_truth_sections)

    sections.extend([
        "【文字规则】{0}".format(text_rule(image, text_enabled, lang=lang)),
        RENDER_BAN_SECTION,
    ])
    return join_sections(sections)
