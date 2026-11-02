"""
routes/client.py — Client Job Management & Applicant Review for WorkBridge.

All routes require:
    - User is authenticated (session["user_id"] exists)
    - User role == "client"

Handles:
    GET  /client/dashboard                  — Client overview with metrics and active jobs
    GET  /client/jobs/new                   — Create job form
    POST /client/jobs/new                   — Save new job
    GET  /client/jobs/<job_id>              — View job details & applicants
    GET  /client/jobs/<job_id>/edit         — Edit job form
    POST /client/jobs/<job_id>/edit         — Update job
    POST /client/jobs/<job_id>/close        — Close job
    POST /client/jobs/<job_id>/reopen       — Reopen closed job
    GET  /client/jobs/<job_id>/proposals    — Proposals for specific job
    POST /client/proposals/<prop_id>/accept — Accept proposal & close competing
    POST /client/proposals/<prop_id>/reject — Reject proposal
"""

import logging
from functools import wraps
from datetime import datetime, timezone, date
from bson import ObjectId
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
    get_users_collection,
    get_jobs_collection,
    get_proposals_collection,
    get_freelancer_profiles_collection,
    get_contracts_collection,
    get_milestones_collection,
    get_contract_activities_collection,
    get_messages_collection,
    get_payments_collection,
    get_reviews_collection,
)
from services.notifications import create_notification

logger = logging.getLogger(__name__)

client_bp = Blueprint("client", __name__, url_prefix="/client")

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


# ---------------------------------------------------------------------------
# Access guard decorator
# ---------------------------------------------------------------------------

def client_required(f):
    """
    Decorator — enforces client-only access.
    - Unauthenticated → /login
    - Freelancer attempting access → /freelancer/dashboard
    """
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to access your dashboard.", "warning")
            return redirect(url_for("auth.login"))
        if session.get("role") != "client":
            flash("That area is for clients only.", "warning")
            return redirect(url_for("freelancer.dashboard"))
        return f(*args, **kwargs)
    return decorated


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


def _get_proposal_by_id(proposals_col, proposal_id_str):
    """Fetch proposal document by ObjectId or string ID."""
    oid = _parse_object_id(proposal_id_str)
    if oid:
        p = proposals_col.find_one({"_id": oid})
        if p:
            return p
    return proposals_col.find_one({"_id": str(proposal_id_str)})


def _normalize_skills(skills_input):
    """Parse, trim, normalize, and de-duplicate comma-separated skills."""
    if isinstance(skills_input, list):
        raw = skills_input
    elif isinstance(skills_input, str):
        raw = skills_input.split(",")
    else:
        raw = []

    seen = set()
    cleaned = []
    for item in raw:
        s = str(item).strip()
        if s and s.lower() not in seen:
            seen.add(s.lower())
            # Format nicely (Title Case if short, preserve acronyms like UI/UX)
            cleaned.append(s)
    return cleaned


# ---------------------------------------------------------------------------
# Client Dashboard
# ---------------------------------------------------------------------------

