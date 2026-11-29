"""Professional mode API routes.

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

professional_bp = Blueprint("professional", __name__, url_prefix="/api/professional")
GENERATED_FOLDER = os.path.join(config.WRITABLE_DIR, "generated")
os.makedirs(GENERATED_FOLDER, exist_ok=True)


def _professional_backend(analyzer, model=None):
    from services.professional_doubao_cp import analyze_design_plan

    return resolve_llm_backend(analyzer, analyze_design_plan, model=model)


@professional_bp.route("/design-plan", methods=["POST"])
def design_plan():
    return handle_design_plan(
        data=get_json_object(request, silent=True),
        mode_label="Professional",
        logger=logger,
        backend_resolver=_professional_backend,
    )


@professional_bp.route("/write-options", methods=["POST"])
def write_options():
    def _load_options():
        from services.professional_write_options import generate_write_options
        return generate_write_options

    return handle_write_options(
        data=get_json_object(request, silent=True),
        mode_label="Professional",
        logger=logger,
        backend_resolver=_professional_backend,
        options_loader=_load_options,
    )


@professional_bp.route("/rewrite-image", methods=["POST"])
def rewrite_image():
    from services.professional_design_plan import normalize_design_plan
    return handle_rewrite_image(
        data=get_json_object(request, silent=True),
        mode_label="Professional",
        logger=logger,
        backend_resolver=_professional_backend,
        normalizer=normalize_design_plan,
    )


@professional_bp.route("/prompts", methods=["POST"])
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
        from services.professional_prompt_builder import build_generation_prompts_from_plan
    except ImportError:
        logger.warning("Professional prompt builder service is unavailable")
        return json_error(
            "Professional prompt builder service is unavailable.",
            status=503,
            code="service_unavailable",
        )

    try:
        built_prompts = build_generation_prompts_from_plan(
            plan,
            ratio=data.get("ratio", "3:4"),
            size=data.get("size", "1024x1360"),
            model=data.get("model", ""),
            text_enabled=data.get("text_enabled", True),
            product_name=data.get("product_name", ""),
            platform=data.get("platform", ""),
            lang=data.get("langLabel") or data.get("lang", ""),
            mode=data.get("mode", "set"),
            type_counts=data.get("type_counts") or {},
        )
    except Exception:
        logger.exception("Professional prompt build failed")
        return json_error(
            "Failed to build professional prompts. Please retry or switch back to quick mode.",
            status=502,
            code="prompt_build_failed",
        )

    return jsonify({"prompts": built_prompts, "design_plan": plan})


@professional_bp.route("/copy-check", methods=["POST"])
def copy_check():
    def _load_checker():
        from services.professional_copy_check import check_professional_copy
        return check_professional_copy

    return handle_copy_check(
        data=get_json_object(request, silent=True),
        mode_label="Professional",
        logger=logger,
        checker_loader=_load_checker,
    )


@professional_bp.route("/generate", methods=["POST"])
def generate():
    def _load_submit():
        from services.professional_jobs import submit_professional_generation
        return submit_professional_generation

    return handle_generate(
        data=get_json_object(request, silent=True),
        mode_label="Professional",
        error_code="professional_generate_failed",
        logger=logger,
        submit_loader=_load_submit,
    )


@professional_bp.route("/stitch", methods=["POST"])
def stitch():
    return handle_stitch(
        data=get_json_object(request, silent=True),
        generated_folder=GENERATED_FOLDER,
        filename_prefix="professional_stitch",
        mode_label="Professional",
    )


@professional_bp.route("/job/<job_id>", methods=["GET"])
def job_status(job_id):
    def _load_snapshot():
        from services.professional_jobs import get_professional_job_snapshot
        return get_professional_job_snapshot

    return handle_job_status(job_id, "Professional", logger, _load_snapshot)


@professional_bp.route("/history", methods=["GET"])
def history_list():
    def _load_list():
        from services.professional_jobs import list_professional_history
        return list_professional_history

    return handle_history_list(request.args, "Professional", logger, _load_list)


@professional_bp.route("/history", methods=["DELETE"])
def history_clear():
    def _load_clear():
        from services.professional_jobs import clear_professional_history
        return clear_professional_history

    return handle_history_clear("Professional", logger, _load_clear)


@professional_bp.route("/history/<job_id>", methods=["GET"])
def history_detail(job_id):
    def _load_detail():
        from services.professional_jobs import get_professional_job_detail
        return get_professional_job_detail

    return handle_history_detail(job_id, "Professional", logger, _load_detail)


@professional_bp.route("/history/<job_id>", methods=["DELETE"])
def history_delete(job_id):
    def _load_delete():
        from services.professional_jobs import delete_professional_history
        return delete_professional_history

    return handle_history_delete(job_id, "Professional", logger, _load_delete)
