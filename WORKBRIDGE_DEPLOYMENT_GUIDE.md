# WorkBridge — Production Deployment & Operations Guide

## 1. System Overview & Deployment Architecture

**WorkBridge** is a Python Flask 3 & MongoDB web application engineered following the **Application Factory** pattern. It is production-ready for deployment on containerized environments (Docker, Kubernetes), platform-as-a-service providers (Render, Railway, Heroku, Fly.io), and dedicated Linux VPS servers (Ubuntu with Nginx, Systemd, and Gunicorn).

### Deployment Topology Diagram

```
                 Internet
                    │
            [ HTTPS / Port 443 ]
                    │
                    ▼
          ┌───────────────────┐
          │   Reverse Proxy   │
          │  (Nginx / Caddy / │
          │   Cloudflare CDN) │
          └─────────┬─────────┘
                    │
            [ Reverse Proxy ]
                    │
                    ▼
       ┌─────────────────────────┐
       │   WSGI Application      │
       │   Server (Gunicorn /    │
       │   Waitress)             │
       │   app:create_app()      │
       └────────────┬────────────┘
                    │
                    ▼
       ┌─────────────────────────┐
       │     MongoDB Layer       │
       │  (MongoDB Atlas Cluster │
       │   or Dedicated Replica) │
       └─────────────────────────┘
```

---

## 2. Environment Variables & Secret Configuration

Never commit production secrets to Git. Configure environment variables directly in your hosting dashboard or in a secure server-level `.env` file (permissions `600`).

### Production Configuration Parameters

| Variable | Required | Default / Example | Purpose |
|---|---|---|---|
| `FLASK_ENV` | **Yes** | `production` | Activates `ProductionConfig` (enforces HTTPS cookie security, disables debug mode). |
| `SECRET_KEY` | **Yes** | `[64-byte random hex string]` | Flask session cookie signing and CSRF tokens. Must never be the default fallback. |
| `MONGODB_URI` | **Yes** | `mongodb+srv://wb_user:Pass@cluster0.mongodb.net/?retryWrites=true&w=majority` | MongoDB connection URI (supports standard and SRV DNS clusters). |
| `MONGODB_DATABASE` | **Yes** | `workbridge_prod` | Production database name. |
| `PORT` | Optional | `5000` | Port for the WSGI server to listen on. |
| `MAX_CONTENT_LENGTH` | Optional | `16777216` (16 MB) | Upload file size ceiling. |

### Generating a Cryptographically Secure `SECRET_KEY`

Execute this one-liner in Python:
```bash
python -c "import secrets; print(secrets.token_hex(32))"
```
Example output: `f4b82d77a836018e69733c3e80456108e4ef9a557bfa39726dc6a0c563e3b320`

---

## 3. MongoDB Atlas Configuration

For production deployments, **MongoDB Atlas** provides managed high availability, automated replicas, SSL/TLS encryption, and automated backups.

