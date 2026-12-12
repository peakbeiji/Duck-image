"""Configurable OpenAI-compatible LLM and synchronous image services."""
import base64
import binascii
import json
import re
import time
from urllib.parse import urlparse
import config
import requests
from services.base import detect_mime, extract_task_id, make_data_uri, poll_t8star, request_without_env_proxy, split_data_uri


DEEPSEEK_ID = "custom_0000000000000001"
YOUKOU_ID = "custom_2800000000000001"
SYNVOW_ID = "custom_0800000000000002"
JINBEIBEI_ID = "custom_2200000000000003"

DEEPSEEK_DEFAULT = {
    "id": DEEPSEEK_ID,
    "kind": "llm",
    "protocol": "chat",
    "name": "DeepSeek",
    "base_url": "https://api.deepseek.com",
    "model": "deepseek-flash",
    "api_key": "",
    "models": ["deepseek-flash"],
    "enabled_models": ["deepseek-flash"],
}
YOUKOU_DEFAULT = {
    "id": YOUKOU_ID,
    "kind": "image",
    "protocol": "youkou_async",
    "name": "优口生图（国内直连主力）",
    "base_url": "https://api.youkou.cc",
    "model": "TT-image-2.6-sunburst 必安",
    "api_key": "",
    "models": [
        "TT-image-2.6-sunburst 必安",
        "TT-image-2.6-flare 必安",
        "TT-image-2.5 必安",
    ],
    "enabled_models": [
        "TT-image-2.6-sunburst 必安",
        "TT-image-2.6-flare 必安",
        "TT-image-2.5 必安",
    ],
}
SYNVOW_DEFAULT = {
    "id": SYNVOW_ID,
    "kind": "image",
    "protocol": "synvow_async",
    "name": "Synvow 生图（国内直连备选）",
    "base_url": "https://service.synvow.com/api/v1",
    "model": "gpt-image-2.6-sunburst-ch",
    "api_key": "",
    "models": [
        "gpt-image-2.6-sunburst-ch",
        "gpt-image-2.6-flare-ch",
        "gpt-image-2.6-wd",
        "gpt-image-2-1k-2605",
    ],
    "enabled_models": [
        "gpt-image-2.6-sunburst-ch",
        "gpt-image-2.6-flare-ch",
        "gpt-image-2.6-wd",
        "gpt-image-2-1k-2605",
    ],
}
JINBEIBEI_DEFAULT = {
    "id": JINBEIBEI_ID,
    "kind": "image",
    "protocol": "images",
    "name": "金贝贝生图（备用）",
    "base_url": "https://jbbt.pages.dev/v1",
    "model": "gpt-image-2.5",
    "api_key": "",
    "fallback_base_url": "https://downstream.jbbtoken.cn/v1",
    "models": [
        "gpt-image-2.5",
        "gpt-image-2.5-ultra-fast",
        "gpt-image-2",
    ],
    "enabled_models": [
        "gpt-image-2.5",
        "gpt-image-2.5-ultra-fast",
        "gpt-image-2",
    ],
}
DEFAULT_PROVIDERS = (
    DEEPSEEK_DEFAULT,
    YOUKOU_DEFAULT,
    SYNVOW_DEFAULT,
    JINBEIBEI_DEFAULT,
)


def with_default(entries):
    items = [p for p in entries if isinstance(p, dict)] if isinstance(entries, list) else []
    existing_ids = {p.get("id") for p in items}
    missing = [p for p in DEFAULT_PROVIDERS if p["id"] not in existing_ids]
    return [with_model_defaults(p) for p in (items + missing)]


def with_model_defaults(provider):
    item = dict(provider)
    model = item.get("model", "")
    if "models" not in item or not isinstance(item["models"], list):
        item["models"] = [model] if model else []
    else:
        item["models"] = list(item["models"])
    if "enabled_models" not in item or not isinstance(item["enabled_models"], list):
        item["enabled_models"] = [model] if model else []
    else:
        item["enabled_models"] = list(item["enabled_models"])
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
        with open(config.SETTINGS_PATH, encoding="utf-8-sig") as f:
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
        kind, protocol = item.get("kind"), item.get("protocol")
        if (kind, protocol) not in {("llm", "chat"), ("llm", "responses"), ("image", "images"), ("image", "youkou_async"), ("image", "synvow_async")}:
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
        fb = item.get("fallback_base_url", "")
        if isinstance(fb, str) and fb.strip():
            fb_clean = fb.strip()
            fb_parsed = urlparse(fb_clean)
            if fb_parsed.scheme not in ("http", "https") or not fb_parsed.netloc or fb_parsed.username or fb_parsed.password or fb_parsed.query or fb_parsed.fragment:
                raise ValueError("备用接口地址格式无效")
            entry["fallback_base_url"] = fb_clean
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


