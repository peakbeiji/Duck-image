"""AI Image Pipeline — standalone image generation web app."""

import base64
import hashlib
import ipaddress
import json
import logging
import os
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from io import BytesIO

import requests
from flask import Flask, render_template, request, jsonify, send_from_directory, send_file
from PIL import Image
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.utils import secure_filename

import config
import detail_config
from services.base import detect_mime, make_data_uri, split_data_uri
from services.doubao_cp import analyze as doubao_cp_analyze, generate_listing as doubao_cp_generate_listing
from services.synvow import generate as synvow_generate, submit as synvow_submit, submit_secondary as synvow_submit_secondary, poll as synvow_poll
from services.t8star import submit as t8star_submit, submit_secondary as t8star_submit_secondary, poll as t8star_poll
from services.xiaoxin_image import submit as xiaoxin_submit, submit_secondary as xiaoxin_submit_secondary
from services.history_manager import HistoryManager
from services.job_manager import jobs
from services.request_utils import JsonObjectRequired, get_json_object, normalize_analyzer
from professional_routes import professional_bp
from spu_routes import spu_bp
from translation_routes import translation_bp
from analysis_preset_routes import analysis_presets_bp

logger = logging.getLogger(__name__)

app = Flask(__name__,
            template_folder=os.path.join(config.DATA_DIR, "templates"),
            static_folder=os.path.join(config.DATA_DIR, "static"))
app.secret_key = os.urandom(16).hex()
app.config["MAX_CONTENT_LENGTH"] = getattr(config, "MAX_UPLOAD_BYTES", 20 * 1024 * 1024)
app.register_blueprint(professional_bp)
app.register_blueprint(spu_bp)
app.register_blueprint(translation_bp)
app.register_blueprint(analysis_presets_bp)
SERVER_STARTED_AT = time.time()
os.makedirs(config.UPLOAD_FOLDER, exist_ok=True)


GENERATED_FOLDER = os.path.join(config.WRITABLE_DIR, "generated")
os.makedirs(GENERATED_FOLDER, exist_ok=True)
STORAGE_ZIP_FOLDER = os.path.join(config.WRITABLE_DIR, "storage_zips")
os.makedirs(STORAGE_ZIP_FOLDER, exist_ok=True)
FREE_TEMPLATES_PATH = os.path.join(config.WRITABLE_DIR, "storage", "free_prompt_templates.json")
FREE_TEMPLATES_LOCK = threading.Lock()
os.makedirs(os.path.dirname(FREE_TEMPLATES_PATH), exist_ok=True)

history = HistoryManager(os.path.join(config.WRITABLE_DIR, "history", "jobs.json"))
for _job_id, _job in history.active_jobs():
    jobs.load(_job_id, _job)


# Poll function mapping by provider
POLL_FUNCS = {
    "t8star": t8star_poll,
    "synvow": synvow_poll,
}
STORAGE_AREAS = {
    "uploads": config.UPLOAD_FOLDER,
    "generated": GENERATED_FOLDER,
}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}
MAX_GENERATE_PROMPTS = 30
TASK_POLL_TIMEOUT_SECONDS = 30 * 60
_restart_lock = threading.Lock()
_restart_requested = False


def persist_job_history(job_id):
    """Persist the current in-memory job state to history storage."""
    job = jobs.get_detail_snapshot(job_id)
    if job:
        history.upsert(job_id, job)


def _status_from_history(job_id):
    job = history.get(job_id)
    if not job:
        return None
    return {
        "status": job.get("status", "unknown"),
        "done": job.get("done", 0),
        "failed": job.get("failed", 0),
        "total": job.get("total", 0),
        "results": list(job.get("results", [])),
        "mode": job.get("mode", "set"),
        "provider": job.get("provider", ""),
        "image_model": job.get("image_model", ""),
        "prompts": list(job.get("prompts", [])),
        "ratio": job.get("ratio", ""),
        "size": job.get("size", ""),
        "lang": job.get("lang", ""),
        "lang_label": job.get("lang_label", ""),
        "country": job.get("country", ""),
        "country_label": job.get("country_label", ""),
        "platform": job.get("platform", ""),
        "platform_label": job.get("platform_label", ""),
        "text_enabled": job.get("text_enabled", True),
    }


def _storage_dir(area):
    if area not in STORAGE_AREAS:
        return None
    folder = os.path.abspath(STORAGE_AREAS[area])
    os.makedirs(folder, exist_ok=True)
    return folder


def _safe_storage_name(filename):
    if not filename or "/" in filename or "\\" in filename or ".." in filename:
        return None
    safe = secure_filename(filename)
    return filename if safe == filename else None


def _is_restart_request_allowed(remote_addr):
    if not remote_addr:
        return False
    try:
        ip = ipaddress.ip_address(remote_addr)
        return ip.is_loopback or ip.is_private
    except ValueError:
        return remote_addr in {"localhost"}


def _restart_argv():
    executable = sys.executable
    if getattr(sys, "frozen", False):
        return [executable] + sys.argv[1:]
    return [executable] + sys.argv


def _delayed_restart(delay=0.7):
    global _restart_requested
    time.sleep(delay)
    args = _restart_argv()
    logger.warning("Restarting server process with argv: %s", args)
    try:
        sys.stdout.flush()
        sys.stderr.flush()
    except Exception:
        pass
    try:
        popen_kwargs = {"close_fds": True}
        if os.name == "nt":
            popen_kwargs["creationflags"] = (
                subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS
            )
        if getattr(sys, "frozen", False) and os.name == "nt":
            quoted = subprocess.list2cmdline(args)
            subprocess.Popen(
                ["cmd", "/c", f"ping 127.0.0.1 -n 3 >nul & start \"\" {quoted}"],
                cwd=os.getcwd(),
                **popen_kwargs,
            )
        else:
            helper_code = (
                "import json, os, subprocess, sys, time;"
                "args=json.loads(sys.argv[1]);"
                "cwd=sys.argv[2];"
                "time.sleep(1.8);"
                "subprocess.Popen(args, cwd=cwd, close_fds=True)"
            )
            subprocess.Popen(
                [sys.executable, "-c", helper_code, json.dumps(args), os.getcwd()],
                **popen_kwargs,
            )
    except Exception:
        logger.exception("Failed to spawn replacement server process")
        with _restart_lock:
            _restart_requested = False
        return
    os._exit(0)


def _list_storage_files(area):
    folder = _storage_dir(area)
    if not folder:
        return []
    files = []
    for name in os.listdir(folder):
        if not _safe_storage_name(name):
            continue
        path = os.path.join(folder, name)
        if not os.path.isfile(path):
            continue
        stat = os.stat(path)
        files.append({
            "name": name,
            "size": stat.st_size,
            "mtime": stat.st_mtime,
            "url": f"/generated/{name}" if area == "generated" else f"/uploads/{name}",
            "is_image": os.path.splitext(name)[1].lower() in IMAGE_EXTS,
        })
    return sorted(files, key=lambda x: x["mtime"], reverse=True)


