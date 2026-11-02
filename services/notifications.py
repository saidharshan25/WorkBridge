"""
services/notifications.py — In-App Notification Service for WorkBridge.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional
from bson import ObjectId

from database.mongodb import get_notifications_collection

logger = logging.getLogger(__name__)


def create_notification(
    user_id: str,
    notification_type: str = "",
    title: str = "",
    message: str = "",
    link: str = "",
    related_id: str = "",
    **kwargs,
) -> Optional[ObjectId]:
    """
    Create a new in-app notification for a user.
    """
    if not user_id:
        return None

    ntype = notification_type or kwargs.get("type", "general")
    try:
        notifications_col = get_notifications_collection()
        doc = {
            "user_id": str(user_id),
            "type": str(ntype),
            "title": str(title),
            "message": str(message),
            "link": str(link or ""),
            "related_id": str(related_id or ""),
            "is_read": False,
            "created_at": datetime.now(timezone.utc),
            "read_at": None,
        }
        res = notifications_col.insert_one(doc)
        return res.inserted_id
    except Exception as exc:
        logger.warning("Failed to create notification for user %s: %s", user_id, exc)
        return None


def get_unread_notifications_count(user_id: str) -> int:
    """Return count of unread notifications for a specific user."""
    if not user_id:
        return 0
    try:
        notifications_col = get_notifications_collection()
        return notifications_col.count_documents({"user_id": str(user_id), "is_read": False})
    except Exception:
        return 0


def mark_notification_as_read(notification_id: str, user_id: str) -> bool:
    """
    Mark an individual notification as read.
    Enforces that notification belongs to the specified user_id.
    """
    if not notification_id or not user_id:
        return False
    try:
        notifications_col = get_notifications_collection()
        oid = None
        try:
            oid = ObjectId(str(notification_id))
        except Exception:
            pass

        query = {
            "$or": [{"_id": oid}, {"_id": str(notification_id)}],
            "user_id": str(user_id),
        }
        now = datetime.now(timezone.utc)
        result = notifications_col.update_one(query, {"$set": {"is_read": True, "read_at": now}})
        return result.modified_count > 0
    except Exception as exc:
        logger.warning("Failed to mark notification %s as read: %s", notification_id, exc)
        return False


def mark_all_notifications_as_read(user_id: str) -> int:
    """Mark all unread notifications for a user as read."""
    if not user_id:
        return 0
    try:
        notifications_col = get_notifications_collection()
        now = datetime.now(timezone.utc)
        result = notifications_col.update_many(
            {"user_id": str(user_id), "is_read": False},
            {"$set": {"is_read": True, "read_at": now}},
        )
        return result.modified_count
    except Exception as exc:
        logger.warning("Failed to mark all notifications as read for %s: %s", user_id, exc)
        return 0
