# -*- coding: utf-8 -*-
"""Superbaiss OpenAI-compatible image generation adapter."""

import base64
import logging
import time

import requests

from .base import extract_task_id, make_data_uri, permanent_poll_http_failure


logger = logging.getLogger(__name__)

API_BASE = "https://superbaiss.pages.dev/v1"
MODEL_DEFAULT = "gpt-image-2"


def _api_base(base_url=None):
    value = (base_url or API_BASE).strip().rstrip("/")
    if not value:
        raise ValueError("Superbaiss image Base URL is required")
    return value


def _generation_url(base_url=None):
    value = _api_base(base_url)
    if value.endswith("/images/generations"):
        return value
    return value + "/images/generations"


def _decode_result_item(item):
    if isinstance(item, str):
        if item.startswith(("http://", "https://")):
            return {"success": True, "urls": [item]}
        return None
    if not isinstance(item, dict):
        return None

    url = item.get("url") or item.get("image_url") or item.get("imageUrl")
    if isinstance(url, str) and url.startswith(("http://", "https://")):
        return {"success": True, "urls": [url]}

    b64 = item.get("b64_json") or item.get("b64") or item.get("base64")
    if isinstance(b64, str) and b64:
        return {"success": True, "b64": b64}
    return None


def _extract_result(data):
    if not isinstance(data, dict):
        return None

    values = data.get("data", data)
    if isinstance(values, list):
        for item in values:
            result = _decode_result_item(item)
            if result:
                return result
    else:
        result = _decode_result_item(values)
        if result:
            return result

    task_id = extract_task_id(data)
    if task_id:
        return {"success": True, "task_id": task_id}
    return None


def _error_message(data, fallback):
    if isinstance(data, dict):
        error = data.get("error")
        if isinstance(error, dict):
            message = error.get("message") or error.get("detail")
            if message:
                return str(message)[:300]
        elif error:
            return str(error)[:300]
        message = data.get("message") or data.get("detail")
        if message:
            return str(message)[:300]
    return fallback


def _submit(prompt, api_key, model=None, size="1024x1360", base_url=None, images=None):
    model = model or MODEL_DEFAULT
    headers = {
        "Authorization": "Bearer {0}".format(api_key),
        "Content-Type": "application/json",
        # Superbaiss now processes image generation asynchronously. Without
        # this preference the gateway waits for the image and commonly hits
        # the client timeout before returning the task id.
        "Prefer": "respond-async",
    }
    payload = {
        "model": model,
        "prompt": prompt,
        "size": size,
        "response_format": "b64_json",
    }
    image_values = [make_data_uri(image) for image in (images or []) if image]
    if image_values:
        payload["image"] = image_values

    try:
        response = requests.post(
            _generation_url(base_url),
            headers=headers,
            json=payload,
            timeout=(30, 60),
        )
        try:
            body = response.json()
        except ValueError:
            body = {}
        if not response.ok:
            return {"success": False, "error": _error_message(body, "提交失败 (HTTP {0})".format(response.status_code))}
    except requests.exceptions.Timeout:
        return {"success": False, "error": "提交超时"}
    except Exception as exc:
        return {"success": False, "error": "提交失败: {0}".format(str(exc)[:200])}

    result = _extract_result(body)
    if not result:
        return {"success": False, "error": "响应中未找到图片或任务 ID: {0}".format(str(body)[:300])}
    result.update({"headers": headers, "base_url": _api_base(base_url), "model": model})
    return result


def submit(product_image_b64, prompt, api_key, model=None, size="1024x1360", base_url=None,
           image_b64_list=None, **_kwargs):
    """Submit a generation request; supports text-to-image and image references."""
    images = image_b64_list or ([product_image_b64] if product_image_b64 else [])
    return _submit(prompt, api_key, model=model, size=size, base_url=base_url, images=images)


def submit_secondary(image_data_uri, prompt, api_key, model=None, size="1024x1360", base_url=None,
                     **_kwargs):
    """Submit a secondary edit request using one reference image."""
    return _submit(prompt, api_key, model=model, size=size, base_url=base_url, images=[image_data_uri])


def _poll_result_for_job(result):
    """Normalize a completed provider result to the app poll-worker contract."""
    if not isinstance(result, dict):
        return result
    if result.get("urls"):
        return {"success": True, "image_url": result["urls"][0]}
    if result.get("b64"):
        raw = result["b64"]
        if raw.startswith("data:"):
            raw = raw.split(",", 1)[1]
        try:
            return {"success": True, "image_data": base64.b64decode(raw)}
        except Exception:
            return {"success": False, "task_failed": True, "error": "任务完成但图片 Base64 数据无效"}
    return result


def poll(meta):
    """Poll task-style responses if the upstream returns a task ID."""
    task_id = meta.get("task_id")
    if not task_id:
        return None
    headers = meta.get("headers") or {}
    base_url = _api_base(meta.get("base_url"))
    try:
        response = requests.get(
            "{0}/images/tasks/{1}".format(base_url, task_id),
            headers=headers,
            timeout=30,
        )
        # 202 is the normal response while a task is queued or running.
        terminal_error = permanent_poll_http_failure(response, "Superbaiss")
        if terminal_error:
            return terminal_error
        response.raise_for_status()
        body = response.json()
    except Exception as exc:
        logger.warning("Superbaiss poll temporary error, will retry: %s", exc)
        return None

    if not isinstance(body, dict):
        return {"success": False, "task_failed": True, "error": "Superbaiss任务状态响应格式异常"}

    result = _extract_result(body)
    if result and ("urls" in result or "b64" in result):
        return _poll_result_for_job(result)
    status_body = body.get("data", body)
    if isinstance(status_body, dict):
        # The updated endpoint returns the final image under result/output.
        for key in ("result", "output", "images"):
            nested = status_body.get(key)
            if nested is not None:
                nested_result = _extract_result(nested if isinstance(nested, dict) else {"data": nested})
                if nested_result and ("urls" in nested_result or "b64" in nested_result):
                    return _poll_result_for_job(nested_result)
    status = str(status_body.get("status", "")).lower() if isinstance(status_body, dict) else ""
    if status in {"failed", "failure", "error", "cancelled", "canceled", "expired", "rejected"}:
        return {"success": False, "task_failed": True, "error": _error_message(status_body, "任务失败")}
    return None


def generate(product_image_b64, prompt, api_key, model=None, timeout=600, size="1024x1360", base_url=None):
    """Synchronous convenience wrapper matching the other image adapters."""
    result = submit(product_image_b64, prompt, api_key, model=model, size=size, base_url=base_url)
    if not result.get("success"):
        return result
    if result.get("b64"):
        raw = result["b64"].split(",", 1)[1] if result["b64"].startswith("data:") else result["b64"]
        try:
            return {"success": True, "image_data": base64.b64decode(raw)}
        except Exception:
            return {"success": False, "error": "返回的图片 Base64 数据无效"}
    if result.get("urls"):
        try:
            response = requests.get(result["urls"][0], timeout=60)
            response.raise_for_status()
            return {"success": True, "image_data": response.content}
        except Exception as exc:
            return {"success": False, "error": "下载失败: {0}".format(str(exc)[:100])}

    deadline = time.time() + timeout
    while time.time() < deadline:
        time.sleep(5)
        polled = poll(result)
        if polled is not None:
            return polled
    return {"success": False, "error": "轮询超时 ({0}s)".format(timeout)}
