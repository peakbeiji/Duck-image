# -*- coding: utf-8 -*-
"""Independent SPU-mode generation jobs built on services.mode_job_runtime."""

from __future__ import unicode_literals

import logging
import os
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed

import config
from services.job_manager import JobManager
from services.mode_job_runtime import (
    build_base_job_snapshot,
    clear_mode_history,
    dedupe_images as _dedupe_images,
    delete_mode_history,
    generation_image_list as _generation_image_list,
    get_mode_job_detail,
    mark_unfilled_slots_failed,
    persist_job,
    poll_mode_job,
    record_submission_result,
    resolve_image_provider,
    validate_b64_list,
    validate_image_input as _validate_image_input,
    validate_prompts,
)
from services.spu_design_plan import normalize_spu_skus
from services.spu_history import spu_history
from services.synvow import poll as synvow_poll, submit as synvow_submit, submit_secondary as synvow_submit_secondary
from services.t8star import poll as t8star_poll, submit as t8star_submit, submit_secondary as t8star_submit_secondary


logger = logging.getLogger(__name__)

MAX_SPU_PROMPTS = 30
TASK_POLL_TIMEOUT_SECONDS = 30 * 60
GENERATED_FOLDER = os.path.join(config.WRITABLE_DIR, "generated")
os.makedirs(GENERATED_FOLDER, exist_ok=True)

spu_jobs = JobManager()
for _job_id, _job in spu_history.active_jobs():
    spu_jobs.load(_job_id, _job)

PROVIDER_SUBMIT = {
    "t8star": (t8star_submit, t8star_submit_secondary, "T8STAR_API_KEY", "T8STAR_MODEL", "T8STAR_BASE_URL"),
    "synvow": (synvow_submit, synvow_submit_secondary, "SYNVOW_API_KEY", "SYNVOW_MODEL", "SYNVOW_BASE_URL"),
}

POLL_FUNCS = {
    "t8star": t8star_poll,
    "synvow": synvow_poll,
}


def _normalize_sku_images(value, include_base64=False):
    if not isinstance(value, list):
        return []
    normalized = []
    for index, item in enumerate(value, 1):
        if not isinstance(item, dict):
            continue
        images = item.get("base64_list") or []
        if not isinstance(images, list):
            images = []
        valid_images = [img for img in images if img and _validate_image_input(img)]
        entry = {
            "sku_id": str(item.get("sku_id") or "sku_{0}".format(index)),
            "sku_label": str(item.get("sku_label") or "SKU {0}".format(index)),
            "sku_delta": str(item.get("sku_delta") or item.get("sku_label") or "SKU {0}".format(index)),
            "image_names": [str(name) for name in (item.get("image_names") or []) if str(name or "").strip()],
            "image_count": len(valid_images),
        }
        if include_base64:
            entry["base64_list"] = valid_images
        normalized.append(entry)
    return normalized


def _flatten_sku_image_b64(sku_images):
    images = []
    for group in sku_images or []:
        if isinstance(group, dict):
            images.extend(group.get("base64_list") or [])
    return images


def _sku_image_map(sku_images):
    result = {}
    for group in sku_images or []:
        if not isinstance(group, dict):
            continue
        sku_id = str(group.get("sku_id") or "").strip()
        images = [img for img in (group.get("base64_list") or []) if img]
        if sku_id and images:
            result[sku_id] = images
    return result


def _prompt_indexes_from_group(group):
    indexes = group.get("prompt_indexes")
    if isinstance(indexes, list):
        return indexes
    try:
        start = int(group.get("prompt_start") or 0)
        count = int(group.get("prompt_count") or 0)
    except (TypeError, ValueError):
        return []
    return list(range(start, start + max(count, 0)))


def _prompt_sku_map(prompt_groups):
    result = {}
    for group in prompt_groups or []:
        if not isinstance(group, dict):
            continue
        sku_id = str(group.get("sku_id") or "").strip()
        if not sku_id:
            continue
        for index in _prompt_indexes_from_group(group):
            try:
                result[int(index)] = sku_id
            except (TypeError, ValueError):
                continue
    return result


