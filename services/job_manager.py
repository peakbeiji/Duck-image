"""Job manager — thread-safe storage and lifecycle for generation jobs."""

import copy
import time
import threading
from typing import Dict, List, Optional, Tuple


JOB_EXPIRY_SECONDS = 3600  # Clean up completed jobs after 1 hour


class JobManager:
    """Thread-safe job storage with automatic expiry cleanup."""

    def __init__(self):
        self._jobs = {}  # type: Dict[str, dict]
        self._lock = threading.Lock()

    def create(self, job_id: str, **kwargs) -> dict:
        """Create a new job and return it."""
        job = {"status": "generating", **kwargs}
        if job.get("status") == "done":
            job.setdefault("completed_at", time.time())
        with self._lock:
            self._jobs[job_id] = job
        return job

    def get(self, job_id: str) -> Optional[dict]:
        """Get a job by ID."""
        with self._lock:
            return self._jobs.get(job_id)

    def load(self, job_id: str, job: dict):
        """Load a persisted job into memory."""
        with self._lock:
            self._jobs[job_id] = copy.deepcopy(job)

    def update(self, job_id: str, **kwargs) -> Optional[dict]:
        """Update job fields. Returns the job dict."""
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                job.update(kwargs)
            return job

    def _maybe_complete(self, job: dict):
        pending = job.get("pending") or []
        submitting = job.get("submitting", 0)
        total = job.get("total", 0)
        settled = job.get("done", 0) + job.get("failed", 0)
        if not pending and submitting <= 0 and settled >= total:
            all_failed = total > 0 and job.get("done", 0) == 0 and job.get("failed", 0) >= total
            job["status"] = "failed" if all_failed else "done"
            job["completed_at"] = time.time()

    def set_result(self, job_id: str, index: int, result: dict):
        """Set a single result at the given index."""
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                previous = job["results"][index]
                job["results"][index] = result
                if previous is None:
                    if result.get("success"):
                        job["done"] = job.get("done", 0) + 1
                    else:
                        job["failed"] = job.get("failed", 0) + 1
                self._maybe_complete(job)

    def replace_result(self, job_id: str, index: int, result: dict):
        """Replace a result without changing done/failed counters."""
        with self._lock:
            job = self._jobs.get(job_id)
            if job and 0 <= index < len(job.get("results", [])):
                job["results"][index] = result

    def set_pending(self, job_id: str, pending_tasks: list):
        """Update the pending tasks list."""
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                job["pending"] = pending_tasks
                self._maybe_complete(job)

    def add_pending(self, job_id: str, pending_task: dict):
        """Append a pending task while submissions are still running."""
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                task = copy.deepcopy(pending_task)
                task.setdefault("created_at", time.time())
                job.setdefault("pending", []).append(task)

    def finish_submission(self, job_id: str):
        """Mark one prompt submission attempt as finished."""
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                job["submitting"] = max(0, job.get("submitting", 0) - 1)
                self._maybe_complete(job)

    def set_pending_after_poll(self, job_id: str, polled_tasks: list, still_pending: list):
        """Replace only tasks that were part of this poll pass."""
        def task_key(task):
            meta = task.get("meta") or {}
            return (task.get("index"), meta.get("task_id") or meta.get("id") or meta.get("taskId"))

        polled_keys = {task_key(task) for task in polled_tasks}
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                preserved = [
                    task for task in job.get("pending", [])
                    if task_key(task) not in polled_keys
                ]
                job["pending"] = preserved + copy.deepcopy(still_pending)
                self._maybe_complete(job)

    def complete_job(self, job_id: str):
        """Mark job as done."""
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                job["status"] = "done"
                job["completed_at"] = time.time()

    def cleanup_expired(self):
        """Remove completed jobs older than JOB_EXPIRY_SECONDS."""
        now = time.time()
        expired_ids = []
        with self._lock:
            for job_id, job in self._jobs.items():
                if job.get("status") in ("done", "failed"):
                    completed_at = job.get("completed_at", 0)
                    if completed_at and (now - completed_at) > JOB_EXPIRY_SECONDS:
                        expired_ids.append(job_id)
            for job_id in expired_ids:
                del self._jobs[job_id]

    def get_jobs_to_poll(self) -> List[Tuple[str, dict]]:
        """Return list of (job_id, job) tuples for jobs that need polling."""
        with self._lock:
            return [
                (job_id, copy.deepcopy(job))
                for job_id, job in self._jobs.items()
                if job["status"] not in ("done", "failed") and job.get("pending")
            ]

    def get_snapshot(self, job_id: str) -> Optional[dict]:
        """Get a snapshot of job status for API response."""
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return None
            return {
                "status": job["status"],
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

    def get_detail_snapshot(self, job_id: str) -> Optional[dict]:
        """Get a serializable copy of the full job state."""
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return None
            return copy.deepcopy(job)


# Global singleton
jobs = JobManager()
