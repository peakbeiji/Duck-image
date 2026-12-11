# -*- coding: utf-8 -*-
"""Doubao Vision (Ark API) — product image analysis for prompt generation."""

from collections import Counter
import json
import re
import requests

DEFAULT_MODEL = "doubao-seed-2-0-lite-260428"
DEFAULT_BASE_URL = "https://ark.cn-beijing.volces.com/api/v3/responses"


def _load_template(filename):
    """Load prompt template from txt file."""
    import os
    import sys
    if getattr(sys, "frozen", False):
        base = sys._MEIPASS
    else:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(base, filename)
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            return f.read().strip()
    except Exception:
        return ""


TEMPLATE = _load_template("生图固定版本.txt")
DETAIL_TEMPLATE = _load_template("生图固定版本-详情图版.txt")
LISTING_TEMPLATE = _load_template("商品简介模板.txt")


def empty_listing():
    return {
        "zh": {"title": "", "description": "", "search_terms": ""},
        "target": {"title": "", "description": "", "search_terms": ""},
    }


def _extract_output_text(data):
    output = data.get("output", [])
    text = ""
    for item in output:
        if item.get("role") == "assistant":
            for c in item.get("content", []):
                if isinstance(c, dict) and c.get("type") == "output_text":
                    text += c.get("text", "")
                elif isinstance(c, str):
                    text += c
    return text.strip()


def _parse_listing_json(text):
    if not text:
        return empty_listing()

    candidates = [text]
    block = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if block:
        candidates.insert(0, block.group(1).strip())
    brace = re.search(r"\{.*\}", text, re.DOTALL)
    if brace:
        candidates.append(brace.group(0))

    parsed = None
    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
            break
        except Exception:
            continue

    listing = empty_listing()
    if not isinstance(parsed, dict):
        return listing

    for lang_key in ("zh", "target"):
        value = parsed.get(lang_key, {})
        if isinstance(value, dict):
            listing[lang_key]["title"] = str(value.get("title", "") or "").strip()
            listing[lang_key]["description"] = str(value.get("description", "") or "").strip()
    return listing


def _allocate_types(n):
    """Allocate image types for n images. Returns ordered list of type names.
       Fallback: all images default to 主图 when type_counts not specified."""
    if n <= 0:
        return []
    return ["主图"] * n


def build_system_prompt(ratio="3:4", platform="通用电商平台", lang="中文",
                        mode="set", text_enabled=True, product_name="",
                        image_count=6, type_counts=None, platform_styles=None,
                        base_template=None, extra_info="", custom_rules="",
                        detail_styles=None, country=""):
    if mode == "detail":
        tpl = base_template or DETAIL_TEMPLATE
    else:
        tpl = base_template or TEMPLATE

    sp = (tpl
          .replace("[比例]", ratio)
          .replace("[目标平台]", platform)
          .replace("[语言]", lang)
          .replace("[国家]", country))

    if product_name:
        sp = sp.replace("((name))", product_name)
    else:
        sp = sp.replace("((name))", "该产品")

    if country:
        try:
            from config import get_country_aesthetic_hint
            hint = get_country_aesthetic_hint(country)
            if hint:
                sp += f"\n\n目标国家审美与环境本地化（{country}）：{hint}"
        except Exception:
            pass

    if mode == "detail":
        if detail_styles:
            sp += "\n\n以下为【" + platform + "】平台的详情页视觉规范，请严格融入对应模块的提示词中："
            detail_order = ["整体规范", "首屏海报", "功能解析", "细节展示", "使用场景", "参数服务"]
            for t in detail_order:
                if t in detail_styles and detail_styles[t]:
                    sp += f"\n- {t}：{detail_styles[t]}"
    else:
        if type_counts:
            parts = []
            total = 0
            for t in ["主图", "卖点图", "场景图", "尺寸图", "信息图", "对比图", "配件清单图"]:
                c = type_counts.get(t, 0)
                if c > 0:
                    parts.append(f"{t}{c}张")
                    total += c
            sp += f"\n\n重要：本次只需生成{total}条提示词，严格按照以下分配：" + " + ".join(parts) + "。"
            sp += "\n禁止多生成、禁止少生成、禁止生成额外提示词。"
        else:
            types = _allocate_types(image_count)
            counts = Counter(types)
            parts = []
            total = 0
            for t in ["主图", "卖点图", "场景图", "尺寸图", "信息图", "对比图", "配件清单图"]:
                c = counts.get(t, 0)
                if c > 0:
                    parts.append(f"{t}{c}张")
                    total += c
            sp += f"\n\n重要：本次只需生成{total}条提示词，严格按照以下分配：" + " + ".join(parts) + "。"
            sp += "\n禁止多生成、禁止少生成、禁止生成额外提示词。"

        if platform_styles:
            sp += "\n\n以下为【" + platform + "】平台的各图类型视觉规范，请将其转化为具体视觉场景描述融入对应类型的提示词中，禁止将规范原文写入提示词："
            for t in ["主图", "卖点图", "场景图", "尺寸图", "信息图", "对比图", "配件清单图"]:
                if t in platform_styles and platform_styles[t]:
                    sp += f"\n- {t}：{platform_styles[t]}"

    if not text_enabled:
        sp += ("\n\n文字输出开关已关闭，所有生成的提示词必须严格遵循以下规则："
               "\n- 画面中绝对禁止出现任何文字、字符、logo、水印、价格标签"
               "\n- 专注于纯视觉场景展示：产品摆放角度、光影氛围、背景环境、材质质感"
               "\n- 图片应为纯净的商品视觉展示图，适合作为无字海报/背景素材使用")

    if product_name:
        sp += f"\n\n产品名称：{product_name}"

    if extra_info:
        sp += f"\n\n以下额外信息适用于所有图类型，请自然融入每条提示词中（尺码/材质/政策等直接写入对应类型描述）：{extra_info}"

    if custom_rules:
        sp += f"\n\n自定义规则（优先级最高，覆盖上述默认规则）：{custom_rules}"

    return sp


