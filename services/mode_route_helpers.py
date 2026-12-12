# -*- coding: utf-8 -*-
"""Shared route validation, backend resolution, stitching, and history helpers
for professional and SPU API blueprints."""

from __future__ import unicode_literals

from datetime import datetime, timedelta
from functools import partial
import os
import uuid

from flask import jsonify
from PIL import Image

import config
from services.request_utils import build_image_urls, normalize_analyzer


def json_error(message, status=400, code="route_error", **extra):
    payload = {"error": message, "code": code}
    payload.update({k: v for k, v in extra.items() if v is not None})
    return jsonify(payload), status


def public_exception_message(exc):
    text = str(exc or "").strip()
    if not text:
        return ""
    return text.replace("\n", " ")[:500]


def resolve_llm_backend(analyzer, analyze_fn, model=None):
    """Resolve custom or built-in LLM backend config for design-plan/write-options."""
    from services.custom_providers import get_provider, selected_model

    custom = get_provider(analyzer, "llm")
    if custom:
        return {
            "name": analyzer,
            "analyze_design_plan": partial(analyze_fn, protocol=custom["protocol"]),
            "api_key": custom["api_key"],
            "base_url": custom["base_url"],
            "model": selected_model(custom, model),
        }

    if analyzer == "superbaiss_llm":
        return {
            "name": analyzer,
            "analyze_design_plan": analyze_fn,
            "api_key": config.SUPERBAISS_LLM_API_KEY,
            "base_url": config.SUPERBAISS_LLM_BASE_URL,
            "model": config.SUPERBAISS_LLM_MODEL,
        }
    return {
        "name": "doubao_cp",
        "analyze_design_plan": analyze_fn,
        "api_key": config.DOUBAO_CP_API_KEY,
        "base_url": config.DOUBAO_CP_BASE_URL,
        "model": config.DOUBAO_CP_MODEL,
    }


def validate_analyzer_and_images(data, extra_base64_groups=None):
    """Validate analyzer and image inputs; returns (analyzer, image_urls, error_response)."""
    analyzer = normalize_analyzer(data.get("analyzer"))
    if not analyzer:
        return None, None, json_error(
            "Unsupported analyzer. Use 'doubao_cp' or 'superbaiss_llm'.",
            status=400,
            code="invalid_analyzer",
        )

    try:
        image_urls = build_image_urls(data, extra_base64_groups=extra_base64_groups)
    except ValueError as exc:
        return None, None, json_error(str(exc), status=400, code="invalid_image_input")

    if not image_urls:
        return None, None, json_error(
            "Missing image input. Provide base64 or base64_list.",
            status=400,
            code="missing_image_input",
        )

    return analyzer, image_urls, None


def stitch_generated_images(image_paths, output_filename, generated_folder):
    """Vertically stitch generated images into a single WEBP output."""
    images = []
    for path in image_paths:
        try:
            with Image.open(path) as opened:
                img = opened.convert("RGB") if opened.mode != "RGB" else opened.copy()
            images.append(img)
        except Exception:
            continue
    if not images:
        return None

    target_width = min(img.width for img in images)
    resized = []
    for img in images:
        if img.width != target_width:
            ratio = target_width / img.width
            img = img.resize((target_width, int(img.height * ratio)), Image.LANCZOS)
        resized.append(img)

    total_height = sum(img.height for img in resized)
    stitched = Image.new("RGB", (target_width, total_height), (255, 255, 255))
    y = 0
    for img in resized:
        stitched.paste(img, (0, y))
        y += img.height

    out_path = os.path.join(generated_folder, output_filename)
    stitched.save(out_path, "WEBP", quality=90)
    return out_path


def parse_history_filters(args):
    """Parse standard query parameters for mode history list endpoints."""
    def _clean_arg(name):
        return (args.get(name) or "").strip()

    def _parse_date(name, end_of_day=False):
        value = _clean_arg(name)
        if not value:
            return None
        try:
            dt = datetime.strptime(value, "%Y-%m-%d")
        except ValueError:
            return None
        if end_of_day:
            dt = dt + timedelta(days=1) - timedelta(seconds=1)
        return dt.timestamp()

    filters = {
        "product_name": _clean_arg("product_name"),
        "target": _clean_arg("target"),
        "status": _clean_arg("status").lower(),
        "keyword": _clean_arg("keyword"),
        "created_from": _parse_date("created_from"),
        "created_to": _parse_date("created_to", end_of_day=True),
    }
    return {key: value for key, value in filters.items() if value}


