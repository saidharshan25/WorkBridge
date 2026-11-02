"""
routes/freelancer.py — Freelancer Profile, Skills Management, and Dashboard for WorkBridge.

Handles:
    GET  /freelancer/dashboard             — Private freelancer dashboard
    GET  /freelancer/profile               — Private view of logged-in freelancer's own profile
    GET  /freelancer/profile/edit          — Edit profile & skills form
    POST /freelancer/profile/edit          — Update profile details and avatar upload
    POST /freelancer/profile/skills/add    — Add a new skill (with duplicate prevention)
    POST /freelancer/profile/skills/remove — Remove a skill
    GET  /freelancer/profile/<user_id>     — Public profile view (for clients/visitors)
    GET  /freelancer/<user_id>             — Shorthand public profile
"""

import os
import uuid
import logging
from functools import wraps
from datetime import datetime, timezone
from bson import ObjectId
from werkzeug.utils import secure_filename
from flask import (
    Blueprint,
    render_template,
    redirect,
    url_for,
    request,
    session,
    flash,
    current_app,
)

from database.mongodb import (
    get_users_collection,
    get_freelancer_profiles_collection,
    get_jobs_collection,
    get_proposals_collection,
    get_contracts_collection,
    get_payments_collection,
)
from services.reviews import calculate_freelancer_rating

logger = logging.getLogger(__name__)

freelancer_bp = Blueprint("freelancer", __name__, url_prefix="/freelancer")

ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}
MAX_FILE_SIZE = 5 * 1024 * 1024  # 5 MB


def _allowed_file(filename: str) -> bool:
    """Check if uploaded file has an allowed image extension."""
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_IMAGE_EXTENSIONS


def _get_user_by_id_or_num(users_col, user_id_str):
    """Find user document by string ObjectId or integer userId."""
    user = None
    try:
        user = users_col.find_one({"_id": ObjectId(user_id_str)})
    except Exception:
        pass
    if not user and str(user_id_str).isdigit():
        user = users_col.find_one({"userId": int(user_id_str)})
    if not user:
        user = users_col.find_one({"_id": user_id_str})
    return user


def _get_or_create_profile(profiles_col, user):
    """Find or initialize a freelancer profile document for a user."""
    u_id_str = str(user["_id"])
    u_id_num = user.get("userId")

    query_parts = [{"user_id": u_id_str}]
    if u_id_num is not None:
        query_parts.append({"userId": u_id_num})
    
    profile = profiles_col.find_one({"$or": query_parts})
    if not profile:
        new_profile = {
            "userId": u_id_num if u_id_num is not None else u_id_str,
            "user_id": u_id_str,
            "fullName": user.get("full_name") or user.get("fullName") or "",
            "username": user.get("username") or "",
            "professionalTitle": "",
            "bio": "",
            "skills": [],
            "experience": "",
            "location": "",
            "hourlyRate": None,
            "startingPrice": None,
            "services": "",
            "profileImage": "",
            "portfolioWebsite": "",
            "githubUrl": "",
            "linkedinUrl": "",
            "createdAt": datetime.now(timezone.utc),
            "updatedAt": datetime.now(timezone.utc),
        }
        res = profiles_col.insert_one(new_profile)
        new_profile["_id"] = res.inserted_id
        return new_profile
    return profile


def _calculate_profile_completion(user, profile):
    """Calculate profile completeness percentage dynamically."""
    fields_to_check = [
        bool(user.get("full_name") or (profile and profile.get("fullName"))),
        bool(profile and profile.get("professionalTitle")),
        bool(profile and profile.get("bio")),
        bool(profile and profile.get("skills") and len(profile.get("skills")) > 0),
        bool(profile and profile.get("experience")),
        bool(profile and profile.get("location")),
        bool(profile and (profile.get("hourlyRate") or profile.get("startingPrice"))),
        bool(profile and profile.get("profileImage")),
    ]
    completed = sum(1 for f in fields_to_check if f)
    total = len(fields_to_check)
    return int((completed / total) * 100)


# ---------------------------------------------------------------------------
# Access Guard Decorator
# ---------------------------------------------------------------------------

