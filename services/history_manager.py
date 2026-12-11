"""Persistent history storage for image generation jobs."""

import copy
import json
import os
import tempfile
import threading
import time
from typing import Dict, Iterable, Optional, Tuple


HISTORY_TTL_SECONDS = 7 * 24 * 3600


class HistoryManager:
    """Small JSON-backed job history store."""

    def __init__(
        self,
        path: str,
        ttl_seconds: int = HISTORY_TTL_SECONDS,
        tmp_prefix: str = "jobs_",
        default_mode: str = "set",
        restart_error_message: str = "服务重启导致提交中断，请重新生成该图",
    ):
        self.path = path
        self.ttl_seconds = ttl_seconds
        self.tmp_prefix = tmp_prefix
        self.default_mode = default_mode
        self.restart_error_message = restart_error_message
        self._lock = threading.Lock()
        os.makedirs(os.path.dirname(path), exist_ok=True)

    def _read_unlocked(self) -> Dict[str, dict]:
        try:
            with open(self.path, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except FileNotFoundError:
            return {}
        except Exception:
            return {}

    def _write_unlocked(self, data: Dict[str, dict]):
        directory = os.path.dirname(self.path)
        os.makedirs(directory, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(prefix=self.tmp_prefix, suffix=".json", dir=directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(tmp_path, self.path)
        finally:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    def _json_safe(self, job: dict) -> dict:
        return json.loads(json.dumps(copy.deepcopy(job), ensure_ascii=False, default=str))

    def upsert(self, job_id: str, job: dict):
        with self._lock:
            data = self._read_unlocked()
            item = self._json_safe(job)
            item.setdefault("created_at", time.time())
            item["job_id"] = job_id
            data[job_id] = item
            self._write_unlocked(self._clean_expired_unlocked(data))

    def _clean_expired_unlocked(self, data: Dict[str, dict]) -> Dict[str, dict]:
        now = time.time()
        kept = {}
        for job_id, job in data.items():
            if job.get("status") in ("done", "failed"):
                completed_at = job.get("completed_at") or job.get("created_at") or 0
                if completed_at and now - float(completed_at) > self.ttl_seconds:
                    continue
            kept[job_id] = job
        return kept

    def _contains_any(self, values: Iterable[object], needle: str) -> bool:
        if not needle:
            return True
        needle = needle.lower()
        return any(needle in str(value or "").lower() for value in values)

    def _matches_filters(self, job_id: str, job: dict, filters: Optional[dict]) -> bool:
        if not filters:
            return True

        product_name = filters.get("product_name", "")
        if product_name and not self._contains_any([job.get("product_name")], product_name):
            return False

        target = filters.get("target", "")
        if target and not self._contains_any([
            job.get("platform"),
            job.get("platform_label"),
            job.get("country"),
            job.get("country_label"),
            job.get("lang"),
            job.get("lang_label"),
        ], target):
            return False

        status = filters.get("status", "")
        if status:
            job_status = str(job.get("status", "unknown")).lower()
            try:
                failed = int(job.get("failed") or 0)
            except (TypeError, ValueError):
                failed = 0
            if status == "failed":
                if job_status != "failed" and failed <= 0:
                    return False
            elif job_status != status:
                return False

        created_at = float(job.get("created_at") or 0)
        created_from = filters.get("created_from")
        if created_from is not None and created_at < float(created_from):
            return False
        created_to = filters.get("created_to")
        if created_to is not None and created_at > float(created_to):
            return False

        keyword = filters.get("keyword", "")
        if keyword:
            prompts = job.get("prompts") or []
            keyword_values = [
                job_id,
                job.get("product_name"),
                job.get("free_prompt"),
                job.get("free_image_count"),
                job.get("provider"),
                job.get("mode"),
                job.get("platform"),
                job.get("platform_label"),
                job.get("country"),
                job.get("country_label"),
                job.get("lang"),
                job.get("lang_label"),
                job.get("ratio"),
                job.get("size"),
            ]
            keyword_values.extend(prompts if isinstance(prompts, list) else [])
            if not self._contains_any(keyword_values, keyword):
                return False

        return True

    def matches_filters(self, job_id: str, job: dict, filters: Optional[dict]) -> bool:
        return self._matches_filters(job_id, job, filters)

    def summary_item(self, job_id: str, job: dict) -> dict:
        results = job.get("results") or []
        prompts = job.get("prompts") or []
        free_prompt = job.get("free_prompt", "") or (
            prompts[0] if job.get("mode") == "free" and isinstance(prompts, list) and prompts else ""
        )
        return {
            "job_id": job_id,
            "status": job.get("status", "unknown"),
            "mode": job.get("mode", self.default_mode),
            "provider": job.get("provider", ""),
            "created_at": job.get("created_at"),
            "completed_at": job.get("completed_at"),
            "done": job.get("done", 0),
            "failed": job.get("failed", 0),
            "total": job.get("total", 0),
            "success_count": len([r for r in results if r and r.get("success")]),
            "product_name": "" if job.get("mode") == "free" else job.get("product_name", ""),
            "free_prompt": free_prompt,
            "free_image_count": job.get("free_image_count", 0) or job.get("total", 0),
            "platform": "" if job.get("mode") == "free" else job.get("platform", ""),
            "platform_label": "" if job.get("mode") == "free" else job.get("platform_label", ""),
            "country": "" if job.get("mode") == "free" else job.get("country", ""),
            "country_label": "" if job.get("mode") == "free" else job.get("country_label", ""),
            "lang": "" if job.get("mode") == "free" else job.get("lang", ""),
            "lang_label": "" if job.get("mode") == "free" else job.get("lang_label", ""),
            "ratio": job.get("ratio", ""),
        }

    def list(self, filters: Optional[dict] = None) -> list:
        with self._lock:
            data = self._clean_expired_unlocked(self._read_unlocked())
            self._write_unlocked(data)
            items = []
            for job_id, job in data.items():
                if not self._matches_filters(job_id, job, filters):
                    continue
                items.append(self.summary_item(job_id, job))
            return sorted(items, key=lambda x: x.get("created_at") or 0, reverse=True)

    def get(self, job_id: str) -> Optional[dict]:
        with self._lock:
            data = self._clean_expired_unlocked(self._read_unlocked())
            self._write_unlocked(data)
            job = data.get(job_id)
            return copy.deepcopy(job) if job else None

    def delete(self, job_id: str) -> bool:
        with self._lock:
            data = self._read_unlocked()
            existed = job_id in data
            if existed:
                del data[job_id]
                self._write_unlocked(data)
            return existed

    def clear(self):
        with self._lock:
            self._write_unlocked({})

    def active_jobs(self) -> Iterable[Tuple[str, dict]]:
        with self._lock:
            data = self._clean_expired_unlocked(self._read_unlocked())
            changed = False
            for job_id, job in data.items():
                if job.get("status") in ("done", "failed"):
                    continue
                if job.get("submitting", 0) > 0:
                    pending_indexes = {
                        task.get("index")
                        for task in (job.get("pending") or [])
                        if isinstance(task, dict)
                    }
                    results = list(job.get("results") or [])
                    for index, result in enumerate(results):
                        if result is None and index not in pending_indexes:
                            results[index] = {
                                "success": False,
                                "error": self.restart_error_message,
                            }
                            changed = True
                    job["results"] = results
                    job["submitting"] = 0
                    job["done"] = len([r for r in results if r and r.get("success")])
                    job["failed"] = len([r for r in results if r and not r.get("success")])
                    if not job.get("pending"):
                        job["status"] = "failed" if results and job["done"] == 0 else "done"
                        job.setdefault("completed_at", time.time())
                    changed = True
                if job.get("status") not in ("done", "failed") and job.get("pending"):
                    yield job_id, copy.deepcopy(job)
            if changed:
                self._write_unlocked(data)
