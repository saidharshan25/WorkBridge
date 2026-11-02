"""
routes/jobs.py — Public Job Board, Search, Job Detail, and Proposal Submission.

Handles:
    GET  /jobs               — Public job discovery & search
    GET  /jobs/<job_id>      — Detailed view of a job posting
    GET  /jobs/<job_id>/apply — Proposal application form (freelancer only)
    POST /jobs/<job_id>/apply — Submit proposal (freelancer only)
"""

import math
import re
import logging
from datetime import datetime, timezone
from bson import ObjectId
from pymongo.errors import DuplicateKeyError
from flask import (
    Blueprint,
    render_template,
    redirect,
    url_for,
    request,
    session,
    flash,
)

from database.mongodb import (
    get_jobs_collection,
    get_proposals_collection,
    get_users_collection,
    get_freelancer_profiles_collection,
)
from services.notifications import create_notification

logger = logging.getLogger(__name__)

jobs_bp = Blueprint("jobs", __name__, url_prefix="/jobs")

CATEGORIES = [
    "Web Development",
    "Mobile Development",
    "UI/UX & Design",
    "3D & Motion Design",
    "AI & Machine Learning",
    "Content & Copywriting",
    "Marketing & SEO",
    "Other",
]


def _parse_object_id(id_str):
    """Safely parse ObjectId string."""
    try:
        return ObjectId(str(id_str))
    except Exception:
        return None


def _get_job_by_id(jobs_col, job_id_str):
    """Fetch job document by ObjectId or string ID."""
    oid = _parse_object_id(job_id_str)
    if oid:
        job = jobs_col.find_one({"_id": oid})
        if job:
            return job
    return jobs_col.find_one({"_id": str(job_id_str)})


def _get_user_by_id(users_col, user_id_str):
    """Fetch user document by ObjectId or string ID."""
    oid = _parse_object_id(user_id_str)
    if oid:
        u = users_col.find_one({"_id": oid})
        if u:
            return u
    if str(user_id_str).isdigit():
        u = users_col.find_one({"userId": int(user_id_str)})
        if u:
            return u
    return users_col.find_one({"_id": str(user_id_str)})


# ---------------------------------------------------------------------------
# Public Job Board
# ---------------------------------------------------------------------------

@jobs_bp.route("", methods=["GET"])
@jobs_bp.route("/", methods=["GET"])
def list_jobs():
    """
    Explore and search all open jobs with keyword, category, skill,
    budget range, budget type filtering, and pagination.
    """
    jobs_col = get_jobs_collection()
    proposals_col = get_proposals_collection()

    q = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    skill = request.args.get("skill", "").strip()
    budget_type = request.args.get("budget_type", "").strip().lower()
    min_budget_raw = request.args.get("min_budget", "").strip()
    max_budget_raw = request.args.get("max_budget", "").strip()
    sort_by = request.args.get("sort", "newest").strip().lower()

    # Pagination
    try:
        page = max(1, int(request.args.get("page", 1)))
    except (ValueError, TypeError):
        page = 1
    per_page = 9

    # Build safe MongoDB query
    query = {"status": "open"}

    # Keyword search across title, description, category, and skills
    if q:
        safe_q = re.escape(q)
        query["$or"] = [
            {"title": {"$regex": safe_q, "$options": "i"}},
            {"description": {"$regex": safe_q, "$options": "i"}},
            {"category": {"$regex": safe_q, "$options": "i"}},
            {"required_skills": {"$regex": safe_q, "$options": "i"}},
        ]

    if category and category.lower() != "all":
        query["category"] = {"$regex": f"^{re.escape(category)}$", "$options": "i"}

    if skill:
        query["required_skills"] = {"$regex": f"^{re.escape(skill)}$", "$options": "i"}

    if budget_type in ("fixed", "hourly"):
        query["budget_type"] = budget_type

    # Budget range
    budget_cond = {}
    if min_budget_raw:
        try:
            min_val = float(min_budget_raw)
            if min_val >= 0:
                budget_cond["$gte"] = min_val
        except ValueError:
            pass

    if max_budget_raw:
        try:
            max_val = float(max_budget_raw)
            if max_val > 0:
                budget_cond["$lte"] = max_val
        except ValueError:
            pass

    if budget_cond:
        query["budget"] = budget_cond

    # Sorting
    if sort_by == "budget_high":
        sort_criteria = [("budget", -1), ("created_at", -1)]
    elif sort_by == "budget_low":
        sort_criteria = [("budget", 1), ("created_at", -1)]
    else:
        sort_criteria = [("created_at", -1)]

    total_jobs = jobs_col.count_documents(query)
    total_pages = max(1, math.ceil(total_jobs / per_page))
    if page > total_pages:
        page = total_pages

    skip = (page - 1) * per_page
    cursor = jobs_col.find(query).sort(sort_criteria).skip(skip).limit(per_page)
    jobs_list = list(cursor)

    # Decorate jobs with accurate proposal count
    for j in jobs_list:
        j_id_str = str(j["_id"])
        if "proposals_count" not in j or j["proposals_count"] is None:
            j["proposals_count"] = proposals_col.count_documents({"job_id": j_id_str})

    return render_template(
        "jobs.html",
        jobs=jobs_list,
        categories=CATEGORIES,
        total_jobs=total_jobs,
        page=page,
        total_pages=total_pages,
        q=q,
        selected_category=category,
        selected_skill=skill,
        selected_budget_type=budget_type,
        min_budget=min_budget_raw,
        max_budget=max_budget_raw,
        sort_by=sort_by,
    )


