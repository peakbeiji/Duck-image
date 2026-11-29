# -*- coding: utf-8 -*-
"""Shared request parsing helpers for image-generation routes."""

from __future__ import unicode_literals

import base64
from binascii import Error as BinasciiError

from services.base import make_data_uri, split_data_uri


DEFAULT_ALLOWED_ANALYZERS = {"doubao_cp", "superbaiss_llm"}


class JsonObjectRequired(ValueError):
    """Raised when a JSON endpoint receives a non-object top-level value."""


def get_json_object(flask_request, silent=False):
    data = flask_request.get_json(silent=silent)
    if data is None and not flask_request.is_json:
        return {}
    if not isinstance(data, dict):
        raise JsonObjectRequired("JSON request body must be an object.")
    return data


def normalize_analyzer(value, default="doubao_cp", allowed=None):
    # JSON clients can send non-string values; treat them as unsupported
    # instead of raising AttributeError and turning validation into a 500.
    analyzer = str(value if value is not None else default).strip().lower()
    allowed_values = set(allowed or DEFAULT_ALLOWED_ANALYZERS)
    if allowed is None:
        from services.custom_providers import get_provider
        if get_provider(analyzer, "llm"):
            return analyzer
    if analyzer not in allowed_values:
        return None
    return analyzer


def is_probably_base64(value):
    raw, _ = split_data_uri(value)
    if not raw:
        return False
    try:
        base64.b64decode(raw, validate=True)
        return True
    except (BinasciiError, ValueError):
        return False


def build_image_urls(data, extra_base64_groups=None):
    image_urls = []

    image_url = data.get("image_url") or ""
    if image_url and not isinstance(image_url, str):
        raise ValueError("image_url must be a string")
    image_url = image_url.strip()
    if image_url:
        image_urls.append(image_url)

    primary = data.get("base64") or ""
    b64_list = data.get("base64_list") or []
    if not isinstance(b64_list, list):
        raise ValueError("base64_list must be an array")

    extra_items = []
    if extra_base64_groups:
        if not isinstance(extra_base64_groups, list):
            raise ValueError("extra_base64_groups must be an array")
        for group in extra_base64_groups:
            if not isinstance(group, dict):
                raise ValueError("extra_base64_groups items must be objects")
            group_images = group.get("base64_list") or []
            if group_images and not isinstance(group_images, list):
                raise ValueError("extra_base64_groups base64_list must be an array")
            extra_items.extend(group_images)

    seen = set()
    for image_data in [primary] + b64_list + extra_items:
        if not image_data:
            continue
        if not isinstance(image_data, str):
            raise ValueError("base64/base64_list items must be strings")
        if image_data in seen:
            continue
        if not is_probably_base64(image_data):
            raise ValueError("base64/base64_list contains invalid base64 image data")
        seen.add(image_data)
        image_urls.append(make_data_uri(image_data))

    return image_urls
