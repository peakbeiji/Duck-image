"""SynVow GPT-Image-2 — async image generation via SynVow proxy."""

import base64
import logging
import time
import requests

from .base import detect_mime, make_data_uri, permanent_poll_http_failure, split_data_uri

logger = logging.getLogger(__name__)

MODEL_T2I = "gpt-image-2-1k-2605"
MODEL_I2I = "gpt-image-2-1k-2605"

RATIO_TO_SIZE = {
    "1:1": "1024x1024", "16:9": "1536x1024", "9:16": "1024x1536",
    "4:3": "1360x1024", "3:4": "1024x1360", "5:4": "1280x1024",
    "4:5": "1024x1280", "3:2": "1152x768", "2:3": "768x1152",
}

# Map size to aspect ratio for SynVow
SIZE_TO_RATIO = {
    "1024x1024": "1:1", "1536x1024": "16:9", "1024x1536": "9:16", "1024x1792": "9:16",
    "1360x1024": "4:3", "1024x1360": "3:4", "1280x1024": "5:4",
    "1024x1280": "4:5", "1152x768": "3:2", "768x1152": "2:3",
}


def _api_base(base_url):
    api_base = (base_url or "").strip().rstrip("/")
    if not api_base:
        raise ValueError("SynVow Base URL is required")
    for suffix in ("/api/v1", "/v1"):
        if api_base.endswith(suffix):
            api_base = api_base[: -len(suffix)].rstrip("/")
            break
    return api_base


def _upload_image(api_key, image_b64, base_url=None):
    """Upload image to SynVow and return URL. Expects raw base64."""
    raw_b64, _ = split_data_uri(image_b64)
    ext, mime = detect_mime(raw_b64)

    img_data = base64.b64decode(raw_b64)
    
    try:
        api_base = _api_base(base_url)
        upload_url = f"{api_base}/api/upload/images"
        files = [("files", (f"image.{ext}", img_data, mime))]
        res = requests.post(upload_url, headers={"X-API-Key": api_key}, files=files, timeout=60)
        res.raise_for_status()
        data = res.json()
        if res.status_code == 200 and data.get("code") == 200:
            urls = data.get("data", {}).get("urls", [])
            if urls:
                return urls[0]
    except Exception:
        pass
    return None


def _upload_images(api_key, images, base_url=None):
    """Upload every requested reference image, or fail the whole batch."""
    image_values = [image for image in (images or []) if image]
    if not image_values:
        return []

    urls = []
    for image in image_values:
        url = _upload_image(api_key, image, base_url=base_url)
        if not url:
            return None
        urls.append(url)
    return urls


def _submit_internal(payload, api_key, base_url=None):
    """Internal function to submit task to SynVow API."""
    headers = {"X-API-Key": api_key, "Content-Type": "application/json"}
    
    try:
        api_base = _api_base(base_url)
        resp = requests.post(f"{api_base}/api/models/image/edit",
                             headers=headers, json=payload,
                             params={"async": "true"}, timeout=60)
        if resp.status_code != 200:
            pass
        resp.raise_for_status()
        data = resp.json()
    except requests.exceptions.Timeout:
        return {"success": False, "error": "提交超时"}
    except Exception as e:
        return {"success": False, "error": f"提交失败: {str(e)[:200]}"}

    body = data.get("data", data) if isinstance(data, dict) else data
    if not isinstance(body, dict):
        return {"success": False, "error": f"响应格式异常: {str(data)[:200]}"}

    task_id = body.get("task_id") or (body.get("sourceData") or {}).get("task_id") or (body.get("sourceData") or {}).get("id")
    consumption_id = data.get("consumption_id") or body.get("consumption_id")

    # Check for sync success
    source_data = body.get("sourceData") or {}
    if source_data.get("status") == "succeeded":
        urls = _extract_urls(body)
        if urls:
            return {"success": True, "urls": urls, "headers": headers}

    if not task_id:
        urls = _extract_urls(body)
        if urls:
            return {"success": True, "urls": urls, "headers": headers}
        return {"success": False, "error": f"无 task_id: {str(data)[:300]}"}

    return {"success": True, "task_id": task_id, "consumption_id": consumption_id,
            "headers": headers, "base_url": api_base}


def submit(product_image_b64, prompt, api_key, model=None, size="1024x1024", image_url=None, base_url=None,
           image_b64_list=None, image_urls=None):
    """Submit an async image-to-image task. Returns metadata dict or error.
    Expects raw base64 for product_image_b64.
    """
    if not model:
        model = MODEL_I2I

    # Use pre-uploaded URLs if provided, otherwise upload all reference images.
    uploaded_urls = image_urls or ([image_url] if image_url else [])
    if not uploaded_urls:
        images = image_b64_list or [product_image_b64]
        uploaded_urls = _upload_images(api_key, images, base_url=base_url)
        if uploaded_urls is None:
            return {"success": False, "error": "参考图片上传失败，已取消生成以避免丢失参考图"}
    
    aspect_ratio = SIZE_TO_RATIO.get(size, "1:1")
    
    payload = {
        "model": model,
        "prompt": prompt,
        "replyType": "async",
        "aspectRatio": aspect_ratio,
        "quality": "auto"
    }
    
    if uploaded_urls:
        payload["images"] = uploaded_urls
    elif product_image_b64:
        payload["image"] = make_data_uri(product_image_b64)

    result = _submit_internal(payload, api_key, base_url=base_url)
    if result.get("success"):
        result["model"] = model
    return result


