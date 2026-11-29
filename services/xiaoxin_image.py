"""Synchronous Xiaoxin image generation and editing adapter."""

import base64
import binascii
from io import BytesIO

import requests

from .base import detect_mime, request_without_env_proxy, split_data_uri


API_BASE = "https://nervgate.com/v1"
MODEL_DEFAULT = "gpt-image-2.5-sunburst"
REQUEST_TIMEOUT = (30, 180)


def _base_url(base_url):
    return (base_url or API_BASE).strip().rstrip("/")


def _result(response):
    try:
        payload = response.json()
    except ValueError:
        return {"success": False, "error": "小新生图返回了非 JSON 响应 (HTTP {0})".format(response.status_code)}

    if not response.ok:
        detail = (payload.get("error") or payload.get("message")) if isinstance(payload, dict) else None
        if isinstance(detail, dict):
            detail = detail.get("message") or detail.get("detail")
        return {"success": False, "error": "小新生图请求失败 (HTTP {0}): {1}".format(response.status_code, str(detail or "上游错误")[:200])}

    rows = payload.get("data") if isinstance(payload, dict) else None
    item = rows[0] if isinstance(rows, list) and rows else None
    if isinstance(item, dict):
        b64 = item.get("b64_json") or item.get("b64")
        if isinstance(b64, str) and b64:
            raw = b64.split(",", 1)[1] if b64.startswith("data:") and "," in b64 else b64
            try:
                base64.b64decode(raw, validate=True)
            except (ValueError, binascii.Error):
                return {"success": False, "error": "小新生图返回的 Base64 图片无效"}
            extension, _ = detect_mime(raw)
            return {"success": True, "b64": raw, "extension": extension}
        url = item.get("url") or item.get("image_url")
        if isinstance(url, str) and url.startswith(("https://", "http://")):
            return {"success": True, "urls": [url]}

    # This provider's task_id is a trace identifier, not a pollable task.
    return {"success": False, "error": "小新生图响应中没有图片数据；不要用 task_id 轮询当前渠道"}


def _request(prompt, api_key, model, size, base_url, images):
    if not api_key:
        return {"success": False, "error": "请先在设置中填写小新生图 API Key"}
    url = _base_url(base_url)
    headers = {
        "Authorization": "Bearer {0}".format(api_key),
        "Accept": "application/json",
        "Prefer": "respond-async",
    }
    fields = {
        "model": model or MODEL_DEFAULT,
        "prompt": prompt,
        "n": 1,
        "size": size,
        "response_format": "b64_json",
    }
    try:
        if images:
            files = []
            for index, image in enumerate(images):
                raw, mime = split_data_uri(image)
                content = base64.b64decode(raw, validate=True)
                extension = "jpg" if mime == "image/jpeg" else "webp" if mime == "image/webp" else "png"
                files.append(("image", ("reference_{0}.{1}".format(index + 1, extension), BytesIO(content), mime)))
            response = request_without_env_proxy(
                "POST", url + "/images/edits", headers=headers, data=fields, files=files, timeout=REQUEST_TIMEOUT,
            )
        else:
            response = request_without_env_proxy(
                "POST", url + "/images/generations", headers=headers, json=fields, timeout=REQUEST_TIMEOUT,
            )
    except requests.exceptions.Timeout:
        return {"success": False, "error": "小新生图请求超时，结果状态未知；请勿立即重复提交"}
    except (ValueError, binascii.Error):
        return {"success": False, "error": "参考图 Base64 数据无效"}
    except requests.exceptions.RequestException as exc:
        return {"success": False, "error": "小新生图请求失败: {0}".format(str(exc)[:200])}
    return _result(response)


def submit(product_image_b64, prompt, api_key, model=None, size="1024x1360", base_url=None,
           image_b64_list=None, **_kwargs):
    images = image_b64_list or ([product_image_b64] if product_image_b64 else [])
    return _request(prompt, api_key, model, size, base_url, images)


def submit_secondary(image_data_uri, prompt, api_key, model=None, size="1024x1360", base_url=None,
                     **_kwargs):
    return _request(prompt, api_key, model, size, base_url, [image_data_uri])