def _storage_stats(area):
    files = _list_storage_files(area)
    return {
        "count": len(files),
        "size": sum(item["size"] for item in files),
    }


def _resolve_storage_files(area, filenames):
    folder = _storage_dir(area)
    if not folder:
        return None, []
    resolved = []
    for name in filenames:
        safe = _safe_storage_name(name)
        if not safe:
            continue
        path = os.path.abspath(os.path.join(folder, safe))
        if os.path.commonpath([folder, path]) == folder and os.path.isfile(path):
            resolved.append((safe, path))
    return folder, resolved


def _poll_worker():
    """Background thread to poll pending tasks in parallel."""
    while True:
        try:
            jobs_to_poll = jobs.get_jobs_to_poll()

            if not jobs_to_poll:
                time.sleep(2)
                continue

            for job_id, job in jobs_to_poll:
                poll_func = POLL_FUNCS.get(job["provider"])
                if not poll_func:
                    for task in job.get("pending", []):
                        index = task.get("index")
                        if isinstance(index, int) and index >= 0:
                            jobs.set_result(job_id, index, {
                                "success": False,
                                "task_failed": True,
                                "error": "任务服务商不可用，无法继续轮询",
                            })
                    jobs.set_pending_after_poll(job_id, job.get("pending", []), [])
                    persist_job_history(job_id)
                    continue

                still_pending = []
                tasks_left = len(job["pending"])

                def poll_one(task):
                    started_at = task.get("created_at") or job.get("created_at") or time.time()
                    if time.time() - float(started_at) > TASK_POLL_TIMEOUT_SECONDS:
                        return task, {
                            "task_failed": True,
                            "error": "任务轮询超时，请重新生成该图",
                        }
                    try:
                        return task, poll_func(task["meta"])
                    except Exception as e:
                        logger.warning("Task poll exception: %s", e)
                        return task, None

                with ThreadPoolExecutor(max_workers=tasks_left) as ex:
                    futures = {ex.submit(poll_one, t): t for t in job["pending"]}
                    for f in as_completed(futures):
                        task, result = f.result()
                        i = task["index"]

                        if result is None or not isinstance(result, dict):
                            still_pending.append(task)
                        elif result.get("success"):
                            if "image_url" in result:
                                filename = f"gen_{job_id}_{i}.webp"
                                jobs.set_result(job_id, i, {"success": True, "url": result["image_url"]})
                                threading.Thread(
                                    target=_cache_remote_result,
                                    args=(job_id, i, result["image_url"], filename),
                                    daemon=True,
                                ).start()
                            elif "image_data" in result:
                                filename = f"gen_{job_id}_{i}.webp"
                                filepath = os.path.join(GENERATED_FOLDER, filename)
                                with open(filepath, "wb") as f:
                                    f.write(result["image_data"])
                                jobs.set_result(job_id, i, _success_result(f"/generated/{filename}", filepath))
                            else:
                                still_pending.append(task)
                        elif result.get("task_failed") or result.get("success") is False:
                            failure = dict(result)
                            failure["success"] = False
                            failure["task_failed"] = True
                            failure.setdefault("error", "任务轮询失败")
                            jobs.set_result(job_id, i, failure)
                        else:
                            still_pending.append(task)

                jobs.set_pending_after_poll(job_id, job["pending"], still_pending)
                persist_job_history(job_id)
                if not still_pending:
                    logger.info("Job %s completed", job_id)
        except Exception as e:
            logger.exception("Poll worker error: %s", e)
        time.sleep(2)


def stitch_images(image_paths, output_filename):
    """Vertically stitch multiple images into one long image."""
    if not image_paths:
        return None
    images = []
    for p in image_paths:
        try:
            img = Image.open(p)
            if img.mode != "RGB":
                img = img.convert("RGB")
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
            new_h = int(img.height * ratio)
            img = img.resize((target_width, new_h), Image.LANCZOS)
        resized.append(img)

    total_h = sum(img.height for img in resized)
    stitched = Image.new("RGB", (target_width, total_h), (255, 255, 255))
    y = 0
    for img in resized:
        stitched.paste(img, (0, y))
        y += img.height

    out_path = os.path.join(GENERATED_FOLDER, output_filename)
    stitched.save(out_path, "WEBP", quality=90)
    return out_path


def save_remote_image(url, output_filename, timeout=60):
    """Download a generated image URL into the local generated folder."""
    try:
        r = requests.get(url, timeout=timeout)
        r.raise_for_status()
        out_path = os.path.join(GENERATED_FOLDER, output_filename)
        with open(out_path, "wb") as f:
            f.write(r.content)
        return out_path
    except Exception:
        return None


def _image_dimensions(path):
    try:
        with Image.open(path) as img:
            return {"width": img.width, "height": img.height}
    except Exception:
        return {}


def _success_result(url, path=None):
    result = {"success": True, "url": url}
    if path:
        result.update(_image_dimensions(path))
    return result


def _cache_remote_result(job_id, index, url, filename):
    """Cache a remote result after the user-visible URL has already been returned."""
    path = save_remote_image(url, filename, timeout=60)
    if path:
        jobs.replace_result(job_id, index, _success_result(f"/generated/{filename}", path))
        persist_job_history(job_id)


def _record_submission_result(job_id, index, meta):
    """Store one submission result or enqueue it for provider polling."""
    if not meta or not meta.get("success"):
        jobs.set_result(job_id, index, {
            "success": False,
            "error": (meta or {}).get("error", "submit returned empty"),
        })
    elif "b64" in meta:
        image_data = base64.b64decode(meta["b64"].split(",", 1)[1] if meta["b64"].startswith("data:") else meta["b64"])
        extension = meta.get("extension", "webp")
        if extension not in {"png", "jpg", "webp"}:
            extension = "webp"
        filename = f"gen_{job_id}_{index}.{extension}"
        filepath = os.path.join(GENERATED_FOLDER, filename)
        with open(filepath, "wb") as f:
            f.write(image_data)
        jobs.set_result(job_id, index, _success_result(f"/generated/{filename}", filepath))
    elif "urls" in meta and meta["urls"]:
        jobs.set_result(job_id, index, {"success": True, "url": meta["urls"][0]})
    elif "task_id" in meta:
        jobs.add_pending(job_id, {"index": index, "meta": meta})
    else:
        jobs.set_result(job_id, index, {
            "success": False,
            "error": meta.get("error", "submit response missing result metadata"),
        })


