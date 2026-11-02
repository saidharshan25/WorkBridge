"""
routes/messages.py — Client-Freelancer Messaging System for WorkBridge.

Handles:
    GET  /messages              — User inbox / conversations list
    GET  /messages/<partner_id> — Active conversation between current user and partner
    POST /messages/<partner_id> — Send a message to partner
"""

import re
import logging
from datetime import datetime, timezone
from bson import ObjectId
from flask import (
    Blueprint,
    render_template,
    redirect,
    url_for,
    request,
    session,
    flash,
    abort,
    jsonify,
)

from database.mongodb import get_users_collection, get_messages_collection, get_freelancer_profiles_collection
from services.notifications import create_notification

logger = logging.getLogger(__name__)

messages_bp = Blueprint("messages", __name__, url_prefix="/messages")


def login_required(f):
    """Decorator to enforce login."""
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to access messages.", "warning")
            return redirect(url_for("auth.login"))
        return f(*args, **kwargs)
    return decorated


def _get_user_by_any_id(users_col, user_id_str):
    """Find user by ObjectId or numeric userId string."""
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


@messages_bp.route("/")
@login_required
def inbox():
    """Display list of all conversations for the authenticated user."""
    current_user_id_str = session["user_id"]
    users_col = get_users_collection()
    messages_col = get_messages_collection()
    
    current_user = _get_user_by_any_id(users_col, current_user_id_str)
    if not current_user:
        session.clear()
        return redirect(url_for("auth.login"))
        
    current_oid = str(current_user["_id"])
    current_uid_int = current_user.get("userId")

    # Find all messages where current user is sender OR receiver
    user_identifiers = [current_oid]
    if current_uid_int is not None:
        user_identifiers.append(current_uid_int)
        user_identifiers.append(str(current_uid_int))

    query = {
        "$or": [
            {"sender_id": {"$in": user_identifiers}},
            {"receiver_id": {"$in": user_identifiers}},
        ]
    }

    all_msgs = list(messages_col.find(query).sort("created_at", -1))
    
    # Group messages by conversation partner
    conversations = {}
    for m in all_msgs:
        s_id = str(m.get("sender_id"))
        r_id = str(m.get("receiver_id"))
        
        partner_id = r_id if s_id in user_identifiers or s_id == current_oid else s_id
        if partner_id not in conversations:
            conversations[partner_id] = {
                "partner_id": partner_id,
                "last_message": m.get("message", ""),
                "created_at": m.get("created_at"),
                "unread": not m.get("read", False) and str(m.get("receiver_id")) in user_identifiers,
            }

    # Fetch partner user details
    convo_list = []
    for pid, cdata in conversations.items():
        partner_user = _get_user_by_any_id(users_col, pid)
        if partner_user:
            # Check profile for title
            profiles_col = get_freelancer_profiles_collection()
            p_profile = profiles_col.find_one({"$or": [{"user_id": str(partner_user["_id"])}, {"userId": partner_user.get("userId")}]}) if profiles_col is not None else None
            
            p_title = p_profile.get("professionalTitle") if p_profile else ("Freelancer" if partner_user.get("role") == "freelancer" else "Client")
            
            convo_list.append({
                "partner_id": str(partner_user["_id"]),
                "partner_name": partner_user.get("full_name") or partner_user.get("fullName") or partner_user.get("username"),
                "partner_username": partner_user.get("username"),
                "partner_role": partner_user.get("role", "user"),
                "partner_title": p_title,
                "last_message": cdata["last_message"],
                "created_at": cdata["created_at"],
                "unread": cdata["unread"],
            })

    return render_template("messages/inbox.html", conversations=convo_list)


