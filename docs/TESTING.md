# WorkBridge — Automated Testing Documentation

This document describes the automated test suites, execution procedures, test fixtures, database isolation strategy, and coverage for the WorkBridge platform.

---

## 1. Test Suite Summary

The WorkBridge test suite is implemented using **Pytest** and contains **95 automated tests** across 7 test modules.

| Test Module | Tests | Scope |
|---|---|---|
| `test_auth.py` | 28 | Registration, login, logout, password hashing, session guards, role redirection |
| `test_jobs_and_proposals.py` | 18 | Job creation, editing, closing, proposal submissions, rate validation, applicant review |
| `test_contracts_and_milestones.py` | 13 | Hiring, contract creation, milestone submissions, deliverable uploads, approvals |
| `test_phase5_reviews_notifications_payments.py` | 17 | Reviews (1-5★), rating aggregates, in-app notification center, simulated escrow |
| `test_phase6_security_e2e_readiness.py` | 10 | Security audit, health checks, security headers, E2E Workflows A–E, IDOR protection |
| `test_profile_and_skills.py` | 6 | Freelancer profile editing, skills normalization, avatar upload validation |
| `test_search_and_messages.py` | 3 | Talent search filtering, 1-on-1 messaging history, unread counters |
| **Total** | **95** | **100% Passing Rate (0 failures, 0 skipped)** |

---

## 2. Test Database Isolation

All integration and end-to-end tests use dedicated, temporary MongoDB databases:
- `workbridge_test_contracts_phase4`
- `workbridge_test_phase5`
- `workbridge_test_phase6`

Before test execution, test fixtures clear any leftover test records. After test execution, the database is dropped cleanly to prevent state pollution.

Production data or production credentials are **never** targeted during test runs.

---

## 3. End-to-End Workflows Verified

### Workflow A: Client Hires a Freelancer
1. Client registers and creates a fixed-price job posting.
2. Freelancer discovers the job and submits a bid proposal.
3. Client reviews applicant proposals and executes the hiring flow.
4. System establishes a contract with agreed pricing terms and closes conflicting proposals.

### Workflow B: Milestone Deliverables & Completion
1. Contract starts in active status with defined deliverables.
2. Freelancer starts milestone and submits deliverable notes.
3. Client reviews and requests a revision with specific feedback.
4. Freelancer re-submits updated deliverables.
5. Client approves milestone deliverables.
6. Client completes the contract.

### Workflow C: Marketplace Trust & Reviews
1. Upon contract completion, client and freelancer submit reciprocal reviews.
2. Duplicate reviews on the same contract are rejected.
3. Aggregated freelancer star ratings and review counts update immediately.
4. Public profile reflects dynamic verified reviews.

### Workflow D: Simulated Payment & Invoicing
1. Client views simulated escrow workspace.
2. Client simulates depositing contract funds into escrow.
3. Premature release attempts prior to contract completion are blocked.
4. Upon contract completion, client releases funds to freelancer.
5. System generates printable invoice and payment receipt with simulation disclaimers.

### Workflow E: Authorization & IDOR Protection
1. Unauthorized client cannot view or modify another client's job postings.
2. Unauthorized user cannot access other participants' contract payments.
3. Non-participants cannot view private invoices or download private deliverables.

---

## 4. Running the Tests

### Run All Tests
```powershell
.\venv\Scripts\pytest -v
```

### Run Specific Test Module
```powershell
.\venv\Scripts\pytest tests/test_phase6_security_e2e_readiness.py -v
```

### Run With Short Summary
```powershell
.\venv\Scripts\pytest -q
```
