"""SPU mode API routes.

Thin Blueprint delegating shared validation, backend resolution, stitching,
and history boilerplate to services.mode_route_helpers.
"""

import logging
import os

from flask import Blueprint, jsonify, request

import config
from services.mode_route_helpers import (
    handle_copy_check,
    handle_design_plan,
    handle_generate,
    handle_history_clear,
    handle_history_delete,
    handle_history_detail,
    handle_history_list,
    handle_job_status,
    handle_rewrite_image,
    handle_stitch,
    handle_write_options,
    json_error,
    resolve_llm_backend,
)
from services.request_utils import get_json_object


logger = logging.getLogger(__name__)

spu_bp = Blueprint("spu", __name__, url_prefix="/api/spu")
GENERATED_FOLDER = os.path.join(config.WRITABLE_DIR, "generated")
os.makedirs(GENERATED_FOLDER, exist_ok=True)


def _spu_backend(analyzer, model=None):
    from services.spu_doubao_cp import analyze_design_plan

    return resolve_llm_backend(analyzer, analyze_design_plan, model=model)


def _spu_context_extra(data):
    from services.spu_design_plan import normalize_spu_skus

    parts = []
    spu_id = str(data.get("spu_id") or "").strip()
    if spu_id:
        parts.append("SPU ID: {0}".format(spu_id))
    skus = normalize_spu_skus(data.get("skus") or [])
    if skus:
        sku_lines = []
        for sku in skus:
            facts = sku.get("critical_facts") or {}
            fact_text = ""
            if facts.get("package_quantity"):
                fact_text = "; locked package quantity: {0}".format(facts.get("package_quantity"))
            sku_lines.append("{0}: {1}{2}".format(
                sku.get("sku_label") or sku.get("sku_id"),
                sku.get("sku_delta") or "",
                fact_text,
            ))
        parts.append("SKU list and SKU-level differences: " + " | ".join(sku_lines))
    if data.get("sku_image_policy"):
        parts.append("SKU image policy: {0}".format(data.get("sku_image_policy")))
    if data.get("sku_reference_note"):
        parts.append("SKU reference note: {0}".format(data.get("sku_reference_note")))
    base = str(data.get("extra_info") or "").strip()
    if base and parts:
        return base + "\n" + "\n".join(parts)
    if parts:
        return "\n".join(parts)
    return base


@spu_bp.route("/design-plan", methods=["POST"])
def design_plan():
    data = get_json_object(request, silent=True)
    return handle_design_plan(
        data=data,
        mode_label="Spu",
        logger=logger,
        backend_resolver=_spu_backend,
        extra_info_builder=_spu_context_extra,
        extra_base64_groups=data.get("sku_images") or [],
    )


@spu_bp.route("/write-options", methods=["POST"])
def write_options():
    data = get_json_object(request, silent=True)

    def _load_options():
        from services.spu_write_options import generate_write_options
        return generate_write_options

    def _spu_option_kwargs(payload):
        return {
            "spu_id": payload.get("spu_id", ""),
            "skus": payload.get("skus") or [],
            "sku_image_policy": payload.get("sku_image_policy", ""),
            "sku_reference_note": payload.get("sku_reference_note", ""),
        }

    return handle_write_options(
        data=data,
        mode_label="Spu",
        logger=logger,
        backend_resolver=_spu_backend,
        options_loader=_load_options,
        extra_base64_groups=data.get("sku_images") or [],
        extra_kwargs_builder=_spu_option_kwargs,
    )


@spu_bp.route("/rewrite-image", methods=["POST"])
def rewrite_image():
    from services.spu_design_plan import normalize_design_plan
    return handle_rewrite_image(
        data=get_json_object(request, silent=True),
        mode_label="Spu",
        logger=logger,
        backend_resolver=_spu_backend,
        normalizer=normalize_design_plan,
    )