def submit_secondary(image_data_uri, prompt, api_key, model=None, size="1024x1024", base_url=None):
    """Submit secondary edit task using a Data URI image.
    Expects image_data_uri to be a full Data URI string (e.g., 'data:image/webp;base64,...').
    Uploads the image first, then uses the URL for editing.
    """
    if not model:
        model = MODEL_I2I

    aspect_ratio = SIZE_TO_RATIO.get(size, "1:1")
    
    pure_b64, _ = split_data_uri(image_data_uri)
    img_url = _upload_image(api_key, pure_b64, base_url=base_url)
    
    if not img_url:
        return {"success": False, "error": "二次创作图片上传失败"}
    
    payload = {
        "model": model,
        "prompt": prompt,
        "replyType": "async",
        "aspectRatio": aspect_ratio,
        "quality": "auto",
        "images": [img_url]  # Use uploaded URL
    }

    result = _submit_internal(payload, api_key, base_url=base_url)
    if result.get("success"):
        result["model"] = model
    return result


def poll(meta):
    """Poll a previously submitted task. Returns result or None if still pending."""
    headers = meta["headers"]
    task_id = meta["task_id"]
    model = meta["model"]
    try:
        api_base = _api_base(meta.get("base_url"))
    except ValueError as e:
        return {"success": False, "task_failed": True, "error": str(e)}

    poll_body = {"task_id": task_id, "model": model}
    if meta.get("consumption_id") is not None:
        poll_body["consumption_id"] = meta["consumption_id"]

    try:
        pr = requests.post(f"{api_base}/api/models/tasks",
                           headers=headers, json=poll_body, timeout=30)
        terminal_error = permanent_poll_http_failure(pr, "SynVow")
        if terminal_error:
            return terminal_error
        pr.raise_for_status()
        pj = pr.json()
    except Exception as e:
        logger.warning("SynVow poll temp error, will retry: %s", e)
        return None

    if not isinstance(pj, dict):
        return {"success": False, "task_failed": True, "error": "SynVow任务状态响应格式异常"}
    df = pj.get("data", pj)
    if not isinstance(df, dict):
        return {"success": False, "task_failed": True, "error": "SynVow任务状态响应格式异常"}

    status = str(df.get("status", "")).strip().lower()
    if status in ("success", "completed", "done", "finished", "succeeded"):
        urls = _extract_urls(df)
        if urls:
            try:
                r = requests.get(urls[0], timeout=60)
                r.raise_for_status()
                return {"success": True, "image_data": r.content}
            except Exception as e:
                # The upstream task is already finished and billed. Do not keep
                # the local job pending just because our cache download failed.
                return {"success": True, "image_url": urls[0], "download_warning": str(e)[:200]}
        return {"task_failed": True, "error": "任务完成但未提取到图片URL"}
    elif status in ("failure", "failed", "error", "exception", "cancelled", "canceled", "expired", "rejected"):
        msg = df.get("fail_reason", df.get("message", df.get("error", "未知错误")))
        return {"success": False, "task_failed": True, "error": f"任务失败: {str(msg)[:200]}"}

    if df.get("success") is False:
        msg = df.get("message", df.get("error", "轮询请求失败"))
        return {"success": False, "task_failed": True, "error": f"任务失败: {str(msg)[:200]}"}

    return None


def generate(product_image_b64, prompt, api_key, model=None, timeout=600, size="1024x1024", base_url=None):
    """Submit image-to-image task, poll until done, return image bytes."""
    # Pass size by keyword: ``submit`` has no timeout positional parameter,
    # while this helper keeps timeout as its fifth argument.
    meta = submit(product_image_b64, prompt, api_key, model=model, size=size, base_url=base_url)
    if not meta.get("success"):
        return meta
    if "urls" in meta:
        try:
            r = requests.get(meta["urls"][0], timeout=60)
            r.raise_for_status()
            return {"success": True, "image_data": r.content}
        except Exception as e:
            return {"success": False, "error": f"下载失败: {str(e)[:100]}"}

    deadline = time.time() + timeout
    while time.time() < deadline:
        time.sleep(5)
        result = poll(meta)
        if result is not None:
            return result

    return {"success": False, "error": f"轮询超时 ({timeout}s)"}


def _extract_urls(d):
    if isinstance(d, str):
        if d.startswith(("http://", "https://")):
            return [d]
        return []
    if isinstance(d, list):
        urls = []
        for item in d:
            urls.extend(_extract_urls(item))
        return urls
    if isinstance(d, dict):
        for key in ("url", "image_url", "imageUrl"):
            value = d.get(key)
            if isinstance(value, str) and value.startswith(("http://", "https://")):
                return [value]
        for key in (
            "urls",
            "image_urls",
            "imageUrls",
            "results",
            "result",
            "output",
            "outputs",
            "data",
            "sourceData",
            "images",
            "files",
            "file",
            "resource",
            "resources",
            "resource_url",
            "resourceUrl",
            "image",
            "content",
            "message",
        ):
            if key in d:
                result = _extract_urls(d[key])
                if result:
                    return result
        urls = []
        for value in d.values():
            urls.extend(_extract_urls(value))
        if urls:
            return urls
    return []
