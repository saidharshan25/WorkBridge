"""
services/payments.py — Simulated Escrow and Payment Service for WorkBridge.

SIMULATION-ONLY NOTICE:
All payments in this system are strictly simulated for marketplace lifecycle
demonstrations. No real money, credentials, or bank transfers are used.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Optional, Tuple, Dict, Any
from bson import ObjectId

from database.mongodb import get_payments_collection, get_milestones_collection

logger = logging.getLogger(__name__)

SIMULATED_NOTICE = "SIMULATION-ONLY: This is a demonstration transaction. No real funds were charged or transferred."


def generate_payment_reference() -> str:
    """Generate unique simulated payment reference."""
    return f"WB-SIM-{uuid.uuid4().hex[:10].upper()}"


def get_or_create_contract_payment(contract: Dict[str, Any]) -> Dict[str, Any]:
    """
    Get active payment record for contract or create initial pending record
    derived strictly from trusted contract terms.
    """
    payments_col = get_payments_collection()
    c_id_str = str(contract["_id"])

    payment = payments_col.find_one({"contract_id": c_id_str})
    if payment:
        return payment

    amount = float(contract.get("agreed_amount") or contract.get("budget") or 0.0)
    now = datetime.now(timezone.utc)

    payment_doc = {
        "contract_id": c_id_str,
        "client_id": str(contract.get("client_id")),
        "freelancer_id": str(contract.get("freelancer_id")),
        "amount": round(amount, 2),
        "currency": "USD",
        "status": "pending",
        "payment_reference": generate_payment_reference(),
        "is_simulated": True,
        "created_at": now,
        "funded_at": None,
        "released_at": None,
        "refunded_at": None,
        "updated_at": now,
        "audit_trail": [
            {
                "action": "escrow_created",
                "status": "pending",
                "actor_id": str(contract.get("client_id")),
                "actor_role": "client",
                "timestamp": now,
                "note": f"Initial simulated escrow created for ${amount:.2f} USD.",
            }
        ],
    }
    res = payments_col.insert_one(payment_doc)
    payment_doc["_id"] = res.inserted_id
    return payment_doc


def fund_simulated_escrow(contract: Dict[str, Any], user_id: str) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """
    Client simulates funding the escrow account.
    Validates contract ownership and status.
    """
    if str(contract.get("client_id")) != str(user_id):
        return False, "Only the client on this contract can fund escrow.", None

    if contract.get("status") in ("completed", "cancelled"):
        return False, "Cannot fund escrow for a completed or cancelled contract.", None

    payments_col = get_payments_collection()
    payment = get_or_create_contract_payment(contract)

    if payment.get("status") == "funded":
        return False, "Escrow is already funded for this contract.", payment

    if payment.get("status") in ("released", "refunded"):
        return False, f"Payment is already {payment.get('status')}.", payment

    now = datetime.now(timezone.utc)
    audit_entry = {
        "action": "escrow_funded",
        "status": "funded",
        "actor_id": str(user_id),
        "actor_role": "client",
        "timestamp": now,
        "note": f"Client simulated deposit of ${payment['amount']:.2f} USD into escrow.",
    }

    payments_col.update_one(
        {"_id": payment["_id"]},
        {
            "$set": {
                "status": "funded",
                "funded_at": now,
                "updated_at": now,
            },
            "$push": {"audit_trail": audit_entry},
        },
    )
    payment["status"] = "funded"
    payment["funded_at"] = now
    return True, f"Simulated escrow of ${payment['amount']:.2f} successfully funded!", payment


def release_simulated_payment(contract: Dict[str, Any], user_id: str) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """
    Client releases simulated escrow funds to freelancer upon satisfactory completion.
    Validates completion conditions.
    """
    if str(contract.get("client_id")) != str(user_id):
        return False, "Only the client on this contract can release funds from escrow.", None

    payments_col = get_payments_collection()
    payment = get_or_create_contract_payment(contract)

    if payment.get("status") != "funded":
        return False, f"Cannot release payment with status '{payment.get('status')}'. Escrow must be funded first.", payment

    # Release conditions: contract must be marked as completed before releasing funds
    if contract.get("status") != "completed":
        return False, "Contract must be marked as completed before releasing funds.", payment

    now = datetime.now(timezone.utc)
    audit_entry = {
        "action": "payment_released",
        "status": "released",
        "actor_id": str(user_id),
        "actor_role": "client",
        "timestamp": now,
        "note": f"Client released ${payment['amount']:.2f} USD from escrow to freelancer.",
    }

    payments_col.update_one(
        {"_id": payment["_id"]},
        {
            "$set": {
                "status": "released",
                "released_at": now,
                "updated_at": now,
            },
            "$push": {"audit_trail": audit_entry},
        },
    )
    payment["status"] = "released"
    payment["released_at"] = now
    return True, f"Payment of ${payment['amount']:.2f} USD successfully released to freelancer!", payment


def refund_simulated_payment(contract: Dict[str, Any], user_id: str, reason: str = "") -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """
    Simulated refund back to client when contract is cancelled.
    """
    if str(contract.get("client_id")) != str(user_id) and str(contract.get("freelancer_id")) != str(user_id):
        return False, "Unauthorized payment action.", None

    payments_col = get_payments_collection()
    payment = get_or_create_contract_payment(contract)

    if payment.get("status") != "funded":
        return False, f"Cannot refund payment with status '{payment.get('status')}'. Only funded payments can be refunded.", payment

    if contract.get("status") != "cancelled":
        return False, "Payment refunds are only available for cancelled contracts.", payment

    now = datetime.now(timezone.utc)
    audit_entry = {
        "action": "payment_refunded",
        "status": "refunded",
        "actor_id": str(user_id),
        "actor_role": "system",
        "timestamp": now,
        "note": f"Simulated refund of ${payment['amount']:.2f} USD issued. Reason: {reason or 'Contract cancelled'}",
    }

    payments_col.update_one(
        {"_id": payment["_id"]},
        {
            "$set": {
                "status": "refunded",
                "refunded_at": now,
                "updated_at": now,
            },
            "$push": {"audit_trail": audit_entry},
        },
    )
    payment["status"] = "refunded"
    payment["refunded_at"] = now
    return True, f"Simulated refund of ${payment['amount']:.2f} USD processed.", payment
