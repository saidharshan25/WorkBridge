# WorkBridge — Database Documentation

This document describes the MongoDB database architecture, schemas, collections, indexes, and backup/restore procedures for the WorkBridge freelance platform.

---

## 1. Database Collections Overview

WorkBridge organizes marketplace data into 11 distinct MongoDB collections:

| Collection | Description | Primary Key |
|---|---|---|
| `users` | User credentials, roles (`client`, `freelancer`), emails, and display names | `_id` (ObjectId) |
| `freelancer_profiles` | Professional titles, bios, skills list, hourly rates, location, avatar filenames | `_id` (ObjectId) |
| `jobs` | Job postings, categories, budgets, skill requirements, deadlines, statuses | `_id` (ObjectId) |
| `proposals` | Freelancer job bids, proposed rates, cover letters, delivery timelines, statuses | `_id` (ObjectId) |
| `contracts` | Binding client-freelancer agreements, agreed amounts, milestones, statuses | `_id` (ObjectId) |
| `milestones` | Project deliverables, descriptions, amounts, statuses, submission records | `_id` (ObjectId) |
| `contract_activities`| Audit trail of contract lifecycle events (hiring, submissions, approvals) | `_id` (ObjectId) |
| `reviews` | Client and freelancer star ratings (1–5) and written feedback | `_id` (ObjectId) |
| `notifications` | In-app notification center alerts with read/unread statuses and links | `_id` (ObjectId) |
| `payments` | Simulated escrow records, status tracking, unique simulation references, audit history | `_id` (ObjectId) |
| `messages` | 1-to-1 conversation history, sender/receiver IDs, message text, timestamps | `_id` (ObjectId) |

---

## 2. Idempotent Index Definitions

All indexes are created automatically and idempotently during application startup via `database.mongodb.ensure_indexes()`:

```python
# Jobs
jobs.create_index("client_id")
jobs.create_index([("status", 1), ("created_at", -1)])
jobs.create_index("category")

# Proposals
proposals.create_index([("job_id", 1), ("freelancer_id", 1)], unique=True)
proposals.create_index([("client_id", 1), ("status", 1)])
proposals.create_index([("freelancer_id", 1), ("created_at", -1)])

# Contracts
contracts.create_index([("client_id", 1), ("status", 1)])
contracts.create_index([("freelancer_id", 1), ("status", 1)])
contracts.create_index("job_id")

# Milestones
milestones.create_index([("contract_id", 1), ("status", 1)])

# Reviews
reviews.create_index([("contract_id", 1), ("reviewer_id", 1)], unique=True)
reviews.create_index("reviewee_id")

# Notifications
notifications.create_index([("user_id", 1), ("is_read", 1), ("created_at", -1)])

# Payments
payments.create_index([("contract_id", 1), ("status", 1)])
payments.create_index("payment_reference", unique=True)
```

---

## 3. Database Backup & Restore Procedures

### 3.1 Backup with `mongodump`
```bash
# Local backup
mongodump --uri="mongodb://127.0.0.1:27017/workbridge" --out="./backups/$(date +%Y%m%d_%H%M%S)"

# MongoDB Atlas production backup
mongodump --uri="mongodb+srv://<user>:<password>@cluster.mongodb.net/workbridge" --gzip --archive="./backups/workbridge_backup.gz"
```

### 3.2 Restore with `mongorestore`
```bash
# Restore local backup
mongorestore --uri="mongodb://127.0.0.1:27017/workbridge" --drop "./backups/20261027_120000/workbridge"

# Restore from compressed archive
mongorestore --uri="mongodb://127.0.0.1:27017/workbridge" --gzip --archive="./backups/workbridge_backup.gz"
```

> **WARNING:** Always verify backup archives on an isolated testing instance. Never execute `--drop` against a live production database without a confirmed snapshot.