def handle_design_plan(data, mode_label, logger, backend_resolver, extra_info_builder=None, extra_base64_groups=None):
    analyzer, image_urls, error_resp = validate_analyzer_and_images(
        data,
        extra_base64_groups=extra_base64_groups,
    )
    if error_resp is not None:
        return error_resp

    try:
        backend = backend_resolver(analyzer, data.get("analyzer_model"))
    except ImportError:
        logger.warning("%s analyzer service is unavailable: %s", mode_label, analyzer)
        return json_error(
            "{0} analyzer service is unavailable.".format(mode_label),
            status=503,
            code="service_unavailable",
            analyzer=analyzer,
        )

    from services.analysis_presets import merge_extra_info_with_preferences

    base_extra_info = extra_info_builder(data) if extra_info_builder else data.get("extra_info", "")
    extra_info, analysis_temp = merge_extra_info_with_preferences(
        base_extra_info,
        data.get("analysis_preferences"),
        text_enabled=bool(data.get("text_enabled", True)),
    )
    call_kwargs = {
        "image_urls": image_urls,
        "api_key": backend["api_key"],
        "base_url": backend["base_url"],
        "model": backend["model"],
        "ratio": data.get("ratio", "3:4"),
        "platform": data.get("platform", ""),
        "lang": data.get("langLabel") or data.get("lang", ""),
        "mode": data.get("mode", "set"),
        "product_name": data.get("product_name", ""),
        "image_count": data.get("image_count", 6),
        "type_counts": data.get("type_counts") or {},
        "text_enabled": data.get("text_enabled", True),
        "extra_info": extra_info,
    }
    if analysis_temp is not None:
        call_kwargs["temperature"] = analysis_temp
    try:
        plan = backend["analyze_design_plan"](**call_kwargs)
    except Exception as exc:
        logger.exception("%s design-plan failed with %s", mode_label, analyzer)
        detail = public_exception_message(exc)
        message = "Failed to build {0} design plan.".format(mode_label.lower())
        if detail:
            message += " " + detail
        message += " Please retry or switch back to quick mode."
        return json_error(
            message,
            status=502,
            code="design_plan_failed",
            analyzer=analyzer,
        )

    return jsonify({"design_plan": plan, "analyzer": backend["name"]})


def handle_write_options(
        data,
        mode_label,
        logger,
        backend_resolver,
        options_loader,
        extra_base64_groups=None,
        extra_kwargs_builder=None):
    analyzer, image_urls, error_resp = validate_analyzer_and_images(
        data,
        extra_base64_groups=extra_base64_groups,
    )
    if error_resp is not None:
        return error_resp

    try:
        backend = backend_resolver(analyzer, data.get("analyzer_model"))
        generate_write_options = options_loader()
    except ImportError:
        logger.warning("%s write-options service is unavailable: %s", mode_label, analyzer)
        return json_error(
            "{0} write-options service is unavailable.".format(mode_label),
            status=503,
            code="service_unavailable",
            analyzer=analyzer,
        )

    kwargs = {
        "analyzer": backend["name"],
        "image_urls": image_urls,
        "api_key": backend["api_key"],
        "base_url": backend["base_url"],
        "model": backend["model"],
        "platform": data.get("platformLabel") or data.get("platform", ""),
        "lang": data.get("langLabel") or data.get("lang", ""),
        "product_name": data.get("product_name", ""),
        "extra_info": data.get("extra_info", ""),
    }
    if extra_kwargs_builder:
        kwargs.update(extra_kwargs_builder(data))

    try:
        options = generate_write_options(**kwargs)
    except Exception as exc:
        logger.exception("%s write-options failed with %s", mode_label, analyzer)
        detail = public_exception_message(exc)
        message = "Failed to build AI write options."
        if detail:
            message += " " + detail
        return json_error(
            message,
            status=502,
            code="write_options_failed",
            analyzer=analyzer,
        )

    return jsonify({"options": options, "analyzer": backend["name"]})


def handle_copy_check(data, mode_label, logger, checker_loader):
    plan = data.get("design_plan")
    if plan is not None and not isinstance(plan, dict):
        return json_error("Invalid design_plan.", status=400, code="invalid_design_plan")

    prompts = data.get("prompts") or []
    if not isinstance(prompts, list):
        return json_error("prompts must be an array.", status=400, code="invalid_prompts")

    try:
        check_copy = checker_loader()
    except ImportError:
        logger.warning("%s copy checker service is unavailable", mode_label)
        return json_error(
            "{0} copy checker service is unavailable.".format(mode_label),
            status=503,
            code="service_unavailable",
        )

    report = check_copy(
        design_plan=plan,
        prompts=prompts,
        lang=data.get("lang", ""),
        lang_label=data.get("langLabel", ""),
        text_enabled=data.get("text_enabled", True),
    )
    return jsonify(report)


