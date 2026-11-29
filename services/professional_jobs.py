# -*- coding: utf-8 -*-
"""Independent professional-mode generation jobs built on services.mode_job_runtime."""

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
from services.professional_history import professional_history
from services.synvow import poll as synvow_poll, submit as synvow_submit, submit_secondary as synvow_submit_secondary
from services.t8star import poll as t8star_poll, submit as t8star_submit, submit_secondary as t8star_submit_secondary


logger = logging.getLogger(__name__)

MAX_PROFESSIONAL_PROMPTS = 30
TASK_POLL_TIMEOUT_SECONDS = 30 * 60
GENERATED_FOLDER = os.path.join(config.WRITABLE_DIR, "generated")
os.makedirs(GENERATED_FOLDER, exist_ok=True)

professional_jobs = JobManager()
for _job_id, _job in professional_history.active_jobs():
    professional_jobs.load(_job_id, _job)

PROVIDER_SUBMIT = {
    "t8star": (t8star_submit, t8star_submit_secondary, "T8STAR_API_KEY", "T8STAR_MODEL", "T8STAR_BASE_URL"),
    "synvow": (synvow_submit, synvow_submit_secondary, "SYNVOW_API_KEY", "SYNVOW_MODEL", "SYNVOW_BASE_URL"),
}

POLL_FUNCS = {
    "t8star": t8star_poll,
    "synvow": synvow_poll,
}


def _persist_professional_job(job_id):
    persist_job(professional_jobs, professional_history, job_id)


def _snapshot_from_job(job_id, job):
    return build_base_job_snapshot(job_id, job, default_mode="professional")


def _record_submission_result(job_id, index, meta):
    record_submission_result(
        professional_jobs,
        professional_history,
        job_id,
        index,
        meta,
        file_prefix="professional",
        generated_folder=GENERATED_FOLDER,
    )


def _submit_professional_generation_job(job_id, prompts, b64, generation_images, provider, is_secondary,
                                        submit_func, submit_kwargs, size, prompt_prefix):
    synvow_image_urls = []
    try:
        if not is_secondary and provider == "synvow":
            from services.synvow import _upload_images
            synvow_image_urls = _upload_images(
                config.SYNVOW_API_KEY,
                generation_images,
                base_url=config.SYNVOW_BASE_URL,
            )
            if synvow_image_urls is None:
                raise RuntimeError("SynVow参考图片上传失败，已取消生成以避免丢失参考图")

        def submit_one(index, prompt):
            full_prompt = "{0} {1}".format(prompt_prefix, prompt) if prompt_prefix else prompt
            if is_secondary:
                return submit_func(b64, full_prompt, size=size, **submit_kwargs)
            if provider == "synvow" and synvow_image_urls:
                return submit_func(b64, full_prompt, size=size, image_urls=synvow_image_urls, **submit_kwargs)
            return submit_func(b64, full_prompt, size=size, image_b64_list=generation_images, **submit_kwargs)

        submit_workers = 1 if (provider == "t8star" and len(generation_images) > 1) else len(prompts)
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
                    logger.warning("Professional task submit exception: %s", exc)
                    meta = {"success": False, "error": str(exc)}
                _record_submission_result(job_id, index, meta)
                professional_jobs.finish_submission(job_id)
                _persist_professional_job(job_id)
    except Exception as exc:
        logger.exception("Professional submission worker error for job %s: %s", job_id, exc)
        mark_unfilled_slots_failed(professional_jobs, professional_history, job_id, len(prompts), str(exc))


def _build_prompt_prefix(data, size):
    lang = data.get("lang", "")
    lang_label = data.get("langLabel", "")
    text_enabled = data.get("text_enabled", True)
    prefix_parts = ["专业模式生图任务"]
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
    prefix_parts.append("严格结合专业模式提示词完整内容生成")
    return "。".join(prefix_parts)


def submit_professional_generation(data):
    b64 = data.get("base64", "")
    b64_list = data.get("base64_list") or []
    size = data.get("size", "1024x1360")
    provider = data.get("provider", "synvow")

    if not b64:
        raise ValueError("需要上传图片")
    if not _validate_image_input(b64):
        raise ValueError("base64 图片格式错误")
    validate_b64_list(b64_list)
    prompts = validate_prompts(data.get("prompts", []), MAX_PROFESSIONAL_PROMPTS)

    is_secondary = data.get("is_secondary_edit", False)
    submit_func, submit_kwargs = resolve_image_provider(
        provider,
        is_secondary,
        data.get("image_model"),
        PROVIDER_SUBMIT,
    )

    generation_images = _generation_image_list(b64, b64_list)
    total = len(prompts)
    job_id = "professional_{0}".format(uuid.uuid4().hex[:12])
    professional_jobs.create(
        job_id,
        status="generating",
        results=[None] * total,
        pending=[],
        provider=provider,
        image_model=submit_kwargs["model"],
        mode="professional",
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
        size=size,
        text_enabled=data.get("text_enabled", True),
        reference_image_count=len(generation_images),
        created_at=time.time(),
        done=0,
        failed=0,
        submitting=total,
        total=total,
    )
    _persist_professional_job(job_id)

    threading.Thread(
        target=_submit_professional_generation_job,
        args=(
            job_id,
            prompts[:total],
            b64,
            generation_images,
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


def poll_professional_job(job_id):
    poll_mode_job(
        professional_jobs,
        professional_history,
        job_id,
        POLL_FUNCS,
        file_prefix="professional",
        generated_folder=GENERATED_FOLDER,
        timeout_seconds=TASK_POLL_TIMEOUT_SECONDS,
        mode_label="Professional",
        logger=logger,
    )


def get_professional_job_snapshot(job_id):
    professional_jobs.cleanup_expired()
    if not professional_jobs.get_detail_snapshot(job_id):
        return _snapshot_from_job(job_id, professional_history.get(job_id))
    poll_professional_job(job_id)
    return _snapshot_from_job(job_id, professional_jobs.get_detail_snapshot(job_id))


def get_professional_job_detail(job_id):
    return get_mode_job_detail(professional_jobs, professional_history, job_id, poll_professional_job)


def list_professional_history(filters=None):
    return professional_history.list(filters=filters)


def delete_professional_history(job_id):
    return delete_mode_history(professional_jobs, professional_history, job_id)


def clear_professional_history():
    clear_mode_history(professional_jobs, professional_history)
