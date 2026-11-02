"""
routes/contracts.py — Contract Lifecycle, Milestone Management, and Deliverables Submission.

Handles:
    GET  /contracts                                         — Contract list for active user
    GET  /contracts/<contract_id>                           — Detailed contract & milestone view
    POST /contracts/<contract_id>/accept                    — Freelancer accepts contract offer
    POST /contracts/<contract_id>/decline                   — Freelancer declines contract offer
    POST /contracts/<contract_id>/cancel                    — Cancel contract
    POST /contracts/<contract_id>/submit                    — Freelancer submits project deliverables
    POST /contracts/<contract_id>/revision                  — Client requests project revision
    POST /contracts/<contract_id>/complete                  — Client completes contract
    POST /contracts/<contract_id>/milestones/new            — Create milestone
    POST /contracts/<contract_id>/milestones/<m_id>/start   — Freelancer starts milestone
    POST /contracts/<contract_id>/milestones/<m_id>/submit  — Freelancer submits milestone & file
    POST /contracts/<contract_id>/milestones/<m_id>/approve — Client approves milestone
    POST /contracts/<contract_id>/milestones/<m_id>/revision— Client requests milestone revision
    GET  /contracts/<contract_id>/deliverables/<d_id>/download — Secure deliverable download
"""

import os
import uuid
import logging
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
    abort,
    current_app,
    send_from_directory,
)

from database.mongodb import (
    get_contracts_collection,
    get_milestones_collection,
    get_contract_activities_collection,
    get_users_collection,
    get_freelancer_profiles_collection,
    get_jobs_collection,
    get_messages_collection,
)
from services.notifications import create_notification

logger = logging.getLogger(__name__)

contracts_bp = Blueprint("contracts", __name__, url_prefix="/contracts")

ALLOWED_DELIVERABLE_EXTENSIONS = {
    "zip", "tar", "gz", "7z", "rar",
    "pdf", "doc", "docx", "txt", "md",
    "png", "jpg", "jpeg", "webp", "svg",
    "mp4", "mov", "avi",
    "json", "csv", "xlsx",
}
MAX_DELIVERABLE_SIZE = 15 * 1024 * 1024  # 15 MB


def _get_deliverables_dir():
    """Return absolute path to secure deliverables storage directory."""
    dir_path = os.path.join(current_app.root_path, "uploads", "deliverables")
    os.makedirs(dir_path, exist_ok=True)
    return dir_path


def _parse_object_id(id_str):
    """Safely parse ObjectId string."""
    try:
        return ObjectId(str(id_str))
    except Exception:
        return None


def _get_contract_by_id(contracts_col, contract_id_str):
    """Fetch contract document by ObjectId or string ID."""
    oid = _parse_object_id(contract_id_str)
    if oid:
        c = contracts_col.find_one({"_id": oid})
        if c:
            return c
    return contracts_col.find_one({"_id": str(contract_id_str)})


def _get_milestone_by_id(milestones_col, milestone_id_str):
    """Fetch milestone document by ObjectId or string ID."""
    oid = _parse_object_id(milestone_id_str)
    if oid:
        m = milestones_col.find_one({"_id": oid})
        if m:
            return m
    return milestones_col.find_one({"_id": str(milestone_id_str)})


def _check_participant(contract, user_id_str):
    """Verify user is either the client or freelancer on this contract."""
    if not contract or not user_id_str:
        return False
    u_str = str(user_id_str)
    return u_str == str(contract.get("client_id")) or u_str == str(contract.get("freelancer_id"))


def _log_activity(contract_id, action, message):
    """Append activity event to contract_activities collection."""
    activities_col = get_contract_activities_collection()
    user_id = session.get("user_id", "")
    full_name = session.get("full_name", "System")
    role = session.get("role", "system")

    activities_col.insert_one({
        "contract_id": str(contract_id),
        "actor_id": str(user_id),
        "actor_name": full_name,
        "actor_role": role,
        "action": action,
        "message": message,
        "created_at": datetime.now(timezone.utc),
    })


def _allowed_file(filename):
    """Check if uploaded deliverable has an approved file extension."""
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_DELIVERABLE_EXTENSIONS


def _get_file_size(file_storage) -> int:
    """Return file size in bytes from FileStorage stream without consuming it."""
    file_storage.seek(0, os.SEEK_END)
    size = file_storage.tell()
    file_storage.seek(0)
    return size


# ---------------------------------------------------------------------------
# Contracts Dashboard
# ---------------------------------------------------------------------------