_IMAGE_MODEL_TOKENS = (
    "gpt-image", "tt image", "dall-e", "dalle", "flux", "sdxl", "sd3", "stable-diffusion",
    "midjourney", "mj-", "mj_", "seedream", "imagen", "ideogram", "recraft",
    "kolors", "grok-image", "nano-banana", "nanobanana", "kling-image",
    "jimeng", "wanx", "cogview", "hunyuan-image", "qwen-image", "z-image",
    "hidream", "bagel", "playground-v", "auraflow", "pixart", "-image-", "_image_",
)
_LLM_MODEL_TOKENS = (
    "gpt-3", "gpt-4", "gpt-5", "gpt-6", "chatgpt", "claude", "deepseek", "gemini",
    "qwen", "doubao", "glm-", "chatglm", "llama", "mistral", "mixtral",
    "kimi", "moonshot", "ernie", "baichuan", "minimax", "abab", "spark",
    "hunyuan", "grok-", "step-", "command-r", "sonar", "phi-", "gemma",
    "codex", "yi-", "-vl", "-vision", "reasoner", "thinking", "instruct", "chat",
)


def infer_model_kind(model_id, row=None):
    """Heuristically classify a discovered model as 'image', 'llm', or 'unknown'."""
    if isinstance(row, dict):
        if str(row.get("output_type") or "").strip().lower() == "image":
            return "image"
        out_mod = row.get("output_modalities")
        if isinstance(out_mod, list):
            lower_mods = [str(x).strip().lower() for x in out_mod]
            if "image" in lower_mods and "text" not in lower_mods:
                return "image"
        for meta_key in ("type", "mode", "task"):
            val = str(row.get(meta_key) or "").strip().lower()
            if val and any(tok in val for tok in ("image", "img2img", "txt2img")):
                return "image"

    lower = str(model_id or "").strip().lower()
    if not lower:
        return "unknown"
    if any(tok in lower for tok in _IMAGE_MODEL_TOKENS) or lower.endswith(("-image", "_image")):
        return "image"
    if any(tok in lower for tok in _LLM_MODEL_TOKENS) or re.match(r"^o[134](?:-|$)", lower):
        return "llm"
    return "unknown"


_SYNVOW_BUILTIN_MODELS = (
    "gpt-image-2.6-sunburst-ch",
    "gpt-image-2.6-flare-ch",
    "gpt-image-2.6-wd",
    "gpt-image-2-1k-2605",
)