def _submit_generation_job(job_id, prompts, b64, generation_images, provider, is_secondary,
                           submit_func, submit_kwargs, size, prompt_prefix):
    """Submit prompt groups in the background so the UI can poll immediately."""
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

        def _prepare_ref_image(img_data):
            raw_b64, mime = split_data_uri(img_data)
            if len(raw_b64) < 1_800_000:
                return img_data
            try:
                raw = base64.b64decode(raw_b64)
                with Image.open(BytesIO(raw)) as im:
                    if max(im.size) <= 2048 and len(raw) <= 2_500_000:
                        return img_data
                    im = im.convert("RGB")
                    im.thumbnail((2048, 2048), Image.LANCZOS)
                    buf = BytesIO()
                    im.save(buf, format="JPEG", quality=92)
                return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
            except Exception:
                return img_data

        prepared_images = [_prepare_ref_image(x) for x in (generation_images or [])]
        prepared_b64 = _prepare_ref_image(b64) if b64 else b64

        def submit_one(index, prompt):
            full_prompt = f"{prompt_prefix} {prompt}" if prompt_prefix else prompt
            if is_secondary:
                return submit_func(prepared_b64, full_prompt, size=size, **submit_kwargs)
            if provider == "synvow" and synvow_image_urls:
                return submit_func(prepared_b64, full_prompt, size=size, image_urls=synvow_image_urls, **submit_kwargs)
            return submit_func(prepared_b64, full_prompt, size=size, image_b64_list=prepared_images, **submit_kwargs)

        submit_workers = len(prompts)
        if provider == "t8star" and len(generation_images) > 1:
            submit_workers = 1

        with ThreadPoolExecutor(max_workers=max(1, submit_workers)) as ex:
            futures = {
                ex.submit(submit_one, index, prompt): index
                for index, prompt in enumerate(prompts)
            }
            for future in as_completed(futures):
                index = futures[future]
                try:
                    meta = future.result()
                except Exception as e:
                    logger.warning("Task submit exception: %s", e)
                    meta = {"success": False, "error": str(e)}
                _record_submission_result(job_id, index, meta)
                jobs.finish_submission(job_id)
                persist_job_history(job_id)
    except Exception as e:
        logger.exception("Submission worker error for job %s: %s", job_id, e)
        for index in range(len(prompts)):
            snapshot = jobs.get_detail_snapshot(job_id) or {}
            results = snapshot.get("results") or []
            if index < len(results) and results[index] is None:
                jobs.set_result(job_id, index, {"success": False, "error": str(e)})
                jobs.finish_submission(job_id)
        persist_job_history(job_id)


@app.route("/")
def index():
    return render_template("index.html")


from services.custom_providers import ModelSelectionError


@app.errorhandler(ModelSelectionError)
def handle_model_selection_error(error):
    return jsonify({"error": str(error)}), 400


@app.errorhandler(RequestEntityTooLarge)
def handle_upload_too_large(_):
    limit_mb = app.config["MAX_CONTENT_LENGTH"] // (1024 * 1024)
    return jsonify({"error": f"图片过大，请上传不超过 {limit_mb}MB 的文件"}), 413


@app.errorhandler(JsonObjectRequired)
def handle_json_object_required(error):
    return jsonify({"error": str(error)}), 400


# ── Upload ──

@app.route("/api/upload", methods=["POST"])
def api_upload():
    f = request.files.get("image")
    if not f:
        return jsonify({"error": "未选择图片"}), 400

    if f.content_type and not f.content_type.startswith("image/"):
        return jsonify({"error": "仅支持图片文件"}), 400

    safe_name = secure_filename(f.filename) or "upload"
    filename = f"{uuid.uuid4().hex}_{safe_name}"
    path = os.path.join(config.UPLOAD_FOLDER, filename)
    f.save(path)

    try:
        with Image.open(path) as img:
            img.verify()
    except Exception:
        try:
            os.remove(path)
        except OSError:
            pass
        return jsonify({"error": "图片文件无法识别"}), 400

    with open(path, "rb") as fh:
        b64 = base64.b64encode(fh.read()).decode()
    _, mime = detect_mime(b64)
    return jsonify({"ok": True, "filename": filename, "base64": b64, "mime": mime})


# ── Settings ──

SETTINGS_PATH = config.SETTINGS_PATH


def _mask_key(k):
    if not k or len(k) < 8:
        return "***"
    return k[:6] + "…" + k[-4:]


# Service config mapping: settings_key -> (config_attr_prefix, fields)
_SERVICE_FIELDS = {
    "doubao_cp": ["api_key", "model", "base_url", "custom_template"],
    "superbaiss_llm": ["api_key", "model", "base_url"],
    "synvow": ["api_key", "model", "base_url"],
    "t8star": ["api_key", "model", "base_url"],
    "xiaoxin_image": ["api_key", "model", "base_url"],
}
_REMOVED_SERVICE_KEYS = {"doubao", "qwen", "mimo", "apimart", "t8star_url", "packy", "superbaiss_image"}


def _update_config_from_settings(s):
    """Update config module globals from settings dict without restart."""
    if not isinstance(s, dict):
        s = {}
    for svc_key, fields in _SERVICE_FIELDS.items():
        svc_data = s.get(svc_key, {})
        if not isinstance(svc_data, dict):
            continue
        for field in fields:
            if field not in svc_data:
                continue
            val = svc_data.get(field, "")
            if field == "api_key" and not val:
                continue
            attr_name = f"{svc_key.upper()}_{field.upper()}"
            setattr(config, attr_name, val)
    if not getattr(config, "DOUBAO_CP_MODEL", ""):
        config.DOUBAO_CP_MODEL = config.DOUBAO_CP_DEFAULT_MODEL
    if not getattr(config, "DOUBAO_CP_BASE_URL", ""):
        config.DOUBAO_CP_BASE_URL = config.DOUBAO_CP_DEFAULT_BASE_URL
    if not getattr(config, "SYNVOW_BASE_URL", ""):
        config.SYNVOW_BASE_URL = config.SYNVOW_DEFAULT_BASE_URL
    if not getattr(config, "SUPERBAISS_LLM_MODEL", ""):
        config.SUPERBAISS_LLM_MODEL = config.SUPERBAISS_LLM_DEFAULT_MODEL
    if not getattr(config, "SUPERBAISS_LLM_BASE_URL", ""):
        config.SUPERBAISS_LLM_BASE_URL = config.SUPERBAISS_LLM_DEFAULT_BASE_URL
    if not getattr(config, "XIAOXIN_IMAGE_MODEL", ""):
        config.XIAOXIN_IMAGE_MODEL = config.XIAOXIN_IMAGE_DEFAULT_MODEL
    if not getattr(config, "XIAOXIN_IMAGE_BASE_URL", ""):
        config.XIAOXIN_IMAGE_BASE_URL = config.XIAOXIN_IMAGE_DEFAULT_BASE_URL


