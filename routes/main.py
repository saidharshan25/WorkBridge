"""
routes/main.py — Public-facing routes and Search for WorkBridge.

Handles:
    GET  /         — Landing page (home)
    GET  /explore  — Explore & Search talent (live MongoDB query, freelancers only)
"""

import re
import logging
from flask import Blueprint, render_template, request
from database.mongodb import get_users_collection, get_freelancer_profiles_collection, get_jobs_collection
from services.reviews import calculate_freelancer_rating

logger = logging.getLogger(__name__)

main_bp = Blueprint("main", __name__)


def _build_freelancer_list(search_query=""):
    """
    Fetch verified freelancers from MongoDB users collection (role='freelancer')
    and join with freelancer_profiles.
    Optionally filter by search_query across name, username, title, skills, bio, location.
    """
    users_col = get_users_collection()
    profiles_col = get_freelancer_profiles_collection()
    
    # 1. Fetch real freelancers from users collection
    real_users = list(
        users_col.find(
            {"role": "freelancer"},
            {
                "_id": 1,
                "userId": 1,
                "full_name": 1,
                "fullName": 1,
                "username": 1,
                "created_at": 1,
                "createdAt": 1,
            },
        ).sort([("created_at", -1), ("createdAt", -1)])
    )

    freelancers = []
    q_clean = search_query.strip().lower() if search_query else ""

    for u in real_users:
        u_id_str = str(u["_id"])
        u_id_num = u.get("userId")
        
        profile = None
        if profiles_col is not None:
            if u_id_num is not None:
                profile = profiles_col.find_one({"userId": u_id_num})
            if not profile:
                profile = profiles_col.find_one({"$or": [{"user_id": u_id_str}, {"userId": u_id_str}]})
        
        full_name = u.get("full_name") or u.get("fullName") or (profile.get("fullName") if profile else None) or "Freelancer"
        username = u.get("username") or (profile.get("username") if profile else None) or "user"
        
        title = (profile.get("professionalTitle") if profile else None) or "Freelancer"
        bio = (profile.get("bio") if profile else None) or "Verified WorkBridge talent ready for hire."
        location = (profile.get("location") if profile else None) or "Remote"
        
        hourly_rate = None
        if profile:
            hourly_rate = profile.get("hourlyRate") or profile.get("startingPrice")
            
        skills = []
        if profile and profile.get("skills"):
            raw_skills = profile.get("skills")
            if isinstance(raw_skills, list):
                skills = [str(s) for s in raw_skills]
            elif isinstance(raw_skills, str):
                skills = [s.strip() for s in raw_skills.split(",") if s.strip()]

        # Search matching
        if q_clean:
            match_name = q_clean in full_name.lower()
            match_username = q_clean in username.lower()
            match_title = q_clean in title.lower()
            match_bio = q_clean in bio.lower()
            match_loc = q_clean in location.lower()
            match_skills = any(q_clean in s.lower() for s in skills)
            
            if not (match_name or match_username or match_title or match_bio or match_loc or match_skills):
                continue

        profile_image = profile.get("profileImage") if profile else ""
        rating_data = calculate_freelancer_rating(u_id_str)

        freelancers.append({
            "id": u_id_str,
            "full_name": full_name,
            "username": username,
            "professional_title": title,
            "bio": bio,
            "location": location,
            "hourly_rate": hourly_rate,
            "profile_image": profile_image,
            "skills": skills[:5],
            "rating": rating_data["average_rating"],
            "average_rating": rating_data["average_rating"],
            "review_count": rating_data["review_count"],
            "created_at": u.get("created_at") or u.get("createdAt"),
        })

    return freelancers


@main_bp.route("/")
def home():
    """Landing page with featured talent, active jobs, and domain categories."""
    featured = _build_freelancer_list()[:6]
    jobs_col = get_jobs_collection()
    featured_jobs = []
    if jobs_col is not None:
        try:
            featured_jobs = list(jobs_col.find({"status": "open"}).sort("created_at", -1).limit(4))
        except Exception:
            featured_jobs = []
    return render_template(
        "home.html",
        featured_freelancers=featured,
        featured_jobs=featured_jobs,
    )


@main_bp.route("/explore")
def explore():
    """
    Explore & Search Talent page.
    Queries MongoDB for real freelancers matching the search parameter 'q'.
    """
    search_query = request.args.get("q", "").strip()
    freelancers = _build_freelancer_list(search_query)

    logger.debug("Explore search '%s': found %d freelancer(s)", search_query, len(freelancers))

    return render_template(
        "explore.html",
        freelancers=freelancers,
        search_query=search_query,
    )