@client_bp.route("/dashboard")
@client_required
def dashboard():
    """Client dashboard with metrics, recent jobs, and applicant tracking."""
    users_col = get_users_collection()
    jobs_col = get_jobs_collection()
    proposals_col = get_proposals_collection()
    profiles_col = get_freelancer_profiles_collection()

    user_id_str = str(session["user_id"])
    user = users_col.find_one(
        {"$or": [{"_id": _parse_object_id(user_id_str)}, {"_id": user_id_str}]},
        {"password_hash": 0},
    )

    if not user:
        session.clear()
        flash("Your account could not be found. Please log in again.", "error")
        return redirect(url_for("auth.login"))

    # Metrics
    client_filter = {"client_id": user_id_str}
    total_jobs = jobs_col.count_documents(client_filter)
    open_jobs = jobs_col.count_documents({**client_filter, "status": "open"})
    closed_jobs = jobs_col.count_documents({**client_filter, "status": "closed"})
    total_proposals = proposals_col.count_documents(client_filter)

    # Recent jobs (up to 5)
    recent_jobs = list(jobs_col.find(client_filter).sort("created_at", -1).limit(5))
    for job in recent_jobs:
        job_id_str = str(job["_id"])
        job["proposals_count"] = proposals_col.count_documents({"job_id": job_id_str})

    # Recent proposals across all client jobs (up to 5)
    recent_proposals = list(proposals_col.find(client_filter).sort("created_at", -1).limit(5))
    for prop in recent_proposals:
        # Attach job title
        job = _get_job_by_id(jobs_col, prop.get("job_id"))
        prop["job_title"] = job.get("title", "Project") if job else "Archived Job"
        
        # Attach freelancer profile
        f_id = prop.get("freelancer_id")
        f_prof = profiles_col.find_one({"$or": [{"user_id": f_id}, {"userId": f_id}]})
        prop["freelancer_title"] = f_prof.get("professionalTitle", "") if f_prof else ""
        prop["freelancer_image"] = f_prof.get("profileImage", "") if f_prof else ""

    # Contracts metrics
    contracts_col = get_contracts_collection()
    total_contracts = contracts_col.count_documents(client_filter)
    active_contracts = contracts_col.count_documents({**client_filter, "status": "active"})
    pending_offers = contracts_col.count_documents({**client_filter, "status": "pending_acceptance"})
    submitted_contracts = contracts_col.count_documents({**client_filter, "status": "work_submitted"})
    completed_contracts = contracts_col.count_documents({**client_filter, "status": "completed"})
    recent_contracts = list(contracts_col.find(client_filter).sort("created_at", -1).limit(5))

    # Payments summary
    payments_col = get_payments_collection()
    client_payments = list(payments_col.find(client_filter).sort("created_at", -1))
    total_paid = sum(float(p.get("amount", 0)) for p in client_payments if p.get("status") == "released")
    in_escrow = sum(float(p.get("amount", 0)) for p in client_payments if p.get("status") == "funded")

    # Reviews received
    reviews_col = get_reviews_collection()
    recent_reviews = list(reviews_col.find({"reviewee_id": user_id_str}).sort("created_at", -1).limit(4))
    for r in recent_reviews:
        rev_id = r.get("reviewer_id")
        reviewer = users_col.find_one({"$or": [{"_id": ObjectId(rev_id) if ObjectId.is_valid(rev_id) else None}, {"_id": rev_id}]}) if rev_id else None
        r["reviewer_name"] = (reviewer.get("full_name") or reviewer.get("username")) if reviewer else "Freelancer"

    return render_template(
        "client_dashboard.html",
        user=user,
        total_jobs=total_jobs,
        open_jobs=open_jobs,
        closed_jobs=closed_jobs,
        total_proposals=total_proposals,
        recent_jobs=recent_jobs,
        recent_proposals=recent_proposals,
        total_contracts=total_contracts,
        active_contracts=active_contracts,
        pending_offers=pending_offers,
        submitted_contracts=submitted_contracts,
        completed_contracts=completed_contracts,
        recent_contracts=recent_contracts,
        total_paid=total_paid,
        in_escrow=in_escrow,
        recent_payments=client_payments[:5],
        recent_reviews=recent_reviews,
    )


# ---------------------------------------------------------------------------
# Create Job
# ---------------------------------------------------------------------------