def freelancer_required(f):
    """
    Decorator — enforces that the active session belongs to an authenticated freelancer.
    - Unauthenticated -> /login
    - Client -> /client/dashboard
    """
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to access your profile.", "warning")
            return redirect(url_for("auth.login"))
        if session.get("role") != "freelancer":
            flash("That area is for freelancers only.", "warning")
            return redirect(url_for("client.dashboard"))
        return f(*args, **kwargs)
    return decorated


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@freelancer_bp.route("/dashboard")
@freelancer_required
def dashboard():
    """Freelancer dashboard."""
    users = get_users_collection()
    user = _get_user_by_id_or_num(users, session["user_id"])

    if not user:
        session.clear()
        flash("Your account could not be found. Please log in again.", "error")
        return redirect(url_for("auth.login"))

    profiles_col = get_freelancer_profiles_collection()
    profile = _get_or_create_profile(profiles_col, user)
    completion = _calculate_profile_completion(user, profile)

    proposals_col = get_proposals_collection()
    jobs_col = get_jobs_collection()
    f_id = str(user["_id"])

    proposals_count = proposals_col.count_documents({"freelancer_id": f_id})
    accepted_count = proposals_col.count_documents({"freelancer_id": f_id, "status": "accepted"})
    pending_count = proposals_col.count_documents({"freelancer_id": f_id, "status": "pending"})

    recent_proposals = list(proposals_col.find({"freelancer_id": f_id}).sort("created_at", -1).limit(4))
    for p in recent_proposals:
        job = None
        try:
            job = jobs_col.find_one({"_id": ObjectId(p.get("job_id"))})
        except Exception:
            pass
        if not job:
            job = jobs_col.find_one({"_id": str(p.get("job_id"))})
        p["job_title"] = job.get("title", "Project") if job else "Archived Job"
        p["job_status"] = job.get("status", "closed") if job else "closed"

    # Contract metrics
    contracts_col = get_contracts_collection()
    f_filter = {"freelancer_id": f_id}
    total_contracts = contracts_col.count_documents(f_filter)
    active_contracts = contracts_col.count_documents({**f_filter, "status": "active"})
    pending_offers = contracts_col.count_documents({**f_filter, "status": "pending_acceptance"})
    submitted_contracts = contracts_col.count_documents({**f_filter, "status": "work_submitted"})
    completed_contracts = contracts_col.count_documents({**f_filter, "status": "completed"})
    recent_contracts = list(contracts_col.find(f_filter).sort("created_at", -1).limit(4))

    # Ratings and reviews
    rating_info = calculate_freelancer_rating(f_id)

    # Payments summary
    payments_col = get_payments_collection()
    freelancer_payments = list(payments_col.find(f_filter).sort("created_at", -1))
    total_earned = sum(float(p.get("amount", 0)) for p in freelancer_payments if p.get("status") == "released")
    in_escrow = sum(float(p.get("amount", 0)) for p in freelancer_payments if p.get("status") == "funded")

    return render_template(
        "freelancer_dashboard.html",
        user=user,
        profile=profile,
        completion=completion,
        proposals_count=proposals_count,
        accepted_count=accepted_count,
        pending_count=pending_count,
        recent_proposals=recent_proposals,
        total_contracts=total_contracts,
        active_contracts=active_contracts,
        pending_offers=pending_offers,
        submitted_contracts=submitted_contracts,
        completed_contracts=completed_contracts,
        recent_contracts=recent_contracts,
        rating_info=rating_info,
        total_earned=total_earned,
        in_escrow=in_escrow,
        recent_payments=freelancer_payments[:4],
    )


@freelancer_bp.route("/profile")
@freelancer_required
def my_profile():
    """Private profile page for the currently logged-in freelancer."""
    users_col = get_users_collection()
    user = _get_user_by_id_or_num(users_col, session["user_id"])

    if not user:
        session.clear()
        return redirect(url_for("auth.login"))

    profiles_col = get_freelancer_profiles_collection()
    profile = _get_or_create_profile(profiles_col, user)
    completion = _calculate_profile_completion(user, profile)

    full_name = user.get("full_name") or user.get("fullName") or profile.get("fullName") or "Freelancer"
    
    skills = profile.get("skills", [])
    if isinstance(skills, str):
        skills = [s.strip() for s in skills.split(",") if s.strip()]

    freelancer_data = {
        "id": str(user["_id"]),
        "full_name": full_name,
        "username": user.get("username"),
        "email": user.get("email"),
        "professional_title": profile.get("professionalTitle", ""),
        "bio": profile.get("bio", ""),
        "experience": profile.get("experience", ""),
        "location": profile.get("location", ""),
        "hourly_rate": profile.get("hourlyRate") or profile.get("startingPrice"),
        "services": profile.get("services", ""),
        "profile_image": profile.get("profileImage", ""),
        "skills": skills,
        "portfolio_website": profile.get("portfolioWebsite", ""),
        "github_url": profile.get("githubUrl", ""),
        "linkedin_url": profile.get("linkedinUrl", ""),
        "created_at": user.get("created_at") or user.get("createdAt"),
    }

    return render_template(
        "freelancer_my_profile.html",
        freelancer=freelancer_data,
        profile=profile,
        completion=completion,
        is_owner=True,
    )