def _validate_prompt_groups(prompt_groups, prompts, skus, sku_images):
    total = len(prompts)
    sku_ids = {str(sku.get("sku_id") or "").strip() for sku in skus or [] if str(sku.get("sku_id") or "").strip()}
    sku_image_ids = {
        str(group.get("sku_id") or "").strip()
        for group in sku_images or []
        if isinstance(group, dict) and str(group.get("sku_id") or "").strip() and group.get("image_count", 0)
    }
    requires_groups = len(sku_ids) > 1 or bool(sku_image_ids)
    if not requires_groups:
        return {}
    if not isinstance(prompt_groups, list) or not prompt_groups:
        raise ValueError("SPU 生图需要传入 prompt_groups，用于绑定每条 prompt 所属 SKU")

    assignments = {}
    group_sku_ids = set()
    for group in prompt_groups:
        if not isinstance(group, dict):
            raise ValueError("prompt_groups items must be objects")
        sku_id = str(group.get("sku_id") or "").strip()
        if not sku_id:
            raise ValueError("prompt_groups 中每组都必须包含 sku_id")
        if sku_ids and sku_id not in sku_ids:
            raise ValueError("prompt_groups 包含未知 sku_id: {0}".format(sku_id))
        group_sku_ids.add(sku_id)

        indexes = _prompt_indexes_from_group(group)
        if not indexes:
            raise ValueError("prompt_groups[{0}] 缺少 prompt_indexes 或 prompt_count".format(sku_id))
        for raw_index in indexes:
            try:
                index = int(raw_index)
            except (TypeError, ValueError):
                raise ValueError("prompt_groups[{0}] 包含无效 prompt index".format(sku_id))
            if index < 0 or index >= total:
                raise ValueError("prompt_groups[{0}] 的 prompt index 越界: {1}".format(sku_id, index))
            if index in assignments:
                raise ValueError("prompt index {0} 被多个 SKU 重复绑定".format(index))
            assignments[index] = sku_id

    missing = [index for index in range(total) if index not in assignments]
    if missing:
        raise ValueError("prompt_groups 未覆盖所有 prompts，缺少 index: {0}".format(",".join(str(i) for i in missing)))

    unmatched_image_skus = sku_image_ids - group_sku_ids
    if unmatched_image_skus:
        raise ValueError("sku_images 中存在无法匹配 prompt_groups 的 sku_id: {0}".format(",".join(sorted(unmatched_image_skus))))
    return assignments


def _reference_images_for_prompt(index, fallback_b64, public_images, prompt_to_sku, sku_images_by_id):
    sku_id = prompt_to_sku.get(index)
    sku_images = sku_images_by_id.get(sku_id, []) if sku_id else []
    if sku_images:
        other_sku_images = set()
        for other_sku_id, images in sku_images_by_id.items():
            if other_sku_id != sku_id:
                other_sku_images.update(images or [])
        public_style_images = [img for img in (public_images or []) if img not in other_sku_images]
        return _dedupe_images(list(sku_images) + public_style_images)
    return _dedupe_images(list(public_images or []) + ([fallback_b64] if fallback_b64 else []))


