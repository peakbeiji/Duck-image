# -*- coding: utf-8 -*-
"""Shared runtime helpers for professional and SPU image generation jobs."""

from __future__ import unicode_literals

import base64
import os
import time

from PIL import Image

import config
from services.base import split_data_uri


def image_dimensions(path):
    try:
        with Image.open(path) as img:
            return {"width": img.width, "height": img.height}
    except Exception:
        return {}


def success_result(url, path=None):
    result = {"success": True, "url": url}
    if path:
        result.update(image_dimensions(path))
    return result


def dedupe_images(images):
    result = []
    seen = set()
    for img in images or []:
        if not img or img in seen:
            continue
        seen.add(img)
        result.append(img)
    return result


def generation_image_list(primary_b64, b64_list):
    return dedupe_images([primary_b64] + list(b64_list or []))


def validate_image_input(image_data):
    if not isinstance(image_data, str):
        return False
    raw, _ = split_data_uri(image_data)
    if not raw:
        return False
    try:
        base64.b64decode(raw, validate=True)
        return True
    except Exception:
        return False


def validate_b64_list(b64_list):
    if not isinstance(b64_list, list):
        raise ValueError("base64_list 格式错误")
    for item in b64_list:
        if item and not validate_image_input(item):
            raise ValueError("base64_list 包含无效图片")


def validate_prompts(prompts, max_prompts):
    if not isinstance(prompts, list):
        raise ValueError("提示词格式错误")
    if not prompts:
        raise ValueError("需要至少一条提示词")
    if any(not isinstance(prompt, str) or not prompt.strip() for prompt in prompts):
        raise ValueError("提示词不能为空且必须是字符串")
    cleaned = [prompt.strip() for prompt in prompts]
    if len(cleaned) > max_prompts:
        raise ValueError("单次最多生成 {0} 张图片".format(max_prompts))
    return cleaned


def resolve_image_provider(provider, is_secondary, image_model, provider_submit_map):
    """Resolve (submit_func, submit_kwargs) for custom or built-in image providers."""
    from services.custom_providers import get_provider, selected_model, submit_image

    custom = get_provider(provider, "image")
    if not isinstance(provider, str) or (provider not in provider_submit_map and not custom):
        raise ValueError("未知生图源")

    if custom:
        submit_func = submit_image
        submit_kwargs = {
            "api_key": custom["api_key"],
            "model": selected_model(custom, image_model),
            "base_url": custom["base_url"],
            "protocol": custom.get("protocol", "images"),
            "fallback_base_url": custom.get("fallback_base_url", ""),
        }
    else:
        submit_normal, submit_secondary, key_attr, model_attr, base_url_attr = provider_submit_map[provider]
        submit_func = submit_secondary if is_secondary else submit_normal
        submit_kwargs = {
            "api_key": getattr(config, key_attr),
            "model": getattr(config, model_attr),
        }
        if base_url_attr:
            submit_kwargs["base_url"] = getattr(config, base_url_attr)

    if provider == "t8star":
        submit_kwargs["no_proxy"] = True
    return submit_func, submit_kwargs


def persist_job(job_store, history_store, job_id):
    job = job_store.get_detail_snapshot(job_id)
    if job:
        history_store.upsert(job_id, job)


def build_base_job_snapshot(job_id, job, default_mode, extra_fields=None):
    if not job:
        return None
    snapshot = {
        "job_id": job_id,
        "status": job.get("status", "unknown"),
        "done": job.get("done", 0),
        "failed": job.get("failed", 0),
        "total": job.get("total", 0),
        "results": list(job.get("results", [])),
        "mode": job.get("mode", default_mode),
        "provider": job.get("provider", ""),
        "image_model": job.get("image_model", ""),
        "prompts": list(job.get("prompts", [])),
        "design_plan": job.get("design_plan") or {},
        "ratio": job.get("ratio", ""),
        "size": job.get("size", ""),
        "lang": job.get("lang", ""),
        "lang_label": job.get("lang_label", ""),
        "country": job.get("country", ""),
        "country_label": job.get("country_label", ""),
        "platform": job.get("platform", ""),
        "platform_label": job.get("platform_label", ""),
        "product_name": job.get("product_name", ""),
        "text_enabled": job.get("text_enabled", True),
        "reference_image_count": job.get("reference_image_count", 0),
        "created_at": job.get("created_at"),
        "completed_at": job.get("completed_at"),
    }
    if extra_fields:
        snapshot.update(extra_fields)
    return snapshot