@app.route("/api/settings", methods=["GET"])
def api_settings_get():
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8-sig") as f:
            s = json.load(f)
    except Exception:
        s = {}
    if not isinstance(s, dict):
        s = {}

    result = {}
    for svc_key, fields in _SERVICE_FIELDS.items():
        svc_data = s.get(svc_key, {})
        if not isinstance(svc_data, dict):
            svc_data = {}
        for field in fields:
            settings_val = svc_data.get(field)
            config_val = getattr(config, f"{svc_key.upper()}_{field.upper()}", "")
            val = settings_val if settings_val not in (None, "") else config_val
            result[f"{svc_key}_{field}"] = _mask_key(val) if "key" in field else val

    platform_styles = s.get("platform_styles", {})
    result["platform_styles"] = platform_styles if isinstance(platform_styles, dict) else {}
    from services.custom_providers import public_providers
    result["custom_providers"] = public_providers(s.get("custom_providers", []))

    return jsonify(result)


@app.route("/api/settings", methods=["POST"])
def api_settings_post():
    data = get_json_object(request)
    s = {}
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8-sig") as f:
            s = json.load(f)
    except Exception:
        pass
    if not isinstance(s, dict):
        s = {}

    for svc in _SERVICE_FIELDS:
        s.setdefault(svc, {})
        if not isinstance(s.get(svc), dict):
            s[svc] = {}
        svc_payload = data.get(svc, {})
        if not isinstance(svc_payload, dict):
            continue
        for field in svc_payload:
            val = str(svc_payload[field] or "").strip()
            if "key" in field:
                if val and "…" not in val and val != "***":
                    s[svc][field] = val
            else:
                s[svc][field] = val

    if "custom_providers" in data:
        from services.custom_providers import validate_providers
        try:
            s["custom_providers"] = validate_providers(data["custom_providers"], s.get("custom_providers", []))
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

    if "platform_styles" in data:
        platform_styles = data["platform_styles"]
        if not isinstance(platform_styles, dict):
            return jsonify({"error": "platform_styles 必须是对象"}), 400
        if not isinstance(s.get("platform_styles"), dict):
            s["platform_styles"] = {}
        for platform, styles in platform_styles.items():
            if styles:
                s["platform_styles"][platform] = styles
            elif platform in s["platform_styles"]:
                del s["platform_styles"][platform]

    os.makedirs(os.path.dirname(SETTINGS_PATH), exist_ok=True)
    with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False, indent=2)

    _update_config_from_settings(s)
    return jsonify({"ok": True})


@app.route("/api/custom-providers/models", methods=["POST"])
def api_custom_provider_models():
    from services.custom_providers import get_provider, list_models, list_models_for_kind
    data = get_json_object(request)
    identifier = data.get("id", "")
    if not isinstance(identifier, str):
        return jsonify({"error": "接口标识无效"}), 400
    existing = get_provider(identifier)
    if identifier == "superbaiss_llm":
        existing = {"base_url": config.SUPERBAISS_LLM_BASE_URL, "api_key": config.SUPERBAISS_LLM_API_KEY, "kind": "llm"}
    url, key = data.get("base_url", ""), data.get("api_key", "")
    if not isinstance(url, str) or not isinstance(key, str) or len(url) > 2048 or len(key) > 4096:
        return jsonify({"error": "接口地址或密钥格式无效"}), 400
    url, key = url.strip(), key.strip()
    if not key and existing:
        if url.rstrip("/") != existing["base_url"].rstrip("/"):
            return jsonify({"error": "地址已更改，请重新输入密钥后获取模型"}), 400
        key = existing.get("api_key", "")
    kind = str(data.get("kind") or (existing or {}).get("kind") or "").strip().lower()
    protocol = str(data.get("protocol") or (existing or {}).get("protocol") or "").strip().lower() or None
    try:
        if kind in ("llm", "image"):
            res = list_models_for_kind(url, key, kind, protocol=protocol)
            return jsonify({
                "models": res["models"],
                "all_models": res["all_models"],
                "filtered_count": res["filtered_count"],
                "kind": kind,
            })
        return jsonify({"models": list_models(url, key, protocol=protocol)})
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except requests.exceptions.SSLError:
        return jsonify({"error": "连接模型服务时 TLS 证书校验失败，请检查服务地址和证书"}), 502
    except requests.exceptions.Timeout:
        return jsonify({"error": "连接模型服务超时，服务端没有及时返回模型列表"}), 502
    except requests.exceptions.ConnectionError:
        return jsonify({"error": "连接模型服务失败或连接被重置，未收到服务端响应；请检查服务地址和网络连接"}), 502
    except Exception:
        return jsonify({"error": "获取模型失败，请检查网络、地址、密钥及接口是否支持模型列表"}), 502


@app.route("/api/custom-providers/<provider_id>/test", methods=["POST"])
def api_custom_provider_test(provider_id):
    from services.custom_providers import get_provider, list_models, post_text, request_without_env_proxy
    data = get_json_object(request, silent=True) if hasattr(request, "get_json") else {}
    if not isinstance(data, dict):
        data = {}
    provider = get_provider(provider_id)
    if not provider:
        return jsonify({"error": "未找到该接口配置，请先保存"}), 404
    api_key = str(data.get("api_key") or provider.get("api_key") or "").strip()
    base_url = str(data.get("base_url") or provider.get("base_url") or "").strip()
    protocol = str(data.get("protocol") or provider.get("protocol") or "").strip()
    if not api_key:
        return jsonify({"error": "请先填写 API Key"}), 400
    kind = str(provider.get("kind") or "llm").lower()
    try:
        if kind == "image":
            if protocol == "synvow_async":
                api_base = base_url.rstrip("/")
                r = request_without_env_proxy(
                    "GET",
                    api_base + "/api/account/summary",
                    headers={"Authorization": "Bearer " + api_key},
                    timeout=(10, 20),
                )
                if not getattr(r, "ok", False):
                    return jsonify({"error": "连接或鉴权失败（HTTP {}）".format(getattr(r, "status_code", 502))}), 502
                return jsonify({"ok": True, "message": "Synvow 连接与密钥验证成功（未扣费生图）"})
            models = list_models(base_url, api_key, protocol=protocol or None)
            if not models:
                return jsonify({"error": "接口已响应，但未返回可用模型"}), 502
            return jsonify({"ok": True, "message": "连接与密钥验证成功（未扣费生图）"})
        text = post_text(api_key, base_url, provider["model"],
                         "请简短回答。", [], "请回复 OK。", protocol=protocol or "chat", timeout=30)
        if not text:
            return jsonify({"error": "接口已响应，但未返回文本"}), 502
        return jsonify({"ok": True, "message": "连接成功"})
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception:
        return jsonify({"error": "连接失败，请检查协议、地址、模型、密钥和网络"}), 502


@app.route("/api/system/restart", methods=["POST"])
def api_system_restart():
    global _restart_requested
    if not _is_restart_request_allowed(request.remote_addr or ""):
        return jsonify({"error": "Restart is only allowed from local/private network clients."}), 403

    with _restart_lock:
        if _restart_requested:
            return jsonify({"ok": True, "restarting": True, "message": "Restart already scheduled."})
        _restart_requested = True

    threading.Thread(target=_delayed_restart, daemon=True).start()
    return jsonify({
        "ok": True,
        "restarting": True,
        "message": "Server restart scheduled.",
        "port": config.PORT,
    })