def _build_reference_manifest(public_images, sku_images, prompt_groups, prompt_count):
    prompt_to_sku = _prompt_sku_map(prompt_groups)
    sku_reference_counts = {}
    for group in sku_images or []:
        if not isinstance(group, dict):
            continue
        sku_id = str(group.get("sku_id") or "").strip()
        if sku_id:
            sku_reference_counts[sku_id] = int(group.get("image_count") or 0)

    return {
        "public_reference_role": "SPU-level style, material mood, background direction, lighting atmosphere, and broad series reference only",
        "sku_reference_role": "Current SKU subject truth and hard SKU-content reference; not an automatic layout template",
        "layout_source_role": "Layout must come from design_plan, SPU visual master, and current image slot lock",
        "public_reference_count": len(public_images or []),
        "sku_references": [
            {
                "sku_id": group.get("sku_id", ""),
                "sku_label": group.get("sku_label", ""),
                "image_count": int(group.get("image_count") or 0),
                "image_names": list(group.get("image_names") or []),
            }
            for group in sku_images or []
            if isinstance(group, dict)
        ],
        "prompt_references": [
            {
                "prompt_index": index,
                "sku_id": prompt_to_sku.get(index, ""),
                "uses_sku_reference": bool(sku_reference_counts.get(prompt_to_sku.get(index, ""), 0)),
                "uses_public_reference": bool(public_images),
            }
            for index in range(prompt_count)
        ],
        "conflict_rule": "When public references conflict with current SKU references, follow the current SKU reference.",
    }


def _persist_spu_job(job_id):
    persist_job(spu_jobs, spu_history, job_id)


def _snapshot_from_job(job_id, job):
    if not job:
        return None
    return build_base_job_snapshot(
        job_id,
        job,
        default_mode="spu",
        extra_fields={
            "spu_id": job.get("spu_id", ""),
            "sku_image_policy": job.get("sku_image_policy", ""),
            "sku_reference_note": job.get("sku_reference_note", ""),
            "skus": list(job.get("skus", [])),
            "sku_images": list(job.get("sku_images", [])),
            "prompt_groups": list(job.get("prompt_groups", [])),
            "reference_manifest": job.get("reference_manifest") or {},
        },
    )


def _record_submission_result(job_id, index, meta):
    record_submission_result(
        spu_jobs,
        spu_history,
        job_id,
        index,
        meta,
        file_prefix="spu",
        generated_folder=GENERATED_FOLDER,
    )


def _submit_spu_generation_job(job_id, prompts, b64, public_images, sku_images_for_generation,
                               prompt_groups, provider, is_secondary, submit_func,
                               submit_kwargs, size, prompt_prefix):
    synvow_image_url_cache = {}
    synvow_upload_lock = threading.Lock()
    prompt_to_sku = _prompt_sku_map(prompt_groups)
    sku_images_by_id = _sku_image_map(sku_images_for_generation)

    def reference_images(index):
        return _reference_images_for_prompt(index, b64, public_images, prompt_to_sku, sku_images_by_id)

    try:
        def synvow_urls_for(images):
            key = tuple(images or [])
            with synvow_upload_lock:
                if key in synvow_image_url_cache:
                    return synvow_image_url_cache[key]
                from services.synvow import _upload_images
                urls = _upload_images(
                    config.SYNVOW_API_KEY,
                    images,
                    base_url=config.SYNVOW_BASE_URL,
                )
                synvow_image_url_cache[key] = urls
                return urls

        def submit_one(index, prompt):
            full_prompt = "{0} {1}".format(prompt_prefix, prompt) if prompt_prefix else prompt
            images = reference_images(index)
            primary = images[0] if images else b64
            if is_secondary:
                return submit_func(primary, full_prompt, size=size, **submit_kwargs)
            if provider == "synvow":
                synvow_image_urls = synvow_urls_for(images)
                if synvow_image_urls is None:
                    return {"success": False, "error": "SynVow参考图片上传失败，已取消生成以避免丢失参考图"}
                if synvow_image_urls:
                    return submit_func(primary, full_prompt, size=size, image_urls=synvow_image_urls, **submit_kwargs)
            return submit_func(primary, full_prompt, size=size, image_b64_list=images, **submit_kwargs)

        max_reference_count = max([len(reference_images(index)) for index in range(len(prompts))] or [1])
        submit_workers = 1 if (provider == "t8star" and max_reference_count > 1) else len(prompts)
        with ThreadPoolExecutor(max_workers=max(1, submit_workers)) as ex:
            futures = {
                ex.submit(submit_one, index, prompt): index
                for index, prompt in enumerate(prompts)
            }
            for future in as_completed(futures):
                index = futures[future]
                try:
                    meta = future.result()
                except Exception as exc:
                    logger.warning("Spu task submit exception: %s", exc)
                    meta = {"success": False, "error": str(exc)}
                _record_submission_result(job_id, index, meta)
                spu_jobs.finish_submission(job_id)
                _persist_spu_job(job_id)
    except Exception as exc:
        logger.exception("Spu submission worker error for job %s: %s", job_id, exc)
        mark_unfilled_slots_failed(spu_jobs, spu_history, job_id, len(prompts), str(exc))


