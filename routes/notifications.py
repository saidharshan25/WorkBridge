"""
routes/notifications.py — Notification Center routes for WorkBridge.

Routes:
    GET  /notifications               — View paginated notification list
    POST /notifications/<id>/read     — Mark individual notification as read
    POST /notifications/read-all      — Mark all notifications as read
    GET  /api/notifications/unread-count — JSON endpoint for header badge polling
"""

from __future__ import annotations

import logging
from bson import ObjectId
from flask import Blueprint, render_template, request, session, redirect, url_for, flash, jsonify

from database.mongodb import get_notifications_collection
from services.notifications import (
    mark_notification_as_read,
    mark_all_notifications_as_read,
    get_unread_notifications_count,
)

logger = logging.getLogger(__name__)

notifications_bp = Blueprint("notifications", __name__)


def login_required(f):
    """Decorator to enforce login."""
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to access your notifications.", "warning")
            return redirect(url_for("auth.login"))
        return f(*args, **kwargs)
    return decorated


@notifications_bp.route("/notifications", methods=["GET"])
@login_required
def notification_center():
    """Display user's notification center with status filter tabs and pagination."""
    user_id_str = str(session["user_id"])
    notifications_col = get_notifications_collection()

    filter_type = request.args.get("filter", "all").strip().lower()
    page = request.args.get("page", 1, type=int)
    per_page = 15

    query = {"user_id": user_id_str}
    if filter_type == "unread":
        query["is_read"] = False

    total_count = notifications_col.count_documents(query)
    total_unread = notifications_col.count_documents({"user_id": user_id_str, "is_read": False})

    skip = max(0, (page - 1) * per_page)
    notifications = list(
        notifications_col.find(query).sort("created_at", -1).skip(skip).limit(per_page)
    )

    total_pages = max(1, (total_count + per_page - 1) // per_page)

    return render_template(
        "notifications.html",
        notifications=notifications,
        total_count=total_count,
        total_unread=total_unread,
        filter_type=filter_type,
        page=page,
        total_pages=total_pages,
    )


@notifications_bp.route("/notifications/<notification_id>/read", methods=["POST"])
@login_required
def mark_read(notification_id):
    """Mark a single notification as read. Strict ownership enforced."""
    user_id_str = str(session["user_id"])
    success = mark_notification_as_read(notification_id, user_id_str)

    if request.is_json or request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return jsonify({"success": success})

    if not success:
        flash("Could not mark notification as read.", "error")
    return redirect(request.referrer or url_for("notifications.notification_center"))


@notifications_bp.route("/notifications/read-all", methods=["POST"])
@login_required
def mark_all_read():
    """Mark all notifications for authenticated user as read."""
    user_id_str = str(session["user_id"])
    count = mark_all_notifications_as_read(user_id_str)

    if request.is_json or request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return jsonify({"success": True, "count": count})

    flash(f"All notifications marked as read.", "success")
    return redirect(request.referrer or url_for("notifications.notification_center"))


@notifications_bp.route("/api/notifications/unread-count", methods=["GET"])
@login_required
def unread_count_api():
    """Lightweight API endpoint for unread badge updates."""
    user_id_str = str(session["user_id"])
    count = get_unread_notifications_count(user_id_str)
    return jsonify({"unread_count": count})