# ── Platforms ──

@app.route("/api/system/health", methods=["GET"])
def api_system_health():
    return jsonify({
        "ok": True,
        "pid": os.getpid(),
        "started_at": SERVER_STARTED_AT,
        "port": config.PORT,
    })


@app.route("/api/platforms", methods=["GET"])
def api_platforms():
    return jsonify(config.PLATFORM_CONFIG)


@app.route("/api/listing-rules", methods=["GET"])
def api_listing_rules():
    """Return listing-specific hard rules and generation guidance for the UI/template."""
    return jsonify({
        platform: cfg.get("listing_rules", {})
        for platform, cfg in config.PLATFORM_CONFIG.items()
    })


@app.route("/api/template", methods=["GET"])
def api_template():
    from services.doubao_cp import TEMPLATE, DETAIL_TEMPLATE
    return jsonify({"template": TEMPLATE, "detail_template": DETAIL_TEMPLATE})


# ── Prompts (Doubao Coding Plan) ──

def _safe_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _prompt_slot_count(data):
    if data.get("mode") == "detail":
        return 1

    type_counts = data.get("type_counts")
    if isinstance(type_counts, dict):
        total = sum(max(_safe_int(value), 0) for value in type_counts.values())
        if total > 0:
            return min(total, MAX_GENERATE_PROMPTS)

    return min(max(_safe_int(data.get("image_count"), 6), 1), MAX_GENERATE_PROMPTS)


def _fit_prompts_to_slots(prompts, slot_count):
    slot_count = min(max(_safe_int(slot_count, 1), 1), MAX_GENERATE_PROMPTS)
    values = [str(prompt).strip() for prompt in (prompts or []) if str(prompt).strip()]

    if not values:
        return [""] * slot_count
    if len(values) <= slot_count:
        return values + [""] * (slot_count - len(values))

    fitted = values[:slot_count]
    fitted[-1] = "\n".join([fitted[-1], *values[slot_count:]])
    return fitted


@app.route("/api/prompts", methods=["POST"])
def api_prompts():
    data = get_json_object(request)
    if not normalize_analyzer(data.get("analyzer")):
        return jsonify({"error": "Unsupported analyzer. Use 'doubao_cp' or 'superbaiss_llm'."}), 400
    try:
        image_urls = _build_image_urls(data)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    if not image_urls:
        return jsonify({"error": "需要 base64 或 image_url"}), 400

    mode = data.get("mode", "set")
    platform = data.get("platform", "")
    platform_styles = None
    detail_styles = None
    if platform and platform in config.PLATFORM_CONFIG:
        platform_styles = config.get_platform_styles(platform)
    if mode == "detail" and platform and platform in detail_config.DETAIL_PLATFORM_STYLES:
        detail_styles = detail_config.DETAIL_PLATFORM_STYLES[platform]

    country_label = data.get("countryLabel", "")
    lang_label = data.get("langLabel", "")

    from services.analysis_presets import merge_extra_info_with_preferences
    merged_extra_info, analysis_temp = merge_extra_info_with_preferences(
        data.get("extra_info", ""),
        data.get("analysis_preferences"),
        text_enabled=bool(data.get("text_enabled", True)),
    )

    backend = _analysis_backend(data)

    def run_prompts():
        kwargs = {
            "image_urls": image_urls,
            "api_key": backend["api_key"],
            "base_url": backend["base_url"],
            "model": backend["model"],
            "country": data.get("country"),
            "lang": data.get("lang"),
            "country_label": country_label,
            "lang_label": lang_label,
            "ratio": data.get("ratio", "3:4"),
            "mode": mode,
            "text_enabled": data.get("text_enabled", True),
            "product_name": data.get("product_name", ""),
            "image_count": data.get("image_count", 6),
            "type_counts": data.get("type_counts"),
            "extra_info": merged_extra_info,
            "target_keywords": data.get("listing_keywords", "") if data.get("keywords_in_prompts", True) else "",
            "custom_rules": data.get("custom_rules", ""),
            "custom_template": config.DOUBAO_CP_CUSTOM_TEMPLATE or data.get("custom_template", ""),
            "platform": platform,
            "platform_styles": platform_styles,
            "detail_styles": detail_styles,
        }
        if analysis_temp is not None:
            kwargs["temperature"] = analysis_temp
        return backend["analyze"](**kwargs)

    def run_listing():
        return backend["listing"](image_urls=image_urls, api_key=backend["api_key"],
                                  base_url=backend["base_url"], model=backend["model"],
                                  platform=platform, lang=data.get("lang"),
                                  lang_label=lang_label,
                                  product_name=data.get("product_name", ""),
                                  extra_info=data.get("extra_info", ""),
                                  target_keywords=data.get("listing_keywords", ""),
                                  platform_rules=config.PLATFORM_CONFIG.get(platform, {}).get("listing_rules", {}))

    if data.get("generate_listing", False):
        with ThreadPoolExecutor(max_workers=2) as ex:
            prompts_future = ex.submit(run_prompts)
            listing_future = ex.submit(run_listing)
            prompts = _fit_prompts_to_slots(prompts_future.result(), _prompt_slot_count(data))
            listing = listing_future.result()
    else:
        prompts = _fit_prompts_to_slots(run_prompts(), _prompt_slot_count(data))
        listing = {}

    return jsonify({"prompts": prompts, "listing": listing, "analyzer": backend["name"]})


def _build_image_urls(data):
    b64 = data.get("base64", "")
    b64_list = data.get("base64_list", [])
    image_url = data.get("image_url", "")

    if image_url and not isinstance(image_url, str):
        raise ValueError("image_url 必须是字符串")
    if b64 and not isinstance(b64, str):
        raise ValueError("base64 必须是字符串")
    if not isinstance(b64_list, list):
        raise ValueError("base64_list 必须是数组")
    if any(item and not isinstance(item, str) for item in b64_list):
        raise ValueError("base64_list 项必须是字符串")

    image_urls = []
    if image_url:
        image_urls.append(image_url)
    values = [b64] + b64_list if b64 and b64 not in b64_list else list(b64_list)
    for b in values:
        if isinstance(b, str) and b:
            image_urls.append(_make_analysis_data_uri(b))
    return image_urls


_ANALYSIS_IMG_CACHE = {}
_ANALYSIS_IMG_CACHE_LOCK = threading.Lock()


