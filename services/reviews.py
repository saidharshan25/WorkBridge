"""
services/reviews.py — Rating & Review Calculations and Helpers for WorkBridge.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional, Tuple, Dict, Any, List
from bson import ObjectId

from database.mongodb import get_reviews_collection, get_users_collection

logger = logging.getLogger(__name__)


def calculate_freelancer_rating(user_id: str) -> Dict[str, Any]:
    """
    Calculate aggregate rating and review count for a freelancer from real review documents.
    """
    if not user_id:
        return {"average_rating": 0.0, "review_count": 0, "reviews": []}

    try:
        reviews_col = get_reviews_collection()
        users_col = get_users_collection()
        u_str = str(user_id)

        reviews = list(reviews_col.find({"reviewee_id": u_str}).sort("created_at", -1))
        review_count = len(reviews)
        if review_count == 0:
            return {"average_rating": 0.0, "review_count": 0, "reviews": []}

        total_rating = sum(float(r.get("rating", 0)) for r in reviews)
        avg = round(total_rating / review_count, 1)

        # Attach reviewer display names
        for r in reviews:
            r_id = r.get("reviewer_id")
            reviewer = users_col.find_one({"$or": [{"_id": ObjectId(r_id) if ObjectId.is_valid(r_id) else None}, {"_id": r_id}]}) if r_id else None
            r["reviewer_name"] = reviewer.get("full_name") or reviewer.get("username") or "Client" if reviewer else "Verified User"

        return {
            "average_rating": avg,
            "review_count": review_count,
            "reviews": reviews,
        }
    except Exception as exc:
        logger.warning("Failed to calculate freelancer rating for %s: %s", user_id, exc)
        return {"average_rating": 0.0, "review_count": 0, "reviews": []}


def can_review_contract(contract: Dict[str, Any], user_id: str) -> Tuple[bool, str, Optional[str]]:
    """
    Verify if user is eligible to submit a review for this contract.
    Returns: (is_eligible, reason_if_not, reviewee_id)
    """
    if not contract:
        return False, "Contract does not exist.", None

    if contract.get("status") != "completed":
        return False, "Reviews can only be submitted for completed contracts.", None

    u_str = str(user_id)
    client_id = str(contract.get("client_id"))
    freelancer_id = str(contract.get("freelancer_id"))

    if u_str not in (client_id, freelancer_id):
        return False, "Only participants of this contract can submit reviews.", None

    reviewee_id = freelancer_id if u_str == client_id else client_id
    if reviewee_id == u_str:
        return False, "Users cannot review themselves.", None

    reviews_col = get_reviews_collection()
    existing = reviews_col.find_one({
        "contract_id": str(contract["_id"]),
        "reviewer_id": u_str,
    })
    if existing:
        return False, "You have already reviewed this contract.", None

    return True, "", reviewee_id
