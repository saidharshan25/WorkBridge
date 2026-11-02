"""
routes/reviews.py — Contract Reviews & Ratings Blueprint for WorkBridge.

Routes:
    GET  /contracts/<contract_id>/review — View review submission form
    POST /contracts/<contract_id>/review — Submit rating & written review
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from bson import ObjectId
from flask import Blueprint, render_template, request, session, redirect, url_for, flash, abort

from database.mongodb import (
    get_contracts_collection,
    get_reviews_collection,
    get_users_collection,
    get_contract_activities_collection,
)
from services.reviews import can_review_contract
from services.notifications import create_notification

logger = logging.getLogger(__name__)

reviews_bp = Blueprint("reviews", __name__)


def login_required(f):
    """Decorator to enforce login."""
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to submit a review.", "warning")
            return redirect(url_for("auth.login"))
        return f(*args, **kwargs)
    return decorated


def _get_contract_by_id(contracts_col, contract_id_str):
    """Fetch contract by ObjectId or string ID."""
    try:
        oid = ObjectId(str(contract_id_str))
        c = contracts_col.find_one({"_id": oid})
        if c:
            return c
    except Exception:
        pass
    return contracts_col.find_one({"_id": str(contract_id_str)})


@reviews_bp.route("/contracts/<contract_id>/review", methods=["GET"])
@login_required
def review_form(contract_id):
    """Display review submission form for a completed contract."""
    contracts_col = get_contracts_collection()
    contract = _get_contract_by_id(contracts_col, contract_id)
    if not contract:
        flash("Contract not found.", "error")
        return redirect(url_for("contracts.list_contracts"))

    user_id_str = str(session["user_id"])
    can_review, reason, reviewee_id = can_review_contract(contract, user_id_str)
    if not can_review:
        flash(reason, "warning")
        return redirect(url_for("contracts.view_contract", contract_id=contract_id))

    users_col = get_users_collection()
    reviewee = users_col.find_one({"$or": [{"_id": ObjectId(reviewee_id) if ObjectId.is_valid(reviewee_id) else None}, {"_id": reviewee_id}]})
    reviewee_name = reviewee.get("full_name") or reviewee.get("username") or "Project Partner" if reviewee else "Project Partner"

    return render_template(
        "review_form.html",
        contract=contract,
        reviewee_name=reviewee_name,
        reviewer_role=session.get("role", "user"),
    )


@reviews_bp.route("/contracts/<contract_id>/review", methods=["POST"])
@login_required
def submit_review(contract_id):
    """Process review submission."""
    contracts_col = get_contracts_collection()
    reviews_col = get_reviews_collection()
    contract = _get_contract_by_id(contracts_col, contract_id)
    if not contract:
        flash("Contract not found.", "error")
        return redirect(url_for("contracts.list_contracts"))

    user_id_str = str(session["user_id"])
    can_review, reason, reviewee_id = can_review_contract(contract, user_id_str)
    if not can_review:
        flash(reason, "error")
        return redirect(url_for("contracts.view_contract", contract_id=contract_id))

    rating_raw = request.form.get("rating", "").strip()
    comment = request.form.get("comment", "").strip()

    # Validate rating
    try:
        rating = int(rating_raw)
        if rating < 1 or rating > 5:
            raise ValueError()
    except (ValueError, TypeError):
        flash("Rating must be an integer between 1 and 5 stars.", "error")
        return redirect(url_for("reviews.review_form", contract_id=contract_id))

    # Validate written comment
    if not comment or len(comment) < 10:
        flash("Please provide written feedback of at least 10 characters.", "error")
        return redirect(url_for("reviews.review_form", contract_id=contract_id))

    if len(comment) > 1000:
        flash("Review comment cannot exceed 1000 characters.", "error")
        return redirect(url_for("reviews.review_form", contract_id=contract_id))

    now = datetime.now(timezone.utc)
    reviewer_role = session.get("role", "user")

    review_doc = {
        "contract_id": str(contract["_id"]),
        "reviewer_id": user_id_str,
        "reviewee_id": str(reviewee_id),
        "reviewer_role": reviewer_role,
        "rating": rating,
        "comment": comment,
        "created_at": now,
        "updated_at": now,
    }

    try:
        reviews_col.insert_one(review_doc)
    except Exception as exc:
        logger.warning("Duplicate or failed review insertion: %s", exc)
        flash("You have already reviewed this contract.", "error")
        return redirect(url_for("contracts.view_contract", contract_id=contract_id))

    # Log contract activity
    activities_col = get_contract_activities_collection()
    activities_col.insert_one({
        "contract_id": str(contract["_id"]),
        "actor_id": user_id_str,
        "actor_name": session.get("full_name", "User"),
        "actor_role": reviewer_role,
        "action": "review_submitted",
        "message": f"{reviewer_role.capitalize()} submitted a {rating}-star review.",
        "created_at": now,
    })

    # Trigger in-app notification to reviewee
    create_notification(
        user_id=str(reviewee_id),
        notification_type="review_received",
        title=f"New {rating}★ Review Received",
        message=f"{session.get('full_name', 'Your partner')} left a {rating}-star review for '{contract.get('title')}'.",
        link=url_for("contracts.view_contract", contract_id=contract_id),
        related_id=str(contract["_id"]),
    )

    flash("Thank you! Your review has been submitted successfully.", "success")
    return redirect(url_for("contracts.view_contract", contract_id=contract_id))
