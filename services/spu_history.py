"""Persistent history storage for SPU-mode generation jobs."""

import os

import config
from services.history_manager import HISTORY_TTL_SECONDS, HistoryManager


SPU_HISTORY_TTL_SECONDS = HISTORY_TTL_SECONDS
SPU_HISTORY_PATH = os.path.join(config.WRITABLE_DIR, "history", "spu_jobs.json")


class SpuHistory(HistoryManager):
    """JSON-backed store isolated from legacy generation history."""

    def __init__(self, path: str = SPU_HISTORY_PATH):
        super().__init__(
            path=path,
            ttl_seconds=SPU_HISTORY_TTL_SECONDS,
            tmp_prefix="spu_jobs_",
            default_mode="spu",
            restart_error_message="Spu submission was interrupted by a service restart.",
        )

    def summary_item(self, job_id: str, job: dict) -> dict:
        results = job.get("results") or []
        return {
            "job_id": job_id,
            "status": job.get("status", "unknown"),
            "mode": job.get("mode", "spu"),
            "provider": job.get("provider", ""),
            "created_at": job.get("created_at"),
            "completed_at": job.get("completed_at"),
            "done": job.get("done", 0),
            "failed": job.get("failed", 0),
            "total": job.get("total", 0),
            "success_count": len([r for r in results if r and r.get("success")]),
            "product_name": job.get("product_name", ""),
            "platform": job.get("platform", ""),
            "platform_label": job.get("platform_label", ""),
            "country": job.get("country", ""),
            "country_label": job.get("country_label", ""),
            "lang": job.get("lang", ""),
            "lang_label": job.get("lang_label", ""),
            "ratio": job.get("ratio", ""),
            "size": job.get("size", ""),
            "skus": list(job.get("skus") or []),
        }


spu_history = SpuHistory()