@contracts_bp.route("", methods=["GET"], endpoint="dashboard")
@contracts_bp.route("", methods=["GET"])
@contracts_bp.route("/", methods=["GET"])
def list_contracts():
    """List all contracts for the authenticated user (client or freelancer)."""
    if "user_id" not in session:
        flash("Please log in to view your contracts.", "warning")
        return redirect(url_for("auth.login"))

    contracts_col = get_contracts_collection()
    milestones_col = get_milestones_collection()
    user_id_str = str(session["user_id"])
    role = session.get("role")

    status_filter = request.args.get("status", "all").strip().lower()

    if role == "client":
        query = {"client_id": user_id_str}
    else:
        query = {"freelancer_id": user_id_str}

    if status_filter and status_filter != "all":
        query["status"] = status_filter

    contracts = list(contracts_col.find(query).sort("created_at", -1))

    # Decorate with milestone completion metrics and safe defaults
    for c in contracts:
        c.setdefault("agreed_amount", c.get("budget", 0.0))
        c.setdefault("budget", c.get("agreed_amount", 0.0))
        c.setdefault("delivery_timeline", "Milestone schedule")
        c.setdefault("deliverables", [])
        c_id_str = str(c["_id"])
        total_m = milestones_col.count_documents({"contract_id": c_id_str})
        approved_m = milestones_col.count_documents({"contract_id": c_id_str, "status": "approved"})
        c["milestones_total"] = total_m
        c["milestones_approved"] = approved_m

    # Count categories for tab badges
    base_q = {"client_id": user_id_str} if role == "client" else {"freelancer_id": user_id_str}
    counts = {
        "all": contracts_col.count_documents(base_q),
        "pending_acceptance": contracts_col.count_documents({**base_q, "status": "pending_acceptance"}),
        "active": contracts_col.count_documents({**base_q, "status": "active"}),
        "work_submitted": contracts_col.count_documents({**base_q, "status": "work_submitted"}),
        "completed": contracts_col.count_documents({**base_q, "status": "completed"}),
        "cancelled": contracts_col.count_documents({**base_q, "status": "cancelled"}),
    }

    return render_template(
        "contracts.html",
        contracts=contracts,
        status_filter=status_filter,
        counts=counts,
    )


# ---------------------------------------------------------------------------
# Contract Detail View
# ---------------------------------------------------------------------------

@contracts_bp.route("/<contract_id>", methods=["GET"], endpoint="contract_detail")
@contracts_bp.route("/<contract_id>", methods=["GET"])
def view_contract(contract_id):
    """Detailed contract view showing terms, milestones, deliverables, and activity."""
    if "user_id" not in session:
        flash("Please log in to view this contract.", "warning")
        return redirect(url_for("auth.login"))

    contracts_col = get_contracts_collection()
    milestones_col = get_milestones_collection()
    activities_col = get_contract_activities_collection()
    users_col = get_users_collection()
    profiles_col = get_freelancer_profiles_collection()

    contract = _get_contract_by_id(contracts_col, contract_id)
    if not contract:
        flash("Contract not found.", "error")
        return redirect(url_for("contracts.list_contracts"))

    user_id_str = str(session["user_id"])
    if not _check_participant(contract, user_id_str):
        flash("Unauthorized: You do not have permission to view this contract.", "error")
        return redirect(url_for("contracts.list_contracts"))

    contract.setdefault("agreed_amount", contract.get("budget", 0.0))
    contract.setdefault("budget", contract.get("agreed_amount", 0.0))
    contract.setdefault("delivery_timeline", "Milestone schedule")
    contract.setdefault("deliverables", [])

    c_id_str = str(contract["_id"])
    milestones = list(milestones_col.find({"contract_id": c_id_str}).sort("created_at", 1))
    activities = list(activities_col.find({"contract_id": c_id_str}).sort("created_at", -1))

    # Profiles
    freelancer_user = users_col.find_one({"$or": [{"_id": _parse_object_id(contract["freelancer_id"])}, {"_id": contract["freelancer_id"]}]})
    client_user = users_col.find_one({"$or": [{"_id": _parse_object_id(contract["client_id"])}, {"_id": contract["client_id"]}]})
    freelancer_profile = profiles_col.find_one({"$or": [{"user_id": contract["freelancer_id"]}, {"userId": contract["freelancer_id"]}]})

    # Milestone statistics
    all_milestones_approved = bool(milestones and all(m.get("status") == "approved" for m in milestones))
    any_revision_pending = any(m.get("status") == "revision_requested" for m in milestones) or contract.get("status") == "revision_requested"

    is_client = (user_id_str == str(contract["client_id"]))
    is_freelancer = (user_id_str == str(contract["freelancer_id"]))

    return render_template(
        "contract_detail.html",
        contract=contract,
        milestones=milestones,
        activities=activities,
        freelancer_user=freelancer_user,
        client_user=client_user,
        freelancer_profile=freelancer_profile,
        all_milestones_approved=all_milestones_approved,
        any_revision_pending=any_revision_pending,
        is_client=is_client,
        is_freelancer=is_freelancer,
    )


