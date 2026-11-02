# WorkBridge — Production Deployment Guide

This guide describes how to configure, deploy, secure, and monitor WorkBridge in production environments.

---

## 1. Production Architecture Overview

In production, WorkBridge runs as a WSGI application behind an asynchronous HTTP server:

```
[ Internet / HTTPS Clients ]
             │
             ▼ (Port 443)
[ Reverse Proxy: Nginx / Cloudflare ]
             │ (Reverse proxy, SSL termination, static file caching)
             ▼ (Port 5000)
[ WSGI Server: Gunicorn (4 workers, 2 threads) ]
             │
             ▼
[ Flask Application Factory: app:create_app() ]
             │
             ▼ (Encrypted TLS / Port 27017)
[ MongoDB Atlas / Clustered Replica Set ]
```

---

## 2. Server Configuration

### 2.1 Production WSGI Server (Gunicorn)
Run using the application factory pattern:
```bash
gunicorn "app:create_app()" \
    --workers 4 \
    --threads 2 \
    --bind 0.0.0.0:5000 \
    --access-logfile - \
    --error-logfile - \
    --timeout 60
```

Formula for worker count: `(2 x $NUM_CORES) + 1`.

### 2.2 Environment Variables

Ensure the following variables are set in production:

```env
FLASK_ENV=production
FLASK_DEBUG=False
SECRET_KEY=<generate-strong-64-character-random-hex-string>
MONGODB_URI=mongodb+srv://<db_user>:<db_pass>@<cluster>.mongodb.net/?retryWrites=true&w=majority
MONGODB_DATABASE=workbridge_prod
PORT=5000
```

To generate a secure production secret key:
```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

---

## 3. Containerized Deployment (Docker)

### 3.1 Build Container Image
```bash
docker build -t workbridge:latest .
```

### 3.2 Run Container
```bash
docker run -d \
    --name workbridge-app \
    -p 5000:5000 \
    -e FLASK_ENV=production \
    -e SECRET_KEY="your-production-secret-key" \
    -e MONGODB_URI="mongodb+srv://..." \
    -e MONGODB_DATABASE="workbridge_prod" \
    --restart always \
    workbridge:latest
```

---

## 4. Nginx Reverse Proxy Configuration

Create `/etc/nginx/sites-available/workbridge.conf`:

```nginx
server {
    listen 80;
    server_name workbridge.yourdomain.com;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl http2;
    server_name workbridge.yourdomain.com;

    ssl_certificate /etc/letsencrypt/live/workbridge.yourdomain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/workbridge.yourdomain.com/privkey.pem;

    client_max_body_size 16M;

    # Static file serving
    location /static/ {
        alias /app/static/;
        expires 30d;
        add_header Cache-Control "public, no-transform";
    }

    # Proxy pass to Gunicorn
    location / {
        proxy_pass http://127.0.0.1:5000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

---

## 5. Health Check & Monitoring

WorkBridge exposes a lightweight monitoring endpoint:
```http
GET /health
```

Expected 200 Response:
```json
{
  "status": "healthy",
  "database": "connected"
}
```

If database connectivity drops, it returns HTTP 503 with `"status": "degraded"`.

---

## 6. Rollback Procedures

If a deployment issues an error:
1. Re-tag and run the previous stable Docker container tag or Git commit.
2. Verify `/health` returns HTTP 200.
3. Check application logs via `docker logs -f workbridge-app` or Gunicorn error logs.
