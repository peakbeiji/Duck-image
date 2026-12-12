"""Analysis visual presets API blueprint (built-in + user-defined presets)."""

from flask import Blueprint, jsonify, request

from services.analysis_presets import (
    add_category,
    add_slot_tag,
    create_custom_preset,
    delete_category,
    delete_custom_preset,
    delete_slot_tag,
    list_analysis_presets,
    reset_builtin_preset,
    rename_category,
    restore_default_categories,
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


@analysis_presets_bp.route("/categories", methods=["POST"])
def create_preset_category():
    data = get_json_object(request, silent=True)
    try:
        categories = add_category(data.get("name"))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"ok": True, "categories": categories}), 201


@analysis_presets_bp.route("/categories", methods=["PUT"])
def edit_preset_category():
    data = get_json_object(request, silent=True)
    try:
        categories = rename_category(data.get("old_name"), data.get("new_name"))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"ok": True, "categories": categories})


@analysis_presets_bp.route("/categories/delete", methods=["POST"])
def remove_preset_category():
    data = get_json_object(request, silent=True)
    try:
        result = delete_category(data.get("name"))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"ok": True, **result})


@analysis_presets_bp.route("/categories/restore", methods=["POST"])
def restore_preset_categories():
    result = restore_default_categories()
    return jsonify({"ok": True, **result})


@analysis_presets_bp.route("/slot-tags", methods=["POST"])
def create_slot_tag():
    data = get_json_object(request, silent=True)
    try:
        add_slot_tag(
            data.get("image_type"),
            data.get("label"),
            preset_id=data.get("preset_id") or "__default__",
            group=data.get("group") or "",
            multi=data.get("multi"),
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"ok": True, **list_analysis_presets()}), 201


@analysis_presets_bp.route("/slot-tags/delete", methods=["POST"])
def remove_slot_tag():
    data = get_json_object(request, silent=True)
    try:
        delete_slot_tag(
            data.get("image_type"),
            data.get("label"),
            preset_id=data.get("preset_id") or "__default__",
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"ok": True, **list_analysis_presets()})


@analysis_presets_bp.route("/<preset_id>/reset", methods=["POST"])
def reset_builtin(preset_id):
    try:
        item = reset_builtin_preset(preset_id)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"ok": True, "item": item})
