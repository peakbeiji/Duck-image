# -*- coding: utf-8 -*-
"""Doubao Coding Plan image analysis via its OpenAI-compatible endpoint."""

import requests

from services.doubao_vl import (
    DETAIL_TEMPLATE,
    LISTING_TEMPLATE,
    TEMPLATE,
    _extract_output_text,
    _parse_listing_json,
    build_system_prompt,
    empty_listing,
)


DEFAULT_MODEL = "doubao-seed-2.0-code"
DEFAULT_BASE_URL = "https://ark.cn-beijing.volces.com/api/coding/v3"


def _chat_url(base_url=None):
    api_base = (base_url or DEFAULT_BASE_URL).rstrip("/")
    if api_base.endswith("/chat/completions"):
        return api_base
    return "{0}/chat/completions".format(api_base)


def _extract_chat_text(data):
    choices = data.get("choices") or []
    if not choices:
        return _extract_output_text(data)
    message = choices[0].get("message") or {}
    content = message.get("content", "")
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict):
                parts.append(item.get("text", "") or item.get("content", ""))
            elif isinstance(item, str):
                parts.append(item)
        return "".join(parts).strip()
    return ""


def _post_chat(api_key, base_url, model, system_prompt, image_urls, user_text, timeout=90, temperature=0.2):
    content = [{"type": "image_url", "image_url": {"url": url}} for url in image_urls]
    content.append({"type": "text", "text": user_text})
    payload = {
        "model": model or DEFAULT_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": content},
        ],
        "temperature": 0.2 if temperature is None else float(temperature),
    }
    resp = requests.post(
        _chat_url(base_url),
        headers={"Authorization": "Bearer {0}".format(api_key), "Content-Type": "application/json"},
        json=payload,
        timeout=timeout,
    )
    resp.raise_for_status()
    return _extract_chat_text(resp.json())


def _analysis_user_text(image_count, mode, product_name):
    if mode == "detail":
        text = "请综合分析商品图片，按系统规则生成1张详情页长图提示词。"
    elif image_count > 1:
        text = "请综合分析这{0}张同一商品图片，按系统规则生成电商图片提示词。".format(image_count)
    else:
        text = "请分析这个商品图片，按系统规则生成电商图片提示词。"
    if product_name:
        return "产品《{0}》：{1}".format(product_name, text)
    return text


def _append_target_keywords(text, target_keywords, lang_label=None):
    keywords = ", ".join(
        item.strip() for item in str(target_keywords or "").replace("，", ",").split(",") if item.strip()
    )
    if not keywords:
        return text
    return (
        f"{text} 用户提供的搜索关键词：{keywords}。请将其作为搜索意图参考，"
        f"自然融入相关商品图提示词；先按目标市场语言（{lang_label or '目标语言'}）理解，"
        "不要把关键词原样堆成标签，不要据此臆造图片中不存在的商品事实。"
    )


def analyze(image_url=None, api_key=None, base_url=None, model=None, system_prompt=None,
            country=None, lang=None, country_label=None, lang_label=None,
            ratio="3:4", mode="set", text_enabled=True, product_name="",
            image_count=6, type_counts=None, platform=None, platform_styles=None,
            detail_styles=None, image_urls=None, extra_info="", custom_rules="",
            custom_template="", target_keywords="", protocol=None, temperature=None):
    """Generate image prompts with Doubao Coding Plan."""
    if not image_urls:
        image_urls = [image_url] if image_url else []
    if not image_urls:
        return ["(无图片URL)"]

    platform_name = platform or "通用电商平台"
    image_lang = lang_label or lang or "中文"
    template = custom_template or (DETAIL_TEMPLATE if mode == "detail" else TEMPLATE)
    prompt = system_prompt or build_system_prompt(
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
        base_template=template or None,
        country=country_label or country or "",
    )

    try:
        post = _post_chat
        if protocol:
            from functools import partial
            from services.custom_providers import post_text
            post_kwargs = {"protocol": protocol}
            if temperature is not None:
                post_kwargs["temperature"] = temperature
            post = partial(post_text, **post_kwargs)
            text = post(
                api_key,
                base_url,
                model,
                prompt,
                image_urls,
                _append_target_keywords(
                    _analysis_user_text(len(image_urls), mode, product_name),
                    target_keywords,
                    image_lang,
                ),
            )
        else:
            post_kwargs = {}
            if temperature is not None:
                post_kwargs["temperature"] = temperature
            text = post(
                api_key,
                base_url,
                model,
                prompt,
                image_urls,
                _append_target_keywords(
                    _analysis_user_text(len(image_urls), mode, product_name),
                    target_keywords,
                    image_lang,
                ),
                **post_kwargs,
            )
        if text:
            lines = [line.strip() for line in text.split("\n") if line.strip()]
            return lines or [text]
        return ["(豆包 CP 返回为空)"]
    except Exception as exc:
        return ["(豆包 CP 分析失败: {0})".format(str(exc)[:100])]


def generate_listing(image_urls=None, api_key=None, base_url=None, model=None,
                     platform=None, lang=None, lang_label=None, product_name="",
                     extra_info="", target_keywords="", platform_rules=None, protocol=None):
    """Generate editable bilingual listing descriptions with Doubao Coding Plan."""
    if not image_urls:
        return empty_listing()

    target_lang = lang_label or lang or "目标语言"
    platform_name = platform or "通用电商平台"
    template = LISTING_TEMPLATE or (
        "你是专业跨境电商商品运营专家。请根据商品图片生成中文和目标语言商品标题与简介，"
        "严格输出JSON：{\"zh\":{\"title\":\"\",\"description\":\"\"},"
        "\"target\":{\"title\":\"\",\"description\":\"\"}}。"
    )
    prompt = template.replace("{语言}", target_lang).replace("{平台}", platform_name)
    rules = platform_rules if isinstance(platform_rules, dict) else {}
    hard_rules = rules.get("hard_rules") or []
    title_rules = rules.get("title_rules") or []
    description_rules = rules.get("description_rules") or []
    keyword_rules = rules.get("keyword_rules") or []
    rule_lines = []
    if hard_rules:
        rule_lines.append("平台硬性规则（必须遵守）：" + "；".join(str(x) for x in hard_rules))
    if title_rules:
        rule_lines.append("平台标题规则：" + "；".join(str(x) for x in title_rules))
    if description_rules:
        rule_lines.append("平台简介规则：" + "；".join(str(x) for x in description_rules))
    if keyword_rules:
        rule_lines.append("平台关键词规则：" + "；".join(str(x) for x in keyword_rules))
    if rule_lines:
        prompt += "\n\n" + "\n".join(rule_lines)
    user_text = "请根据图片生成电商商品简介，只输出JSON。"
    if product_name:
        user_text = "产品名称：{0}。{1}".format(product_name, user_text)
    if extra_info:
        user_text += " 补充信息：{0}".format(extra_info)
    keywords = ", ".join(
        item.strip() for item in str(target_keywords or "").replace("，", ",").split(",") if item.strip()
    )
    if keywords:
        user_text += (
            " 用户手动输入的搜索关键词：{0}。这些关键词表示必须覆盖的检索意图；"
            "请将其含义自然本地化为{1}，并在目标语言标题和简介中准确覆盖，"
            "不要照抄成生硬关键词堆砌，也不要输出关键词列表。"
        ).format(keywords, target_lang)

    try:
        post = _post_chat
        if protocol:
            from functools import partial
            from services.custom_providers import post_text
            post = partial(post_text, protocol=protocol)
        text = post(api_key, base_url, model, prompt, image_urls, user_text)
        return _parse_listing_json(text)
    except Exception:
        return empty_listing()
