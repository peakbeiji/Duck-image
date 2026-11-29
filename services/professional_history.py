"""Persistent history storage for professional-mode generation jobs."""

import os

import config
from services.history_manager import HISTORY_TTL_SECONDS, HistoryManager


PROFESSIONAL_HISTORY_TTL_SECONDS = HISTORY_TTL_SECONDS
PROFESSIONAL_HISTORY_PATH = os.path.join(config.WRITABLE_DIR, "history", "professional_jobs.json")


class ProfessionalHistory(HistoryManager):
    """JSON-backed store isolated from legacy generation history."""

    def __init__(self, path: str = PROFESSIONAL_HISTORY_PATH):
        super().__init__(
            path=path,
            ttl_seconds=PROFESSIONAL_HISTORY_TTL_SECONDS,
            tmp_prefix="professional_jobs_",
            default_mode="professional",
            restart_error_message="Professional submission was interrupted by a service restart.",
        )

    def summary_item(self, job_id: str, job: dict) -> dict:
        results = job.get("results") or []
        return {
            "job_id": job_id,
            "status": job.get("status", "unknown"),
            "mode": job.get("mode", "professional"),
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
        }


professional_history = ProfessionalHistory()
