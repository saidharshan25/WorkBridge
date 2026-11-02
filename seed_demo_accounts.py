"""
seed_demo_accounts.py — WorkBridge Demonstration Seed Script.

Idempotently creates sample demo accounts and seed records for live demonstrations:
- Client: demo.client@workbridge.local / DemoClient2026!
- Freelancer: demo.freelancer@workbridge.local / DemoFreelancer2026!
- Active sample job and proposal

Does NOT overwrite or delete existing user data or production records.
"""

from datetime import datetime, timezone
from bson import ObjectId
from werkzeug.security import generate_password_hash

from database.mongodb import (
    init_db,
    close_db,
    get_users_collection,
    get_freelancer_profiles_collection,
    get_jobs_collection,
    get_proposals_collection,
    get_notifications_collection,
)
from app import create_app


def seed_demo():
    print("=" * 70)
    print("WorkBridge — Seeding Demonstration Accounts & Marketplace Records")
    print("=" * 70)

    app = create_app()
    with app.app_context():
        users = get_users_collection()
        profiles = get_freelancer_profiles_collection()
        jobs = get_jobs_collection()
        proposals = get_proposals_collection()
        notifications = get_notifications_collection()

        # 1. Seed Demo Client
        client_email = "demo.client@workbridge.local"
        client = users.find_one({"email": client_email})
        if not client:
            client_id = users.insert_one({
                "full_name": "Sarah Connor",
                "username": "sarah_client_demo",
                "email": client_email,
                "role": "client",
                "password_hash": generate_password_hash("DemoClient2026!"),
                "created_at": datetime.now(timezone.utc),
            }).inserted_id
            client = users.find_one({"_id": client_id})
            print(f"[OK] Created Demo Client: {client_email} (username: sarah_client_demo)")
        else:
            print(f"[EXISTS] Demo Client already present: {client_email}")

        # 2. Seed Demo Freelancer
        freelancer_email = "demo.freelancer@workbridge.local"
        freelancer = users.find_one({"email": freelancer_email})
        if not freelancer:
            freelancer_id = users.insert_one({
                "full_name": "Marcus Vance",
                "username": "marcus_freelancer_demo",
                "email": freelancer_email,
                "role": "freelancer",
                "password_hash": generate_password_hash("DemoFreelancer2026!"),
                "created_at": datetime.now(timezone.utc),
            }).inserted_id
            freelancer = users.find_one({"_id": freelancer_id})
            print(f"[OK] Created Demo Freelancer: {freelancer_email} (username: marcus_freelancer_demo)")
        else:
            print(f"[EXISTS] Demo Freelancer already present: {freelancer_email}")

        # 3. Seed Freelancer Profile
        profile = profiles.find_one({"user_id": str(freelancer["_id"])})
        if not profile:
            profiles.insert_one({
                "user_id": str(freelancer["_id"]),
                "fullName": freelancer["full_name"],
                "username": freelancer["username"],
                "professionalTitle": "Senior Full-Stack Python & Cloud Architect",
                "bio": (
                    "Specialist in Python Flask, distributed microservices, MongoDB schema optimization, "
                    "and clean frontend architectures. 8+ years building enterprise SaaS applications."
                ),
                "skills": ["Python", "Flask", "MongoDB", "Docker", "REST API", "TailwindCSS", "Pytest"],
                "location": "San Francisco, CA / Remote",
                "hourlyRate": 95.0,
                "createdAt": datetime.now(timezone.utc),
                "updatedAt": datetime.now(timezone.utc),
            })
            print(f"[OK] Created complete profile for Marcus Vance (7 verified skills)")
        else:
            print(f"[EXISTS] Freelancer profile already present for {freelancer['username']}")

        # 4. Seed Active Sample Job
        job_title = "Enterprise SaaS API & Integration Platform"
        job = jobs.find_one({"title": job_title, "client_id": str(client["_id"])})
        if not job:
            job_id = jobs.insert_one({
                "client_id": str(client["_id"]),
                "client_name": client["full_name"],
                "title": job_title,
                "description": (
                    "We need a seasoned Python & Flask backend specialist to design a robust REST API layer, "
                    "integrate MongoDB data indexing, configure automated test suites, and deploy to Docker."
                ),
                "category": "Backend Development",
                "budget_type": "fixed",
                "budget": 2400.0,
                "skills_required": ["Python", "Flask", "MongoDB", "Docker"],
                "status": "open",
                "proposals_count": 0,
                "created_at": datetime.now(timezone.utc),
            }).inserted_id
            job = jobs.find_one({"_id": job_id})
            print(f"[OK] Created Open Demo Job: '{job_title}' ($2,400 Fixed Budget)")
        else:
            print(f"[EXISTS] Demo job already present: '{job_title}'")

        # 5. Seed Proposal for the Job
        existing_proposal = proposals.find_one({
            "job_id": str(job["_id"]),
            "freelancer_id": str(freelancer["_id"]),
        })
        if not existing_proposal:
            proposals.insert_one({
                "job_id": str(job["_id"]),
                "job_title": job["title"],
                "client_id": str(client["_id"]),
                "freelancer_id": str(freelancer["_id"]),
                "freelancer_name": freelancer["full_name"],
                "freelancer_username": freelancer["username"],
                "bid_amount": 2400.0,
                "cover_letter": (
                    "Hello Sarah, I reviewed your project scope for the Enterprise SaaS API. "
                    "I have extensive experience building scalable Flask/MongoDB services with 100% test coverage "
                    "and clean Docker deployments. I can deliver this with clear milestone checkpoints."
                ),
                "estimated_days": 14,
                "status": "submitted",
                "created_at": datetime.now(timezone.utc),
            })
            jobs.update_one({"_id": job["_id"]}, {"$inc": {"proposals_count": 1}})
            print(f"[OK] Submitted sample proposal from Marcus Vance for '{job_title}'")
        else:
            print(f"[EXISTS] Proposal already present for this job")

        # 6. Sample Welcome Notifications
        for user_record in [client, freelancer]:
            has_notif = notifications.find_one({"user_id": str(user_record["_id"])})
            if not has_notif:
                notifications.insert_one({
                    "user_id": str(user_record["_id"]),
                    "title": "Welcome to WorkBridge!",
                    "message": f"Welcome aboard, {user_record['full_name']}. Your demo workspace is fully initialized.",
                    "type": "system",
                    "is_read": False,
                    "created_at": datetime.now(timezone.utc),
                })
                print(f"[OK] Created welcome notification for {user_record['username']}")

    close_db()
    print("=" * 70)
    print("DEMO CREDENTIALS READY FOR LIVE PRESENTATION:")
    print("  Client Account:")
    print("    Email:    demo.client@workbridge.local")
    print("    Password: DemoClient2026!")
    print("  Freelancer Account:")
    print("    Email:    demo.freelancer@workbridge.local")
    print("    Password: DemoFreelancer2026!")
    print("=" * 70)


if __name__ == "__main__":
    seed_demo()