def _make_analysis_data_uri(image_data, max_side=960, quality=76):
    """Resize uploaded images for vision analysis only (with SHA-256 cache); generation still uses sharp originals."""
    raw_b64, _ = split_data_uri(image_data)
    cache_key = (hashlib.sha256(raw_b64.encode("ascii", errors="ignore")).hexdigest(), max_side, quality)
    with _ANALYSIS_IMG_CACHE_LOCK:
        cached = _ANALYSIS_IMG_CACHE.get(cache_key)
    if cached:
        return cached
    try:
        raw = base64.b64decode(raw_b64)
        with Image.open(BytesIO(raw)) as img:
            img = img.convert("RGB")
            img.thumbnail((max_side, max_side), Image.LANCZOS)
            out = BytesIO()
            img.save(out, format="JPEG", quality=quality)
        compressed = base64.b64encode(out.getvalue()).decode()
        uri = f"data:image/jpeg;base64,{compressed}"
        with _ANALYSIS_IMG_CACHE_LOCK:
            if len(_ANALYSIS_IMG_CACHE) > 64:
                _ANALYSIS_IMG_CACHE.clear()
            _ANALYSIS_IMG_CACHE[cache_key] = uri
        return uri
    except Exception:
        return make_data_uri(image_data)


def _analysis_backend(data):
    analyzer = normalize_analyzer(data.get("analyzer"))
    from functools import partial
    from services.custom_providers import get_provider, selected_model
    custom = get_provider(analyzer, "llm")
    if custom:
        return {"name": analyzer, "analyze": partial(doubao_cp_analyze, protocol=custom["protocol"]),
                "listing": partial(doubao_cp_generate_listing, protocol=custom["protocol"]),
                "api_key": custom["api_key"], "base_url": custom["base_url"], "model": selected_model(custom, data.get("analyzer_model"))}
    if analyzer == "superbaiss_llm":
        return {
            "name": analyzer,
            "analyze": doubao_cp_analyze,
            "listing": doubao_cp_generate_listing,
            "api_key": config.SUPERBAISS_LLM_API_KEY,
            "base_url": config.SUPERBAISS_LLM_BASE_URL,
            "model": config.SUPERBAISS_LLM_MODEL,
        }
    return {
        "name": "doubao_cp",
        "analyze": doubao_cp_analyze,
        "listing": doubao_cp_generate_listing,
        "api_key": config.DOUBAO_CP_API_KEY,
        "base_url": config.DOUBAO_CP_BASE_URL,
        "model": config.DOUBAO_CP_MODEL,
    }


def _generation_image_list(primary_b64, b64_list):
    """Return ordered unique generation reference images, preserving the primary first."""
    images = []
    seen = set()
    for img in [primary_b64] + list(b64_list or []):
        if not img or img in seen:
            continue
        seen.add(img)
        images.append(img)
    return images


@app.route("/api/listing", methods=["POST"])
def api_listing():
    data = get_json_object(request)
    if not normalize_analyzer(data.get("analyzer")):
        return jsonify({"error": "Unsupported analyzer. Use 'doubao_cp' or 'superbaiss_llm'."}), 400
    try:
        image_urls = _build_image_urls(data)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    if not image_urls:
        return jsonify({"error": "需要 base64 或 image_url"}), 400

    backend = _analysis_backend(data)
    listing = backend["listing"](image_urls=image_urls, api_key=backend["api_key"],
                                 base_url=backend["base_url"], model=backend["model"],
                                 platform=data.get("platform", ""),
                                 lang=data.get("lang"), lang_label=data.get("langLabel", ""),
                                 product_name=data.get("product_name", ""),
                                 extra_info=data.get("extra_info", ""),
                                 target_keywords=data.get("listing_keywords", ""),
                                 platform_rules=config.PLATFORM_CONFIG.get(data.get("platform", ""), {}).get("listing_rules", {}))
    return jsonify({"listing": listing, "analyzer": backend["name"]})


# ── Generate Images ──