def handle_generate(data, mode_label, error_code, logger, submit_loader):
    try:
        submit_fn = submit_loader()
    except ImportError:
        logger.warning("%s job service is unavailable", mode_label)
        return json_error(
            "{0} job service is unavailable.".format(mode_label),
            status=503,
            code="service_unavailable",
        )

    try:
        result = submit_fn(data)
    except ValueError as exc:
        return json_error(str(exc), status=400, code="invalid_generate_request")
    except Exception:
        logger.exception("%s generate submit failed", mode_label)
        return json_error(
            "Failed to submit {0} generation job.".format(mode_label.lower()),
            status=502,
            code=error_code,
        )

    return jsonify(result)


def handle_stitch(data, generated_folder, filename_prefix, mode_label):
    filenames = data.get("filenames") or []
    if not isinstance(filenames, list) or len(filenames) < 2:
        return json_error(
            "At least two generated images are required.",
            status=400,
            code="invalid_stitch_request",
        )

    image_paths = []
    for filename in filenames:
        filename = str(filename or "")
        if not filename or ".." in filename or "/" in filename or "\\" in filename:
            return json_error(
                "Invalid generated filename.",
                status=400,
                code="invalid_generated_filename",
            )
        path = os.path.join(generated_folder, filename)
        if not os.path.exists(path):
            return json_error(
                "Generated file not found: {0}".format(filename),
                status=404,
                code="generated_file_not_found",
            )
        image_paths.append(path)

    output_filename = "{0}_{1}.webp".format(filename_prefix, uuid.uuid4().hex[:8])
    out = stitch_generated_images(image_paths, output_filename, generated_folder)
    if not out:
        return json_error(
            "Failed to stitch {0} detail image.".format(mode_label.lower()),
            status=500,
            code="stitch_failed",
        )

    return jsonify({"ok": True, "stitched_url": "/generated/{0}".format(output_filename)})


def handle_job_status(job_id, mode_label, logger, snapshot_loader):
    try:
        get_snapshot = snapshot_loader()
    except ImportError:
        logger.warning("%s job service is unavailable", mode_label)
        return json_error(
            "{0} job service is unavailable.".format(mode_label),
            status=503,
            code="service_unavailable",
        )

    job = get_snapshot(job_id)
    if not job:
        return json_error("{0} job not found.".format(mode_label), status=404, code="job_not_found")
    return jsonify(job)


def handle_history_list(args, mode_label, logger, list_loader):
    try:
        list_fn = list_loader()
    except ImportError:
        logger.warning("%s history service is unavailable", mode_label)
        return json_error(
            "{0} history service is unavailable.".format(mode_label),
            status=503,
            code="service_unavailable",
        )

    return jsonify({"items": list_fn(filters=parse_history_filters(args))})


def handle_history_clear(mode_label, logger, clear_loader):
    try:
        clear_fn = clear_loader()
    except ImportError:
        logger.warning("%s history service is unavailable", mode_label)
        return json_error(
            "{0} history service is unavailable.".format(mode_label),
            status=503,
            code="service_unavailable",
        )

    clear_fn()
    return jsonify({"ok": True})


def handle_history_detail(job_id, mode_label, logger, detail_loader):
    try:
        detail_fn = detail_loader()
    except ImportError:
        logger.warning("%s history service is unavailable", mode_label)
        return json_error(
            "{0} history service is unavailable.".format(mode_label),
            status=503,
            code="service_unavailable",
        )

    job = detail_fn(job_id)
    if not job:
        return json_error("{0} job not found.".format(mode_label), status=404, code="job_not_found")
    return jsonify(job)


