"""Configurable OpenAI-compatible LLM and synchronous image services."""
import base64
import binascii
import json
import re
from urllib.parse import urlparse
import config
import requests
from services.base import detect_mime, split_data_uri, request_without_env_proxy


DEEPSEEK_ID = "custom_0000000000000001"
DEEPSEEK_DEFAULT = {"id": DEEPSEEK_ID, "kind": "llm", "protocol": "chat", "name": "DeepSeek",
                    "base_url": "https://api.deepseek.com", "model": "deepseek-flash", "api_key": ""}


def with_default(entries):
    entries = [p for p in entries if isinstance(p, dict)] if isinstance(entries, list) else []
    saved = next((p for p in entries if p.get("id") == DEEPSEEK_ID), {})
    default = dict(DEEPSEEK_DEFAULT)
    default["api_key"] = saved.get("api_key", "")
    default["model"] = saved.get("model") or default["model"]
    for field in ("models", "enabled_models"):
        if field in saved:
            default[field] = saved[field]
    return [with_model_defaults(p) for p in [default] + [p for p in entries if p.get("id") != DEEPSEEK_ID]]


def with_model_defaults(provider):
    item = dict(provider)
    model = item.get("model", "")
    if "models" not in item:
        item["models"] = [model] if model else []
    if "enabled_models" not in item:
        item["enabled_models"] = [model] if model else []
    return item


class ModelSelectionError(ValueError):
    pass


def selected_model(provider, requested=None):
    enabled = provider.get("enabled_models", [])
    if requested is None:
        requested = provider.get("model") or (enabled[0] if enabled else "")
    if not isinstance(requested, str) or requested not in enabled:
        raise ModelSelectionError("请选择该来源已启用的模型")
    return requested


def load_providers():
    try:
        with open(config.SETTINGS_PATH, encoding="utf-8") as f:
            entries = json.load(f).get("custom_providers", [])
        return with_default(entries)
    except (OSError, ValueError, AttributeError):
        return with_default([])


def get_provider(identifier, kind=None):
    return next((p for p in load_providers() if isinstance(p, dict) and p.get("id") == identifier
                 and (kind is None or p.get("kind") == kind)), None)


def validate_providers(entries, previous):
    if not isinstance(entries, list) or len(entries) > 100:
        raise ValueError("自定义接口应为列表，最多 100 项")
    old = {p.get("id"): p for p in with_default(previous)}
    seen, result = set(), []
    for item in entries:
        if not isinstance(item, dict):
            raise ValueError("接口配置格式错误")
        identifier = item.get("id", "")
        if not isinstance(identifier, str) or not re.fullmatch(r"custom_[a-f0-9]{16,32}", identifier) or identifier in seen:
            raise ValueError("接口标识无效或重复")
        seen.add(identifier)
        if identifier == DEEPSEEK_ID:
            item = dict(item, kind="llm", protocol="chat", name="DeepSeek", base_url=DEEPSEEK_DEFAULT["base_url"])
        kind, protocol = item.get("kind"), item.get("protocol")
        if (kind, protocol) not in {("llm", "chat"), ("llm", "responses"), ("image", "images")}:
            raise ValueError("不支持的接口协议")
        entry = {"id": identifier, "kind": kind, "protocol": protocol}
        for field in ("name", "base_url"):
            value = item.get(field, "")
            if not isinstance(value, str) or not value.strip() or len(value) > 2048:
                raise ValueError("请填写接口名称和地址")
            entry[field] = value.strip()
        model = item.get("model", "")
        if not isinstance(model, str) or len(model) > 512:
            raise ValueError("模型名称格式错误")
        entry["model"] = model.strip()
        parsed = urlparse(entry["base_url"])
        if parsed.scheme not in ("http", "https") or not parsed.netloc or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("接口地址应为不带账号密码、查询参数的 HTTP(S) 地址")
        key = item.get("api_key", "")
        if not isinstance(key, str) or len(key) > 4096:
            raise ValueError("密钥格式无效")
        previous = old.get(identifier, {})
        previous_url = urlparse(previous.get("base_url", ""))
        try:
            previous_origin = (previous_url.scheme, previous_url.hostname, previous_url.port)
            new_origin = (parsed.scheme, parsed.hostname, parsed.port)
        except ValueError:
            raise ValueError("接口地址的端口无效")
        if previous.get("api_key") and not key.strip() and previous_origin != new_origin:
            raise ValueError("接口地址的域名或协议已更改，请重新填写该接口的 API Key")
        entry["api_key"] = key.strip() or previous.get("api_key", "")
        models = item.get("models", [entry["model"]] if entry["model"] else [])
        enabled = item.get("enabled_models", [entry["model"]] if entry["model"] else [])
        if not isinstance(models, list) or len(models) > 2000 or any(not isinstance(m, str) or not m.strip() or len(m) > 512 for m in models):
            raise ValueError("模型列表格式错误")
        if not isinstance(enabled, list) or any(not isinstance(m, str) or m not in models for m in enabled):
            raise ValueError("启用模型列表格式错误")
        entry["models"] = list(dict.fromkeys(models))
        entry["enabled_models"] = list(dict.fromkeys(enabled))
        if entry["enabled_models"] and entry["model"] not in entry["enabled_models"]:
            entry["model"] = entry["enabled_models"][0]
        result.append(entry)
    return with_default(result)