def _build_prompt_prefix(data, size):
    lang = data.get("lang", "")
    lang_label = data.get("langLabel", "")
    text_enabled = data.get("text_enabled", True)
    prefix_parts = ["SPU模式生图任务", "同一SPU共享视觉母版，仅SKU自身差异允许变化"]
    if data.get("spu_id"):
        prefix_parts.append("SPU：{0}".format(data.get("spu_id")))
    if data.get("sku_image_policy"):
        prefix_parts.append("SKU image policy: {0}".format(data.get("sku_image_policy")))
    if data.get("sku_reference_note"):
        prefix_parts.append("SKU reference note: {0}".format(data.get("sku_reference_note")))
    if data.get("product_name"):
        prefix_parts.append("产品：{0}".format(data.get("product_name")))
    if data.get("platformLabel") or data.get("platform"):
        prefix_parts.append("目标平台：{0}".format(data.get("platformLabel") or data.get("platform")))
    if data.get("countryLabel") or data.get("country"):
        prefix_parts.append("目标国家：{0}".format(data.get("countryLabel") or data.get("country")))
    if lang_label or lang:
        if text_enabled:
            prefix_parts.append("图片中所有可读文字统一使用{0}".format(lang_label or lang))
        else:
            prefix_parts.append("视觉风格适配{0}目标市场".format(lang_label or lang))
    if data.get("ratio"):
        prefix_parts.append("图片比例：{0}，输出尺寸参考：{1}".format(data.get("ratio"), size))
    if not text_enabled:
        prefix_parts.append("不新增营销文案、标题、参数、价格、水印或伪文字，参考图中的商品本体标识按原样保留")
    prefix_parts.append("公共参考图只用于提取系列结构、尺寸、材质、文字和信息层，不得覆盖当前SKU专属图的颜色、款式和外观蓝图")
    prefix_parts.append("当前SKU专属参考图是本次生成的主要商品蓝图；若公共图与SKU图冲突，必须以当前SKU专属图为准")
    prefix_parts.append("严格结合SPU模式提示词完整内容生成")
    return "。".join(prefix_parts)