# ---------------------------------------------------------------------------
# Contract Lifecycle Actions
# ---------------------------------------------------------------------------

@contracts_bp.route("/<contract_id>/accept", methods=["POST"])
def accept_contract_offer(contract_id):
    """Freelancer explicitly accepts contract offer, moving status to 'active'."""
    if "user_id" not in session or session.get("role") != "freelancer":
        flash("Only the assigned freelancer can accept this contract offer.", "warning")
        return redirect(url_for("contracts.list_contracts"))

    contracts_col = get_contracts_collection()
    contract = _get_contract_by_id(contracts_col, contract_id)
    if not contract:
        flash("Contract not found.", "error")
        return redirect(url_for("contracts.list_contracts"))

    user_id_str = str(session["user_id"])
    if str(contract.get("freelancer_id")) != user_id_str:
        flash("You are not the designated freelancer for this contract.", "error")
        return redirect(url_for("contracts.list_contracts"))

    if contract.get("status") != "pending_acceptance":
        flash(f"Cannot accept contract because its current status is '{contract.get('status')}'.", "warning")
        return redirect(url_for("contracts.view_contract", contract_id=contract_id))

    now = datetime.now(timezone.utc)
    contracts_col.update_one(
        {"_id": contract["_id"]},
        {"$set": {"status": "active", "accepted_at": now, "updated_at": now}},
    )

    _log_activity(contract["_id"], "offer_accepted", "Freelancer accepted the contract offer. Work has officially started!")
    create_notification(
        user_id=str(contract["client_id"]),
        notification_type="contract_activated",
        title="Contract Activated",
        message=f"{contract.get('freelancer_name', 'Freelancer')} accepted contract '{contract.get('title')}'. Work has officially started!",
        link=url_for("contracts.view_contract", contract_id=contract_id),
        related_id=str(contract["_id"]),
    )
    flash("Congratulations! You accepted the contract offer. You can now start working on milestones.", "success")
    return redirect(url_for("contracts.view_contract", contract_id=contract_id))


@contracts_bp.route("/<contract_id>/decline", methods=["POST"])
def decline_contract_offer(contract_id):
    """Freelancer declines contract offer, marking it 'cancelled'."""
    if "user_id" not in session or session.get("role") != "freelancer":
        flash("Only the invited freelancer can decline this contract.", "warning")
        return redirect(url_for("contracts.list_contracts"))

    contracts_col = get_contracts_collection()
    contract = _get_contract_by_id(contracts_col, contract_id)
    if not contract:
        flash("Contract not found.", "error")
        return redirect(url_for("contracts.list_contracts"))

    user_id_str = str(session["user_id"])
    if str(contract.get("freelancer_id")) != user_id_str:
        flash("You are not authorized to decline this contract.", "error")
        return redirect(url_for("contracts.list_contracts"))

    if contract.get("status") != "pending_acceptance":
        flash("Cannot decline this contract offer as it is no longer pending acceptance.", "warning")
        return redirect(url_for("contracts.view_contract", contract_id=contract_id))

    now = datetime.now(timezone.utc)
    contracts_col.update_one(
        {"_id": contract["_id"]},
        {"$set": {"status": "cancelled", "cancelled_at": now, "updated_at": now, "cancellation_reason": "Declined by freelancer"}},
    )

    _log_activity(contract["_id"], "offer_declined", "Freelancer declined the contract offer.")
    create_notification(
        user_id=str(contract["client_id"]),
        notification_type="contract_cancelled",
        title="Contract Offer Declined",
        message=f"{contract.get('freelancer_name', 'Freelancer')} declined contract offer '{contract.get('title')}'.",
        link=url_for("contracts.view_contract", contract_id=contract_id),
        related_id=str(contract["_id"]),
    )
    flash("You have declined the contract offer.", "info")
    return redirect(url_for("contracts.view_contract", contract_id=contract_id))


