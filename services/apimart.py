"""APImart GPT-Image-2 — async submit + poll."""

import base64
import logging
import requests

from .base import detect_mime, permanent_poll_http_failure, split_data_uri

logger = logging.getLogger(__name__)

API_BASE = "https://api.apimart.ai"
MODEL_DEFAULT = "gpt-image-2"

SIZE_TO_RATIO = {
    "1024x1024": "1:1", "1536x1024": "16:9", "1024x1792": "9:16",
    "1360x1024": "4:3", "1024x1360": "3:4", "1280x1024": "5:4",
    "1024x1280": "4:5", "1152x768": "3:2", "768x1152": "2:3",
}


def _upload_image(api_key, image_b64, base_url=None):
    """Upload base64 image to APImart and return public URL."""
    raw_b64, _ = split_data_uri(image_b64)
    ext, mime = detect_mime(raw_b64)
    api_base = base_url or API_BASE

    img_data = base64.b64decode(raw_b64)
    try:
        resp = requests.post(
            f"{api_base}/v1/uploads/images",
            headers={"Authorization": f"Bearer {api_key}"},
            files={"file": (f"image.{ext}", img_data, mime)},
            timeout=60
        )
        resp.raise_for_status()
        data = resp.json()
        if data.get("url"):
            return data["url"]
    except Exception:
        pass
    return None


def submit(product_image_b64, prompt, api_key, model=None, size="1024x1360", base_url=None, image_b64_list=None):
    """Submit async image-to-image task. Expects raw base64."""
    model = model or MODEL_DEFAULT
    api_base = base_url or API_BASE

    images = image_b64_list or [product_image_b64]
    reference_images = [img for img in images if img]
    image_urls = [_upload_image(api_key, img, base_url=api_base) for img in reference_images]
    if reference_images and any(not url for url in image_urls):
        return {"success": False, "error": "参考图片上传失败"}
    image_urls = [url for url in image_urls if url]
    ratio = SIZE_TO_RATIO.get(size, "3:4")
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": model,
        "prompt": prompt,
        "size": ratio,
        "resolution": "1k",
        "n": 1,
    }
    if image_urls:
        payload["image_urls"] = image_urls

    try:
        resp = requests.post(
            f"{api_base}/v1/images/generations",
            headers=headers, json=payload, timeout=60
        )
        resp.raise_for_status()
        data = resp.json()
    except requests.exceptions.Timeout:
        return {"success": False, "error": "提交超时"}
    except Exception as e:
        return {"success": False, "error": f"提交失败: {str(e)[:200]}"}

    data_list = data.get("data")
    if isinstance(data_list, list) and len(data_list) > 0:
        task_id = data_list[0].get("task_id")
        if task_id:
            return {"success": True, "task_id": task_id, "headers": headers, "base_url": api_base}

    return {"success": False, "error": f"无 task_id: {str(data)[:300]}"}


def submit_secondary(image_data_uri, prompt, api_key, model=None, size="1024x1360", base_url=None):
    """Submit secondary edit using Data URI image."""
    model = model or MODEL_DEFAULT
    api_base = base_url or API_BASE

    if image_data_uri.startswith("data:"):
        pure_b64 = image_data_uri.split(",", 1)[1]
    else:
        pure_b64 = image_data_uri

    img_url = _upload_image(api_key, pure_b64, base_url=api_base)
    if not img_url:
        return {"success": False, "error": "图片上传失败"}

    ratio = SIZE_TO_RATIO.get(size, "3:4")
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": model,
        "prompt": prompt,
        "size": ratio,
        "resolution": "1k",
        "n": 1,
        "image_urls": [img_url]
    }

    try:
        resp = requests.post(
            f"{api_base}/v1/images/generations",
            headers=headers, json=payload, timeout=60
        )
        resp.raise_for_status()
        data = resp.json()
    except requests.exceptions.Timeout:
        return {"success": False, "error": "提交超时"}
    except Exception as e:
        return {"success": False, "error": f"提交失败: {str(e)[:200]}"}

    data_list = data.get("data")
    if isinstance(data_list, list) and len(data_list) > 0:
        task_id = data_list[0].get("task_id")
        if task_id:
            return {"success": True, "task_id": task_id, "headers": headers, "base_url": api_base}

    return {"success": False, "error": f"无 task_id: {str(data)[:300]}"}


def poll(meta):
    """Poll task status. Returns result dict or None (still pending)."""
    headers = meta["headers"]
    task_id = meta["task_id"]
    api_base = meta.get("base_url", API_BASE)

    try:
        pr = requests.get(
            f"{api_base}/v1/tasks/{task_id}",
            headers=headers, timeout=30
        )
        terminal_error = permanent_poll_http_failure(pr, "APImart")
        if terminal_error:
            return terminal_error
        pr.raise_for_status()
        pj = pr.json()
    except Exception as e:
        logger.warning("APImart poll temp error, will retry: %s", e)
        return None

    if not isinstance(pj, dict):
        return {"success": False, "task_failed": True, "error": "APImart任务状态响应格式异常"}
    td = pj.get("data", pj)
    if not isinstance(td, dict):
        return {"success": False, "task_failed": True, "error": "APImart任务状态响应格式异常"}

    status = str(td.get("status", "")).strip().lower()
    logger.info("APImart task=%s status=%s", task_id, status)

    if status == "completed":
        result_data = td.get("result") or {}
        images = result_data.get("images", []) if isinstance(result_data, dict) else []
        if images and len(images) > 0:
            urls = images[0].get("url", []) if isinstance(images[0], dict) else []
            if isinstance(urls, str):
                result_url = urls
            elif isinstance(urls, list) and urls:
                result_url = urls[0]
            else:
                result_url = None
            if result_url:
                try:
                    r = requests.get(result_url, timeout=60)
                    r.raise_for_status()
                    return {"success": True, "image_data": r.content}
                except Exception as exc:
                    # The remote task is already complete. Keep the URL so the
                    # local job can settle even when the optional cache fetch
                    # is temporarily unavailable.
                    return {
                        "success": True,
                        "image_url": result_url,
                        "download_warning": str(exc)[:200],
                    }
        return {"task_failed": True, "error": "任务完成但未提取到图片"}

    if status in ("failure", "failed", "error", "cancelled", "canceled", "expired", "rejected"):
        err = td.get("error", {})
        reason = err.get("message", "未知错误") if isinstance(err, dict) else str(err)
        return {"success": False, "task_failed": True, "error": f"任务失败: {str(reason)[:200]}"}

    if td.get("success") is False:
        err = td.get("error", td.get("message", "轮询请求失败"))
        reason = err.get("message", "未知错误") if isinstance(err, dict) else str(err)
        return {"success": False, "task_failed": True, "error": f"任务失败: {str(reason)[:200]}"}

    return None