def public_providers(entries):
    return [{**{k: v for k, v in p.items() if k != "api_key"}, "has_key": bool(p.get("api_key"))}
            for p in with_default(entries)]


def endpoint(base_url, suffix):
    base = base_url.rstrip("/")
    return base if base.endswith(suffix) else base + suffix


_IMAGE_MODEL_RE = re.compile(
    r"(?:gpt-image|dall-?e|imagen|\bflux\b|flux-|midjourney|^mj[-_]|sdxl|"
    r"stable-diffusion|\bsd3\b|seedream|jimeng|kolors|ideogram|recraft|"
    r"cogview|wanx|qwen-image|nano-banana|gemini.*image|hunyuan-image|"
    r"grok-2-image|hidream|kontext|text-to-image|image-gen|inpaint|upscal)",
    re.IGNORECASE,
)
_OTHER_MODEL_RE = re.compile(
    r"(?:embedding|bge-|rerank|whisper|\btts\b|tts-|speech|transcrib|"
    r"moderation|\bsora\b|\bveo\b|kling|runway|luma|pika|hailuo|"
    r"seedance|vidu|cogvideo|pixverse|suno|udio)",
    re.IGNORECASE,
)


def classify_model_kind(model_id, output_modalities=None):
    """Classify a model id into 'image', 'llm', or 'other'."""
    if isinstance(output_modalities, list) and output_modalities:
        lower_mods = {str(m).strip().lower() for m in output_modalities if isinstance(m, str)}
        if "image" in lower_mods and "text" not in lower_mods:
            return "image"
    ident = str(model_id or "").strip()
    if _OTHER_MODEL_RE.search(ident):
        return "other"
    if _IMAGE_MODEL_RE.search(ident):
        return "image"
    return "llm"


def filter_models_by_kind(models, kind):
    """Filter fetched models for 'llm' or 'image' providers and return (filtered, filtered_count)."""
    norm_kind = str(kind or "").strip().lower()
    if norm_kind == "llm":
        filtered = [m for m in models if m.get("kind") == "llm"]
        return filtered, max(0, len(models) - len(filtered))
    if norm_kind == "image":
        filtered = [m for m in models if m.get("kind") == "image"]
        if not filtered:
            filtered = [m for m in models if m.get("kind") != "other"]
        return filtered, max(0, len(models) - len(filtered))
    return list(models), 0