def list_models(base_url, api_key, protocol=None):
    parsed = urlparse(base_url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("请填写有效的 Base URL")
    if not api_key:
        raise ValueError("请先填写 API Key")
    if protocol == "synvow_async":
        return [
            {
                "id": m,
                "name": m,
                "input_modalities": ["image"],
                "output_modalities": ["image"],
                "detected_kind": "image",
            }
            for m in _SYNVOW_BUILTIN_MODELS
        ]
    base = base_url.rstrip("/")
    for suffix in ("/chat/completions", "/responses", "/images/generations", "/images/edits"):
        if base.endswith(suffix):
            base = base[:-len(suffix)]
            break
    response = None
    if protocol == "youkou_async" or "youkou.cc" in base.lower():
        cat_base = base if base.endswith("/v1") else (base + "/v1")
        try:
            cat_resp = request_without_env_proxy(
                "GET",
                cat_base + "/catalog",
                headers={"Authorization": "Bearer " + api_key},
                timeout=(10, 30),
                allow_redirects=False,
            )
            if getattr(cat_resp, "ok", False) and isinstance(cat_resp.json().get("data"), list):
                response = cat_resp
        except Exception:
            response = None
    if response is None:
        response = request_without_env_proxy("GET", base + "/models", headers={"Authorization": "Bearer " + api_key},
                                             timeout=(10, 30), allow_redirects=False)
        if getattr(response, "status_code", 200) in (301, 302, 303, 307, 308, 404) and not base.endswith("/v1"):
            response = request_without_env_proxy("GET", base + "/v1/models", headers={"Authorization": "Bearer " + api_key},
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
        out_modalities = row.get("output_modalities")
        if not isinstance(out_modalities, list) and isinstance(row.get("output_type"), str) and row.get("output_type").strip():
            out_modalities = [row.get("output_type").strip()]
        display = row.get("display_name") if isinstance(row.get("display_name"), str) and row.get("display_name").strip() else row.get("name")
        models.append({
            "id": identifier,
            "name": display if isinstance(display, str) and display.strip() else identifier,
            "input_modalities": modalities if isinstance(modalities, list) else [],
            "output_modalities": out_modalities if isinstance(out_modalities, list) else [],
            "detected_kind": infer_model_kind(identifier, {**row, "output_modalities": out_modalities}),
        })
    if not models:
        raise ValueError("接口返回的模型列表为空")
    return models


def list_models_for_kind(base_url, api_key, kind, protocol=None):
    """Fetch models and separate those matching the requested kind ('llm' or 'image')."""
    all_models = list_models(base_url, api_key, protocol=protocol)
    norm_kind = str(kind or "").strip().lower()
    if norm_kind not in ("llm", "image"):
        return {"models": all_models, "all_models": all_models, "filtered_count": 0}
    matched = [m for m in all_models if m.get("detected_kind") == norm_kind]
    if not matched:
        matched = list(all_models)
    return {
        "models": matched,
        "all_models": all_models,
        "filtered_count": max(0, len(all_models) - len(matched)),
    }


def post_text(api_key, base_url, model, system_prompt, image_urls, user_text, protocol="chat", timeout=90, temperature=None):
    if protocol == "responses":
        content = [{"type": "input_image", "image_url": url} for url in image_urls]
        content.append({"type": "input_text", "text": user_text})
        payload = {"model": model, "input": [{"role": "system", "content": system_prompt}, {"role": "user", "content": content}]}
        if temperature is not None:
            payload["temperature"] = float(temperature)
        url = endpoint(base_url, "/responses")
    else:
        if image_urls:
            content = [{"type": "image_url", "image_url": {"url": url}} for url in image_urls]
            content.append({"type": "text", "text": user_text})
        else:
            content = user_text
        payload = {"model": model, "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": content}]}
        if temperature is not None:
            payload["temperature"] = float(temperature)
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


def _v1_base(base_url):
    base = str(base_url or "").rstrip("/")
    if not base:
        return base
    if base.endswith("/v1"):
        return base
    parsed = urlparse(base)
    if not parsed.path.strip("/"):
        return base + "/v1"
    return base


def _poll_youkou_task(base_url, api_key, task_id, timeout=180):
    api_v1 = _v1_base(base_url)
    if not api_v1.endswith("/v1"):
        api_v1 = api_v1.rstrip("/") + "/v1"
    headers = {"Authorization": "Bearer " + api_key}
    started = time.time()
    deadline = started + timeout
    while time.time() < deadline:
        time.sleep(1.2 if (time.time() - started) < 35 else 2.0)
        try:
            resp = request_without_env_proxy("GET", "{}/tasks/{}".format(api_v1, task_id), headers=headers, timeout=(15, 30))
        except requests.exceptions.RequestException:
            continue
        if not getattr(resp, "ok", False):
            if getattr(resp, "status_code", 500) in (400, 401, 403, 404):
                return {"success": False, "error": "任务查询失败 (HTTP {})".format(resp.status_code)}
            continue
        try:
            tdata = resp.json()
        except ValueError:
            continue
        body = tdata.get("data", tdata) if isinstance(tdata, dict) else {}
        status = str((body.get("status") if isinstance(body, dict) else "") or "").strip().lower()
        if status in ("completed", "succeeded", "done", "success"):
            try:
                cres = request_without_env_proxy("GET", "{}/tasks/{}/content".format(api_v1, task_id), headers=headers, timeout=(15, 60))
                ctype = str((getattr(cres, "headers", None) or {}).get("Content-Type") or "").lower()
                raw_bytes = getattr(cres, "content", b"")
                if getattr(cres, "ok", False) and raw_bytes and ("image/" in ctype or not ctype):
                    b64 = base64.b64encode(raw_bytes).decode("ascii")
                    return {"success": True, "b64": b64, "extension": detect_mime(b64)[0]}
            except requests.exceptions.RequestException:
                pass
            try:
                rres = request_without_env_proxy("GET", "{}/tasks/{}/result".format(api_v1, task_id), headers=headers, timeout=(15, 30))
                return image_result(rres)
            except requests.exceptions.RequestException:
                return {"success": False, "error": "任务已完成但取图失败"}
        if status in ("failed", "error", "cancelled", "canceled"):
            msg = body.get("error") or body.get("message") or status if isinstance(body, dict) else status
            return {"success": False, "error": "生图任务失败: {}".format(str(msg)[:180])}
    return {"success": False, "error": "异步生图轮询超时"}