@contracts_bp.route("/<contract_id>/cancel", methods=["POST"])
def cancel_contract(contract_id):
    """Cancel contract if still pending acceptance or active with reason."""
    if "user_id" not in session:
        flash("Please log in.", "warning")
        return redirect(url_for("auth.login"))

    contracts_col = get_contracts_collection()
    contract = _get_contract_by_id(contracts_col, contract_id)
    if not contract:
        flash("Contract not found.", "error")
        return redirect(url_for("contracts.list_contracts"))

    user_id_str = str(session["user_id"])
    if not _check_participant(contract, user_id_str):
        flash("Unauthorized action.", "error")
        return redirect(url_for("contracts.list_contracts"))

    if contract.get("status") in ("completed", "cancelled"):
        flash(f"Cannot cancel contract because it is already '{contract.get('status')}'.", "warning")
        return redirect(url_for("contracts.view_contract", contract_id=contract_id))

    reason = request.form.get("reason", "").strip() or "Cancelled by participant"
    now = datetime.now(timezone.utc)

    contracts_col.update_one(
        {"_id": contract["_id"]},
        {"$set": {"status": "cancelled", "cancelled_at": now, "updated_at": now, "cancellation_reason": reason}},
    )

    _log_activity(contract["_id"], "cancelled", f"Contract cancelled. Reason: {reason}")
    other_party_id = str(contract["freelancer_id"]) if user_id_str == str(contract["client_id"]) else str(contract["client_id"])
    create_notification(
        user_id=other_party_id,
        notification_type="contract_cancelled",
        title="Contract Cancelled",
        message=f"Contract '{contract.get('title')}' was cancelled: {reason}",
        link=url_for("contracts.view_contract", contract_id=contract_id),
        related_id=str(contract["_id"]),
    )
    flash("The contract has been cancelled.", "info")
    return redirect(url_for("contracts.view_contract", contract_id=contract_id))


@contracts_bp.route("/<contract_id>/submit", methods=["POST"])
def submit_work(contract_id):
    """Freelancer submits overall project work for client review."""
    if "user_id" not in session or session.get("role") != "freelancer":
        flash("Only the assigned freelancer can submit project deliverables.", "warning")
        return redirect(url_for("contracts.list_contracts"))

    contracts_col = get_contracts_collection()
    contract = _get_contract_by_id(contracts_col, contract_id)
    if not contract:
        flash("Contract not found.", "error")
        return redirect(url_for("contracts.list_contracts"))

    user_id_str = str(session["user_id"])
    if str(contract.get("freelancer_id")) != user_id_str:
        flash("Unauthorized submission.", "error")
        return redirect(url_for("contracts.list_contracts"))

    if contract.get("status") not in ("active", "revision_requested"):
        flash(f"Cannot submit work when contract status is '{contract.get('status')}'.", "warning")
        return redirect(url_for("contracts.view_contract", contract_id=contract_id))

    notes = (request.form.get("submission_notes") or request.form.get("submission_note") or "").strip()
    now = datetime.now(timezone.utc)

    # Handle optional deliverable file attachment
    deliverables = list(contract.get("deliverables", []))
    file = request.files.get("deliverable_file")

    if file and file.filename:
        filename = secure_filename(file.filename)
        if not _allowed_file(filename):
            flash("Disallowed file type. Permitted formats include zip, pdf, docx, png, jpg, mp4, etc.", "error")
            return redirect(url_for("contracts.view_contract", contract_id=contract_id))

        # Validate file size BEFORE saving to permanent storage
        file_size = _get_file_size(file)
        if file_size > MAX_DELIVERABLE_SIZE:
            flash("File size exceeds 15 MB limit.", "error")
            return redirect(url_for("contracts.view_contract", contract_id=contract_id))

        ext = filename.rsplit(".", 1)[1].lower() if "." in filename else ""
        unique_name = f"{uuid.uuid4().hex}_{filename}"
        storage_dir = _get_deliverables_dir()
        file_path = os.path.join(storage_dir, unique_name)

        try:
            file.save(file_path)
            d_id = uuid.uuid4().hex
            deliverable_record = {
                "id": d_id,
                "deliverable_id": d_id,
                "original_filename": filename,
                "stored_filename": unique_name,
                "file_size": file_size,
                "file_type": ext,
                "uploaded_by": str(session["user_id"]),
                "uploaded_at": now,
            }
            deliverables.append(deliverable_record)
        except Exception as exc:
            logger.error("Failed to save deliverable file: %s", exc)
            flash("Could not save deliverable file. Please try again.", "error")

    contracts_col.update_one(
        {"_id": contract["_id"]},
        {
            "$set": {
                "status": "work_submitted",
                "submitted_at": now,
                "updated_at": now,
                "submission_notes": notes,
                "submission_note": notes,
                "deliverables": deliverables,
            }
        },
    )

    _log_activity(contract["_id"], "work_submitted", f"Freelancer submitted project deliverables. Notes: {notes if notes else 'None'}")
    create_notification(
        user_id=str(contract["client_id"]),
        notification_type="work_submitted",
        title="Project Deliverables Submitted",
        message=f"{contract.get('freelancer_name', 'Freelancer')} submitted deliverables for '{contract.get('title')}'.",
        link=url_for("contracts.view_contract", contract_id=contract_id),
        related_id=str(contract["_id"]),
    )
    flash("Project deliverables submitted! The client has been notified to review your work.", "success")
    return redirect(url_for("contracts.view_contract", contract_id=contract_id))