@client_bp.route("/jobs/new", methods=["GET", "POST"])
@client_required
def create_job():
    """Create a new job posting."""
    users_col = get_users_collection()
    jobs_col = get_jobs_collection()

    user_id_str = str(session["user_id"])
    user = users_col.find_one({"$or": [{"_id": _parse_object_id(user_id_str)}, {"_id": user_id_str}]})

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        category = request.form.get("category", "").strip()
        skills_raw = request.form.get("required_skills", "").strip()
        budget_type = request.form.get("budget_type", "fixed").strip().lower()
        budget_raw = request.form.get("budget", "").strip()
        deadline_raw = request.form.get("deadline", "").strip()
        experience_level = request.form.get("experience_level", "intermediate").strip().lower()
        duration = request.form.get("duration", "1-3 months").strip()

        errors = []

        if not title or len(title) < 5 or len(title) > 150:
            errors.append("Job title must be between 5 and 150 characters.")

        if not description or len(description) < 20:
            errors.append("Please provide a detailed job description of at least 20 characters.")

        if not category:
            errors.append("Please select a job category.")

        skills = _normalize_skills(skills_raw)
        if not skills:
            errors.append("Please specify at least one required skill (comma-separated).")

        if budget_type not in ("fixed", "hourly"):
            errors.append("Budget type must be 'fixed' or 'hourly'.")

        budget = None
        try:
            budget = float(budget_raw)
            if budget <= 0:
                errors.append("Budget amount must be a positive number.")
        except (ValueError, TypeError):
            errors.append("Please enter a valid numeric budget amount.")

        deadline = None
        if deadline_raw:
            try:
                # Validate date format YYYY-MM-DD
                parsed_date = datetime.strptime(deadline_raw, "%Y-%m-%d").date()
                if parsed_date < date.today():
                    errors.append("Deadline date cannot be in the past.")
                else:
                    deadline = deadline_raw
            except ValueError:
                errors.append("Deadline must be a valid date in YYYY-MM-DD format.")

        if errors:
            for err in errors:
                flash(err, "error")
            return render_template(
                "create_job.html",
                form_data=request.form,
                categories=CATEGORIES,
            )

        job_doc = {
            "client_id": user_id_str,
            "client_name": user.get("full_name") or session.get("full_name", "Client"),
            "client_username": user.get("username", ""),
            "title": title,
            "description": description,
            "category": category,
            "required_skills": skills,
            "budget_type": budget_type,
            "budget": round(budget, 2),
            "deadline": deadline,
            "experience_level": experience_level,
            "duration": duration,
            "status": "open",
            "proposals_count": 0,
            "created_at": datetime.now(timezone.utc),
            "updated_at": datetime.now(timezone.utc),
        }

        res = jobs_col.insert_one(job_doc)
        logger.info("New job created: id=%s by client=%s", res.inserted_id, user_id_str)
        flash("Your job has been posted successfully and is now live for freelancers to discover!", "success")
        return redirect(url_for("client.view_job", job_id=str(res.inserted_id)))

    return render_template(
        "create_job.html",
        form_data={},
        categories=CATEGORIES,
    )


# ---------------------------------------------------------------------------
# View Client Job & Applicants
# ---------------------------------------------------------------------------

@client_bp.route("/jobs/<job_id>", methods=["GET"])
@client_required
def view_job(job_id):
    """View client's own job posting details and submitted proposals."""
    jobs_col = get_jobs_collection()
    proposals_col = get_proposals_collection()
    profiles_col = get_freelancer_profiles_collection()

    job = _get_job_by_id(jobs_col, job_id)
    if not job:
        flash("Job not found.", "error")
        return redirect(url_for("client.dashboard"))

    user_id_str = str(session["user_id"])
    if str(job.get("client_id")) != user_id_str:
        flash("You are not authorized to manage jobs posted by other clients.", "error")
        return redirect(url_for("client.dashboard"))

    job_id_str = str(job["_id"])
    proposals = list(proposals_col.find({"job_id": job_id_str}).sort("created_at", -1))

    # Decorate proposals with freelancer profile data
    for prop in proposals:
        f_id = prop.get("freelancer_id")
        f_prof = profiles_col.find_one({"$or": [{"user_id": f_id}, {"userId": f_id}]})
        prop["freelancer_title"] = f_prof.get("professionalTitle", "") if f_prof else ""
        prop["freelancer_image"] = f_prof.get("profileImage", "") if f_prof else ""
        prop["freelancer_skills"] = f_prof.get("skills", []) if f_prof else []
        prop["freelancer_location"] = f_prof.get("location", "") if f_prof else ""

    return render_template(
        "job_proposals.html",
        job=job,
        proposals=proposals,
    )


@client_bp.route("/jobs/<job_id>/proposals", methods=["GET"])
@client_required
def job_proposals(job_id):
    """Alias for viewing applicants of a specific job."""
    return view_job(job_id)


# ---------------------------------------------------------------------------
# Edit Job
# ---------------------------------------------------------------------------

