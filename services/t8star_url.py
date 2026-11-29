"""T8Star URL variant — image uploaded to scdn.io first, then submitted via URL."""

import requests

from .base import detect_mime, extract_task_id, poll_t8star, request_without_env_proxy, split_data_uri

API_BASE = "https://ai.t8star.cn"
MODEL_DEFAULT = "gpt-image-2"
SCDN_UPLOAD = "https://img.scdn.io/api/v1.php"


def _upload_to_scdn(image_b64, no_proxy=False):
    """Upload base64 image to scdn.io and return public URL."""
    raw_b64, _ = split_data_uri(image_b64)
    ext, mime = detect_mime(raw_b64)

    import base64
    img_data = base64.b64decode(raw_b64)
    try:
        if no_proxy:
            resp = request_without_env_proxy(
                "POST",
                SCDN_UPLOAD,
                files={"image": (f"image.{ext}", img_data, mime)},
                data={"cdn_domain": "img.scdn.io"},
                timeout=60
            )
        else:
            resp = requests.post(
                SCDN_UPLOAD,
                files={"image": (f"image.{ext}", img_data, mime)},
                data={"cdn_domain": "img.scdn.io"},
                timeout=60
            )
        resp.raise_for_status()
        data = resp.json()
        if data.get("success") and data.get("url"):
            return data["url"]
    except Exception:
        pass
    return None


def submit(product_image_b64, prompt, api_key, model=None, size="1024x1360", base_url=None, image_b64_list=None, no_proxy=False):
    """Submit async task using URL from scdn.io upload."""
    model = model or MODEL_DEFAULT
    api_base = base_url or API_BASE

    images = image_b64_list or [product_image_b64]
    reference_images = [img for img in images if img]
    image_urls = [_upload_to_scdn(img, no_proxy=no_proxy) for img in reference_images]
    if reference_images and any(not url for url in image_urls):
        return {"success": False, "error": "参考图片上传失败"}
    image_urls = [url for url in image_urls if url]

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": model,
        "prompt": prompt,
        "size": size,
        # "response_format": "b64_json"
    }
    if image_urls:
        payload["image"] = image_urls

    try:
        url = f"{api_base}/v1/images/generations"
        if no_proxy:
            resp = request_without_env_proxy(
                "POST", url,
                headers=headers, json=payload,
                params={"async": "true"}, timeout=60
            )
        else:
            resp = requests.post(
                url,
                headers=headers, json=payload,
                params={"async": "true"}, timeout=60
            )
        resp.raise_for_status()
        data = resp.json()
    except requests.exceptions.Timeout:
        return {"success": False, "error": "提交超时"}
    except Exception as e:
        return {"success": False, "error": f"提交失败: {str(e)[:200]}"}

    task_id = extract_task_id(data)
    if not task_id:
        return {"success": False, "error": f"无 task_id，响应: {str(data)[:300]}"}

    return {"success": True, "task_id": task_id, "headers": headers, "base_url": api_base, "no_proxy": no_proxy}


def submit_secondary(image_data_uri, prompt, api_key, model=None, size="1024x1360", base_url=None, no_proxy=False):
    """Submit secondary edit using URL from scdn.io upload."""
    model = model or MODEL_DEFAULT
    api_base = base_url or API_BASE

    if image_data_uri.startswith("data:"):
        pure_b64 = image_data_uri.split(",", 1)[1]
    else:
        pure_b64 = image_data_uri

    img_url = _upload_to_scdn(pure_b64, no_proxy=no_proxy)
    if not img_url:
        return {"success": False, "error": "图片上传失败"}

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": model,
        "prompt": prompt,
        "image": [img_url],
        # "response_format": "b64_json"
    }

    if size == "1024x1792":
        payload["aspect_ratio"] = "9:16"
    else:
        payload["size"] = size

    try:
        url = f"{api_base}/v1/images/generations"
        if no_proxy:
            resp = request_without_env_proxy(
                "POST", url,
                headers=headers, json=payload,
                params={"async": "true"}, timeout=60
            )
        else:
            resp = requests.post(
                url,
                headers=headers, json=payload,
                params={"async": "true"}, timeout=60
            )
        resp.raise_for_status()
        data = resp.json()
    except requests.exceptions.Timeout:
        return {"success": False, "error": "提交超时"}
    except Exception as e:
        return {"success": False, "error": f"提交失败: {str(e)[:200]}"}

    task_id = extract_task_id(data)
    if not task_id:
        return {"success": False, "error": f"无 task_id，响应: {str(data)[:300]}"}

    return {"success": True, "task_id": task_id, "headers": headers, "base_url": api_base, "no_proxy": no_proxy}


def poll(meta):
    """Poll a previously submitted task. Returns result dict or None (still pending)."""
    return poll_t8star(meta.get("base_url", API_BASE), meta)