def record_submission_result(job_store, history_store, job_id, index, meta, file_prefix, generated_folder):
    if not meta or not meta.get("success"):
        job_store.set_result(job_id, index, {
            "success": False,
            "error": (meta or {}).get("error", "submit returned empty"),
        })
    elif "b64" in meta:
        raw = meta["b64"].split(",", 1)[1] if meta["b64"].startswith("data:") else meta["b64"]
        image_data = base64.b64decode(raw)
        ext = meta.get("extension") if meta.get("extension") in {"png", "jpg", "webp"} else "webp"
        filename = "{0}_{1}_{2}.{3}".format(file_prefix, job_id, index, ext)
        filepath = os.path.join(generated_folder, filename)
        with open(filepath, "wb") as f:
            f.write(image_data)
        job_store.set_result(job_id, index, success_result("/generated/{0}".format(filename), filepath))
    elif "urls" in meta and meta["urls"]:
        job_store.set_result(job_id, index, {"success": True, "url": meta["urls"][0]})
    elif "task_id" in meta:
        job_store.add_pending(job_id, {"index": index, "meta": meta})
    else:
        job_store.set_result(job_id, index, {
            "success": False,
            "error": meta.get("error", "submit response missing result metadata"),
        })
    persist_job(job_store, history_store, job_id)


def mark_unfilled_slots_failed(job_store, history_store, job_id, prompt_count, error_message):
    for index in range(prompt_count):
        snapshot = job_store.get_detail_snapshot(job_id) or {}
        results = snapshot.get("results") or []
        if index < len(results) and results[index] is None:
            job_store.set_result(job_id, index, {"success": False, "error": error_message})
            job_store.finish_submission(job_id)
            persist_job(job_store, history_store, job_id)


def poll_mode_job(job_store, history_store, job_id, poll_funcs, file_prefix, generated_folder, timeout_seconds, mode_label, logger):
    job = job_store.get_detail_snapshot(job_id)
    if not job or job.get("status") == "done" or not job.get("pending"):
        return
    poll_func = poll_funcs.get(job.get("provider"))
    if not poll_func:
        for task in job.get("pending", []):
            index = task.get("index")
            if isinstance(index, int) and index >= 0:
                job_store.set_result(job_id, index, {
                    "success": False,
                    "task_failed": True,
                    "error": "任务服务商不可用，无法继续轮询",
                })
        job_store.set_pending_after_poll(job_id, job.get("pending", []), [])
        persist_job(job_store, history_store, job_id)
        return

    still_pending = []
    for task in job.get("pending", []):
        started_at = task.get("created_at") or job.get("created_at") or time.time()
        if time.time() - float(started_at) > timeout_seconds:
            job_store.set_result(job_id, task["index"], {
                "success": False,
                "task_failed": True,
                "error": "任务轮询超时，请重新生成该图",
            })
            continue
        try:
            result = poll_func(task["meta"])
        except Exception as exc:
            logger.warning("%s task poll exception: %s", mode_label, exc)
            result = None

        index = task["index"]
        if result is None or not isinstance(result, dict):
            still_pending.append(task)
        elif result.get("success"):
            if "image_url" in result:
                job_store.set_result(job_id, index, {"success": True, "url": result["image_url"]})
            elif "image_data" in result:
                filename = "{0}_{1}_{2}.webp".format(file_prefix, job_id, index)
                filepath = os.path.join(generated_folder, filename)
                with open(filepath, "wb") as f:
                    f.write(result["image_data"])
                job_store.set_result(job_id, index, success_result("/generated/{0}".format(filename), filepath))
            else:
                still_pending.append(task)
        elif result.get("task_failed") or result.get("success") is False:
            failure = dict(result)
            failure["success"] = False
            failure["task_failed"] = True
            failure.setdefault("error", "任务轮询失败")
            job_store.set_result(job_id, index, failure)
        else:
            still_pending.append(task)

    job_store.set_pending_after_poll(job_id, job.get("pending", []), still_pending)
    persist_job(job_store, history_store, job_id)


def get_mode_job_detail(job_store, history_store, job_id, poll_fn):
    job = job_store.get_detail_snapshot(job_id)
    if job:
        poll_fn(job_id)
        job = job_store.get_detail_snapshot(job_id)
    else:
        job = history_store.get(job_id)
    if not job:
        return None
    job["job_id"] = job_id
    return job


def delete_mode_history(job_store, history_store, job_id):
    with job_store._lock:
        existed_in_memory = job_id in job_store._jobs
        if existed_in_memory:
            del job_store._jobs[job_id]
    return history_store.delete(job_id) or existed_in_memory


def clear_mode_history(job_store, history_store):
    with job_store._lock:
        job_store._jobs.clear()
    history_store.clear()