@contracts_bp.route("/<contract_id>/revision", methods=["POST"])
def request_revision(contract_id):
    """Client requests revision with written feedback."""
    if "user_id" not in session or session.get("role") != "client":
        flash("Only the client can request project revisions.", "warning")
        return redirect(url_for("contracts.list_contracts"))

    contracts_col = get_contracts_collection()
    contract = _get_contract_by_id(contracts_col, contract_id)
    if not contract:
        flash("Contract not found.", "error")
        return redirect(url_for("contracts.list_contracts"))

    user_id_str = str(session["user_id"])
    if str(contract.get("client_id")) != user_id_str:
        flash("Unauthorized action.", "error")
        return redirect(url_for("contracts.list_contracts"))

    if contract.get("status") != "work_submitted":
        flash("Can only request revisions on work that has been submitted.", "warning")
        return redirect(url_for("contracts.view_contract", contract_id=contract_id))

    feedback = request.form.get("feedback", "").strip()
    if not feedback or len(feedback) < 5:
        flash("Please provide clear written feedback explaining what changes are needed (at least 5 characters).", "error")
        return redirect(url_for("contracts.view_contract", contract_id=contract_id))

    now = datetime.now(timezone.utc)
    contracts_col.update_one(
        {"_id": contract["_id"]},
        {"$set": {"status": "revision_requested", "updated_at": now, "revision_feedback": feedback}},
    )

    _log_activity(contract["_id"], "revision_requested", f"Client requested revisions: {feedback}")
    create_notification(
        user_id=str(contract["freelancer_id"]),
        notification_type="revision_requested",
        title="Revision Requested",
        message=f"Client requested revision on '{contract.get('title')}': {feedback[:100]}",
        link=url_for("contracts.view_contract", contract_id=contract_id),
        related_id=str(contract["_id"]),
    )
    flash("Revision request sent to freelancer with your feedback.", "info")
    return redirect(url_for("contracts.view_contract", contract_id=contract_id))


@contracts_bp.route("/<contract_id>/complete", methods=["POST"])
def complete_contract(contract_id):
    """
    Client approves submitted work and marks contract as completed.
    Validates that work was submitted and no unresolved revisions exist.
    """
    if "user_id" not in session or session.get("role") != "client":
        flash("Only the client can complete this contract.", "warning")
        return redirect(url_for("contracts.list_contracts"))

    contracts_col = get_contracts_collection()
    milestones_col = get_milestones_collection()
    jobs_col = get_jobs_collection()

    contract = _get_contract_by_id(contracts_col, contract_id)
    if not contract:
        flash("Contract not found.", "error")
        return redirect(url_for("contracts.list_contracts"))

    user_id_str = str(session["user_id"])
    if str(contract.get("client_id")) != user_id_str:
        flash("Unauthorized action.", "error")
        return redirect(url_for("contracts.list_contracts"))

    # Completion validation
    if contract.get("status") in ("completed", "cancelled"):
        flash(f"Contract is already '{contract.get('status')}'.", "warning")
        return redirect(url_for("contracts.view_contract", contract_id=contract_id))

    milestones = list(milestones_col.find({"contract_id": str(contract["_id"])}))
    if milestones:
        unapproved = [m for m in milestones if m.get("status") != "approved"]
        if unapproved:
            flash("Contract cannot be completed until all milestones are approved.", "error")
            return redirect(url_for("contracts.view_contract", contract_id=contract_id))
    elif contract.get("status") != "work_submitted":
        flash("Can only complete a contract after deliverables/work have been submitted.", "warning")
        return redirect(url_for("contracts.view_contract", contract_id=contract_id))

    if contract.get("status") == "revision_requested":
        flash("Cannot complete contract while a revision request is outstanding.", "error")
        return redirect(url_for("contracts.view_contract", contract_id=contract_id))

    now = datetime.now(timezone.utc)

    # Approve any remaining submitted milestones
    milestones_col.update_many(
        {"contract_id": str(contract["_id"]), "status": {"$in": ["submitted", "in_progress", "pending"]}},
        {"$set": {"status": "approved", "approved_at": now, "updated_at": now}},
    )

    # Complete contract
    contracts_col.update_one(
        {"_id": contract["_id"]},
        {"$set": {"status": "completed", "completed_at": now, "updated_at": now}},
    )

    # Update associated job to completed if present
    if contract.get("job_id"):
        try:
            j_oid = _parse_object_id(contract["job_id"])
            if j_oid:
                jobs_col.update_one({"_id": j_oid}, {"$set": {"status": "completed", "updated_at": now}})
            else:
                jobs_col.update_one({"_id": str(contract["job_id"])}, {"$set": {"status": "completed", "updated_at": now}})
        except Exception as exc:
            logger.warning("Could not update job status on contract completion: %s", exc)

    _log_activity(contract["_id"], "contract_completed", "Contract marked as completed! All deliverables approved.")
    create_notification(
        user_id=str(contract["freelancer_id"]),
        notification_type="contract_completed",
        title="Contract Completed",
        message=f"Congratulations! Contract '{contract.get('title')}' is completed. Simulated escrow payment is ready for release.",
        link=url_for("contracts.view_contract", contract_id=contract_id),
        related_id=str(contract["_id"]),
    )
    flash("Congratulations! Contract successfully completed and deliverables approved.", "success")
    return redirect(url_for("contracts.view_contract", contract_id=contract_id))