def list_models(base_url, api_key):
    parsed = urlparse(base_url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("请填写有效的 Base URL")
    if not api_key:
        raise ValueError("请先填写 API Key")
    base = base_url.rstrip("/")
    for suffix in ("/chat/completions", "/responses", "/images/generations", "/images/edits"):
        if base.endswith(suffix):
            base = base[:-len(suffix)]
            break
    response = request_without_env_proxy("GET", base + "/models", headers={"Authorization": "Bearer " + api_key},
                                         timeout=(10, 30), allow_redirects=False)
    if not response.ok or 300 <= response.status_code < 400:
        raise ValueError("获取模型失败（HTTP {}），请检查地址、密钥和接口是否支持模型列表".format(response.status_code))
    try:
        data = response.json()
    except ValueError as exc:
        raise ValueError("模型列表接口返回了网页或其他非 JSON 内容，请检查 Base URL 是否正确及该站是否支持 /models") from exc
    rows = data.get("data") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise ValueError("接口没有返回兼容的模型列表")
    models, seen = [], set()
    for row in rows[:2000]:
        if not isinstance(row, dict):
            continue
        identifier = row.get("id")
        if not isinstance(identifier, str) or not identifier.strip() or len(identifier) > 512 or identifier in seen:
            continue
        seen.add(identifier)
        modalities = row.get("input_modalities")
        out_mods = row.get("output_modalities")
        models.append({
            "id": identifier,
            "name": row.get("name") if isinstance(row.get("name"), str) else identifier,
            "input_modalities": modalities if isinstance(modalities, list) else [],
            "kind": classify_model_kind(identifier, out_mods),
        })
    if not models:
        raise ValueError("接口返回的模型列表为空")
    return models


def list_models_for_kind(base_url, api_key, kind=None):
    all_models = list_models(base_url, api_key)
    filtered, filtered_count = filter_models_by_kind(all_models, kind)
    return {"models": filtered, "all_models": all_models, "filtered_count": filtered_count}


def post_text(api_key, base_url, model, system_prompt, image_urls, user_text, protocol="chat", timeout=90):
    if protocol == "responses":
        content = [{"type": "input_image", "image_url": url} for url in image_urls]
        content.append({"type": "input_text", "text": user_text})
        payload = {"model": model, "input": [{"role": "system", "content": system_prompt}, {"role": "user", "content": content}]}
        url = endpoint(base_url, "/responses")
    else:
        content = [{"type": "image_url", "image_url": {"url": url}} for url in image_urls]
        content.append({"type": "text", "text": user_text})
        payload = {"model": model, "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": content}]}
        url = endpoint(base_url, "/chat/completions")
    response = request_without_env_proxy("POST", url, headers={"Authorization": "Bearer " + api_key}, json=payload, timeout=timeout)
    response.raise_for_status()
    data = response.json()
    if protocol == "responses":
        from services.doubao_vl import _extract_output_text
        return data.get("output_text") or _extract_output_text(data)
    from services.doubao_cp import _extract_chat_text
    return _extract_chat_text(data)


def image_result(response):
    if not response.ok:
        return {"success": False, "error": "生图接口请求失败 (HTTP {})".format(response.status_code)}
    try:
        payload = response.json()
    except ValueError:
        return {"success": False, "error": "生图接口返回的不是 JSON"}
    rows = payload.get("data") if isinstance(payload, dict) else None
    item = rows[0] if isinstance(rows, list) and rows else payload
    if isinstance(item, dict):
        b64 = item.get("b64_json") or item.get("b64") or item.get("base64")
        if isinstance(b64, str) and b64:
            raw = b64.split(",", 1)[1] if b64.startswith("data:") and "," in b64 else b64
            try:
                base64.b64decode(raw, validate=True)
            except (ValueError, binascii.Error):
                return {"success": False, "error": "生图接口返回的 Base64 无效"}
            return {"success": True, "b64": raw, "extension": detect_mime(raw)[0]}
        url = item.get("url") or item.get("image_url")
        if isinstance(url, str) and url.startswith(("https://", "http://")):
            return {"success": True, "urls": [url]}
    return {"success": False, "error": "接口未同步返回图片链接或 Base64；该接口可能使用不同的任务协议"}


def submit_image(product_image_b64, prompt, api_key, model=None, size="1024x1360", base_url=None,
                 image_b64_list=None, **kwargs):
    if not api_key:
        return {"success": False, "error": "请先填写生图接口的 API Key"}
    images = image_b64_list or ([product_image_b64] if product_image_b64 else [])
    headers = {"Authorization": "Bearer " + api_key}
    fields = {"model": model, "prompt": prompt, "n": 1, "size": size}
    try:
        if images:
            files = []
            for index, image in enumerate(images):
                raw, mime = split_data_uri(image)
                ext = {"image/jpeg": "jpg", "image/webp": "webp"}.get(mime, "png")
                files.append(("image", ("reference_{}.{}".format(index + 1, ext), base64.b64decode(raw, validate=True), mime)))
            response = request_without_env_proxy("POST", endpoint(base_url, "/images/edits"), headers=headers,
                                                 data=fields, files=files, timeout=(30, 180))
        else:
            response = request_without_env_proxy("POST", endpoint(base_url, "/images/generations"), headers=headers,
                                                 json=fields, timeout=(30, 180))
        return image_result(response)
    except (ValueError, binascii.Error):
        return {"success": False, "error": "参考图 Base64 无效"}
    except requests.exceptions.Timeout:
        return {"success": False, "error": "生图请求超时，结果状态未知；请先确认后再重试"}
    except requests.exceptions.RequestException:
        return {"success": False, "error": "生图接口连接失败，请检查地址和网络"}