@client_bp.route("/jobs/<job_id>/edit", methods=["GET", "POST"])
@client_required
def edit_job(job_id):
    """Edit an existing job posting owned by the client."""
    jobs_col = get_jobs_collection()

    job = _get_job_by_id(jobs_col, job_id)
    if not job:
        flash("Job not found.", "error")
        return redirect(url_for("client.dashboard"))

    user_id_str = str(session["user_id"])
    if str(job.get("client_id")) != user_id_str:
        flash("You can only edit your own job postings.", "error")
        return redirect(url_for("client.dashboard"))

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        category = request.form.get("category", "").strip()
        skills_raw = request.form.get("required_skills", "").strip()
        budget_type = request.form.get("budget_type", "fixed").strip().lower()
        budget_raw = request.form.get("budget", "").strip()
        deadline_raw = request.form.get("deadline", "").strip()
        experience_level = request.form.get("experience_level", "intermediate").strip().lower()
        duration = request.form.get("duration", "1-3 months").strip()

        errors = []

        if not title or len(title) < 5 or len(title) > 150:
            errors.append("Job title must be between 5 and 150 characters.")

        if not description or len(description) < 20:
            errors.append("Please provide a detailed job description of at least 20 characters.")

        if not category:
            errors.append("Please select a job category.")

        skills = _normalize_skills(skills_raw)
        if not skills:
            errors.append("Please specify at least one required skill.")

        if budget_type not in ("fixed", "hourly"):
            errors.append("Budget type must be 'fixed' or 'hourly'.")

        budget = None
        try:
            budget = float(budget_raw)
            if budget <= 0:
                errors.append("Budget amount must be a positive number.")
        except (ValueError, TypeError):
            errors.append("Please enter a valid numeric budget amount.")

        deadline = None
        if deadline_raw:
            try:
                datetime.strptime(deadline_raw, "%Y-%m-%d")
                deadline = deadline_raw
            except ValueError:
                errors.append("Deadline must be a valid date in YYYY-MM-DD format.")

        if errors:
            for err in errors:
                flash(err, "error")
            return render_template(
                "edit_job.html",
                job=job,
                form_data=request.form,
                categories=CATEGORIES,
            )

        update_fields = {
            "title": title,
            "description": description,
            "category": category,
            "required_skills": skills,
            "budget_type": budget_type,
            "budget": round(budget, 2),
            "deadline": deadline,
            "experience_level": experience_level,
            "duration": duration,
            "updated_at": datetime.now(timezone.utc),
        }

        jobs_col.update_one({"_id": job["_id"]}, {"$set": update_fields})
        flash("Job posting updated successfully!", "success")
        return redirect(url_for("client.view_job", job_id=str(job["_id"])))

    # GET
    return render_template(
        "edit_job.html",
        job=job,
        form_data={},
        categories=CATEGORIES,
    )


# ---------------------------------------------------------------------------
# Close & Reopen Job
# ---------------------------------------------------------------------------

@client_bp.route("/jobs/<job_id>/close", methods=["POST"])
@client_required
def close_job(job_id):
    """Mark a job as closed so it stops accepting proposals."""
    jobs_col = get_jobs_collection()

    job = _get_job_by_id(jobs_col, job_id)
    if not job:
        flash("Job not found.", "error")
        return redirect(url_for("client.dashboard"))

    user_id_str = str(session["user_id"])
    if str(job.get("client_id")) != user_id_str:
        flash("You are not authorized to close this job.", "error")
        return redirect(url_for("client.dashboard"))

    jobs_col.update_one(
        {"_id": job["_id"]},
        {"$set": {"status": "closed", "updated_at": datetime.now(timezone.utc)}},
    )
    flash("The job has been closed. It will no longer appear on the public job board.", "info")
    return redirect(url_for("client.view_job", job_id=str(job["_id"])))


@client_bp.route("/jobs/<job_id>/reopen", methods=["POST"])
@client_required
def reopen_job(job_id):
    """Reopen a previously closed job."""
    jobs_col = get_jobs_collection()

    job = _get_job_by_id(jobs_col, job_id)
    if not job:
        flash("Job not found.", "error")
        return redirect(url_for("client.dashboard"))

    user_id_str = str(session["user_id"])
    if str(job.get("client_id")) != user_id_str:
        flash("You are not authorized to reopen this job.", "error")
        return redirect(url_for("client.dashboard"))

    jobs_col.update_one(
        {"_id": job["_id"]},
        {"$set": {"status": "open", "updated_at": datetime.now(timezone.utc)}},
    )
    flash("The job has been reopened and is now accepting proposals.", "success")
    return redirect(url_for("client.view_job", job_id=str(job["_id"])))


# ---------------------------------------------------------------------------
# Proposal Decision (Accept / Reject)
# ---------------------------------------------------------------------------