# ---------------------------------------------------------------------------
# Milestone Management Actions
# ---------------------------------------------------------------------------

@contracts_bp.route("/<contract_id>/milestones/new", methods=["POST"])
def create_milestone(contract_id):
    """Create a new project milestone for a contract."""
    if "user_id" not in session:
        flash("Please log in.", "warning")
        return redirect(url_for("auth.login"))

    contracts_col = get_contracts_collection()
    milestones_col = get_milestones_collection()

    contract = _get_contract_by_id(contracts_col, contract_id)
    if not contract:
        flash("Contract not found.", "error")
        return redirect(url_for("contracts.list_contracts"))

    user_id_str = str(session["user_id"])
    if user_id_str != str(contract.get("client_id")) or session.get("role") != "client":
        flash("Only the client can create milestones.", "error")
        return redirect(url_for("contracts.view_contract", contract_id=contract_id))

    if contract.get("status") in ("completed", "cancelled"):
        flash("Cannot add milestones to a completed or cancelled contract.", "warning")
        return redirect(url_for("contracts.view_contract", contract_id=contract_id))

    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    amount_raw = request.form.get("amount", "").strip()
    due_date = request.form.get("due_date", "").strip() or None

    if not title or len(title) < 3:
        flash("Milestone title must be at least 3 characters.", "error")
        return redirect(url_for("contracts.view_contract", contract_id=contract_id))

    amount = 0.0
    if amount_raw:
        try:
            amount = float(amount_raw)
            if amount < 0:
                flash("Milestone amount cannot be negative.", "error")
                return redirect(url_for("contracts.view_contract", contract_id=contract_id))
        except ValueError:
            flash("Invalid milestone amount number.", "error")
            return redirect(url_for("contracts.view_contract", contract_id=contract_id))

    now = datetime.now(timezone.utc)
    milestone_doc = {
        "contract_id": str(contract["_id"]),
        "title": title,
        "description": description,
        "amount": round(amount, 2),
        "due_date": due_date,
        "status": "pending",  # pending -> in_progress -> submitted -> revision_requested -> approved
        "created_at": now,
        "updated_at": now,
        "submitted_at": None,
        "approved_at": None,
        "submission_note": None,
        "revision_feedback": None,
        "deliverables": [],
    }

    res = milestones_col.insert_one(milestone_doc)
    _log_activity(contract["_id"], "milestone_created", f"Milestone created: '{title}' (${amount:.2f})")
    flash(f"Milestone '{title}' added successfully.", "success")
    return redirect(url_for("contracts.view_contract", contract_id=contract_id))


@contracts_bp.route("/<contract_id>/milestones/<milestone_id>/start", methods=["POST"])
def start_milestone(contract_id, milestone_id):
    """Freelancer starts working on a milestone."""
    if "user_id" not in session or session.get("role") != "freelancer":
        flash("Only the assigned freelancer can start a milestone.", "warning")
        return redirect(url_for("contracts.list_contracts"))

    contracts_col = get_contracts_collection()
    milestones_col = get_milestones_collection()

    contract = _get_contract_by_id(contracts_col, contract_id)
    milestone = _get_milestone_by_id(milestones_col, milestone_id)

    if not contract or not milestone:
        flash("Record not found.", "error")
        return redirect(url_for("contracts.list_contracts"))

    if str(contract["freelancer_id"]) != str(session["user_id"]):
        flash("Unauthorized action.", "error")
        return redirect(url_for("contracts.list_contracts"))

    if milestone.get("status") != "pending":
        flash("Milestone is already in progress or completed.", "info")
        return redirect(url_for("contracts.view_contract", contract_id=contract_id))

    now = datetime.now(timezone.utc)
    milestones_col.update_one(
        {"_id": milestone["_id"]},
        {"$set": {"status": "in_progress", "updated_at": now}},
    )
    _log_activity(contract["_id"], "milestone_started", f"Freelancer started work on milestone: '{milestone.get('title')}'")
    flash(f"Milestone '{milestone.get('title')}' marked as in progress.", "info")
    return redirect(url_for("contracts.view_contract", contract_id=contract_id))


