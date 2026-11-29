"""Qwen vision analysis via DashScope OpenAI-compatible API."""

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


DEFAULT_MODEL = "qwen3-omni-flash"
DEFAULT_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"


def _chat_url(base_url=None):
    api_base = (base_url or DEFAULT_BASE_URL).rstrip("/")
    if api_base.endswith("/chat/completions"):
        return api_base
    return f"{api_base}/chat/completions"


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


def _post_chat(api_key, base_url, model, system_prompt, image_urls, user_text, timeout=90):
    content = [{"type": "image_url", "image_url": {"url": url}} for url in image_urls]
    content.append({"type": "text", "text": user_text})
    payload = {
        "model": model or DEFAULT_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": content},
        ],
        "temperature": 0.2,
    }
    resp = requests.post(
        _chat_url(base_url),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json=payload,
        timeout=timeout,
    )
    resp.raise_for_status()
    return _extract_chat_text(resp.json())


def _analysis_user_text(image_count, mode, product_name):
    if mode == "detail":
        text = "请综合分析商品图片，按系统规则生成1张详情页长图提示词。"
    elif image_count > 1:
        text = f"请综合分析这{image_count}张同一商品图片，按系统规则生成电商图片提示词。"
    else:
        text = "请分析这个商品图片，按系统规则生成电商图片提示词。"
    if product_name:
        return f"产品《{product_name}》：{text}"
    return text


def analyze(image_url=None, api_key=None, base_url=None, model=None, system_prompt=None,
            country=None, lang=None, country_label=None, lang_label=None,
            ratio="3:4", mode="set", text_enabled=True, product_name="",
            image_count=6, type_counts=None, platform=None, platform_styles=None,
            detail_styles=None, image_urls=None, extra_info="", custom_rules="",
            custom_template=""):
    """Generate image prompts with Qwen VL, returning the same list shape as Doubao."""
    if not image_urls:
        image_urls = [image_url] if image_url else []
    if not image_urls:
        return ["(无图片URL)"]

    platform_name = platform or "通用电商平台"
    image_lang = lang_label or lang or "中文"
    template = custom_template or (DETAIL_TEMPLATE if mode == "detail" else TEMPLATE)
    sp = system_prompt or build_system_prompt(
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
    user_text = _analysis_user_text(len(image_urls), mode, product_name)

    try:
        text = _post_chat(api_key, base_url, model, sp, image_urls, user_text)
        if text:
            lines = [line.strip() for line in text.split("\n") if line.strip()]
            return lines or [text]
        return ["(千问返回为空)"]
    except Exception as e:
        return [f"(千问分析失败: {str(e)[:100]})"]


def generate_listing(image_urls=None, api_key=None, base_url=None, model=None,
                     platform=None, lang=None, lang_label=None, product_name="",
                     extra_info=""):
    """Generate editable bilingual listing descriptions with Qwen VL."""
    if not image_urls:
        return empty_listing()

    target_lang = lang_label or lang or "目标语言"
    platform_name = platform or "通用电商平台"
    tpl = LISTING_TEMPLATE or (
        "你是专业跨境电商商品运营专家。请根据商品图片生成中文和目标语言商品描述，"
        "严格输出JSON：{\"zh\":{\"description\":\"\"},\"target\":{\"description\":\"\"}}。"
    )
    sp = tpl.replace("{语言}", target_lang).replace("{平台}", platform_name)
    user_text = "请根据图片生成电商商品简介，只输出JSON。"
    if product_name:
        user_text = f"产品名称：{product_name}。{user_text}"
    if extra_info:
        user_text += f" 补充信息：{extra_info}"

    try:
        text = _post_chat(api_key, base_url, model, sp, image_urls, user_text)
        return _parse_listing_json(text)
    except Exception:
        return empty_listing()
