"""Organisation, room, and viewer access control checks."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional, Tuple

from .indexes import RenewalContext


def check_access(
    ctx: RenewalContext,
    org: str,
    viewer: str,
    task_id: str,
    q_at: datetime,
) -> Tuple[bool, Optional[Dict[str, Any]], str]:
    """Verify viewer has an active room grant for the task in the same org at q_at.

    Returns (allowed, task_record_if_allowed, reason).
    """
    task = ctx.tasks_by_id.get(task_id)
    if task is None or task["org"] != org:
        return False, None, "Task not found in viewer's organisation"

    if task["_at"] > q_at:
        return False, None, "Task does not exist yet at question timestamp"

    staff = ctx.resolve_staff(org, viewer)
    if staff is not None and not staff.get("active", True):
        return False, None, "Viewer account is inactive"

    entries = ctx.access_by_key.get((org, task["room"], viewer), [])
    latest: Optional[Dict[str, Any]] = None
    for entry in entries:
        if entry["_at"] <= q_at:
            latest = entry
        else:
            break

    if latest is None:
        return False, None, "No access grant exists for viewer in this room at question time"

    if latest["state"] != "grant":
        return False, None, f"Viewer access was revoked by {latest['id']} at {latest['at']}"

    return True, task, f"Granted by {latest['id']} at {latest['at']}"