@client_bp.route("/proposals/<proposal_id>/hire", methods=["POST"], endpoint="hire")
@client_bp.route("/proposals/<proposal_id>/hire", methods=["POST"], endpoint="hire_freelancer")
@client_bp.route("/proposals/<proposal_id>/hire", methods=["POST"])
@client_bp.route("/proposals/<proposal_id>/accept", methods=["POST"])
@client_required
def accept_proposal(proposal_id):
    """
    Accept an applicant proposal and create a formal project contract:
    - Verify proposal exists and belongs to a job owned by this client.
    - Confirm proposal is 'pending'.
    - Ensure no other proposal for this job was already accepted or contracted.
    - Update selected proposal to 'accepted'.
    - Automatically update competing pending proposals for this job to 'rejected'.
    - Update job status to 'closed'.
    - Create contract in 'contracts' collection with status 'pending_acceptance'.
    - Create initial milestone for project scope in 'milestones' collection.
    - Log contract activity in 'contract_activities'.
    - Send notification message to freelancer via 'messages'.
    """
    proposals_col = get_proposals_collection()
    jobs_col = get_jobs_collection()
    contracts_col = get_contracts_collection()
    milestones_col = get_milestones_collection()
    activities_col = get_contract_activities_collection()
    messages_col = get_messages_collection()
    users_col = get_users_collection()

    proposal = _get_proposal_by_id(proposals_col, proposal_id)
    if not proposal:
        flash("Proposal not found.", "error")
        return redirect(url_for("client.dashboard"))

    job = _get_job_by_id(jobs_col, proposal.get("job_id"))
    if not job:
        flash("Associated job posting could not be found.", "error")
        return redirect(url_for("client.dashboard"))

    user_id_str = str(session["user_id"])
    if str(job.get("client_id")) != user_id_str:
        flash("You are not authorized to make decisions on proposals for this job.", "error")
        return redirect(url_for("client.dashboard"))

    # Check for existing accepted proposal or active contract on this job
    already_accepted = proposals_col.find_one({
        "job_id": str(job["_id"]),
        "status": "accepted",
    })
    already_contracted = contracts_col.find_one({
        "job_id": str(job["_id"]),
        "status": {"$ne": "cancelled"},
    })
    if already_accepted or already_contracted:
        flash("A proposal for this job has already been accepted and a contract already exists.", "error")
        return redirect(url_for("client.view_job", job_id=str(job["_id"])))

    if proposal.get("status") != "pending":
        flash(f"Cannot accept this proposal because its current status is '{proposal.get('status')}'.", "warning")
        return redirect(url_for("client.view_job", job_id=str(job["_id"])))

    now = datetime.now(timezone.utc)
    client_user = users_col.find_one({"$or": [{"_id": _parse_object_id(user_id_str)}, {"_id": user_id_str}]})

    # 1. Mark selected proposal as accepted
    proposals_col.update_one(
        {"_id": proposal["_id"]},
        {"$set": {"status": "accepted", "updated_at": now}},
    )

    # 2. Reject all other pending proposals for this job and notify them
    competing_proposals = list(proposals_col.find({
        "job_id": str(job["_id"]),
        "_id": {"$ne": proposal["_id"]},
        "status": "pending",
    }))
    proposals_col.update_many(
        {
            "job_id": str(job["_id"]),
            "_id": {"$ne": proposal["_id"]},
            "status": "pending",
        },
        {"$set": {"status": "rejected", "updated_at": now}},
    )
    for comp_prop in competing_proposals:
        create_notification(
            user_id=str(comp_prop.get("freelancer_id")),
            notification_type="proposal_rejected",
            title="Proposal Update",
            message=f"Your proposal for '{job.get('title')}' was not selected.",
            link=url_for("freelancer.my_proposals"),
            related_id=str(comp_prop.get("_id")),
        )

    # 3. Update job status to closed
    jobs_col.update_one(
        {"_id": job["_id"]},
        {"$set": {"status": "closed", "updated_at": now}},
    )

    # 4. Create formal contract
    agreed_amount = float(proposal.get("proposed_rate") or job.get("budget") or 0.0)
    contract_doc = {
        "job_id": str(job["_id"]),
        "proposal_id": str(proposal["_id"]),
        "client_id": user_id_str,
        "client_name": job.get("client_name") or (client_user.get("full_name") if client_user else "Client"),
        "client_username": client_user.get("username", "") if client_user else "",
        "freelancer_id": str(proposal["freelancer_id"]),
        "freelancer_name": proposal.get("freelancer_name", "Freelancer"),
        "freelancer_username": proposal.get("freelancer_username", ""),
        "title": job.get("title", "Project Contract"),
        "description": job.get("description", ""),
        "budget": round(agreed_amount, 2),
        "budget_type": job.get("budget_type", "fixed"),
        "agreed_amount": round(agreed_amount, 2),
        "delivery_timeline": proposal.get("delivery_timeline", "Standard"),
        "deadline": job.get("deadline"),
        "status": "pending_acceptance",
        "deliverables": [],
        "created_at": now,
        "updated_at": now,
        "accepted_at": None,
        "submitted_at": None,
        "completed_at": None,
        "cancelled_at": None,
        "cancellation_reason": None,
    }
    c_res = contracts_col.insert_one(contract_doc)
    contract_id = c_res.inserted_id

    # 5. Create initial project milestone
    milestones_col.insert_one({
        "contract_id": str(contract_id),
        "title": "Full Project Scope & Deliverables",
        "description": f"Complete all deliverables and milestones for '{job.get('title')}' according to agreed terms.",
        "amount": round(agreed_amount, 2),
        "due_date": job.get("deadline"),
        "status": "pending",
        "created_at": now,
        "updated_at": now,
        "submitted_at": None,
        "approved_at": None,
        "submission_note": None,
        "revision_feedback": None,
        "deliverables": [],
    })

    # 6. Log contract activity
    activities_col.insert_one({
        "contract_id": str(contract_id),
        "actor_id": user_id_str,
        "actor_name": client_user.get("full_name", "Client") if client_user else "Client",
        "actor_role": "client",
        "action": "contract_created",
        "message": f"Client created contract offer for ${agreed_amount:.2f}.",
        "created_at": now,
    })

    # 7. Send notification message
    try:
        messages_col.insert_one({
            "sender_id": user_id_str,
            "receiver_id": str(proposal["freelancer_id"]),
            "message": f"🎉 Contract offer created for '{job.get('title')}'. Please review and accept the offer under your Contracts dashboard.",
            "body": f"🎉 Contract offer created for '{job.get('title')}'. Please review and accept the offer under your Contracts dashboard.",
            "read": False,
            "created_at": now,
        })
    except Exception as exc:
        logger.warning("Could not send contract message notification: %s", exc)

    # In-app notification for accepted freelancer
    create_notification(
        user_id=str(proposal["freelancer_id"]),
        notification_type="contract_offer",
        title="New Contract Offer",
        message=f"You received a contract offer for '{job.get('title')}'.",
        link=url_for("contracts.view_contract", contract_id=str(contract_id)),
        related_id=str(contract_id),
    )

    freelancer_name = proposal.get("freelancer_name", "the freelancer")
    flash(
        f"You accepted the proposal from {freelancer_name} and created a contract offer! The job is now closed to new proposals.",
        "success",
    )
    return redirect(url_for("contracts.view_contract", contract_id=str(contract_id)))


