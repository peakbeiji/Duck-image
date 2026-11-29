"""T8Star OpenAI-compatible image generation — async submit + poll."""

import requests

from .base import extract_task_id, make_data_uri, poll_t8star, request_without_env_proxy

API_BASE = "https://ai.t8star.cn"
MODEL_DEFAULT = "gpt-image-2"


def submit(product_image_b64, prompt, api_key, model=None, size="1024x1360", base_url=None, image_b64_list=None, no_proxy=False):
    """Submit an async image-to-image task. Expects raw base64."""
    model = model or MODEL_DEFAULT
    api_base = base_url or API_BASE
    images = image_b64_list or [product_image_b64]
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": model,
        "prompt": prompt,
        "size": size,
        #"response_format": "b64_json"
    }
    image_values = [make_data_uri(img) for img in images if img]
    if image_values:
        payload["image"] = image_values

    try:
        url = f"{api_base}/v1/images/generations"
        if no_proxy:
            resp = request_without_env_proxy(
                "POST", url,
                headers=headers, json=payload,
                params={"async": "true"}, timeout=(30, 180)
            )
        else:
            resp = requests.post(
                url,
                headers=headers, json=payload,
                params={"async": "true"}, timeout=(30, 180)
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
    """Submit secondary edit task using a Data URI image."""
    model = model or MODEL_DEFAULT
    api_base = base_url or API_BASE
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": model,
        "prompt": prompt,
        "image": [image_data_uri],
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
