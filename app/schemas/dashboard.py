from typing import Any

from pydantic import BaseModel


class DashboardSummary(BaseModel):
    analyses_total: int
    analyses_last_7_days: int
    references_active: int
    matches_pending_review: int
    matches_escalated: int
    cases_by_status: dict[str, int]
    unacknowledged_security_events: int
    recent_matches: list[dict[str, Any]]
    notice: str