@client_bp.route("/proposals/<proposal_id>/reject", methods=["POST"])
@client_required
def reject_proposal(proposal_id):
    """Reject an individual pending proposal."""
    proposals_col = get_proposals_collection()
    jobs_col = get_jobs_collection()

    proposal = _get_proposal_by_id(proposals_col, proposal_id)
    if not proposal:
        flash("Proposal not found.", "error")
        return redirect(url_for("client.dashboard"))

    job = _get_job_by_id(jobs_col, proposal.get("job_id"))
    if not job:
        flash("Associated job posting could not be found.", "error")
        return redirect(url_for("client.dashboard"))

    user_id_str = str(session["user_id"])
    if str(job.get("client_id")) != user_id_str:
        flash("You are not authorized to reject proposals for this job.", "error")
        return redirect(url_for("client.dashboard"))

    if proposal.get("status") != "pending":
        flash(f"Cannot reject this proposal because its current status is '{proposal.get('status')}'.", "warning")
        return redirect(url_for("client.view_job", job_id=str(job["_id"])))

    proposals_col.update_one(
        {"_id": proposal["_id"]},
        {"$set": {"status": "rejected", "updated_at": datetime.now(timezone.utc)}},
    )

    create_notification(
        user_id=str(proposal["freelancer_id"]),
        notification_type="proposal_rejected",
        title="Proposal Update",
        message=f"Your proposal for '{job.get('title')}' was declined.",
        link=url_for("freelancer.my_proposals"),
        related_id=str(proposal["_id"]),
    )

    flash("The proposal has been rejected.", "info")
    return redirect(url_for("client.view_job", job_id=str(job["_id"])))