### 3.1 Step-by-Step Atlas Setup
1. Create a free or dedicated cluster on [MongoDB Atlas](https://www.mongodb.com/cloud/atlas).
2. Under **Database Access**, create a dedicated database user (e.g. `workbridge_app`) with read/write privileges on the `workbridge_prod` database.
3. Under **Network Access**, whitelist your web server's static IP address (or `0.0.0.0/0` with strong authentication if deploying on auto-scaling serverless cloud platforms like Render or Railway).
4. Click **Connect** → **Drivers** → Python:
   ```
   mongodb+srv://workbridge_app:<PASSWORD>@cluster0.xyz.mongodb.net/?retryWrites=true&w=majority&appName=WorkBridge
   ```
5. Ensure `dnspython==2.6.1` is in your environment (already pinned in [`requirements.txt`](file:///D:/Workbridge/requirements.txt)).

### 3.2 Index Verification in Production
Upon startup, `app.py` triggers `database.mongodb.ensure_indexes()`. This idempotent method ensures:
- Unique index on `users.email` and `users.username`.
- Unique index on `proposals(job_id, freelancer_id)`.
- Unique index on `reviews(contract_id, reviewer_id)`.
- Compound search and query indexes across jobs, milestones, contracts, and notifications.

---

## 4. WSGI Server Execution

### 4.1 Linux / Container Environments: Gunicorn
The platform natively supports Gunicorn with asynchronous worker threads:

```bash
# Recommended production command
gunicorn "app:create_app()" \
  --workers 4 \
  --threads 2 \
  --worker-class gthread \
  --bind 0.0.0.0:5000 \
  --timeout 120 \
  --access-logfile - \
  --error-logfile -
```

Both entry point specifications are valid:
* Factory invocation: `gunicorn "app:create_app()"`
* Module attribute: `gunicorn "app:app"`

### 4.2 Windows Production Deployments: Waitress
Gunicorn relies on POSIX system calls (`fork`, `fcntl`) and cannot run natively on Windows. For Windows production or intranet deployments, use **Waitress**:

```powershell
pip install waitress
waitress-serve --listen=0.0.0.0:5000 --threads=8 "app:app"
```

---

## 5. Docker & Containerized Deployment

### 5.1 Building the Production Container
```bash
docker build -t workbridge:latest .
```

### 5.2 Running the Container
```bash
docker run -d \
  --name workbridge-web \
  -p 5000:5000 \
  -e FLASK_ENV=production \
  -e SECRET_KEY="your-secure-production-secret-token" \
  -e MONGODB_URI="mongodb+srv://user:pass@cluster.mongodb.net/?retryWrites=true&w=majority" \
  -e MONGODB_DATABASE="workbridge_prod" \
  --restart unless-stopped \
  workbridge:latest
```

### 5.3 Health Check Verification
The Docker container incorporates a native health-check probe:
```bash
docker inspect --format='{{json .State.Health.Status}}' workbridge-web
```
Returns `"healthy"` when `GET http://localhost:5000/health` responds with HTTP 200.

---

## 6. Cloud Platform Deployment Instructions

### 6.1 Render (Recommended for Fast PaaS Hosting)
1. Fork or push your WorkBridge repository to GitHub.
2. In the Render Dashboard, click **New +** → **Web Service**.
3. Select your repository.
4. Set the following settings:
   - **Environment:** `Python 3`
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `gunicorn "app:create_app()" --workers 4 --threads 2 --bind 0.0.0.0:$PORT`
5. Add Environment Variables:
   - `FLASK_ENV`: `production`
   - `SECRET_KEY`: `[Your 64-char hex key]`
   - `MONGODB_URI`: `[Your MongoDB Atlas URI]`
   - `MONGODB_DATABASE`: `workbridge`
6. Deploy! Render automatically provisions HTTPS/SSL.

### 6.2 Railway Deployment
1. Click **New Project** → **Deploy from GitHub Repo**.
2. Railway detects the `Procfile` automatically:
   `web: gunicorn "app:create_app()" --workers 4 --threads 2 --bind 0.0.0.0:$PORT --access-logfile - --error-logfile -`
3. In the Railway Variables tab, set `FLASK_ENV`, `SECRET_KEY`, and `MONGODB_URI`.
4. Add custom domain or generate a Railway domain with SSL enabled.

---

## 7. Dedicated Linux VPS (Ubuntu 22.04 / 24.04 LTS)

### 7.1 System Setup & Directory Layout
```bash
sudo apt update && sudo apt install -y python3-pip python3-venv nginx curl git
sudo mkdir -p /var/www/workbridge
sudo useradd -r -s /bin/false workbridge
sudo chown -R workbridge:workbridge /var/www/workbridge
```

### 7.2 Systemd Service (`/etc/systemd/system/workbridge.service`)
```ini
[Unit]
Description=WorkBridge Flask Marketplace Service
After=network.target

[Service]
User=workbridge
Group=workbridge
WorkingDirectory=/var/www/workbridge
Environment="PATH=/var/www/workbridge/venv/bin"
EnvironmentFile=/var/www/workbridge/.env
ExecStart=/var/www/workbridge/venv/bin/gunicorn "app:create_app()" \
    --workers 4 \
    --threads 2 \
    --bind 127.0.0.1:5000 \
    --access-logfile /var/log/workbridge/access.log \
    --error-logfile /var/log/workbridge/error.log
Restart=always

[Install]
WantedBy=multi-user.target
```

Enable and start:
```bash
sudo systemctl daemon-reload
sudo systemctl enable workbridge
sudo systemctl start workbridge
```

### 7.3 Nginx Reverse Proxy (`/etc/nginx/sites-available/workbridge`)
```nginx
server {
    listen 80;
    server_name marketplace.yourdomain.com;

    client_max_body_size 16M;

    location /static/ {
        alias /var/www/workbridge/static/;
        expires 30d;
        add_header Cache-Control "public, no-transform";
    }

    location / {
        proxy_pass http://127.0.0.1:5000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

Enable SSL using Let's Encrypt:
```bash
sudo ln -s /etc/nginx/sites-available/workbridge /etc/nginx/sites-enabled/
sudo certbot --nginx -d marketplace.yourdomain.com
sudo systemctl restart nginx
```

---

## 8. Post-Deployment Verification & Smoke Tests

Execute these verification checks immediately after deployment:

1. **Health Check Endpoint:**
   ```bash
   curl -i https://marketplace.yourdomain.com/health
   # Expected: HTTP/2 200 OK
   # Content-Type: application/json
   # {"database":"connected","status":"healthy"}
   ```

2. **Security Headers Verification:**
   ```bash
   curl -I https://marketplace.yourdomain.com/
   # Verify headers present:
   # X-Content-Type-Options: nosniff
   # X-Frame-Options: SAMEORIGIN
   # X-XSS-Protection: 1; mode=block
   # Referrer-Policy: strict-origin-when-cross-origin
   ```

3. **HTTPS Cookie Flag Verification:**
   Inspect the `Set-Cookie` header on login:
   - Must contain `; HttpOnly; Secure; SameSite=Lax`.

---

## 9. Troubleshooting & Failure Recovery Matrix

| Symptom / Error | Root Cause | Solution |
|---|---|---|
| `ServerSelectionTimeoutError: 127.0.0.1:27017` | MongoDB daemon not running or blocked by firewall. | Verify MongoDB is active (`sudo systemctl status mongod` or check Atlas IP Access list). |
| `RuntimeError: SECRET_KEY must be set...` | Default fallback key used in production. | Set `SECRET_KEY` in cloud dashboard or `.env` to a random 64-char hex string. |
| `413 Request Entity Too Large` | Upload file exceeded 16 MB. | Ensure Nginx `client_max_body_size 16M;` matches Flask `MAX_CONTENT_LENGTH`. |
| `WinError 10013` (Windows Sandbox) | Windows socket permission restriction in sandboxed execution. | Run process with elevated permissions or outside sandbox isolation boundary. |
| `400 Bad Request / CSRF token missing` | Form submitted without CSRF token or session cookie dropped over non-HTTPS. | Ensure forms include `{{ csrf_token() }}` and domain has valid HTTPS certificate. |
