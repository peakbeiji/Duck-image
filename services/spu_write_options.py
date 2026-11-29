# -*- coding: utf-8 -*-
"""AI-assisted requirement options for independent SPU mode."""

from __future__ import unicode_literals

import json
import re

import requests
from requests import RequestException

from services.doubao_cp import DEFAULT_BASE_URL, DEFAULT_MODEL, _chat_url, _extract_chat_text


def _to_text(value):
    if value is None:
        return ""
    return str(value).strip()


def _normalize_list(value):
    if isinstance(value, (list, tuple)):
        return [_to_text(item) for item in value if _to_text(item)]
    text = _to_text(value)
    return [text] if text else []


def _normalize_skus(skus):
    if not isinstance(skus, list):
        return []
    normalized = []
    for index, sku in enumerate(skus):
        if isinstance(sku, dict):
            label = _to_text(sku.get("sku_label") or sku.get("label") or sku.get("sku_delta") or sku.get("sku_id"))
            delta = _to_text(sku.get("sku_delta") or label)
            sku_id = _to_text(sku.get("sku_id")) or "sku_{0}".format(index + 1)
        else:
            label = _to_text(sku)
            delta = label
            sku_id = "sku_{0}".format(index + 1)
        if label or delta:
            normalized.append({
                "sku_id": sku_id,
                "sku_label": label or sku_id,
                "sku_delta": delta or label,
            })
    return normalized