@spu_bp.route("/prompts", methods=["POST"])
def prompts():
    data = get_json_object(request, silent=True)
    plan = data.get("design_plan")
    if not isinstance(plan, dict):
        return json_error(
            "Missing or invalid design_plan.",
            status=400,
            code="invalid_design_plan",
        )

    try:
        from services.spu_design_plan import normalize_spu_skus
        from services.spu_prompt_builder import (
            build_generation_prompts_from_plan,
            build_spu_prompt_groups_from_plan,
        )
    except ImportError:
        logger.warning("Spu prompt builder service is unavailable")
        return json_error(
            "Spu prompt builder service is unavailable.",
            status=503,
            code="service_unavailable",
        )

    try:
        prompt_kwargs = {
            "ratio": data.get("ratio", "3:4"),
            "size": data.get("size", "1024x1360"),
            "model": data.get("model", ""),
            "text_enabled": data.get("text_enabled", True),
            "product_name": data.get("product_name", ""),
            "platform": data.get("platform", ""),
            "lang": data.get("langLabel") or data.get("lang", ""),
            "mode": data.get("mode", "set"),
            "type_counts": data.get("type_counts") or {},
            "extra_info": data.get("extra_info", ""),
            "spu_id": data.get("spu_id", ""),
            "sku_image_policy": data.get("sku_image_policy", ""),
            "sku_reference_note": data.get("sku_reference_note", ""),
        }
        skus = normalize_spu_skus(data.get("skus") or plan.get("skus") or [])
        if skus:
            prompt_batch = build_spu_prompt_groups_from_plan(plan, skus, **prompt_kwargs)
            built_prompts = prompt_batch["prompts"]
        else:
            prompt_batch = {}
            built_prompts = build_generation_prompts_from_plan(plan, **prompt_kwargs)
    except Exception:
        logger.exception("Spu prompt build failed")
        return json_error(
            "Failed to build spu prompts. Please retry or switch back to quick mode.",
            status=502,
            code="prompt_build_failed",
        )

    response = {"prompts": built_prompts, "design_plan": plan}
    if prompt_batch:
        response.update({
            "prompt_groups": prompt_batch["prompt_groups"],
            "spu_context": prompt_batch["spu_context"],
            "skus": prompt_batch["skus"],
        })
    return jsonify(response)


@spu_bp.route("/copy-check", methods=["POST"])
def copy_check():
    def _load_checker():
        from services.spu_copy_check import check_spu_copy
        return check_spu_copy

    return handle_copy_check(
        data=get_json_object(request, silent=True),
        mode_label="Spu",
        logger=logger,
        checker_loader=_load_checker,
    )


@spu_bp.route("/generate", methods=["POST"])
def generate():
    def _load_submit():
        from services.spu_jobs import submit_spu_generation
        return submit_spu_generation

    return handle_generate(
        data=get_json_object(request, silent=True),
        mode_label="Spu",
        error_code="spu_generate_failed",
        logger=logger,
        submit_loader=_load_submit,
    )


@spu_bp.route("/stitch", methods=["POST"])
def stitch():
    return handle_stitch(
        data=get_json_object(request, silent=True),
        generated_folder=GENERATED_FOLDER,
        filename_prefix="spu_stitch",
        mode_label="Spu",
    )


@spu_bp.route("/job/<job_id>", methods=["GET"])
def job_status(job_id):
    def _load_snapshot():
        from services.spu_jobs import get_spu_job_snapshot
        return get_spu_job_snapshot

    return handle_job_status(job_id, "Spu", logger, _load_snapshot)


@spu_bp.route("/history", methods=["GET"])
def history_list():
    def _load_list():
        from services.spu_jobs import list_spu_history
        return list_spu_history

    return handle_history_list(request.args, "Spu", logger, _load_list)


@spu_bp.route("/history", methods=["DELETE"])
def history_clear():
    def _load_clear():
        from services.spu_jobs import clear_spu_history
        return clear_spu_history

    return handle_history_clear("Spu", logger, _load_clear)


@spu_bp.route("/history/<job_id>", methods=["GET"])
def history_detail(job_id):
    def _load_detail():
        from services.spu_jobs import get_spu_job_detail
        return get_spu_job_detail

    return handle_history_detail(job_id, "Spu", logger, _load_detail)


@spu_bp.route("/history/<job_id>", methods=["DELETE"])
def history_delete(job_id):
    def _load_delete():
        from services.spu_jobs import delete_spu_history
        return delete_spu_history

    return handle_history_delete(job_id, "Spu", logger, _load_delete)