@app.route("/api/generate", methods=["POST"])
def api_generate():
    data = get_json_object(request)
    b64 = data.get("base64", "")
    b64_list = data.get("base64_list") or []
    prompts = data.get("prompts", [])
    size = data.get("size", "1024x1360")
    provider = data.get("provider", "synvow")
    platform = data.get("platform", "")
    platform_label = data.get("platformLabel", "")
    country = data.get("country", "")
    country_label = data.get("countryLabel", "")
    lang = data.get("lang", "")
    lang_label = data.get("langLabel", "")
    text_enabled = data.get("text_enabled", True)
    mode = data.get("mode", "set")
    # Free creation is independent of commerce context. Do not persist a
    # stale product name from a previous product task into free-history rows.
    product_name = "" if mode == "free" else data.get("product_name", "")
    if mode == "free":
        platform = platform_label = country = country_label = lang = lang_label = ""

    if mode != "free" and not b64:
        return jsonify({"error": "需要上传图片"}), 400
    if b64 and not isinstance(b64, str):
        return jsonify({"error": "图片格式错误"}), 400
    if not isinstance(b64_list, list):
        return jsonify({"error": "参考图片格式错误"}), 400
    if any(item and not isinstance(item, str) for item in b64_list):
        return jsonify({"error": "参考图片格式错误"}), 400
    if not isinstance(prompts, list):
        return jsonify({"error": "提示词格式错误"}), 400
    if not prompts:
        return jsonify({"error": "需要至少一条提示词"}), 400
    if any(not isinstance(prompt, str) or not prompt.strip() for prompt in prompts):
        return jsonify({"error": "提示词不能为空且必须是字符串"}), 400
    prompts = [prompt.strip() for prompt in prompts]
    if len(prompts) > MAX_GENERATE_PROMPTS:
        return jsonify({"error": f"单次最多生成 {MAX_GENERATE_PROMPTS} 张图片"}), 400

    is_secondary = data.get("is_secondary_edit", False)
    if mode == "free" and is_secondary and not b64:
        return jsonify({"error": "参考图编辑需要先上传图片"}), 400
    generation_images = _generation_image_list(b64, b64_list)

    # Provider submit function mapping
    PROVIDER_SUBMIT = {
        "t8star": (t8star_submit, t8star_submit_secondary, "T8STAR_API_KEY", "T8STAR_MODEL", "T8STAR_BASE_URL"),
        "synvow": (synvow_submit, synvow_submit_secondary, "SYNVOW_API_KEY", "SYNVOW_MODEL", "SYNVOW_BASE_URL"),
        "xiaoxin_image": (xiaoxin_submit, xiaoxin_submit_secondary, "XIAOXIN_IMAGE_API_KEY", "XIAOXIN_IMAGE_MODEL", "XIAOXIN_IMAGE_BASE_URL"),
    }

    from services.custom_providers import get_provider, submit_image, selected_model
    custom = get_provider(provider, "image")
    if not isinstance(provider, str) or (provider not in PROVIDER_SUBMIT and not custom):
        return jsonify({"error": "未知生图源"}), 400
    if custom:
        submit_normal = submit_secondary = submit_image
        submit_func = submit_secondary if is_secondary else submit_normal
        submit_kwargs = {
            "api_key": custom["api_key"],
            "model": selected_model(custom, data.get("image_model")),
            "base_url": custom["base_url"],
            "protocol": custom.get("protocol", "images"),
            "fallback_base_url": custom.get("fallback_base_url", ""),
        }
    else:
        submit_normal, submit_secondary, key_attr, model_attr, base_url_attr = PROVIDER_SUBMIT[provider]
        submit_func = submit_secondary if is_secondary else submit_normal
        submit_kwargs = {"api_key": getattr(config, key_attr), "model": getattr(config, model_attr)}
    if provider == "xiaoxin_image" and not submit_kwargs["api_key"]:
        return jsonify({"error": "请先在全局设置中填写小新生图 API Key"}), 400
    if not custom and base_url_attr:
        submit_kwargs["base_url"] = getattr(config, base_url_attr)

    job_id = uuid.uuid4().hex[:12]

    # Build prompt prefix. Free creation deliberately passes the user's
    # prompt through unchanged; all commerce constraints belong to the
    # set/detail modes only.
    prefix_parts = []
    if mode != "free" and product_name:
        prefix_parts.append(f"产品：{product_name}")
    if mode != "free" and (platform_label or platform):
        prefix_parts.append(f"目标平台：{platform_label or platform}")
    if mode != "free" and (country or country_label):
        prefix_parts.append(f"目标国家：{country_label or country}")
    if mode != "free" and (lang or lang_label):
        if text_enabled:
            prefix_parts.append(f"图片中所有文字使用{lang_label or lang}")
        else:
            prefix_parts.append(f"视觉风格适配{lang_label or lang}目标市场")
    if mode != "free" and data.get("ratio"):
        prefix_parts.append(f"图片比例：{data.get('ratio')}，输出尺寸参考：{size}")
    if mode != "free" and not text_enabled:
        prefix_parts.append("画面中禁止出现任何文字、字符、logo、水印，仅输出纯净的商品视觉展示图")
    if mode != "free":
        prefix_parts.append("需严格结合当前提示词列表内容生成，不要只按单句关键词简化处理")
    prompt_prefix = "。".join(prefix_parts) if prefix_parts else ""

    total = len(prompts)
    free_prompt = ""
    free_image_count = total
    if mode == "free":
        free_prompt = str(data.get("free_prompt") or (prompts[0] if prompts else "")).strip()
        try:
            free_image_count = max(int(data.get("free_image_count") or total), 1)
        except (TypeError, ValueError):
            free_image_count = total

    jobs.create(job_id,
                status="generating",
                results=[None] * total,
                pending=[],
                provider=provider,
                image_model=submit_kwargs["model"],
                mode=data.get("mode", "set"),
                prompts=prompts,
                free_prompt=free_prompt,
                free_image_count=free_image_count,
                platform=platform,
                platform_label=platform_label,
                country=country,
                country_label=country_label,
                lang=lang,
                lang_label=lang_label,
                ratio=data.get("ratio", ""),
                product_name=product_name,
                size=size,
                text_enabled=text_enabled,
                reference_image_count=len(generation_images),
                created_at=time.time(),
                done=0,
                failed=0,
                submitting=total,
                total=total)
    persist_job_history(job_id)

    threading.Thread(
        target=_submit_generation_job,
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
            prompt_prefix,
        ),
        daemon=True,
    ).start()

    return jsonify({"job_id": job_id, "total": total})


@app.route("/generated/<filename>")
def generated_file(filename):
    return send_from_directory(GENERATED_FOLDER, filename)


@app.route("/uploads/<filename>")
def uploaded_file(filename):
    return send_from_directory(config.UPLOAD_FOLDER, filename)


@app.route("/api/status/<job_id>")
def api_status(job_id):
    jobs.cleanup_expired()

    job = jobs.get_snapshot(job_id)
    if not job:
        job = _status_from_history(job_id)
    if not job:
        return jsonify({"error": "任务不存在"}), 404

    return jsonify(job)


@app.route("/api/history", methods=["GET"])
def api_history_list():
    def _clean_arg(name):
        return (request.args.get(name) or "").strip()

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
    filters = {key: value for key, value in filters.items() if value not in ("", None)}
    return jsonify({"items": history.list(filters=filters)})


@app.route("/api/history/<job_id>", methods=["GET"])
def api_history_detail(job_id):
    job = jobs.get_detail_snapshot(job_id) or history.get(job_id)
    if not job:
        return jsonify({"error": "任务不存在"}), 404
    job["job_id"] = job_id
    return jsonify(job)


@app.route("/api/history/<job_id>", methods=["DELETE"])
def api_history_delete(job_id):
    # Remove the live copy too; otherwise an active job can re-persist itself
    # after the user deletes its history entry.
    with jobs._lock:
        existed_in_memory = job_id in jobs._jobs
        if existed_in_memory:
            del jobs._jobs[job_id]
    deleted = history.delete(job_id) or existed_in_memory
    return jsonify({"ok": deleted})


@app.route("/api/history", methods=["DELETE"])
def api_history_clear():
    with jobs._lock:
        jobs._jobs.clear()
    history.clear()
    return jsonify({"ok": True})


