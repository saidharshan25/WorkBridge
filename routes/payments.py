"""
routes/payments.py — Simulated Escrow, Payments & Invoicing for WorkBridge.

SIMULATION-ONLY NOTICE:
All payment operations, escrow balances, and receipts in WorkBridge are strictly
simulated for marketplace workflow demonstrations. No real financial credentials,
bank transfers, or currency exchanges are processed.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from bson import ObjectId
from flask import (
    Blueprint,
    render_template,
    request,
    session,
    redirect,
    url_for,
    flash,
    abort,
)

from database.mongodb import (
    get_contracts_collection,
    get_payments_collection,
    get_users_collection,
    get_milestones_collection,
    get_contract_activities_collection,
)
from services.payments import (
    get_or_create_contract_payment,
    fund_simulated_escrow,
    release_simulated_payment,
    refund_simulated_payment,
    SIMULATED_NOTICE,
)
from services.notifications import create_notification

logger = logging.getLogger(__name__)

payments_bp = Blueprint("payments", __name__)


def login_required(f):
    """Decorator to enforce login."""
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to manage payments.", "warning")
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


def _get_payment_by_id(payments_col, payment_id_str):
    """Fetch payment by ObjectId or string ID."""
    try:
        oid = ObjectId(str(payment_id_str))
        p = payments_col.find_one({"_id": oid})
        if p:
            return p
    except Exception:
        pass
    return payments_col.find_one({"_id": str(payment_id_str)})


@payments_bp.route("/contracts/<contract_id>/payments", methods=["GET"])
@login_required
def contract_payments(contract_id):
    """View simulated escrow workspace, audit history, and actions for a contract."""
    contracts_col = get_contracts_collection()
    contract = _get_contract_by_id(contracts_col, contract_id)
    if not contract:
        flash("Contract not found.", "error")
        return redirect(url_for("contracts.list_contracts"))

    user_id_str = str(session["user_id"])
    if user_id_str not in (str(contract.get("client_id")), str(contract.get("freelancer_id"))):
        flash("Unauthorized payment access.", "error")
        return redirect(url_for("contracts.list_contracts"))

    payment = get_or_create_contract_payment(contract)
    users_col = get_users_collection()
    client_user = users_col.find_one({"$or": [{"_id": ObjectId(contract["client_id"]) if ObjectId.is_valid(contract["client_id"]) else None}, {"_id": contract["client_id"]}]})
    freelancer_user = users_col.find_one({"$or": [{"_id": ObjectId(contract["freelancer_id"]) if ObjectId.is_valid(contract["freelancer_id"]) else None}, {"_id": contract["freelancer_id"]}]})

    is_client = (user_id_str == str(contract.get("client_id")))

    return render_template(
        "payments.html",
        contract=contract,
        payment=payment,
        client_user=client_user,
        freelancer_user=freelancer_user,
        is_client=is_client,
        simulated_notice=SIMULATED_NOTICE,
    )


@payments_bp.route("/contracts/<contract_id>/payments/fund", methods=["POST"])
@login_required
def fund_escrow(contract_id):
    """Client funds simulated escrow for contract."""
    contracts_col = get_contracts_collection()
    contract = _get_contract_by_id(contracts_col, contract_id)
    if not contract:
        flash("Contract not found.", "error")
        return redirect(url_for("contracts.list_contracts"))

    user_id_str = str(session["user_id"])
    if user_id_str != str(contract.get("client_id")):
        flash("Only the client on this contract can fund escrow.", "error")
        return redirect(url_for("contracts.list_contracts"))

    success, message, payment = fund_simulated_escrow(contract, user_id_str)
    if success:
        flash(message, "success")
        # Log activity
        activities_col = get_contract_activities_collection()
        activities_col.insert_one({
            "contract_id": str(contract["_id"]),
            "actor_id": user_id_str,
            "actor_name": session.get("full_name", "Client"),
            "actor_role": "client",
            "action": "escrow_funded",
            "message": f"Client funded simulated escrow with ${payment['amount']:.2f} USD.",
            "created_at": datetime.now(timezone.utc),
        })
        # Notify freelancer
        create_notification(
            user_id=str(contract["freelancer_id"]),
            notification_type="payment_funded",
            title="Simulated Escrow Funded",
            message=f"Client deposited ${payment['amount']:.2f} USD into simulated escrow for '{contract.get('title')}'.",
            link=url_for("payments.contract_payments", contract_id=contract_id),
            related_id=str(contract["_id"]),
        )
    else:
        flash(message, "error")

    return redirect(url_for("payments.contract_payments", contract_id=contract_id))


@payments_bp.route("/contracts/<contract_id>/payments/release", methods=["POST"])
@login_required
def release_payment(contract_id):
    """Client releases simulated escrow funds to freelancer."""
    contracts_col = get_contracts_collection()
    contract = _get_contract_by_id(contracts_col, contract_id)
    if not contract:
        flash("Contract not found.", "error")
        return redirect(url_for("contracts.list_contracts"))

    user_id_str = str(session["user_id"])
    if user_id_str != str(contract.get("client_id")):
        flash("Only the client on this contract can release funds from escrow.", "error")
        return redirect(url_for("contracts.list_contracts"))

    success, message, payment = release_simulated_payment(contract, user_id_str)
    if success:
        flash(message, "success")
        # Log activity
        activities_col = get_contract_activities_collection()
        activities_col.insert_one({
            "contract_id": str(contract["_id"]),
            "actor_id": user_id_str,
            "actor_name": session.get("full_name", "Client"),
            "actor_role": "client",
            "action": "payment_released",
            "message": f"Client released ${payment['amount']:.2f} USD from escrow to freelancer.",
            "created_at": datetime.now(timezone.utc),
        })
        # Notify freelancer
        create_notification(
            user_id=str(contract["freelancer_id"]),
            notification_type="payment_released",
            title="Simulated Payment Released",
            message=f"Client released ${payment['amount']:.2f} USD from escrow for '{contract.get('title')}'.",
            link=url_for("payments.contract_payments", contract_id=contract_id),
            related_id=str(contract["_id"]),
        )
    else:
        flash(message, "error")

    return redirect(url_for("payments.contract_payments", contract_id=contract_id))


@payments_bp.route("/contracts/<contract_id>/payments/refund", methods=["POST"])
@login_required
def refund_payment(contract_id):
    """Simulated refund back to client when contract is cancelled."""
    contracts_col = get_contracts_collection()
    contract = _get_contract_by_id(contracts_col, contract_id)
    if not contract:
        flash("Contract not found.", "error")
        return redirect(url_for("contracts.list_contracts"))

    user_id_str = str(session["user_id"])
    reason = request.form.get("reason", "Contract cancellation refund").strip()
    success, message, payment = refund_simulated_payment(contract, user_id_str, reason)
    if success:
        flash(message, "info")
        # Notify client
        create_notification(
            user_id=str(contract["client_id"]),
            notification_type="payment_refunded",
            title="Simulated Refund Issued",
            message=f"A simulated refund of ${payment['amount']:.2f} USD was returned to your client account.",
            link=url_for("payments.contract_payments", contract_id=contract_id),
            related_id=str(contract["_id"]),
        )
    else:
        flash(message, "error")

    return redirect(url_for("payments.contract_payments", contract_id=contract_id))


@payments_bp.route("/contracts/<contract_id>/invoice", methods=["GET"])
@login_required
def contract_invoice(contract_id):
    """Download or print simulated project invoice."""
    contracts_col = get_contracts_collection()
    contract = _get_contract_by_id(contracts_col, contract_id)
    if not contract:
        flash("Contract not found.", "error")
        return redirect(url_for("contracts.list_contracts"))

    user_id_str = str(session["user_id"])
    if user_id_str not in (str(contract.get("client_id")), str(contract.get("freelancer_id"))):
        abort(403)

    payment = get_or_create_contract_payment(contract)
    users_col = get_users_collection()
    milestones_col = get_milestones_collection()

    client_user = users_col.find_one({"$or": [{"_id": ObjectId(contract["client_id"]) if ObjectId.is_valid(contract["client_id"]) else None}, {"_id": contract["client_id"]}]})
    freelancer_user = users_col.find_one({"$or": [{"_id": ObjectId(contract["freelancer_id"]) if ObjectId.is_valid(contract["freelancer_id"]) else None}, {"_id": contract["freelancer_id"]}]})
    milestones = list(milestones_col.find({"contract_id": str(contract["_id"])}).sort("created_at", 1))

    invoice_number = f"INV-WB-{str(contract['_id'])[:8].upper()}-{str(payment.get('payment_reference', 'SIM'))[-6:]}"

    return render_template(
        "invoice.html",
        contract=contract,
        payment=payment,
        client_user=client_user,
        freelancer_user=freelancer_user,
        milestones=milestones,
        invoice_number=invoice_number,
        is_receipt=False,
        simulated_notice=SIMULATED_NOTICE,
    )


@payments_bp.route("/payments/<payment_id>/receipt", methods=["GET"])
@login_required
def payment_receipt(payment_id):
    """Download or print simulated transaction receipt."""
    payments_col = get_payments_collection()
    payment = _get_payment_by_id(payments_col, payment_id)
    if not payment:
        flash("Payment record not found.", "error")
        return redirect(url_for("contracts.list_contracts"))

    contracts_col = get_contracts_collection()
    contract = _get_contract_by_id(contracts_col, payment.get("contract_id"))
    if not contract:
        flash("Associated contract not found.", "error")
        return redirect(url_for("contracts.list_contracts"))

    user_id_str = str(session["user_id"])
    if user_id_str not in (str(contract.get("client_id")), str(contract.get("freelancer_id"))):
        abort(403)

    users_col = get_users_collection()
    client_user = users_col.find_one({"$or": [{"_id": ObjectId(contract["client_id"]) if ObjectId.is_valid(contract["client_id"]) else None}, {"_id": contract["client_id"]}]})
    freelancer_user = users_col.find_one({"$or": [{"_id": ObjectId(contract["freelancer_id"]) if ObjectId.is_valid(contract["freelancer_id"]) else None}, {"_id": contract["freelancer_id"]}]})

    receipt_number = f"REC-WB-{str(payment['_id'])[:8].upper()}"

    return render_template(
        "invoice.html",
        contract=contract,
        payment=payment,
        client_user=client_user,
        freelancer_user=freelancer_user,
        milestones=[],
        invoice_number=receipt_number,
        is_receipt=True,
        simulated_notice=SIMULATED_NOTICE,
    )
