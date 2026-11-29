# -*- coding: utf-8 -*-
"""Deterministic copy-quality checks for professional mode.

The checker is intentionally read-only. It reports risks in design_plan copy
and final prompts without feeding any language constraints back into prompt
assembly.
"""

from __future__ import unicode_literals

import re


CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
HEX_COLOR_RE = re.compile(r"(?<![A-Za-z0-9])#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})(?![A-Za-z0-9])")
JSON_KEY_RE = re.compile(r'["\'](?:headline|subtitle|body|text_content|design_plan|must_not_claim|font|hex)["\']\s*:', re.I)
FIELD_NAME_RE = re.compile(
    r"\b(?:text_content|design_plan|image_type|design_content|primary_message|"
    r"evidence_source|must_not_claim|unsupported_claims|headline|subtitle|body|"
    r"markdown|json|font|hex)\b",
    re.I,
)
MARKDOWN_RE = re.compile(r"```|^\s{0,3}#{1,6}\s+|^\s{0,3}[-*+]\s+", re.M)
FONT_RE = re.compile(r"\b(?:Arial|Helvetica|Times New Roman|Roboto|Noto Sans|Montserrat|font-family|font)\b", re.I)

NON_CJK_LANG_MARKERS = {
    "ru", "rus", "russian", "русский", "俄语", "俄文",
    "en", "eng", "english", "英语", "英文",
    "de", "german", "德语", "fr", "french", "法语",
    "es", "spanish", "西班牙语", "pt", "portuguese", "葡萄牙语",
    "it", "italian", "意大利语", "ar", "arabic", "阿拉伯语",
    "th", "thai", "泰语", "vi", "vietnamese", "越南语",
}
ALLOW_CJK_LANG_MARKERS = {
    "zh", "zho", "chinese", "中文", "简体中文", "繁体中文", "汉语",
    "ja", "japanese", "日语", "日文", "ko", "korean", "韩语", "韩文",
}


def _text(value):
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    return str(value).strip()


def _as_list(value):
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return list(value)
    return [value]


def _contains_marker(text, markers):
    lowered = text.lower()
    for marker in markers:
        if marker.lower() in lowered:
            return True
    return False


def _expects_no_cjk(lang, lang_label):
    target = "{0} {1}".format(_text(lang), _text(lang_label)).strip()
    if not target:
        return False
    if _contains_marker(target, ALLOW_CJK_LANG_MARKERS):
        return False
    return _contains_marker(target, NON_CJK_LANG_MARKERS)


def _iter_images(plan):
    if not isinstance(plan, dict):
        return []
    images = plan.get("images")
    if isinstance(images, list):
        return images
    for alt_key in ("image_plans", "items"):
        images = plan.get(alt_key)
        if isinstance(images, list):
            return images
    return []


def _text_content_fields(image):
    text_content = image.get("text_content") if isinstance(image, dict) else None
    if not isinstance(text_content, dict):
        return []
    result = []
    for key in ("headline", "subtitle", "body"):
        value = _text(text_content.get(key))
        if value:
            result.append((key, value))
    return result


def _positive_copy_fields(image):
    result = []
    for key, value in _text_content_fields(image):
        result.append(("text_content.{0}".format(key), value))
    for key in ("title", "description", "design_content", "primary_message"):
        value = _text(image.get(key)) if isinstance(image, dict) else ""
        if value:
            result.append((key, value))
    return result


def _snippet(value, limit=90):
    value = _text(value).replace("\n", " ")
    return value[:limit] + ("..." if len(value) > limit else "")


def _issue(issues, code, severity, message, location, value=""):
    issues.append({
        "code": code,
        "severity": severity,
        "message": message,
        "location": location,
        "value": _snippet(value),
    })


def _check_text_pollution(issues, image_index, field, value):
    location = "images[{0}].text_content.{1}".format(image_index, field)
    if JSON_KEY_RE.search(value) or FIELD_NAME_RE.search(value):
        _issue(
            issues,
            "text_content_field_pollution",
            "warning",
            "Visible copy appears to contain schema or prompt field names.",
            location,
            value,
        )
    if MARKDOWN_RE.search(value):
        _issue(
            issues,
            "text_content_markdown_pollution",
            "warning",
            "Visible copy appears to contain Markdown or code-fence syntax.",
            location,
            value,
        )
    if HEX_COLOR_RE.search(value) or FONT_RE.search(value):
        _issue(
            issues,
            "text_content_style_token_pollution",
            "warning",
            "Visible copy appears to contain hex color or font/style tokens.",
            location,
            value,
        )


def _check_must_not_claim(issues, image, image_index):
    blocked = [_text(item) for item in _as_list(image.get("must_not_claim") if isinstance(image, dict) else [])]
    blocked = [item for item in blocked if item]
    if not blocked:
        return
    positive_fields = _positive_copy_fields(image)
    for claim in blocked:
        claim_l = claim.lower()
        for field, value in positive_fields:
            if claim_l and claim_l in value.lower():
                _issue(
                    issues,
                    "must_not_claim_in_positive_copy",
                    "warning",
                    "A must_not_claim item also appears in positive visible/design copy.",
                    "images[{0}].{1}".format(image_index, field),
                    claim,
                )


def _check_prompt_pollution(issues, prompts):
    for index, prompt in enumerate(_as_list(prompts)):
        text = _text(prompt)
        if not text:
            continue
        if JSON_KEY_RE.search(text) or re.search(
                r"\b(?:text_content|design_plan|must_not_claim|primary_message|evidence_source)\b",
                text,
                re.I):
            _issue(
                issues,
                "prompt_field_name_pollution",
                "warning",
                "Final prompt contains raw schema field names that may leak into generated text.",
                "prompts[{0}]".format(index),
                text,
            )
        if "```" in text or re.search(r"^\s*[{[]\s*['\"]?\w+['\"]?\s*:", text, re.M):
            _issue(
                issues,
                "prompt_json_markdown_pollution",
                "warning",
                "Final prompt contains JSON/Markdown-looking structure.",
                "prompts[{0}]".format(index),
                text,
            )


def check_professional_copy(design_plan=None, prompts=None, lang="", lang_label="", text_enabled=True):
    """Return a stable report dict for UI display and endpoint responses."""
    issues = []
    images = _iter_images(design_plan)
    visible_text_enabled = bool(text_enabled)

    if visible_text_enabled:
        no_cjk = _expects_no_cjk(lang, lang_label)
        for image_index, image in enumerate(images):
            if not isinstance(image, dict):
                continue
            for field, value in _text_content_fields(image):
                _check_text_pollution(issues, image_index, field, value)
                if no_cjk and CJK_RE.search(value):
                    _issue(
                        issues,
                        "target_language_cjk_mixed",
                        "warning",
                        "Target language appears non-CJK, but visible copy contains CJK characters.",
                        "images[{0}].text_content.{1}".format(image_index, field),
                        value,
                    )
            _check_must_not_claim(issues, image, image_index)

    _check_prompt_pollution(issues, prompts or [])

    warning_count = len([item for item in issues if item.get("severity") == "warning"])
    error_count = len([item for item in issues if item.get("severity") == "error"])
    return {
        "ok": not issues,
        "warning_count": warning_count,
        "error_count": error_count,
        "issue_count": len(issues),
        "issues": issues,
        "summary": "passed" if not issues else "{0} warning(s), {1} error(s)".format(warning_count, error_count),
    }