def submit_spu_generation(data):
    b64 = data.get("base64", "")
    b64_list = data.get("base64_list") or []
    size = data.get("size", "1024x1360")
    provider = data.get("provider", "synvow")
    skus = normalize_spu_skus(data.get("skus") or [])
    sku_images_for_generation = _normalize_sku_images(data.get("sku_images") or [], include_base64=True)
    sku_images_for_history = _normalize_sku_images(data.get("sku_images") or [], include_base64=False)
    prompt_groups = data.get("prompt_groups") if isinstance(data.get("prompt_groups"), list) else []
    sku_b64_flat = _flatten_sku_image_b64(sku_images_for_generation)

    if not b64 and not sku_b64_flat:
        raise ValueError("需要上传图片")
    if b64 and not _validate_image_input(b64):
        raise ValueError("base64 图片格式错误")
    validate_b64_list(b64_list)
    prompts = validate_prompts(data.get("prompts", []), MAX_SPU_PROMPTS)
    _validate_prompt_groups(prompt_groups, prompts, skus, sku_images_for_history)

    is_secondary = data.get("is_secondary_edit", False)
    submit_func, submit_kwargs = resolve_image_provider(
        provider,
        is_secondary,
        data.get("image_model"),
        PROVIDER_SUBMIT,
    )

    base64_is_public = data.get("base64_is_public_reference", True)
    public_primary = b64 if base64_is_public else ""
    public_images = _generation_image_list(public_primary, b64_list)
    fallback_b64 = b64 or (sku_b64_flat[0] if sku_b64_flat else "")
    all_reference_images = _dedupe_images(public_images + sku_b64_flat)
    total = len(prompts)
    reference_manifest = _build_reference_manifest(public_images, sku_images_for_history, prompt_groups, total)
    job_id = "spu_{0}".format(uuid.uuid4().hex[:12])
    spu_jobs.create(
        job_id,
        status="generating",
        results=[None] * total,
        pending=[],
        provider=provider,
        image_model=submit_kwargs["model"],
        mode="spu",
        prompts=prompts,
        design_plan=data.get("design_plan") if isinstance(data.get("design_plan"), dict) else {},
        platform=data.get("platform", ""),
        platform_label=data.get("platformLabel", ""),
        country=data.get("country", ""),
        country_label=data.get("countryLabel", ""),
        lang=data.get("lang", ""),
        lang_label=data.get("langLabel", ""),
        ratio=data.get("ratio", ""),
        product_name=data.get("product_name", ""),
        spu_id=data.get("spu_id", ""),
        sku_image_policy=data.get("sku_image_policy", ""),
        sku_reference_note=data.get("sku_reference_note", ""),
        skus=skus,
        sku_images=sku_images_for_history,
        prompt_groups=prompt_groups,
        size=size,
        text_enabled=data.get("text_enabled", True),
        reference_image_count=len(all_reference_images),
        reference_manifest=reference_manifest,
        created_at=time.time(),
        done=0,
        failed=0,
        submitting=total,
        total=total,
    )
    _persist_spu_job(job_id)

    threading.Thread(
        target=_submit_spu_generation_job,
        args=(
            job_id,
            prompts[:total],
            fallback_b64,
            public_images,
            sku_images_for_generation,
            prompt_groups,
            provider,
            is_secondary,
            submit_func,
            submit_kwargs,
            size,
            _build_prompt_prefix(data, size),
        ),
        daemon=True,
    ).start()
    return {"job_id": job_id, "total": total, "status": "queued"}


def poll_spu_job(job_id):
    poll_mode_job(
        spu_jobs,
        spu_history,
        job_id,
        POLL_FUNCS,
        file_prefix="spu",
        generated_folder=GENERATED_FOLDER,
        timeout_seconds=TASK_POLL_TIMEOUT_SECONDS,
        mode_label="Spu",
        logger=logger,
    )


def get_spu_job_snapshot(job_id):
    spu_jobs.cleanup_expired()
    if not spu_jobs.get_detail_snapshot(job_id):
        return _snapshot_from_job(job_id, spu_history.get(job_id))
    poll_spu_job(job_id)
    return _snapshot_from_job(job_id, spu_jobs.get_detail_snapshot(job_id))


def get_spu_job_detail(job_id):
    return get_mode_job_detail(spu_jobs, spu_history, job_id, poll_spu_job)


def list_spu_history(filters=None):
    items_by_id = {
        item.get("job_id"): item
        for item in spu_history.list(filters=filters)
        if item.get("job_id")
    }
    with spu_jobs._lock:
        memory_jobs = [
            (job_id, job.copy())
            for job_id, job in spu_jobs._jobs.items()
        ]
    for job_id, job in memory_jobs:
        if spu_history.matches_filters(job_id, job, filters):
            items_by_id[job_id] = spu_history.summary_item(job_id, job)
    return sorted(items_by_id.values(), key=lambda x: x.get("created_at") or 0, reverse=True)


def delete_spu_history(job_id):
    return delete_mode_history(spu_jobs, spu_history, job_id)


def clear_spu_history():
    clear_mode_history(spu_jobs, spu_history)