@contracts_bp.route("/<contract_id>/milestones/<milestone_id>/submit", methods=["POST"])
def submit_milestone(contract_id, milestone_id):
    """Freelancer submits completed milestone work with optional file deliverable."""
    if "user_id" not in session or session.get("role") != "freelancer":
        flash("Only the assigned freelancer can submit milestone work.", "warning")
        return redirect(url_for("contracts.list_contracts"))

    contracts_col = get_contracts_collection()
    milestones_col = get_milestones_collection()

    contract = _get_contract_by_id(contracts_col, contract_id)
    milestone = _get_milestone_by_id(milestones_col, milestone_id)

    if not contract or not milestone:
        flash("Record not found.", "error")
        return redirect(url_for("contracts.list_contracts"))

    if str(contract["freelancer_id"]) != str(session["user_id"]):
        flash("Unauthorized action.", "error")
        return redirect(url_for("contracts.list_contracts"))

    if milestone.get("status") == "approved":
        flash("This milestone has already been approved.", "info")
        return redirect(url_for("contracts.view_contract", contract_id=contract_id))

    note = request.form.get("submission_note", "").strip()
    if not note:
        flash("Please provide a submission delivery note detailing your work.", "error")
        return redirect(url_for("contracts.view_contract", contract_id=contract_id))

    # Handle optional deliverable file upload
    deliverables = milestone.get("deliverables", [])
    file = request.files.get("deliverable_file")

    if file and file.filename:
        filename = secure_filename(file.filename)
        if not _allowed_file(filename):
            flash("Disallowed file type. Permitted formats include zip, pdf, docx, png, jpg, mp4, etc.", "error")
            return redirect(url_for("contracts.view_contract", contract_id=contract_id))

        # Validate file size BEFORE saving to permanent storage
        file_size = _get_file_size(file)
        if file_size > MAX_DELIVERABLE_SIZE:
            flash("File size exceeds 15 MB limit.", "error")
            return redirect(url_for("contracts.view_contract", contract_id=contract_id))

        ext = filename.rsplit(".", 1)[1].lower() if "." in filename else ""
        unique_name = f"{uuid.uuid4().hex}_{filename}"
        storage_dir = _get_deliverables_dir()
        file_path = os.path.join(storage_dir, unique_name)

        try:
            file.save(file_path)
            d_id = uuid.uuid4().hex
            deliverable_record = {
                "id": d_id,
                "deliverable_id": d_id,
                "original_filename": filename,
                "stored_filename": unique_name,
                "file_size": file_size,
                "file_type": ext,
                "uploaded_by": str(session["user_id"]),
                "uploaded_at": datetime.now(timezone.utc),
            }
            deliverables.append(deliverable_record)
        except Exception as exc:
            logger.error("Failed to save deliverable: %s", exc)
            flash("Could not save deliverable file. Please try again.", "error")
            return redirect(url_for("contracts.view_contract", contract_id=contract_id))

    now = datetime.now(timezone.utc)
    milestones_col.update_one(
        {"_id": milestone["_id"]},
        {"$set": {
            "status": "submitted",
            "submitted_at": now,
            "updated_at": now,
            "submission_note": note,
            "deliverables": deliverables,
        }},
    )

    # Also update overall contract to work_submitted if it was active
    if contract.get("status") in ("active", "revision_requested"):
        contracts_col.update_one(
            {"_id": contract["_id"]},
            {"$set": {"status": "work_submitted", "submitted_at": now, "updated_at": now}},
        )

    _log_activity(contract["_id"], "milestone_submitted", f"Freelancer submitted milestone: '{milestone.get('title')}'. Note: {note}")
    create_notification(
        user_id=str(contract["client_id"]),
        notification_type="milestone_submitted",
        title="Milestone Deliverables Submitted",
        message=f"{contract.get('freelancer_name', 'Freelancer')} submitted milestone '{milestone.get('title')}'.",
        link=url_for("contracts.view_contract", contract_id=contract_id),
        related_id=str(milestone["_id"]),
    )
    flash(f"Milestone '{milestone.get('title')}' submitted for client review!", "success")
    return redirect(url_for("contracts.view_contract", contract_id=contract_id))


