# -*- coding: utf-8 -*-
"""Professional-mode Doubao VL adapter returning normalized design_plan dicts."""

from __future__ import unicode_literals

import requests
from requests import RequestException

from services.doubao_vl import DEFAULT_BASE_URL, DEFAULT_MODEL, _extract_output_text
from services.professional_design_plan import (
    build_design_plan_system_prompt,
    normalize_design_plan,
    parse_design_plan,
)


def _normalize_image_urls(image_url=None, image_urls=None):
    if image_urls:
        return list(image_urls)
    if image_url:
        return [image_url]
    return []


def _build_user_text(image_count, product_name=""):
    text = "请综合分析上传的商品图片，按系统要求生成结构化 design_plan JSON。"
    if image_count > 1:
        text = "以下是同一商品的{0}张图片，请综合分析产品结构、材质、颜色、标识、比例和可见信息，按系统要求生成结构化 design_plan JSON。".format(image_count)
    if product_name:
        text = "产品《{0}》：{1}".format(product_name, text)
    return text


def analyze_design_plan(
        image_url=None,
        api_key=None,
        base_url=None,
        model=None,
        system_prompt=None,
        country=None,
        lang=None,
        country_label=None,
        lang_label=None,
        ratio="3:4",
        mode="set",
        text_enabled=True,
        product_name="",
        image_count=6,
        type_counts=None,
        platform=None,
        platform_styles=None,
        detail_styles=None,
        image_urls=None,
        extra_info="",
        custom_rules="",
        custom_template=""):
    """Call Doubao VL and return a normalized design_plan dict."""
    urls = _normalize_image_urls(image_url=image_url, image_urls=image_urls)
    if not urls:
        raise ValueError("image_url or image_urls is required")

    platform_name = platform or "通用电商平台"
    image_lang = lang_label or lang or "中文"
    sp = system_prompt or build_design_plan_system_prompt(
        ratio=ratio,
        platform=platform_name,
        lang=image_lang,
        mode=mode,
        text_enabled=text_enabled,
        product_name=product_name,
        image_count=image_count,
        type_counts=type_counts,
        platform_styles=platform_styles,
        detail_styles=detail_styles,
        extra_info=extra_info,
        custom_rules=custom_rules,
        country=country_label or country or "",
    )
    if custom_template:
        sp = custom_template + "\n\n" + sp

    user_content = [{"type": "input_image", "image_url": url} for url in urls]
    user_content.append({"type": "input_text", "text": _build_user_text(len(urls), product_name=product_name)})

    payload = {
        "model": model or DEFAULT_MODEL,
        "input": [
            {"role": "system", "content": [{"type": "input_text", "text": sp}]},
            {"role": "user", "content": user_content},
        ],
    }

    session = requests.Session()
    session.trust_env = False
    try:
        resp = session.post(
            base_url or DEFAULT_BASE_URL,
            headers={"Authorization": "Bearer {0}".format(api_key), "Content-Type": "application/json"},
            json=payload,
            timeout=90,
        )
    except RequestException as exc:
        raise RuntimeError("专业设计方案模型连接失败，请检查 API 地址、密钥或本机代理设置：{0}".format(exc)) from exc
    resp.raise_for_status()
    raw_text = _extract_output_text(resp.json())
    parsed = parse_design_plan(raw_text)
    return normalize_design_plan(parsed, image_count=image_count, type_counts=type_counts, text_enabled=text_enabled, mode=mode)