def analyze(image_url=None, api_key=None, base_url=None, model=None, system_prompt=None,
            country=None, lang=None, country_label=None, lang_label=None,
            ratio="3:4", mode="set", text_enabled=True, product_name="",
            image_count=6, type_counts=None, platform=None, platform_styles=None,
            detail_styles=None, image_urls=None, extra_info="", custom_rules="",
            custom_template=""):
    platform_name = platform or "通用电商平台"
    image_lang = lang_label or lang or "中文"

    sp = system_prompt or build_system_prompt(
        ratio=ratio, platform=platform_name, lang=image_lang,
        mode=mode, text_enabled=text_enabled, product_name=product_name,
        image_count=image_count, type_counts=type_counts,
        platform_styles=platform_styles, detail_styles=detail_styles,
        extra_info=extra_info, custom_rules=custom_rules,
        base_template=custom_template or None, country=country or "")

    # Normalize to list
    if not image_urls:
        image_urls = [image_url] if image_url else []
    if not image_urls:
        return ["(无图片URL)"]

    if mode == "detail":
        data_rule = ("重要：你必须仔细观察所有图片中可见的尺寸标注、材质标签、规格参数、成分说明、认证标志等所有文字和数字信息，"
                     "将这些具体数据明确写入参数信息区的提示词中，写死具体数值和内容（如「高35cm宽20cm深15cm材质ABS+不锈钢」），"
                     "严禁使用模糊引用。"
                     "主体外观必须严格忠于原参考图，严禁擅自写成纯色或空白，严禁把商品自身的图案/纹理拆解或扩画成外部背景环境。")
        if len(image_urls) == 1:
            user_text = f"分析这个产品图，按规则生成1张详情页长图的提示词。" + data_rule
            if product_name:
                user_text = f"产品「{product_name}」：{user_text}"
        else:
            user_text = f"以下是同一产品的{len(image_urls)}张图片，请综合分析所有图片中的产品特征，按规则生成1张详情页长图的提示词。" + data_rule
            if product_name:
                user_text = f"产品「{product_name}」：{user_text}"
    else:
        if len(image_urls) == 1:
            user_text = ("分析这个产品图，按规则生成电商提示词。"
                         "重要数据提取规则：仅在【尺寸图】提示词中写入图片中观察到的具体尺寸数据（长宽高深cm/重量kg/尺码），"
                         "仅在【信息图】提示词中写入材质/规格/功能参数等非尺寸信息。"
                         "主图、卖点图、场景图不需要写这些具体数据，只需描述视觉场景。"
                         "严禁使用「尺码数据」「材质信息」等模糊引用，必须写死实际观察到的数值。"
                         "主体外观保真规则：严格保持参考图中商品原有的颜色、材质、纹理与图案特征，严禁擅自写成纯色或空白；严格区分商品主体与外部环境，严禁将商品自身的图案或纹理元素拆解扩画成外部背景。")
            if product_name:
                user_text = f"产品「{product_name}」：{user_text}"
        else:
            user_text = (f"以下是同一产品的{len(image_urls)}张图片，包含不同角度/细节/材质/尺寸信息。"
                         "请综合分析所有图片中的产品特征，按规则生成电商提示词。"
                         "重要数据提取规则：仅在【尺寸图】提示词中写入图片中观察到的具体尺寸数据（长宽高深cm/重量kg/尺码），"
                         "仅在【信息图】提示词中写入材质/规格/功能参数等非尺寸信息。"
                         "主图、卖点图、场景图不需要写这些具体数据，只需描述视觉场景。"
                         "严禁使用「尺码数据」「材质信息」「根据图片」等模糊引用，必须写死实际观察到的数值。"
                         "主体外观保真规则：严格保持参考图中商品原有的颜色、材质、纹理与图案特征，严禁擅自写成纯色或空白；严格区分商品主体与外部环境，严禁将商品自身的图案或纹理元素拆解扩画成外部背景。")
            if product_name:
                user_text = f"产品「{product_name}」：{user_text}"

    user_content = []
    for url in image_urls:
        user_content.append({"type": "input_image", "image_url": url})
    user_content.append({"type": "input_text", "text": user_text})

    payload = {
        "model": model or DEFAULT_MODEL,
        "input": [
            {"role": "system", "content": [{"type": "input_text", "text": sp}]},
            {"role": "user", "content": user_content}
        ]
    }

    try:
        resp = requests.post(
            base_url or DEFAULT_BASE_URL,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload, timeout=60
        )
        resp.raise_for_status()
        data = resp.json()

        text = _extract_output_text(data)

        if text:
            lines = [l.strip() for l in text.split("\n") if l.strip()]
            return lines or [text]

        return ["(豆包返回为空)"]
    except Exception as e:
        return [f"(豆包分析失败: {str(e)[:100]})"]