def handle_rewrite_image(data, mode_label, logger, backend_resolver, normalizer):
    """Rewrite a single image slot in an existing design_plan using the active LLM."""
    import json
    from services.analysis_presets import compile_analysis_preferences
    from services.design_plan_core import parse_design_plan
    from services.doubao_cp import _post_chat

    plan = data.get("design_plan")
    if not isinstance(plan, dict) or not isinstance(plan.get("images"), list) or not plan["images"]:
        return json_error("Missing or invalid design_plan.", status=400, code="invalid_design_plan")

    try:
        image_index = int(data.get("image_index", -1))
    except (TypeError, ValueError):
        image_index = -1
    if image_index < 0 or image_index >= len(plan["images"]):
        return json_error("Invalid image_index.", status=400, code="invalid_image_index")

    analyzer = normalize_analyzer(data.get("analyzer"))
    if not analyzer:
        return json_error(
            "Unsupported analyzer. Use 'doubao_cp' or 'superbaiss_llm'.",
            status=400,
            code="invalid_analyzer",
        )

    try:
        image_urls = build_image_urls(data) if (data.get("base64") or data.get("base64_list") or data.get("image_url")) else []
    except ValueError as exc:
        return json_error(str(exc), status=400, code="invalid_image_input")

    try:
        backend = backend_resolver(analyzer, data.get("analyzer_model"))
    except ImportError:
        logger.warning("%s analyzer service is unavailable: %s", mode_label, analyzer)
        return json_error(
            "{0} analyzer service is unavailable.".format(mode_label),
            status=503,
            code="service_unavailable",
            analyzer=analyzer,
        )

    target_image = plan["images"][image_index]
    direction = str(data.get("direction") or "").strip()
    text_enabled = bool(data.get("text_enabled", True))
    pref_directive, pref_temp = compile_analysis_preferences(
        data.get("analysis_preferences"),
        text_enabled=text_enabled,
    )
    lang = str(data.get("langLabel") or data.get("lang") or "中文").strip()

    system_prompt = (
        "你是专业电商视觉策划师。请在不破坏整套视觉统一性的前提下，为指定的一张图重新设计更有画面感、更具体可执行的单图方案。"
        "必须严格输出单个 JSON 对象，不要 Markdown 或解释。字段包含："
        "title, image_type, description, primary_message, evidence_source, must_not_claim, design_content, detail_modules, text_content(headline, subtitle, body)。"
        "除 text_content 外全部使用简体中文；design_content 写清机位景别、主光源、背景材质、空间层次与商业信息层。"
        + (" text_content 使用目标语言「{0}」。".format(lang) if text_enabled else " 文字开关关闭，text_content 全部留空字符串。")
    )
    user_lines = [
        "整体视觉规范：{0}".format(plan.get("design_specs", "")),
        "当前第 {0} 张原方案：{1}".format(image_index + 1, json.dumps(target_image, ensure_ascii=False)),
        "重绘要求：{0}".format(direction or "请换一种更有视觉层次、构图更出片、与原方案不同角度的商业画面设计，保持商品本体真实不变。"),
    ]
    if pref_directive:
        user_lines.append(pref_directive)
    user_text = "\n\n".join(user_lines)

    try:
        from services.custom_providers import get_provider, post_text
        custom = get_provider(analyzer, "llm")
        if custom:
            raw_text = post_text(
                backend["api_key"],
                backend["base_url"],
                backend["model"],
                system_prompt,
                image_urls,
                user_text,
                protocol=custom["protocol"],
                temperature=0.65 if pref_temp is None else max(float(pref_temp), 0.55),
            )
        else:
            raw_text = _post_chat(
                backend["api_key"],
                backend["base_url"],
                backend["model"],
                system_prompt,
                image_urls,
                user_text,
                temperature=0.65 if pref_temp is None else max(float(pref_temp), 0.55),
            )
        parsed = parse_design_plan(raw_text)
        rewritten = parsed["images"][0] if isinstance(parsed.get("images"), list) and parsed["images"] else parsed
        updated_plan = dict(plan)
        updated_images = list(plan["images"])
        updated_images[image_index] = rewritten
        updated_plan["images"] = updated_images
        normalized = normalizer(
            updated_plan,
            image_count=len(updated_images),
            text_enabled=text_enabled,
            mode=data.get("mode", "set"),
        )
        return jsonify({
            "ok": True,
            "image_index": image_index,
            "image": normalized["images"][image_index],
            "design_plan": normalized,
        })
    except Exception as exc:
        logger.exception("%s rewrite-image failed with %s", mode_label, analyzer)
        detail = public_exception_message(exc)
        return json_error(
            "单图思路重写失败。" + ((" " + detail) if detail else ""),
            status=502,
            code="rewrite_image_failed",
            analyzer=analyzer,
        )


def handle_history_delete(job_id, mode_label, logger, delete_loader):
    try:
        delete_fn = delete_loader()
    except ImportError:
        logger.warning("%s history service is unavailable", mode_label)
        return json_error(
            "{0} history service is unavailable.".format(mode_label),
            status=503,
            code="service_unavailable",
        )

    return jsonify({"ok": delete_fn(job_id)})
