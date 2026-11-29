"""Analysis visual presets API blueprint (built-in + user-defined presets)."""

from flask import Blueprint, jsonify, request

from services.analysis_presets import (
    create_custom_preset,
    delete_custom_preset,
    list_analysis_presets,
    update_custom_preset,
)
from services.request_utils import get_json_object


analysis_presets_bp = Blueprint("analysis_presets", __name__, url_prefix="/api/analysis-presets")


@analysis_presets_bp.route("", methods=["GET"])
def get_presets():
    return jsonify(list_analysis_presets())


@analysis_presets_bp.route("", methods=["POST"])
def add_preset():
    data = get_json_object(request, silent=True)
    try:
        item = create_custom_preset(data)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"ok": True, "item": item}), 201


@analysis_presets_bp.route("/<preset_id>", methods=["PUT"])
def edit_preset(preset_id):
    data = get_json_object(request, silent=True)
    try:
        item = update_custom_preset(preset_id, data)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    if not item:
        return jsonify({"error": "预设不存在"}), 404
    return jsonify({"ok": True, "item": item})


@analysis_presets_bp.route("/<preset_id>", methods=["DELETE"])
def remove_preset(preset_id):
    try:
        deleted = delete_custom_preset(preset_id)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    if not deleted:
        return jsonify({"error": "预设不存在"}), 404
    return jsonify({"ok": True})
