# -*- coding: utf-8 -*-
"""Professional-mode Doubao Coding Plan adapter for structured design plans."""

from __future__ import unicode_literals

import requests
from requests import RequestException

from services.doubao_cp import DEFAULT_BASE_URL, DEFAULT_MODEL, _chat_url, _extract_chat_text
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
        custom_template="",
        protocol=None,
        temperature=None):
    urls = _normalize_image_urls(image_url=image_url, image_urls=image_urls)
    if not urls:
        raise ValueError("image_url or image_urls is required")

    platform_name = platform or "通用电商平台"
    image_lang = lang_label or lang or "中文"
    prompt = system_prompt or build_design_plan_system_prompt(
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
        prompt = custom_template + "\n\n" + prompt

    if protocol:
        from services.custom_providers import post_text
        text = post_text(
            api_key,
            base_url,
            model,
            prompt,
            urls,
            _build_user_text(len(urls), product_name=product_name),
            protocol=protocol,
            temperature=temperature,
        )
        parsed = parse_design_plan(text)
        return normalize_design_plan(parsed, image_count=image_count, type_counts=type_counts, text_enabled=text_enabled, mode=mode)

    content = [{"type": "image_url", "image_url": {"url": url}} for url in urls]
    content.append({"type": "text", "text": _build_user_text(len(urls), product_name=product_name)})
    payload = {
        "model": model or DEFAULT_MODEL,
        "messages": [
            {"role": "system", "content": prompt},
            {"role": "user", "content": content},
        ],
        "temperature": 0.1 if temperature is None else float(temperature),
    }

    session = requests.Session()
    session.trust_env = False
    try:
        response = session.post(
            _chat_url(base_url or DEFAULT_BASE_URL),
            headers={"Authorization": "Bearer {0}".format(api_key), "Content-Type": "application/json"},
            json=payload,
            timeout=90,
        )
    except RequestException as exc:
        raise RuntimeError("豆包 CP 专业设计方案连接失败，请检查 API 地址、密钥或本机代理设置：{0}".format(exc)) from exc
    response.raise_for_status()
    parsed = parse_design_plan(_extract_chat_text(response.json()))
    return normalize_design_plan(parsed, image_count=image_count, type_counts=type_counts, text_enabled=text_enabled, mode=mode)