@freelancer_bp.route("/profile/edit", methods=["GET", "POST"])
@freelancer_required
def edit_profile():
    """Edit freelancer profile form and update handler."""
    users_col = get_users_collection()
    profiles_col = get_freelancer_profiles_collection()

    user = _get_user_by_id_or_num(users_col, session["user_id"])
    if not user:
        session.clear()
        return redirect(url_for("auth.login"))

    profile = _get_or_create_profile(profiles_col, user)

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        professional_title = request.form.get("professional_title", "").strip()
        bio = request.form.get("bio", "").strip()
        experience = request.form.get("experience", "").strip()
        location = request.form.get("location", "").strip()
        hourly_rate_raw = request.form.get("hourly_rate", "").strip()
        services = request.form.get("services", "").strip()
        portfolio_website = request.form.get("portfolio_website", "").strip()
        github_url = request.form.get("github_url", "").strip()
        linkedin_url = request.form.get("linkedin_url", "").strip()

        # Validation
        if not full_name:
            flash("Full Name is required.", "error")
            return redirect(url_for("freelancer.edit_profile"))

        hourly_rate = None
        if hourly_rate_raw:
            try:
                hourly_rate = float(hourly_rate_raw)
                if hourly_rate < 0:
                    flash("Hourly rate cannot be negative.", "warning")
                    return redirect(url_for("freelancer.edit_profile"))
            except ValueError:
                flash("Please enter a valid numeric hourly rate.", "warning")
                return redirect(url_for("freelancer.edit_profile"))

        # Profile Image Upload
        image_filename = profile.get("profileImage", "")
        if "profile_image" in request.files:
            file = request.files["profile_image"]
            if file and file.filename:
                if not _allowed_file(file.filename):
                    flash("Invalid image file. Please upload JPG, PNG, or WEBP.", "error")
                    return redirect(url_for("freelancer.edit_profile"))

                ext = file.filename.rsplit(".", 1)[1].lower()
                safe_name = f"avatar_{uuid.uuid4().hex[:10]}.{ext}"
                upload_folder = os.path.join(current_app.root_path, "static", "uploads", "avatars")
                os.makedirs(upload_folder, exist_ok=True)
                
                filepath = os.path.join(upload_folder, safe_name)
                file.save(filepath)
                image_filename = safe_name
                logger.info("Saved profile image for user %s: %s", session["user_id"], safe_name)

        # Update MongoDB collections
        users_col.update_one(
            {"_id": user["_id"]},
            {"$set": {"full_name": full_name}}
        )

        update_doc = {
            "fullName": full_name,
            "professionalTitle": professional_title,
            "bio": bio,
            "experience": experience,
            "location": location,
            "hourlyRate": hourly_rate,
            "startingPrice": hourly_rate,
            "services": services,
            "profileImage": image_filename,
            "portfolioWebsite": portfolio_website,
            "githubUrl": github_url,
            "linkedinUrl": linkedin_url,
            "updatedAt": datetime.now(timezone.utc),
        }

        profiles_col.update_one(
            {"_id": profile["_id"]},
            {"$set": update_doc}
        )

        # Update session full name
        session["full_name"] = full_name

        flash("Profile updated successfully.", "success")
        return redirect(url_for("freelancer.my_profile"))

    # Prepare GET form data
    skills = profile.get("skills", [])
    if isinstance(skills, str):
        skills = [s.strip() for s in skills.split(",") if s.strip()]

    form_data = {
        "full_name": user.get("full_name") or user.get("fullName") or profile.get("fullName") or "",
        "username": user.get("username") or "",
        "professional_title": profile.get("professionalTitle", ""),
        "bio": profile.get("bio", ""),
        "experience": profile.get("experience", ""),
        "location": profile.get("location", ""),
        "hourly_rate": profile.get("hourlyRate") or profile.get("startingPrice") or "",
        "services": profile.get("services", ""),
        "profile_image": profile.get("profileImage", ""),
        "portfolio_website": profile.get("portfolioWebsite", ""),
        "github_url": profile.get("githubUrl", ""),
        "linkedin_url": profile.get("linkedinUrl", ""),
        "skills": skills,
    }

    completion = _calculate_profile_completion(user, profile)

    return render_template(
        "freelancer_edit_profile.html",
        form_data=form_data,
        skills=skills,
        completion=completion,
    )