def _submit_synvow_async(product_image_b64, prompt, api_key, model=None, size="1024x1024",
                         base_url=None, image_b64_list=None, timeout=180):
    api_base = str(base_url or "").rstrip("/")
    if not api_base:
        return {"success": False, "error": "请填写生图接口 Base URL"}
    headers = {"Authorization": "Bearer " + api_key, "Content-Type": "application/json"}
    images_raw = [img for img in (image_b64_list or ([product_image_b64] if product_image_b64 else [])) if img]
    data_uris = [make_data_uri(img) for img in images_raw]

    submit_model = str(model or "gpt-image-2.6-sunburst-ch").strip()
    if submit_model.endswith("-ch") or submit_model.endswith("-ch-t2i"):
        if data_uris:
            if submit_model.endswith("-t2i"):
                submit_model = submit_model[:-4]
            payload = {
                "model": submit_model,
                "prompt": prompt,
                "size": size or "1024x1024",
                "quality": "auto",
                "async": True,
                "response_format": "url",
                "images": [{"image_url": u} for u in data_uris],
            }
        else:
            if not submit_model.endswith("-t2i"):
                submit_model = submit_model + "-t2i"
            payload = {
                "model": submit_model,
                "prompt": prompt,
                "size": size or "1024x1024",
                "quality": "auto",
                "async": True,
                "response_format": "url",
            }
    elif submit_model == "gpt-image-2.6-wd":
        ratio_map = {
            "1024x1024": "1:1", "1024x1360": "3:4", "1360x1024": "4:3",
            "1536x1024": "16:9", "1024x1536": "9:16", "1280x1024": "5:4", "1024x1280": "4:5",
        }
        payload = {
            "model": submit_model,
            "version": "sunburst",
            "prompt": prompt,
            "size": ratio_map.get(str(size or ""), "1:1"),
            "quality": "medium",
        }
        if data_uris:
            payload["image_urls"] = data_uris
    else:
        payload = {
            "model": submit_model,
            "prompt": prompt,
            "size": size or "1024x1024",
            "quality": "auto",
            "async": True,
            "response_format": "url",
        }
        if data_uris:
            payload["images"] = [{"image_url": u} for u in data_uris]

    try:
        resp = request_without_env_proxy(
            "POST", "{}/api/models/image/edit".format(api_base),
            headers=headers, json=payload, params={"async": "true"}, timeout=(20, 60),
        )
    except requests.exceptions.Timeout:
        return {"success": False, "error": "生图提交超时"}
    except requests.exceptions.RequestException:
        return {"success": False, "error": "生图接口连接失败"}

    if not getattr(resp, "ok", False):
        return {"success": False, "error": "生图提交失败 (HTTP {})".format(getattr(resp, "status_code", 500))}
    try:
        data = resp.json()
    except ValueError:
        return {"success": False, "error": "生图接口返回非 JSON"}

    task_id = extract_task_id(data)
    if not task_id:
        return image_result(resp)

    from services.synvow import _extract_urls
    started = time.time()
    deadline = started + timeout
    while time.time() < deadline:
        time.sleep(1.2 if (time.time() - started) < 35 else 2.0)
        try:
            pres = request_without_env_proxy(
                "POST", "{}/api/models/tasks".format(api_base),
                headers=headers, json={"task_id": task_id, "model": submit_model}, timeout=(15, 30),
            )
        except requests.exceptions.RequestException:
            continue
        if not getattr(pres, "ok", False):
            if getattr(pres, "status_code", 500) in (400, 401, 403, 404):
                return {"success": False, "error": "生图轮询失败 (HTTP {})".format(pres.status_code)}
            continue
        try:
            pdata = pres.json()
        except ValueError:
            continue
        df = pdata.get("data", pdata) if isinstance(pdata, dict) else {}
        status = str((df.get("status") if isinstance(df, dict) else "") or "").strip().lower()
        if status in ("success", "succeeded", "completed", "done", "finished", "已完成"):
            urls = _extract_urls(df)
            if urls:
                return {"success": True, "urls": [urls[0]]}
            return {"success": False, "error": "生图任务完成但未返回图片链接"}
        if status in ("failed", "failure", "error", "cancelled", "canceled", "expired", "rejected"):
            msg = df.get("fail_reason") or df.get("message") or df.get("error") or status if isinstance(df, dict) else status
            return {"success": False, "error": "生图任务失败: {}".format(str(msg)[:180])}
    return {"success": False, "error": "生图轮询超时"}