def _json_candidates(raw_text):
    text = _to_text(raw_text)
    candidates = [text] if text else []
    for block in re.findall(r"```(?:json)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE):
        block = block.strip()
        if block:
            candidates.insert(0, block)
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        candidates.append(text[start:end + 1])
    start = text.find("[")
    end = text.rfind("]")
    if start != -1 and end > start:
        candidates.append(text[start:end + 1])
    seen = set()
    result = []
    for candidate in candidates:
        if candidate and candidate not in seen:
            seen.add(candidate)
            result.append(candidate)
    return result


def _parse_options(raw_text):
    last_error = None
    for candidate in _json_candidates(raw_text):
        try:
            parsed = json.loads(candidate)
        except Exception as exc:
            last_error = exc
            continue
        if isinstance(parsed, dict):
            options = parsed.get("options") or parsed.get("schemes") or parsed.get("plans")
        else:
            options = parsed
        if isinstance(options, list):
            normalized = [_normalize_option(item, idx) for idx, item in enumerate(options[:3])]
            normalized = [item for item in normalized if item["content"]]
            if normalized:
                return normalized
    raise ValueError("Failed to parse write options: {0}".format(str(last_error)[:160] if last_error else "no options"))


def _section(title, value):
    text = _to_text(value)
    if not text:
        return []
    return ["## {0}".format(title), text, ""]


def _list_section(title, values):
    items = _normalize_list(values)
    if not items:
        return []
    return ["## {0}".format(title)] + ["- {0}".format(item) for item in items] + [""]


def _normalize_option(item, index):
    if not isinstance(item, dict):
        content = _to_text(item)
        return {
            "title": "方案{0}".format(index + 1),
            "style_name": "方案{0}".format(index + 1),
            "content": content,
        }

    title = _to_text(item.get("title") or item.get("style_name") or item.get("name")) or "方案{0}".format(index + 1)
    style_name = _to_text(item.get("style_name") or item.get("name") or title)
    palette = item.get("palette") if isinstance(item.get("palette"), dict) else {}

    content_parts = [
        "**目标平台：** {0}".format(_to_text(item.get("platform"))),
        "",
        "**风格名称：** {0}".format(style_name),
        "",
    ]
    content_parts.extend(_section("SPU视觉母版", item.get("spu_visual_master") or item.get("visual_style")))
    content_parts.extend(_section("SKU差分规则", item.get("sku_delta_rules")))
    content_parts.extend(_section("版式锁定规则", item.get("layout_lock")))
    content_parts.extend(_section("同图型版式绑定", item.get("layout_pairing_rules")))
    content_parts.extend(_section("参数真实性锁定", item.get("parameter_truth_lock")))
    content_parts.extend(_section("多角度图片归属规则", item.get("sku_reference_rules")))
    content_parts.extend(_section("核心卖点", item.get("core_selling_point")))
    content_parts.extend(_list_section("信息层建议", item.get("image_info_layers")))
    content_parts.extend(_list_section("安全文案点", item.get("safe_copy_points") or item.get("features")))
    content_parts.extend(_list_section("场景建议", item.get("scenes") or item.get("user_scenarios")))
    content_parts.extend(_list_section("细节图建议", item.get("detail_suggestions") or item.get("detail_scene_suggestions")))
    content_parts.extend(_section("目标人群", item.get("target_audience")))
    content_parts.extend(_section("产品参数", item.get("product_parameters")))
    content_parts.extend(_section("关键细节", item.get("key_details")))

    palette_lines = [
        "- **主色调：** {0}".format(_to_text(palette.get("primary"))),
        "- **辅助色：** {0}".format(_to_text(palette.get("secondary"))),
        "- **点缀色：** {0}".format(_to_text(palette.get("accent"))),
    ]
    if any(line.rsplit("：", 1)[-1].strip() for line in palette_lines):
        content_parts.extend(["## 主题配色"] + palette_lines + [""])

    mood = ", ".join(_normalize_list(item.get("mood_keywords")))
    if mood:
        content_parts.extend(["**氛围关键词：** {0}".format(mood), ""])

    content = "\n".join(part for part in content_parts if part is not None).strip()
    return {
        "title": title,
        "style_name": style_name,
        "content": content,
    }


def _sku_context_text(skus):
    normalized = _normalize_skus(skus)
    if not normalized:
        return "- SKU list: not provided. Treat uploaded images as SPU-level product references."
    lines = ["- SKU list:"]
    for sku in normalized:
        lines.append("  - {0}: {1}".format(sku["sku_label"], sku["sku_delta"]))
    return "\n".join(lines)


def _user_context_text(platform, lang, product_name, extra_info, spu_id="", skus=None,
                       sku_image_policy="", sku_reference_note=""):
    return "\n".join([
        "- SPU id: {0}".format(_to_text(spu_id) or "not provided"),
        "- Target platform: {0}".format(_to_text(platform) or "general ecommerce platform"),
        "- Target visible text language or market: {0}".format(_to_text(lang) or "follow target market"),
        "- Product name hint: {0}".format(_to_text(product_name) or "not provided"),
        _sku_context_text(skus),
        "- SKU image policy: {0}".format(_to_text(sku_image_policy) or "uploaded images are SPU-level references unless explicitly grouped by SKU"),
        "- SKU reference note: {0}".format(_to_text(sku_reference_note) or "Do not guess exact SKU ownership for ungrouped multi-angle images."),
        "- User original requirement: {0}".format(_to_text(extra_info) or "not provided"),
    ])


def _build_system_prompt(platform, lang, product_name, extra_info, spu_id="", skus=None,
                         sku_image_policy="", sku_reference_note=""):
    return ("""
You are a senior ecommerce visual strategy director for an independent SPU image workflow.
Analyze the uploaded product image(s), SKU list, and user context, then propose exactly 3 distinct requirement-writing schemes.

This is SPU mode, not a single-SKU mode.
The key method is: SPU-level visual master + SKU-level delta generation.
Each scheme must adapt to this product category, material, use case, target platform, and target market.
Do not force a fixed platform-wide template.

Return ONLY JSON:
{
  "options": [
    {
      "title": "方案1",
      "platform": "...",
      "style_name": "...",
      "spu_visual_master": "同一 SPU 下所有 SKU 共享的视觉风格、背景、构图、机位、光影、商品比例、场景氛围，以及当前商品品类自适应的结构还原规则。",
      "sku_delta_rules": "只允许 SKU 本身颜色、款式、规格、材质差异变化；其余视觉要素保持一致。",
      "layout_lock": "主图、卖点图、场景图、尺寸图、细节图分别需要锁定的位置、角度、留白、文字区和商品比例。",
      "layout_pairing_rules": "同一 image slot 下所有 SKU 必须使用相同构图网格、商品位置、商品比例、镜头角度、光线方向、背景/场景、文字区、标注区、图标/徽章/参数区位置，只替换当前 SKU 本身差异。",
      "parameter_truth_lock": "尺寸、规格、重量、材质、认证、性能、适配、保修、价格等数字和事实只使用用户提供、图片可见或已有资料；同一 SPU 已给出的参数值必须跨 SKU 原样复用，不得编造、换算或近似。",
      "sku_reference_rules": "如果多角度图片没有按 SKU 分组，只能作为整体结构和风格参考；不能断定某张图属于某个 SKU。",
      "mood_keywords": ["...", "...", "..."],
      "product_name": "...",
      "core_selling_point": "...",
      "image_info_layers": [
        "主图：商品居中、系列统一背景、保留平台合规留白，突出同系列 SKU 差异。",
        "卖点图：每个 SKU 使用相同信息卡位置和相同卖点顺序，只替换当前 SKU 自身差异。",
        "场景图：商品在同一空间位置、同一透视关系、同一光线方向，只替换 SKU。",
        "尺寸图：尺寸标注位置一致，比例尺一致，参数只写用户提供或可见信息。",
        "细节图：同样的局部角度和裁切逻辑，展示当前商品可见材质纹理、连接关系、边缘造型、功能部件或工艺细节。"
      ],
      "safe_copy_points": ["...", "..."],
      "scenes": ["...", "...", "..."],
      "target_audience": "...",
      "product_parameters": "...",
      "key_details": "...",
      "detail_suggestions": ["...", "..."],
      "palette": {"primary": "... #HEX", "secondary": "... #HEX", "accent": "... #HEX"}
    }
  ]
}

Rules:
- The returned options are shown to a Chinese operator in the UI. Write operator-facing JSON string values in Simplified Chinese.
- Target visible text language or market is only a note for final generated image text; keep option body in Simplified Chinese.
- Treat uploaded images as references for visible product structure and SKU differences. If images are not explicitly grouped by SKU, do not claim that a specific angle belongs to a specific SKU.
- Do not guess exact SKU ownership for ungrouped multi-angle images.
- If the user provides SKU labels such as A/B or color names, use those labels in the scheme.
- Use category-adaptive product restoration rules. Do not hard-code any product-category-specific parts, shapes, markings, functions, or components unless they are visibly present in the uploaded reference images or explicitly provided by the user.
- Protect the current product's visible core identifying features: outer silhouette, structural proportions, key functional parts, visible text/marks, material texture, color relationship, connection/opening/mounting relationships, and SKU-specific differences.
- Make each scheme include enough information density for later prompts: copy hierarchy, layout lock, scene placement, detail image logic, and SKU replacement rules.
- Do not invent certifications, medical effects, guaranteed performance, exact parameters, or materials unless visible in the image or provided by the user.
- Keep numeric facts locked: if the user provides a value such as size, dimension, weight, quantity, compatibility, certification, warranty, or price, every SKU and every matching image slot must reuse that exact value. Do not convert, approximate, upscale, or replace it with another number.
- Bind matching image slots across SKUs: the first image of every SKU shares one layout slot, the second image shares another layout slot, and so on. The option must describe what stays fixed for each slot.
- If information is uncertain, describe it as visual direction or composition advice, not factual claims.
- Make the 3 schemes meaningfully different in style and audience while still keeping strict intra-SPU consistency.
- Treat the user context below as high-priority input. Every option must reflect it when it is provided.

User context:
""".strip() + "\n" + _user_context_text(
        platform, lang, product_name, extra_info, spu_id, skus, sku_image_policy, sku_reference_note
    )).strip()


def _user_request_text(platform, lang, product_name, extra_info, spu_id="", skus=None,
                       sku_image_policy="", sku_reference_note=""):
    return (
        "请基于商品图、SKU 列表和以下用户信息，生成 3 套可选 SPU 模式需求方案。"
        "方案用于中文运营人员审核和编辑；最终图片文案语言只按目标市场说明，不要把正文改成外语。\n"
        "{0}"
    ).format(_user_context_text(platform, lang, product_name, extra_info, spu_id, skus, sku_image_policy, sku_reference_note))


def _user_content_for_doubao_cp(image_urls, platform="", lang="", product_name="", extra_info="",
                                 spu_id="", skus=None, sku_image_policy="", sku_reference_note=""):
    content = [{"type": "image_url", "image_url": {"url": url}} for url in image_urls]
    content.append({
        "type": "text",
        "text": _user_request_text(platform, lang, product_name, extra_info, spu_id, skus, sku_image_policy, sku_reference_note),
    })
    return content


def generate_write_options(analyzer, image_urls, api_key, base_url=None, model=None,
                           platform="", lang="", product_name="", extra_info="",
                           spu_id="", skus=None, sku_image_policy="", sku_reference_note=""):
    if not image_urls:
        raise ValueError("image_urls is required")
    from services.custom_providers import get_provider, post_text
    custom = get_provider(analyzer, "llm")
    if analyzer not in {"doubao_cp", "superbaiss_llm"} and not custom:
        raise ValueError("Unsupported analyzer: {0}".format(analyzer))
    prompt = _build_system_prompt(
        platform, lang, product_name, extra_info, spu_id, skus, sku_image_policy, sku_reference_note
    )
    session = requests.Session()
    session.trust_env = False

    payload = {
        "model": model or DEFAULT_MODEL,
        "messages": [
            {"role": "system", "content": prompt},
            {
                "role": "user",
                "content": _user_content_for_doubao_cp(
                    image_urls, platform, lang, product_name, extra_info, spu_id, skus,
                    sku_image_policy, sku_reference_note
                ),
            },
        ],
        "temperature": 0.45,
    }
    if custom:
        content = payload["messages"][1]["content"]
        texts = [part.get("text", "") for part in content if part.get("type") == "text"]
        text = post_text(api_key, base_url, model, prompt, image_urls, "\n".join(texts), protocol=custom["protocol"])
        return _parse_options(text)
    try:
        resp = session.post(
            _chat_url(base_url or DEFAULT_BASE_URL),
            headers={"Authorization": "Bearer {0}".format(api_key), "Content-Type": "application/json"},
            json=payload,
            timeout=90,
        )
    except RequestException as exc:
        raise RuntimeError("AI write options connection failed: {0}".format(exc)) from exc
    resp.raise_for_status()
    return _parse_options(_extract_chat_text(resp.json()))