def generate_listing(image_urls=None, api_key=None, base_url=None, model=None,
                     platform=None, lang=None, lang_label=None, product_name="",
                     extra_info=""):
    """Generate editable bilingual listing descriptions. Returns empty listing on failure."""
    if not image_urls:
        return empty_listing()

    platform_name = platform or "通用电商平台"
    target_lang = lang_label or lang or "目标语言"
    tpl = LISTING_TEMPLATE or (
        "你是一个专业的跨境电商商品运营专家。请根据提供的商品图片生成中文和目标语言商品描述。"
        "严格输出JSON：{\"zh\":{\"description\":\"\"},\"target\":{\"description\":\"\"}}。"
        "目标语言：{语言}，适配平台：{平台}。"
    )
    sp = tpl.replace("{语言}", target_lang).replace("{平台}", platform_name)

    user_text = "请根据图片生成电商商品简介，只输出JSON。"
    if product_name:
        user_text = f"产品名称：{product_name}。{user_text}"
    if extra_info:
        user_text += f" 以下补充信息可自然融入描述，但不要编造图片中无法支持的信息：{extra_info}"

    user_content = [{"type": "input_image", "image_url": url} for url in image_urls]
    user_content.append({"type": "input_text", "text": user_text})

    payload = {
        "model": model or DEFAULT_MODEL,
        "input": [
            {"role": "system", "content": [{"type": "input_text", "text": sp}]},
            {"role": "user", "content": user_content}
        ]
    }

    try:
        resp = requests.post(
            base_url or DEFAULT_BASE_URL,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload, timeout=60
        )
        resp.raise_for_status()
        return _parse_listing_json(_extract_output_text(resp.json()))
    except Exception:
        return empty_listing()