def _read_free_templates():
    try:
        with open(FREE_TEMPLATES_PATH, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return []


def _write_free_templates(items):
    directory = os.path.dirname(FREE_TEMPLATES_PATH)
    fd, tmp_path = tempfile.mkstemp(prefix="free_templates_", suffix=".json", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, FREE_TEMPLATES_PATH)
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def _normalize_free_template(data, existing=None):
    data = data if isinstance(data, dict) else {}
    now = time.time()
    name = str(data.get("name") or (existing or {}).get("name") or "").strip()
    prompt = str(data.get("prompt") or (existing or {}).get("prompt") or "").strip()
    if not name:
        raise ValueError("模板名称不能为空")
    if len(name) > 100:
        raise ValueError("模板名称不能超过100个字符")
    if not prompt:
        raise ValueError("模板 Prompt 不能为空")
    if len(prompt) > 20000:
        raise ValueError("模板 Prompt 不能超过20000个字符")
    tags = data.get("tags", (existing or {}).get("tags", []))
    if isinstance(tags, str):
        tags = [x.strip() for x in tags.replace("，", ",").split(",") if x.strip()]
    if not isinstance(tags, list):
        tags = []
    tags = [str(x).strip()[:40] for x in tags if str(x).strip()][:12]
    return {
        "id": (existing or {}).get("id") or f"tpl_{uuid.uuid4().hex[:12]}",
        "name": name,
        "prompt": prompt,
        "tags": tags,
        "favorite": bool(data.get("favorite", (existing or {}).get("favorite", False))),
        "use_count": max(0, int(data.get("use_count", (existing or {}).get("use_count", 0)) or 0)),
        "created_at": (existing or {}).get("created_at") or now,
        "updated_at": now,
    }


@app.route("/api/free-templates", methods=["GET"])
def api_free_templates_list():
    with FREE_TEMPLATES_LOCK:
        items = _read_free_templates()
    items.sort(key=lambda item: (not bool(item.get("favorite")), -(item.get("updated_at") or 0)))
    return jsonify({"items": items})


@app.route("/api/free-templates", methods=["POST"])
def api_free_templates_create():
    data = get_json_object(request)
    try:
        item = _normalize_free_template(data)
    except (TypeError, ValueError) as exc:
        return jsonify({"error": str(exc)}), 400
    with FREE_TEMPLATES_LOCK:
        items = _read_free_templates()
        items.append(item)
        _write_free_templates(items)
    return jsonify(item), 201


@app.route("/api/free-templates/<template_id>", methods=["PUT"])
def api_free_templates_update(template_id):
    data = get_json_object(request)
    with FREE_TEMPLATES_LOCK:
        items = _read_free_templates()
        index = next((i for i, item in enumerate(items) if item.get("id") == template_id), None)
        if index is None:
            return jsonify({"error": "模板不存在"}), 404
        existing = items[index]
        try:
            item = _normalize_free_template(data, existing=existing)
        except (TypeError, ValueError) as exc:
            return jsonify({"error": str(exc)}), 400
        items[index] = item
        _write_free_templates(items)
    return jsonify(item)


@app.route("/api/free-templates/<template_id>", methods=["DELETE"])
def api_free_templates_delete(template_id):
    with FREE_TEMPLATES_LOCK:
        items = _read_free_templates()
        kept = [item for item in items if item.get("id") != template_id]
        if len(kept) == len(items):
            return jsonify({"error": "模板不存在"}), 404
        _write_free_templates(kept)
    return jsonify({"ok": True})


@app.route("/api/storage", methods=["GET"])
def api_storage_stats():
    return jsonify({
        "uploads": _storage_stats("uploads"),
        "generated": _storage_stats("generated"),
    })


@app.route("/api/storage/<area>", methods=["GET"])
def api_storage_files(area):
    if area not in STORAGE_AREAS:
        return jsonify({"error": "未知空间"}), 404
    try:
        page = max(int(request.args.get("page", 1) or 1), 1)
        per_page = min(max(int(request.args.get("per_page", 24) or 24), 1), 100)
    except (TypeError, ValueError):
        return jsonify({"error": "page 和 per_page 必须是整数"}), 400
    files = _list_storage_files(area)
    start = (page - 1) * per_page
    return jsonify({
        "area": area,
        "page": page,
        "per_page": per_page,
        "total": len(files),
        "items": files[start:start + per_page],
    })


@app.route("/api/storage/<area>", methods=["DELETE"])
def api_storage_delete(area):
    if area not in STORAGE_AREAS:
        return jsonify({"error": "未知空间"}), 404
    data = get_json_object(request)
    folder = _storage_dir(area)
    filenames = data.get("filenames") or []
    if not isinstance(filenames, list):
        return jsonify({"error": "filenames 必须是数组"}), 400
    if data.get("all"):
        filenames = [item["name"] for item in _list_storage_files(area)]
    older_than_days = data.get("older_than_days")
    if older_than_days is not None:
        try:
            cutoff = time.time() - float(older_than_days) * 86400
        except (TypeError, ValueError):
            return jsonify({"error": "older_than_days 必须是数字"}), 400
        filenames = [
            item["name"] for item in _list_storage_files(area)
            if item["mtime"] < cutoff
        ]
    if not filenames and older_than_days is not None:
        return jsonify({"ok": True, "deleted": [], "stats": _storage_stats(area)})
    if not filenames:
        return jsonify({"error": "未选择文件"}), 400

    deleted = []
    for name, path in _resolve_storage_files(area, filenames)[1]:
        try:
            os.remove(path)
            deleted.append(name)
        except OSError:
            pass
    return jsonify({"ok": True, "deleted": deleted, "stats": _storage_stats(area)})


@app.route("/api/storage/download", methods=["POST"])
def api_storage_download_create():
    data = get_json_object(request)
    area = data.get("area", "generated")
    filenames = data.get("filenames") or []
    if area not in STORAGE_AREAS:
        return jsonify({"error": "未知空间"}), 404
    if not filenames:
        filenames = [item["name"] for item in _list_storage_files(area)]
    _, resolved = _resolve_storage_files(area, filenames)
    if not resolved:
        return jsonify({"error": "未选择可下载文件"}), 400

    zip_name = f"{area}_{uuid.uuid4().hex[:10]}.zip"
    zip_path = os.path.join(STORAGE_ZIP_FOLDER, zip_name)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, path in resolved:
            zf.write(path, arcname=name)
    return jsonify({"ok": True, "download_url": f"/api/storage/download/{zip_name}"})


@app.route("/api/storage/download/<filename>", methods=["GET"])
def api_storage_download_file(filename):
    safe = _safe_storage_name(filename)
    if not safe or not safe.endswith(".zip"):
        return jsonify({"error": "无效文件"}), 400
    path = os.path.join(STORAGE_ZIP_FOLDER, safe)
    if not os.path.isfile(path):
        return jsonify({"error": "文件不存在"}), 404
    return send_file(path, as_attachment=True, download_name=safe)


@app.route("/api/stitch", methods=["POST"])
def api_stitch():
    """Manually stitch generated images into a vertical long image."""
    data = get_json_object(request)
    filenames = data.get("filenames", [])
    if not isinstance(filenames, list) or not filenames or len(filenames) < 2:
        return jsonify({"error": "至少需要2张图片"}), 400

    image_paths = []
    for fn in filenames:
        if not isinstance(fn, str):
            return jsonify({"error": "文件名必须是字符串"}), 400
        if ".." in fn or "/" in fn or "\\" in fn:
            return jsonify({"error": f"无效文件名: {fn}"}), 400
        p = os.path.join(GENERATED_FOLDER, fn)
        if not os.path.exists(p):
            return jsonify({"error": f"文件不存在: {fn}"}), 404
        image_paths.append(p)

    stitch_filename = f"stitch_{uuid.uuid4().hex[:8]}.webp"
    out = stitch_images(image_paths, stitch_filename)
    if not out:
        return jsonify({"error": "拼接失败"}), 500

    return jsonify({"ok": True, "stitched_url": f"/generated/{stitch_filename}"})


if __name__ == "__main__":
    threading.Thread(target=_poll_worker, daemon=True).start()

    frozen = getattr(sys, "frozen", False)
    if not frozen:
        debug = config.DEBUG
    else:
        debug = False
        def _open_browser_when_ready():
            import webbrowser
            time.sleep(0.9)
            webbrowser.open(f"http://127.0.0.1:{config.PORT}")
        threading.Thread(target=_open_browser_when_ready, daemon=True).start()
    app.run(host=config.BIND_HOST, port=config.PORT, debug=debug, threaded=True, use_reloader=False)
