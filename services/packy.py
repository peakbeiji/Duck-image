"""PackyAPI GPT-Image-2 image editing via OpenAI Images API."""

import base64
import requests

from .base import detect_mime, split_data_uri

API_BASE = "https://www.packyapi.com/v1"
MODEL_DEFAULT = "gpt-image-2"


def _api_base(base_url=None):
    api_base = (base_url or API_BASE).strip().rstrip("/")
    if not api_base.endswith("/v1"):
        api_base = f"{api_base}/v1"
    return api_base


def _session():
    session = requests.Session()
    # Packy image requests are long-running; local proxy tools often reset them.
    session.trust_env = False
    return session


def _parse_result(data):
    items = data.get("data") if isinstance(data, dict) else None
    if not isinstance(items, list) or not items:
        return {"success": False, "error": f"响应缺少图片数据: {str(data)[:300]}"}

    first = items[0] if isinstance(items[0], dict) else {}
    if first.get("url"):
        return {"success": True, "urls": [first["url"]]}
    if first.get("b64_json"):
        return {"success": True, "b64": first["b64_json"]}

    return {"success": False, "error": f"未找到 url 或 b64_json: {str(data)[:300]}"}


def _submit_edit(image_data, prompt, api_key, model=None, size="1024x1360", base_url=None):
    raw_b64, _ = split_data_uri(image_data)
    ext, mime = detect_mime(raw_b64)
    image_bytes = base64.b64decode(raw_b64)

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "*/*",
    }
    fields = {
        "model": model or MODEL_DEFAULT,
        "prompt": prompt,
        "size": size,
        "quality": "high",
        "output_format": "png",
        "response_format": "url",
        "input_fidelity": "high",
        "n": "1",
    }

    try:
        resp = _session().post(
            f"{_api_base(base_url)}/images/edits",
            headers=headers,
            data=fields,
            files={"image": (f"image.{ext}", image_bytes, mime)},
            timeout=(30, 360),
        )
        if resp.status_code >= 400:
            return {"success": False, "error": f"Packy提交失败 {resp.status_code}: {resp.text[:300]}"}
        return _parse_result(resp.json())
    except requests.exceptions.Timeout:
        return {"success": False, "error": "Packy提交超时，请确认 packyapi.com 已设置为直连"}
    except Exception as e:
        return {"success": False, "error": f"Packy提交失败: {str(e)[:200]}"}


def _submit_generate(prompt, api_key, model=None, size="1024x1360", base_url=None):
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model or MODEL_DEFAULT,
        "prompt": prompt,
        "size": size,
        "quality": "high",
        "output_format": "png",
        "response_format": "url",
        "n": 1,
    }

    try:
        resp = _session().post(
            f"{_api_base(base_url)}/images/generations",
            headers=headers,
            json=payload,
            timeout=(30, 360),
        )
        if resp.status_code >= 400:
            return {"success": False, "error": f"Packy提交失败 {resp.status_code}: {resp.text[:300]}"}
        return _parse_result(resp.json())
    except requests.exceptions.Timeout:
        return {"success": False, "error": "Packy提交超时，请确认 packyapi.com 已设置为直连"}
    except Exception as e:
        return {"success": False, "error": f"Packy提交失败: {str(e)[:200]}"}


def submit(product_image_b64, prompt, api_key, model=None, size="1024x1360", base_url=None, image_b64_list=None):
    """Submit text-to-image or image-to-image. Packy accepts one edit reference."""
    images = [img for img in (image_b64_list or [product_image_b64]) if img]
    if not images:
        return _submit_generate(prompt, api_key, model=model, size=size, base_url=base_url)
    return _submit_edit(images[0], prompt, api_key, model=model, size=size, base_url=base_url)


def submit_secondary(image_data_uri, prompt, api_key, model=None, size="1024x1360", base_url=None):
    """Submit secondary edit using the current generated image."""
    return _submit_edit(image_data_uri, prompt, api_key, model=model, size=size, base_url=base_url)


def poll(_meta):
    return {"task_failed": True, "error": "Packy使用同步返回结果，不需要轮询"}
