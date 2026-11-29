"""Routes for isolated image translation tasks."""
from flask import Blueprint, jsonify, request
import config
from services.image_translation import TranslationService, LANGUAGES
from services.request_utils import get_json_object

translation_bp = Blueprint("translation", __name__, url_prefix="/api/translation")
service = TranslationService(config.WRITABLE_DIR)


@translation_bp.route("/options")
def options():
    return jsonify(languages=LANGUAGES, providers=[{"id": "xiaoxin_image", "name": "小新生图"}])


@translation_bp.route("/jobs", methods=["POST"])
def create():
    try:
        return jsonify(service.create(get_json_object(request)))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400


@translation_bp.route("/imports", methods=["POST"])
def create_import():
    try:
        return jsonify(service.create_import(get_json_object(request)))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400


@translation_bp.route("/jobs/<job_id>/images/<int:index>", methods=["POST"])
def upload(job_id, index):
    image = request.files.get("image")
    if not image:
        return jsonify(error="请选择图片文件"), 400
    try:
        return jsonify(item=service.upload(job_id, index, image.stream.read(15 * 1024 * 1024 + 1)))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400


@translation_bp.route("/jobs")
def history():
    items = []
    for summary in service.store.list():
        job = service.store.get(summary["job_id"])
        items.append({k: job[k] for k in ("job_id", "created_at", "status", "options", "total", "done", "failed")})
    return jsonify(items=items)


@translation_bp.route("/jobs/<job_id>")
def detail(job_id):
    job = service.store.get(job_id)
    return jsonify(job) if job else (jsonify(error="任务不存在"), 404)


@translation_bp.route("/jobs/<job_id>/run", methods=["POST"])
def run(job_id):
    try:
        return jsonify(service.start(job_id, get_json_object(request)))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400