@freelancer_bp.route("/profile/skills/add", methods=["POST"])
@freelancer_required
def add_skill():
    """Add a skill to the logged-in freelancer's profile."""
    skill = request.form.get("skill", "").strip()

    if not skill:
        flash("Please enter a skill.", "warning")
        return redirect(request.referrer or url_for("freelancer.edit_profile"))

    if len(skill) > 50:
        flash("Skill name must be under 50 characters.", "warning")
        return redirect(request.referrer or url_for("freelancer.edit_profile"))

    users_col = get_users_collection()
    profiles_col = get_freelancer_profiles_collection()

    user = _get_user_by_id_or_num(users_col, session["user_id"])
    if not user:
        session.clear()
        return redirect(url_for("auth.login"))

    profile = _get_or_create_profile(profiles_col, user)
    existing_skills = profile.get("skills", [])
    if isinstance(existing_skills, str):
        existing_skills = [s.strip() for s in existing_skills.split(",") if s.strip()]

    # Case-insensitive duplicate check
    if any(s.lower() == skill.lower() for s in existing_skills):
        flash("That skill has already been added.", "warning")
        return redirect(request.referrer or url_for("freelancer.edit_profile"))

    existing_skills.append(skill)

    profiles_col.update_one(
        {"_id": profile["_id"]},
        {"$set": {"skills": existing_skills, "updatedAt": datetime.now(timezone.utc)}}
    )

    flash("Skill added successfully.", "success")
    return redirect(request.referrer or url_for("freelancer.edit_profile"))


@freelancer_bp.route("/profile/skills/remove", methods=["POST"])
@freelancer_required
def remove_skill():
    """Remove a skill from the logged-in freelancer's profile."""
    skill_to_remove = request.form.get("skill", "").strip()

    if not skill_to_remove:
        return redirect(request.referrer or url_for("freelancer.edit_profile"))

    users_col = get_users_collection()
    profiles_col = get_freelancer_profiles_collection()

    user = _get_user_by_id_or_num(users_col, session["user_id"])
    if not user:
        session.clear()
        return redirect(url_for("auth.login"))

    profile = _get_or_create_profile(profiles_col, user)
    existing_skills = profile.get("skills", [])
    if isinstance(existing_skills, str):
        existing_skills = [s.strip() for s in existing_skills.split(",") if s.strip()]

    updated_skills = [s for s in existing_skills if s.lower() != skill_to_remove.lower()]

    profiles_col.update_one(
        {"_id": profile["_id"]},
        {"$set": {"skills": updated_skills, "updatedAt": datetime.now(timezone.utc)}}
    )

    flash("Skill removed successfully.", "success")
    return redirect(request.referrer or url_for("freelancer.edit_profile"))


@freelancer_bp.route("/profile/<user_id>")
@freelancer_bp.route("/<user_id>")
def public_profile(user_id):
    """Public profile view of a verified freelancer (accessible by clients/visitors)."""
    users_col = get_users_collection()
    user = _get_user_by_id_or_num(users_col, user_id)

    if not user or user.get("role") != "freelancer":
        flash("Freelancer profile not found.", "warning")
        return redirect(url_for("main.explore"))

    profiles_col = get_freelancer_profiles_collection()
    profile = profiles_col.find_one({"$or": [{"user_id": str(user["_id"])}, {"userId": user.get("userId")}]}) if profiles_col is not None else None

    full_name = user.get("full_name") or user.get("fullName") or (profile.get("fullName") if profile else None) or "Freelancer"
    username = user.get("username") or (profile.get("username") if profile else None) or "user"
    
    title = (profile.get("professionalTitle") if profile else None) or ""
    bio = (profile.get("bio") if profile else None) or ""
    experience = (profile.get("experience") if profile else None) or ""
    location = (profile.get("location") if profile else None) or ""
    hourly_rate = (profile.get("hourlyRate") or profile.get("startingPrice")) if profile else None
    services = (profile.get("services") if profile else None) or ""
    profile_image = (profile.get("profileImage") if profile else None) or ""
    
    skills = []
    if profile and profile.get("skills"):
        raw_skills = profile.get("skills")
        if isinstance(raw_skills, list):
            skills = [str(s) for s in raw_skills]
        elif isinstance(raw_skills, str):
            skills = [s.strip() for s in raw_skills.split(",") if s.strip()]

    portfolio_url = profile.get("portfolioWebsite") if profile else None
    github_url = profile.get("githubUrl") if profile else None
    linkedin_url = profile.get("linkedinUrl") if profile else None

    # Determine if logged-in user is viewing their own profile
    is_owner = bool(session.get("user_id") and str(user["_id"]) == str(session["user_id"]))
    
    # Calculate real aggregate reviews and rating
    rating_data = calculate_freelancer_rating(str(user["_id"]))

    freelancer_data = {
        "id": str(user["_id"]),
        "full_name": full_name,
        "username": username,
        "professional_title": title,
        "bio": bio,
        "experience": experience,
        "location": location,
        "hourly_rate": hourly_rate,
        "services": services,
        "profile_image": profile_image,
        "skills": skills,
        "portfolio_website": portfolio_url,
        "github_url": github_url,
        "linkedin_url": linkedin_url,
        "created_at": user.get("created_at") or user.get("createdAt"),
        "rating": rating_data["average_rating"],
        "average_rating": rating_data["average_rating"],
        "review_count": rating_data["review_count"],
        "reviews": rating_data["reviews"],
    }

    return render_template(
        "freelancer_profile.html",
        freelancer=freelancer_data,
        is_owner=is_owner,
        rating=rating_data["average_rating"],
        review_count=rating_data["review_count"],
        reviews=rating_data["reviews"],
    )


