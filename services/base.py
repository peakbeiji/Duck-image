"""Shared utilities for image generation services."""

import base64
import logging
import threading
import urllib.request
from typing import Optional, Tuple

import requests
from requests.adapters import HTTPAdapter

logger = logging.getLogger(__name__)
_REAL_SESSION_CLS = requests.Session
_THREAD_SESSIONS = threading.local()


def _get_pooled_session(trust_env: bool):
    if requests.Session is not _REAL_SESSION_CLS:
        s = requests.Session()
        s.trust_env = trust_env
        return s, True
    attr = "proxy_session" if trust_env else "direct_session"
    sess = getattr(_THREAD_SESSIONS, attr, None)
    if sess is None:
        sess = requests.Session()
        sess.trust_env = trust_env
        adapter = HTTPAdapter(pool_connections=32, pool_maxsize=64)
        sess.mount("http://", adapter)
        sess.mount("https://", adapter)
        setattr(_THREAD_SESSIONS, attr, sess)
    return sess, False


RETRYABLE_POLL_HTTP_STATUSES = frozenset((408, 409, 425, 429))


MIME_TO_EXT = {
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}


def split_data_uri(image_data: str) -> Tuple[str, str]:
    """Return (raw_base64, mime_type) from a raw base64 string or Data URI."""
    if image_data.startswith("data:") and "," in image_data:
        header, raw_b64 = image_data.split(",", 1)
        mime = header[5:].split(";", 1)[0] or "image/png"
        return raw_b64, mime
    _, mime = detect_mime(image_data)
    return image_data, mime


def detect_mime(b64: str) -> Tuple[str, str]:
    """Detect mime type and extension from base64 data header.
    Returns (ext, mime_type) tuple.
    """
    if b64.startswith("data:"):
        _, mime = split_data_uri(b64)
        return MIME_TO_EXT.get(mime, "png"), mime
    if b64.startswith("/9j/"):
        return "jpg", "image/jpeg"
    if b64.startswith("iVBORw0KGgo"):
        return "png", "image/png"
    if b64.startswith("UklGR"):
        return "webp", "image/webp"
    return "png", "image/png"


def make_data_uri(image_data: str) -> str:
    """Build a correctly typed Data URI from raw base64 or return an existing one."""
    if image_data.startswith("data:"):
        return image_data
    _, mime = detect_mime(image_data)
    return f"data:{mime};base64,{image_data}"


def _has_system_proxy() -> bool:
    """Return True if OS or environment defines an HTTP/HTTPS/ALL proxy."""
    try:
        proxies = urllib.request.getproxies() or {}
    except Exception:
        return False
    return any(str(proxies.get(key) or "").strip() for key in ("http", "https", "all"))


def request_without_env_proxy(method: str, url: str, **kwargs):
    """Issue a direct request first (reusing keep-alive pool), falling back once to system proxy on connect errors."""
    stream = bool(kwargs.get("stream"))
    session, ephemeral = _get_pooled_session(trust_env=False)
    try:
        return session.request(method, url, **kwargs)
    except (requests.exceptions.ConnectionError, requests.exceptions.ConnectTimeout):
        if not _has_system_proxy():
            raise
        logger.info("Direct request failed for %s; retrying once via system proxy", url)
    finally:
        if ephemeral and not stream and hasattr(session, "close"):
            session.close()

    proxy_session, proxy_ephemeral = _get_pooled_session(trust_env=True)
    try:
        return proxy_session.request(method, url, **kwargs)
    finally:
        if proxy_ephemeral and not stream and hasattr(proxy_session, "close"):
            proxy_session.close()


