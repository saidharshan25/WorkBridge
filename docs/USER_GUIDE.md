# WorkBridge — User Guide

Welcome to WorkBridge! This guide provides step-by-step instructions for both **Clients** and **Freelancers** using the platform.

---

## 1. Getting Started & Account Roles

WorkBridge supports two dedicated user roles:
- **Client:** Posts jobs, reviews candidate proposals, funds simulated escrow, reviews submitted deliverables, approves milestones, and rates freelancers.
- **Freelancer:** Creates a professional profile, lists specialized skills, discovers opportunities, submits proposals, completes contract milestones, uploads deliverables, and earns verified ratings.

Registration is available at `/register` with role selection.

---

## 2. Client User Guide

### 2.1 Posting a Job
1. Log in as a Client and navigate to your **Client Dashboard**.
2. Click **Post a New Job** (`/client/jobs/new`).
3. Fill in the job title, category, description, required skills (comma-separated), budget type (fixed or hourly), budget amount, and deadline.
4. Click **Publish Job**. Your job is now live on the public job board (`/jobs`).

### 2.2 Reviewing Applicants & Hiring
1. From your dashboard, open the job under **Active Job Postings**.
2. Review applicant cover letters, proposed rates, delivery timelines, and freelancer profiles.
3. Click **Hire Freelancer** on the chosen proposal.
4. An official Contract is created in `pending_acceptance` or `active` status.

### 2.3 Managing Milestones & Reviewing Deliverables
1. Open the contract view (`/contracts/<contract_id>`).
2. Add milestones if project terms call for phased delivery.
3. When the freelancer submits work, examine the submission notes and download deliverable files.
4. Choose either:
   - **Request Revision:** Provide clear feedback on what needs refinement.
   - **Approve Deliverable:** Approve satisfactory deliverables.

### 2.4 Simulated Escrow & Payments
1. In the contract view, click **Manage Escrow & Payments**.
2. Under **Funding**, click **Deposit to Escrow (Simulated)**. The agreed contract amount is funded.
3. Once all deliverables are approved and the contract is completed, click **Release Payment (Simulated)**.
4. Click **View Invoice** or **View Receipt** to print or save simulated financial documentation.

### 2.5 Submitting a Review
1. Once a contract is in `completed` status, navigate to **Leave Review**.
2. Select a star rating (1–5) and write constructive feedback.
3. Click **Submit Review**. The review is posted to the freelancer's public profile and triggers an in-app notification.

---

## 3. Freelancer User Guide

### 3.1 Profile Setup & Skills
1. Log in as a Freelancer and open your **Freelancer Dashboard**.
2. Click **Edit Profile** (`/freelancer/profile/edit`).
3. Add your professional title, bio, hourly rate, location, and upload an avatar.
4. Add relevant technical skills. Your profile completion meter will update automatically.

### 3.2 Finding Jobs & Submitting Proposals
1. Browse opportunities on the **Job Board** (`/jobs`). Filter by category, required skill, or keyword.
2. Click on a job to review requirements.
3. Click **Submit Proposal** (`/jobs/<job_id>/apply`).
4. Enter your cover letter, proposed rate, and estimated delivery timeline.
5. Click **Submit Proposal**. The client will be notified immediately.

### 3.3 Delivering Contract Work
1. When hired, open your contract from the **Contracts Dashboard** (`/contracts`).
2. Accept the contract offer.
3. For phased milestones, click **Start Milestone** to mark progress.
4. When work is complete, click **Submit Deliverable** to attach work notes or deliverable files.
5. If the client requests revisions, review their feedback, update your deliverables, and re-submit.

### 3.4 Messaging & Notifications
- **In-App Notifications:** The bell icon in the top navigation shows unread alerts for proposals, hires, milestone updates, payments, and reviews. Click any notification to jump directly to the relevant resource.
- **Messages:** Message clients directly via `/messages/<client_id>` with automatic message polling.