@contracts_bp.route("/<contract_id>/milestones/<milestone_id>/approve", methods=["POST"])
def approve_milestone(contract_id, milestone_id):
    """Client approves milestone work."""
    if "user_id" not in session or session.get("role") != "client":
        flash("Only the client can approve milestone deliverables.", "warning")
        return redirect(url_for("contracts.list_contracts"))

    contracts_col = get_contracts_collection()
    milestones_col = get_milestones_collection()

    contract = _get_contract_by_id(contracts_col, contract_id)
    milestone = _get_milestone_by_id(milestones_col, milestone_id)

    if not contract or not milestone:
        flash("Record not found.", "error")
        return redirect(url_for("contracts.list_contracts"))

    if str(contract["client_id"]) != str(session["user_id"]):
        flash("Unauthorized action.", "error")
        return redirect(url_for("contracts.list_contracts"))

    now = datetime.now(timezone.utc)
    milestones_col.update_one(
        {"_id": milestone["_id"]},
        {"$set": {"status": "approved", "approved_at": now, "updated_at": now}},
    )

    _log_activity(contract["_id"], "milestone_approved", f"Client approved milestone: '{milestone.get('title')}'")
    create_notification(
        user_id=str(contract["freelancer_id"]),
        notification_type="milestone_approved",
        title="Milestone Approved",
        message=f"Milestone '{milestone.get('title')}' on '{contract.get('title')}' was approved!",
        link=url_for("contracts.view_contract", contract_id=contract_id),
        related_id=str(milestone["_id"]),
    )
    flash(f"Milestone '{milestone.get('title')}' approved!", "success")
    return redirect(url_for("contracts.view_contract", contract_id=contract_id))


@contracts_bp.route("/<contract_id>/milestones/<milestone_id>/revision", methods=["POST"])
def revision_milestone(contract_id, milestone_id):
    """Client requests revision on specific milestone."""
    if "user_id" not in session or session.get("role") != "client":
        flash("Only the client can request milestone revisions.", "warning")
        return redirect(url_for("contracts.list_contracts"))

    contracts_col = get_contracts_collection()
    milestones_col = get_milestones_collection()

    contract = _get_contract_by_id(contracts_col, contract_id)
    milestone = _get_milestone_by_id(milestones_col, milestone_id)

    if not contract or not milestone:
        flash("Record not found.", "error")
        return redirect(url_for("contracts.list_contracts"))

    if str(contract["client_id"]) != str(session["user_id"]):
        flash("Unauthorized action.", "error")
        return redirect(url_for("contracts.list_contracts"))

    feedback = request.form.get("feedback", "").strip()
    if not feedback or len(feedback) < 5:
        flash("Please provide clear written feedback explaining what revisions are required.", "error")
        return redirect(url_for("contracts.view_contract", contract_id=contract_id))

    now = datetime.now(timezone.utc)
    milestones_col.update_one(
        {"_id": milestone["_id"]},
        {"$set": {"status": "revision_requested", "revision_feedback": feedback, "feedback": feedback, "updated_at": now}},
    )

    contracts_col.update_one(
        {"_id": contract["_id"]},
        {"$set": {"status": "revision_requested", "updated_at": now}},
    )

    _log_activity(contract["_id"], "milestone_revision", f"Client requested revisions for '{milestone.get('title')}': {feedback}")
    create_notification(
        user_id=str(contract["freelancer_id"]),
        notification_type="revision_requested",
        title="Milestone Revision Requested",
        message=f"Client requested revision on milestone '{milestone.get('title')}': {feedback[:100]}",
        link=url_for("contracts.view_contract", contract_id=contract_id),
        related_id=str(milestone["_id"]),
    )
    flash(f"Revision request submitted for milestone '{milestone.get('title')}'.", "info")
    return redirect(url_for("contracts.view_contract", contract_id=contract_id))


# ---------------------------------------------------------------------------
# Secure Deliverable Download
# ---------------------------------------------------------------------------

@contracts_bp.route("/<contract_id>/deliverables/<deliverable_id>/download", methods=["GET"])
def download_deliverable(contract_id, deliverable_id):
    """Securely download deliverable file with strict participant authorization."""
    if "user_id" not in session:
        abort(401)

    contracts_col = get_contracts_collection()
    milestones_col = get_milestones_collection()

    contract = _get_contract_by_id(contracts_col, contract_id)
    if not contract:
        abort(404)

    user_id_str = str(session["user_id"])
    if not _check_participant(contract, user_id_str):
        abort(403)

    target_d = None
    # 1. Check deliverables attached directly to contract
    for d in contract.get("deliverables", []):
        if d.get("id") == deliverable_id or d.get("deliverable_id") == deliverable_id:
            target_d = d
            break

    # 2. Check deliverables attached to any milestone
    if not target_d:
        for m in milestones_col.find({"contract_id": str(contract["_id"])}):
            for d in m.get("deliverables", []):
                if d.get("id") == deliverable_id or d.get("deliverable_id") == deliverable_id:
                    target_d = d
                    break
            if target_d:
                break

    if not target_d:
        abort(404)

    storage_dir = _get_deliverables_dir()
    stored_name = target_d["stored_filename"]
    original_name = target_d.get("original_filename", "deliverable")

    if not os.path.exists(os.path.join(storage_dir, stored_name)):
        abort(404)

    return send_from_directory(
        storage_dir,
        stored_name,
        as_attachment=True,
        download_name=original_name,
    )