@messages_bp.route("/<partner_id>", methods=["GET", "POST"])
@login_required
def chat(partner_id):
    """View and send messages in a specific conversation."""
    current_user_id_str = session["user_id"]
    users_col = get_users_collection()
    messages_col = get_messages_collection()

    current_user = _get_user_by_any_id(users_col, current_user_id_str)
    partner_user = _get_user_by_any_id(users_col, partner_id)

    if not partner_user:
        flash("User not found.", "error")
        return redirect(url_for("messages.inbox"))

    if str(current_user["_id"]) == str(partner_user["_id"]):
        flash("You cannot start a conversation with yourself.", "warning")
        return redirect(url_for("messages.inbox"))

    current_oid = str(current_user["_id"])
    partner_oid = str(partner_user["_id"])

    current_identifiers = [current_oid]
    if current_user.get("userId") is not None:
        current_identifiers.append(current_user.get("userId"))
        current_identifiers.append(str(current_user.get("userId")))

    partner_identifiers = [partner_oid]
    if partner_user.get("userId") is not None:
        partner_identifiers.append(partner_user.get("userId"))
        partner_identifiers.append(str(partner_user.get("userId")))

    # Handle POST (send new message)
    if request.method == "POST":
        message_text = ""
        if request.is_json:
            message_text = (request.json.get("message") or "").strip()
        else:
            message_text = (request.form.get("message") or "").strip()

        if not message_text:
            if request.is_json or request.headers.get("X-Requested-With") == "XMLHttpRequest":
                return jsonify({"error": "Message cannot be empty."}), 400
            flash("Message cannot be empty.", "warning")
            return redirect(url_for("messages.chat", partner_id=partner_oid))

        msg_doc = {
            "sender_id": current_oid,
            "receiver_id": partner_oid,
            "message": message_text,
            "created_at": datetime.now(timezone.utc),
            "read": False,
        }

        m_res = messages_col.insert_one(msg_doc)
        logger.info("Message sent from %s to %s", current_oid, partner_oid)

        # In-app notification to receiver
        sender_display_name = current_user.get("full_name") or current_user.get("username", "Someone")
        create_notification(
            user_id=partner_oid,
            notification_type="message",
            title=f"New message from {sender_display_name}",
            message=message_text[:120],
            link=url_for("messages.chat", partner_id=current_oid),
            related_id=str(m_res.inserted_id),
        )

        if request.is_json or request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({
                "success": True,
                "message": {
                    "id": str(m_res.inserted_id),
                    "text": message_text,
                    "created_at": msg_doc["created_at"].strftime("%b %d, %H:%M"),
                    "is_mine": True,
                    "sender_name": sender_display_name,
                }
            })

        return redirect(url_for("messages.chat", partner_id=partner_oid))

    # Fetch conversation messages between these two specific users only
    convo_query = {
        "$or": [
            {"sender_id": {"$in": current_identifiers}, "receiver_id": {"$in": partner_identifiers}},
            {"sender_id": {"$in": partner_identifiers}, "receiver_id": {"$in": current_identifiers}},
        ]
    }

    raw_messages = list(messages_col.find(convo_query).sort("created_at", 1))

    # Mark incoming messages from partner as read
    messages_col.update_many(
        {"sender_id": {"$in": partner_identifiers}, "receiver_id": {"$in": current_identifiers}, "read": False},
        {"$set": {"read": True}}
    )

    # Format message history
    chat_messages = []
    for m in raw_messages:
        s_id = str(m.get("sender_id"))
        is_mine = s_id in current_identifiers or s_id == current_oid
        chat_messages.append({
            "id": str(m["_id"]),
            "text": m.get("message", ""),
            "created_at": m.get("created_at"),
            "is_mine": is_mine,
            "sender_name": current_user.get("full_name") if is_mine else partner_user.get("full_name"),
        })

    # Partner profile title/bio
    profiles_col = get_freelancer_profiles_collection()
    partner_profile = profiles_col.find_one({"$or": [{"user_id": partner_oid}, {"userId": partner_user.get("userId")}]}) if profiles_col is not None else None
    
    partner_info = {
        "id": partner_oid,
        "name": partner_user.get("full_name") or partner_user.get("fullName") or partner_user.get("username"),
        "username": partner_user.get("username"),
        "role": partner_user.get("role"),
        "title": (partner_profile.get("professionalTitle") if partner_profile else None) or ("Freelancer" if partner_user.get("role") == "freelancer" else "Client"),
        "location": (partner_profile.get("location") if partner_profile else None) or "Remote",
    }

    return render_template(
        "messages/chat.html",
        partner=partner_info,
        messages=chat_messages,
    )


@messages_bp.route("/<partner_id>/updates", methods=["GET"])
@login_required
def get_updates(partner_id):
    """Retrieve new messages in conversation since a given message ID for real-time polling."""
    current_user_id_str = session["user_id"]
    users_col = get_users_collection()
    messages_col = get_messages_collection()

    current_user = _get_user_by_any_id(users_col, current_user_id_str)
    partner_user = _get_user_by_any_id(users_col, partner_id)

    if not partner_user or not current_user:
        return jsonify({"error": "User not found"}), 404

    current_oid = str(current_user["_id"])
    partner_oid = str(partner_user["_id"])

    current_identifiers = [current_oid]
    if current_user.get("userId") is not None:
        current_identifiers.append(current_user.get("userId"))
        current_identifiers.append(str(current_user.get("userId")))

    partner_identifiers = [partner_oid]
    if partner_user.get("userId") is not None:
        partner_identifiers.append(partner_user.get("userId"))
        partner_identifiers.append(str(partner_user.get("userId")))

    after_id = request.args.get("after", "").strip()

    convo_query = {
        "$or": [
            {"sender_id": {"$in": current_identifiers}, "receiver_id": {"$in": partner_identifiers}},
            {"sender_id": {"$in": partner_identifiers}, "receiver_id": {"$in": current_identifiers}},
        ]
    }

    if after_id:
        try:
            convo_query["_id"] = {"$gt": ObjectId(after_id)}
        except Exception:
            convo_query["_id"] = {"$gt": after_id}

    raw_messages = list(messages_col.find(convo_query).sort("created_at", 1))

    # Mark incoming partner messages as read
    if raw_messages:
        messages_col.update_many(
            {"sender_id": {"$in": partner_identifiers}, "receiver_id": {"$in": current_identifiers}, "read": False},
            {"$set": {"read": True}}
        )

    updates = []
    for m in raw_messages:
        s_id = str(m.get("sender_id"))
        is_mine = s_id in current_identifiers or s_id == current_oid
        c_at = m.get("created_at")
        formatted_date = c_at.strftime("%b %d, %H:%M") if hasattr(c_at, "strftime") else str(c_at or "")
        updates.append({
            "id": str(m["_id"]),
            "text": m.get("message", ""),
            "created_at": formatted_date,
            "is_mine": is_mine,
            "sender_name": (current_user.get("full_name") or current_user.get("username")) if is_mine else (partner_user.get("full_name") or partner_user.get("username")),
        })

    return jsonify({"messages": updates})