# ---------------------------------------------------------------------------
# Proposal Tracking
# ---------------------------------------------------------------------------

@freelancer_bp.route("/proposals", methods=["GET"])
@freelancer_required
def my_proposals():
    """List all proposals submitted by the logged-in freelancer."""
    proposals_col = get_proposals_collection()
    jobs_col = get_jobs_collection()
    f_id = str(session["user_id"])

    proposals = list(proposals_col.find({"freelancer_id": f_id}).sort("created_at", -1))
    
    # Decorate proposals with job details
    for prop in proposals:
        job = None
        try:
            job = jobs_col.find_one({"_id": ObjectId(prop.get("job_id"))})
        except Exception:
            pass
        if not job:
            job = jobs_col.find_one({"_id": str(prop.get("job_id"))})

        prop["job_title"] = job.get("title", "Project") if job else "Archived Job"
        prop["job_category"] = job.get("category", "") if job else ""
        prop["job_budget"] = job.get("budget", 0) if job else 0
        prop["job_budget_type"] = job.get("budget_type", "fixed") if job else "fixed"
        prop["job_status"] = job.get("status", "closed") if job else "closed"
        prop["client_name"] = job.get("client_name", "Client") if job else "Client"

    return render_template(
        "freelancer_proposals.html",
        proposals=proposals,
    )


@freelancer_bp.route("/proposals/<proposal_id>/withdraw", methods=["POST"])
@freelancer_required
def withdraw_proposal(proposal_id):
    """Withdraw a pending proposal submitted by this freelancer."""
    proposals_col = get_proposals_collection()
    jobs_col = get_jobs_collection()
    f_id = str(session["user_id"])

    proposal = None
    try:
        proposal = proposals_col.find_one({"_id": ObjectId(proposal_id)})
    except Exception:
        pass
    if not proposal:
        proposal = proposals_col.find_one({"_id": str(proposal_id)})

    if not proposal:
        flash("Proposal not found.", "error")
        return redirect(url_for("freelancer.my_proposals"))

    if str(proposal.get("freelancer_id")) != f_id:
        flash("You are not authorized to withdraw proposals from other freelancers.", "error")
        return redirect(url_for("freelancer.my_proposals"))

    if proposal.get("status") != "pending":
        flash(f"Cannot withdraw this proposal because it is already '{proposal.get('status')}'.", "warning")
        return redirect(url_for("freelancer.my_proposals"))

    # Update proposal status
    proposals_col.update_one(
        {"_id": proposal["_id"]},
        {"$set": {"status": "withdrawn", "updated_at": datetime.now(timezone.utc)}},
    )

    # Decrement job proposals_count if possible
    try:
        j_oid = ObjectId(proposal.get("job_id"))
        jobs_col.update_one({"_id": j_oid, "proposals_count": {"$gt": 0}}, {"$inc": {"proposals_count": -1}})
    except Exception:
        pass

    flash("Your proposal has been withdrawn.", "info")
    return redirect(url_for("freelancer.my_proposals"))