# ---------------------------------------------------------------------------
# Job Detail View
# ---------------------------------------------------------------------------

@jobs_bp.route("/<job_id>", methods=["GET"])
def view_job(job_id):
    """Public detail page for an individual job posting."""
    jobs_col = get_jobs_collection()
    users_col = get_users_collection()
    proposals_col = get_proposals_collection()

    job = _get_job_by_id(jobs_col, job_id)
    if not job:
        flash("The requested job posting could not be found.", "error")
        return redirect(url_for("jobs.list_jobs"))

    job_id_str = str(job["_id"])

    # Client information
    client_user = _get_user_by_id(users_col, job.get("client_id", ""))
    client_name = job.get("client_name") or (client_user.get("full_name") if client_user else "Client")
    client_username = job.get("client_username") or (client_user.get("username") if client_user else "")
    client_member_since = client_user.get("created_at") if client_user else None
    client_jobs_count = jobs_col.count_documents({"client_id": str(job.get("client_id", ""))})

    # Proposals count
    proposals_count = proposals_col.count_documents({"job_id": job_id_str})

    # Check if active user is owner or has already applied
    is_owner = False
    has_applied = False
    existing_proposal = None

    if "user_id" in session:
        cur_id = str(session["user_id"])
        if cur_id == str(job.get("client_id")):
            is_owner = True
        elif session.get("role") == "freelancer":
            existing_proposal = proposals_col.find_one({
                "job_id": job_id_str,
                "freelancer_id": cur_id,
            })
            if existing_proposal:
                has_applied = True

    return render_template(
        "job_detail.html",
        job=job,
        client_name=client_name,
        client_username=client_username,
        client_member_since=client_member_since,
        client_jobs_count=client_jobs_count,
        proposals_count=proposals_count,
        is_owner=is_owner,
        has_applied=has_applied,
        existing_proposal=existing_proposal,
    )


# ---------------------------------------------------------------------------
# Freelancer Proposal Submission
# ---------------------------------------------------------------------------