def _normalize_youkou_size(size, model=""):
    raw = str(size or "").strip().lower()
    m = str(model or "").strip().lower()
    if "seedream" in m:
        seedream_map = {
            "1024x1024": "2048x2048",
            "2048x2048": "2048x2048",
            "1536x1024": "2560x1440",
            "1792x1024": "2560x1440",
            "1024x1536": "1440x2560",
            "1024x1792": "1440x2560",
        }
        return seedream_map.get(raw, "auto")
    tt_map = {
        "auto": "auto",
        "1024x1024": "1024x1024",
        "2048x2048": "2048x2048",
        "1024x1360": "768x1024",
        "1360x1024": "1024x768",
        "768x1024": "768x1024",
        "1024x768": "1024x768",
        "1024x1536": "576x1024",
        "1024x1792": "576x1024",
        "576x1024": "576x1024",
        "1536x1024": "1024x576",
        "1792x1024": "1024x576",
        "1024x576": "1024x576",
        "1024x1280": "680x1024",
        "768x1152": "680x1024",
        "680x1024": "680x1024",
        "1280x1024": "1024x680",
        "1152x768": "1024x680",
        "1024x680": "1024x680",
    }
    return tt_map.get(raw, "auto")


def submit_image(product_image_b64, prompt, api_key, model=None, size="1024x1360", base_url=None,
                 image_b64_list=None, protocol="images", fallback_base_url="", **kwargs):
    if not api_key:
        return {"success": False, "error": "请先填写生图接口的 API Key"}
    if protocol == "synvow_async":
        return _submit_synvow_async(
            product_image_b64, prompt, api_key, model=model, size=size,
            base_url=base_url, image_b64_list=image_b64_list,
        )

    images = image_b64_list or ([product_image_b64] if product_image_b64 else [])
    headers = {"Authorization": "Bearer " + api_key}
    eff_size = _normalize_youkou_size(size, model) if (protocol == "youkou_async" or "youkou.cc" in str(base_url or "").lower()) else size
    fields = {"model": model, "prompt": prompt, "n": 1, "size": eff_size}
    bases = [b for b in (base_url, fallback_base_url) if b]

    files = None
    if images:
        try:
            files = []
            for index, image in enumerate(images):
                raw, mime = split_data_uri(image)
                ext = {"image/jpeg": "jpg", "image/webp": "webp"}.get(mime, "png")
                files.append(("image", ("reference_{}.{}".format(index + 1, ext), base64.b64decode(raw, validate=True), mime)))
        except (ValueError, binascii.Error):
            return {"success": False, "error": "参考图 Base64 无效"}

    last_err = None
    for idx, cur_base in enumerate(bases):
        api_base = _v1_base(cur_base) if protocol == "youkou_async" or not urlparse(str(cur_base)).path.strip("/") else cur_base
        try:
            if files is not None:
                response = request_without_env_proxy("POST", endpoint(api_base, "/images/edits"), headers=headers,
                                                     data=fields, files=files, timeout=(30, 180))
            else:
                response = request_without_env_proxy("POST", endpoint(api_base, "/images/generations"), headers=headers,
                                                     json=fields, timeout=(30, 180))
            status_code = getattr(response, "status_code", 200)
            if status_code >= 500 and idx + 1 < len(bases):
                last_err = {"success": False, "error": "生图接口请求失败 (HTTP {})".format(status_code)}
                continue
            if status_code == 202 or protocol == "youkou_async":
                try:
                    payload = response.json()
                except ValueError:
                    return image_result(response)
                task_id = extract_task_id(payload)
                if task_id:
                    return _poll_youkou_task(api_base, api_key, task_id)
                return image_result(response)
            res = image_result(response)
            if not res.get("success") and getattr(response, "ok", False):
                try:
                    payload = response.json()
                    task_id = extract_task_id(payload)
                    if task_id:
                        meta = {"headers": headers, "task_id": task_id, "no_proxy": True}
                        started = time.time()
                        deadline = started + 180
                        while time.time() < deadline:
                            time.sleep(1.2 if (time.time() - started) < 35 else 2.0)
                            polled = poll_t8star(cur_base, meta)
                            if polled is not None:
                                return polled
                        return {"success": False, "error": "生图任务轮询超时"}
                except ValueError:
                    pass
            return res
        except requests.exceptions.Timeout:
            last_err = {"success": False, "error": "生图请求超时，结果状态未知；请先确认后再重试"}
        except requests.exceptions.RequestException:
            last_err = {"success": False, "error": "生图接口连接失败，请检查地址和网络"}
        if idx + 1 < len(bases):
            continue
        return last_err
    return last_err or {"success": False, "error": "生图接口连接失败"}