def permanent_poll_http_failure(response, provider_name: str) -> Optional[dict]:
    """Turn non-retryable HTTP client errors into a terminal task result."""
    status = getattr(response, "status_code", None)
    if (
        not isinstance(status, int)
        or status < 400
        or status >= 500
        or status in RETRYABLE_POLL_HTTP_STATUSES
    ):
        return None

    try:
        detail = " ".join(str(response.text or "").split())[:200]
    except Exception:
        detail = ""
    error = f"{provider_name}轮询失败 (HTTP {status})"
    if detail:
        error = f"{error}: {detail}"
    return {"success": False, "task_failed": True, "error": error}


def extract_task_id(data: dict) -> Optional[str]:
    """Extract task_id from various API response formats."""
    inner = data.get("data")
    if isinstance(inner, str) and inner:
        return inner
    if isinstance(inner, dict):
        task_id = inner.get("task_id") or inner.get("id") or inner.get("taskId")
        if task_id:
            return task_id
    return data.get("task_id") or data.get("id") or data.get("taskId")


def poll_t8star(api_base: str, meta: dict) -> Optional[dict]:
    """Shared poll logic for T8Star-compatible APIs (t8star, t8star_url).
    Returns result dict or None if still pending.
    """
    headers = meta["headers"]
    task_id = meta["task_id"]

    try:
        url = f"{api_base}/v1/images/tasks/{task_id}"
        if meta.get("no_proxy"):
            pr = request_without_env_proxy("GET", url, headers=headers, timeout=30)
        else:
            pr = requests.get(url, headers=headers, timeout=30)
        terminal_error = permanent_poll_http_failure(pr, "T8Star")
        if terminal_error:
            return terminal_error
        pr.raise_for_status()
        pj = pr.json()
    except Exception as e:
        logger.warning("T8Star poll temp error, will retry: %s", e)
        return None

    if not isinstance(pj, dict):
        return {"success": False, "task_failed": True, "error": "T8Star任务状态响应格式异常"}
    task_data = pj.get("data", pj)
    if not isinstance(task_data, dict):
        return {"success": False, "task_failed": True, "error": "T8Star任务状态响应格式异常"}

    status = str(task_data.get("status", "")).strip().lower()
    finish_time = task_data.get("finish_time")
    progress = task_data.get("progress")
    logger.info("T8Star task=%s status=%r progress=%s", task_id, status, progress)

    if status in ("failure", "failed", "error", "exception", "cancelled", "canceled", "expired", "rejected"):
        reason = task_data.get("fail_reason") or task_data.get("message") or task_data.get("error") or "未知错误"
        logger.warning("T8Star task=%s failed: %s", task_id, reason)
        return {"success": False, "task_failed": True, "error": f"任务失败: {str(reason)[:200]}"}

    completed = status in ("success", "succeeded", "completed", "done", "finished")
    if not completed and progress:
        completed = str(progress) in ("100", "100%")
    if not completed and finish_time:
        try:
            completed = float(finish_time) > 0
        except (ValueError, TypeError):
            pass

    if completed:
        img_container = task_data.get("data") or {}
        items = img_container.get("data", []) if isinstance(img_container, dict) else []

        if isinstance(items, list) and len(items) > 0:
            item = items[0]
            if isinstance(item, str) and item.startswith(("http://", "https://")):
                return {"success": True, "image_url": item}
            if not isinstance(item, dict):
                return {"success": False, "task_failed": True, "error": "任务完成但图片数据格式异常"}
            image_url = item.get("url") or item.get("image_url") or item.get("imageUrl")
            if image_url:
                logger.info("T8Star task=%s completed with image URL", task_id)
                return {"success": True, "image_url": image_url}
            if item.get("b64_json"):
                b64 = item["b64_json"]
                if b64.startswith("data:"):
                    b64 = b64.split(",", 1)[1]
                try:
                    return {"success": True, "image_data": base64.b64decode(b64)}
                except Exception:
                    return {"success": False, "task_failed": True, "error": "任务完成但图片 Base64 数据无效"}

        logger.warning("T8Star task=%s completed but no image in response", task_id)
        return {"task_failed": True, "error": "任务完成但未提取到图片"}

    return None