@jobs_bp.route("/<job_id>/apply", methods=["GET", "POST"])
def apply_job(job_id):
    """Submit a proposal for an open job (freelancers only)."""
    if "user_id" not in session:
        flash("Please log in as a freelancer to submit a proposal.", "warning")
        return redirect(url_for("auth.login"))

    if session.get("role") != "freelancer":
        flash("Only freelancers can apply to jobs. Client accounts cannot submit proposals.", "warning")
        return redirect(url_for("jobs.view_job", job_id=job_id))

    jobs_col = get_jobs_collection()
    proposals_col = get_proposals_collection()
    users_col = get_users_collection()
    profiles_col = get_freelancer_profiles_collection()

    job = _get_job_by_id(jobs_col, job_id)
    if not job:
        flash("The job you are trying to apply for was not found.", "error")
        return redirect(url_for("jobs.list_jobs"))

    if job.get("status") != "open":
        flash("This job is currently closed and is not accepting proposals.", "warning")
        return redirect(url_for("jobs.view_job", job_id=job_id))

    job_id_str = str(job["_id"])
    freelancer_id_str = str(session["user_id"])

    # Prevent applying to own job
    if str(job.get("client_id")) == freelancer_id_str:
        flash("You cannot submit a proposal to your own job posting.", "error")
        return redirect(url_for("jobs.view_job", job_id=job_id))

    # Check for existing proposal
    existing = proposals_col.find_one({
        "job_id": job_id_str,
        "freelancer_id": freelancer_id_str,
    })
    if existing:
        flash("You have already submitted a proposal for this job.", "info")
        return redirect(url_for("freelancer.my_proposals"))

    freelancer_user = _get_user_by_id(users_col, freelancer_id_str)
    if not freelancer_user:
        session.clear()
        flash("Your account session is invalid. Please log in again.", "error")
        return redirect(url_for("auth.login"))

    freelancer_profile = profiles_col.find_one({"$or": [{"user_id": freelancer_id_str}, {"userId": freelancer_id_str}]})

    if request.method == "POST":
        cover_letter = request.form.get("cover_letter", "").strip()
        proposed_rate_raw = request.form.get("proposed_rate", "").strip()
        delivery_timeline = request.form.get("delivery_timeline", "").strip()

        errors = []

        if not cover_letter or len(cover_letter) < 30:
            errors.append("Please provide a cover letter with at least 30 characters.")
        elif len(cover_letter) > 4000:
            errors.append("Cover letter must not exceed 4,000 characters.")

        proposed_rate = None
        try:
            proposed_rate = float(proposed_rate_raw)
            if proposed_rate <= 0:
                errors.append("Proposed rate/bid must be a positive number.")
        except (ValueError, TypeError):
            errors.append("Please enter a valid numeric proposed rate.")

        if not delivery_timeline:
            errors.append("Please specify an estimated delivery timeline (e.g. '7 days' or '2 weeks').")
        elif len(delivery_timeline) > 100:
            errors.append("Delivery timeline must not exceed 100 characters.")

        if errors:
            for err in errors:
                flash(err, "error")
            return render_template(
                "apply_job.html",
                job=job,
                form_data=request.form,
                profile=freelancer_profile,
            )

        # Build proposal document
        proposal_doc = {
            "job_id": job_id_str,
            "client_id": str(job.get("client_id")),
            "freelancer_id": freelancer_id_str,
            "freelancer_name": freelancer_user.get("full_name") or session.get("full_name") or "Freelancer",
            "freelancer_username": freelancer_user.get("username", ""),
            "cover_letter": cover_letter,
            "proposed_rate": round(proposed_rate, 2),
            "delivery_timeline": delivery_timeline,
            "status": "pending",  # pending | accepted | rejected | withdrawn
            "created_at": datetime.now(timezone.utc),
            "updated_at": datetime.now(timezone.utc),
        }

        try:
            p_res = proposals_col.insert_one(proposal_doc)
            # Increment proposal counter on job
            jobs_col.update_one(
                {"_id": job["_id"]},
                {"$inc": {"proposals_count": 1}, "$set": {"updated_at": datetime.now(timezone.utc)}},
            )
            # Notify client
            create_notification(
                user_id=str(job.get("client_id")),
                notification_type="proposal_received",
                title="New Proposal Received",
                message=f"{proposal_doc['freelancer_name']} submitted a proposal for '{job.get('title', 'your job')}'.",
                link=url_for("client.view_job", job_id=job_id_str),
                related_id=str(p_res.inserted_id),
            )
            flash("Your proposal was submitted successfully! The client has been notified.", "success")
            return redirect(url_for("freelancer.my_proposals"))
        except DuplicateKeyError:
            flash("You have already applied for this job.", "error")
            return redirect(url_for("freelancer.my_proposals"))
        except Exception as exc:
            logger.error("Failed to insert proposal: %s", exc)
            flash("An unexpected error occurred while submitting your proposal. Please try again.", "error")
            return render_template(
                "apply_job.html",
                job=job,
                form_data=request.form,
                profile=freelancer_profile,
            )

    return render_template(
        "apply_job.html",
        job=job,
        form_data={},
        profile=freelancer_profile,
    )
