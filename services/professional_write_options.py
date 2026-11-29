# -*- coding: utf-8 -*-
"""AI-assisted requirement options for professional mode."""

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


def _normalize_list(value):
    if isinstance(value, (list, tuple)):
        return [_to_text(item) for item in value if _to_text(item)]
    text = _to_text(value)
    return [text] if text else []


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
    scenes = _normalize_list(item.get("scenes") or item.get("user_scenarios"))
    details = _normalize_list(item.get("detail_suggestions") or item.get("detail_scene_suggestions"))
    palette = item.get("palette") if isinstance(item.get("palette"), dict) else {}
    features = _normalize_list(item.get("features") or item.get("function_list"))
    content_parts = [
        "**目标平台：** {0}".format(_to_text(item.get("platform"))),
        "",
        "**风格名称：** {0}".format(style_name),
        "",
        "## 视觉风格",
        _to_text(item.get("visual_style")),
        "",
        "**氛围关键词：** {0}".format(", ".join(_normalize_list(item.get("mood_keywords")))),
        "",
        "## 产品信息",
        "**产品名称：** {0}".format(_to_text(item.get("product_name"))),
        "",
        "**核心卖点：** {0}".format(_to_text(item.get("core_selling_point"))),
        "",
        "## 用户需求场景",
        "\n".join("- [{0}]".format(scene) for scene in scenes),
        "",
        "**适用人群：** {0}".format(_to_text(item.get("target_audience"))),
        "",
        "## 产品参数",
        _to_text(item.get("product_parameters")),
        "",
        "## 关键细节",
        _to_text(item.get("key_details")),
        "",
        "## 功能清单",
        "\n".join("- {0}".format(feature) for feature in features),
        "",
        "## 辅图场景建议",
        "\n".join("- {0}".format(detail) for detail in details),
        "",
        "## 主题配色",
        "- **主色调：** {0}".format(_to_text(palette.get("primary"))),
        "- **辅助色：** {0}".format(_to_text(palette.get("secondary"))),
        "- **点缀色：** {0}".format(_to_text(palette.get("accent"))),
    ]
    content = "\n".join(part for part in content_parts if part is not None).strip()
    return {
        "title": title,
        "style_name": style_name,
        "content": content,
    }


def _system_prompt(platform, lang, product_name, extra_info):
    return _build_system_prompt(platform, lang, product_name, extra_info)


def _user_context_text(platform, lang, product_name, extra_info):
    return "\n".join([
        "- Target platform: {0}".format(_to_text(platform) or "通用电商平台"),
        "- Target visible text language or market: {0}".format(_to_text(lang) or "按目标市场"),
        "- Product name hint: {0}".format(_to_text(product_name) or "未填写"),
        "- User original requirement: {0}".format(_to_text(extra_info) or "未填写"),
    ])


def _build_system_prompt(platform, lang, product_name, extra_info):
    return ("""
You are a senior ecommerce visual strategy director.
Analyze the uploaded product image(s) and user context, then propose exactly 3 distinct requirement-writing schemes for a professional product image workflow.

Return ONLY JSON:
{
  "options": [
    {
      "title": "方案1",
      "platform": "...",
      "style_name": "...",
      "visual_style": "...",
      "mood_keywords": ["...", "...", "..."],
      "product_name": "...",
      "core_selling_point": "...",
      "scenes": ["...", "...", "..."],
      "target_audience": "...",
      "product_parameters": "...",
      "key_details": "...",
      "features": ["...", "..."],
      "detail_suggestions": ["...", "..."],
      "palette": {"primary": "... #HEX", "secondary": "... #HEX", "accent": "... #HEX"}
    }
  ]
}

Rules:
- The returned options are shown to a Chinese operator in the UI. Write operator-facing JSON string values in Simplified Chinese so the operator can review and edit them.
- Target visible text language or market is only a note for the final image-generation step. Keep the option body in Simplified Chinese while describing that final image text should use the target language.
- Do not invent certifications, medical effects, guaranteed performance, exact parameters, or materials unless visible in the image or provided by the user.
- If information is uncertain, describe it as visual direction or composition advice, not factual claims.
- Make the 3 schemes meaningfully different in style and audience.
- Treat the user context below as high-priority input. Every option must reflect it when it is provided.

User context:
""".strip() + "\n" + _user_context_text(platform, lang, product_name, extra_info)).strip()


def _user_request_text(platform, lang, product_name, extra_info):
    return "请基于商品图和以下用户信息生成 3 套可选需求方案。方案内容用于中文运营人员审核，请用简体中文书写；目标语言只作为最终画面文字语言说明。\n{0}".format(
        _user_context_text(platform, lang, product_name, extra_info)
    )


def _user_content_for_doubao_cp(image_urls, platform="", lang="", product_name="", extra_info=""):
    content = [{"type": "image_url", "image_url": {"url": url}} for url in image_urls]
    content.append({"type": "text", "text": _user_request_text(platform, lang, product_name, extra_info)})
    return content


def generate_write_options(analyzer, image_urls, api_key, base_url=None, model=None,
                           platform="", lang="", product_name="", extra_info=""):
    if not image_urls:
        raise ValueError("image_urls is required")
    from services.custom_providers import get_provider, post_text
    custom = get_provider(analyzer, "llm")
    if analyzer not in {"doubao_cp", "superbaiss_llm"} and not custom:
        raise ValueError("Unsupported analyzer: {0}".format(analyzer))
    prompt = _system_prompt(platform, lang, product_name, extra_info)
    session = requests.Session()
    session.trust_env = False

    payload = {
        "model": model or DEFAULT_MODEL,
        "messages": [
            {"role": "system", "content": prompt},
            {"role": "user", "content": _user_content_for_doubao_cp(image_urls, platform, lang, product_name, extra_info)},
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
