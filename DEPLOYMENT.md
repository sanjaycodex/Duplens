# 🚀 DupLens Deployment Guide

This guide covers deploying both the frontend and backend of DupLens to production.

---

## 📋 Deployment Options

### Recommended Stack:
- **Backend**: Railway, Render, or DigitalOcean App Platform
- **Frontend**: Vercel, Netlify, or Cloudflare Pages
- **Database**: SQLite (file-based) or upgrade to PostgreSQL for production

---

## 🔧 Backend Deployment

### Option 1: Deploy to Render (Recommended - Free Tier Available)

#### Prerequisites:
- GitHub account with your repository
- Render account (https://render.com)

#### Steps:

1. **Prepare Backend for Deployment**

Create `backend/render.yaml`:
```yaml
services:
  - type: web
    name: duplens-backend
    env: python
    buildCommand: pip install -r requirements.txt
    startCommand: uvicorn app.main:app --host 0.0.0.0 --port $PORT
    envVars:
      - key: PYTHON_VERSION
        value: 3.11.0
      - key: DEFAULT_THRESHOLD
        value: 10.0
      - key: ALLOWED_ORIGINS
        value: https://your-frontend-url.vercel.app
      - key: GROQ_API_KEY
        sync: false  # Set in Render dashboard
```

2. **Sign up at Render.com**

3. **Create New Web Service**
   - Connect your GitHub repository
   - Select `backend` directory
   - Choose "Python" environment
   - Build command: `pip install -r requirements.txt`
   - Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`

4. **Set Environment Variables** in Render dashboard:
   - `DEFAULT_THRESHOLD=10.0`
   - `PHASH_WEIGHT=0.6`
   - `DHASH_WEIGHT=0.4`
   - `HASH_SIZE=8`
   - `CLUSTER_MODE=connected`
   - `ALLOWED_ORIGINS=https://your-frontend-url.vercel.app`
   - `GROQ_API_KEY=your_groq_api_key_here`
   - `GROQ_MODEL=llama-3.3-70b-versatile`
   - `MAX_UPLOAD_FILE_BYTES=20971520`
   - `MAX_FILES_PER_UPLOAD=100`
   - `MAX_STORED_IMAGES=1000`
   - `EXPLAIN_RATE_LIMIT_PER_MIN=30`
   - `ADMIN_TOKEN=your_secure_admin_token_here`

5. **Deploy**: Click "Create Web Service"

---

### Option 2: Deploy to Railway

#### Steps:

1. **Sign up at Railway.app**

2. **Create New Project**
   - Connect GitHub repository
   - Select backend directory

3. **Add Environment Variables** (same as Render)

4. **Railway will auto-detect** Python and deploy

---

### Option 3: Deploy to DigitalOcean App Platform

#### Steps:

1. **Create `.do/app.yaml`** in project root:

```yaml
name: duplens
services:
  - name: backend
    source:
      repo_url: https://github.com/your-username/Duplens
      branch: main
      deploy_on_push: true
    dockerfile_path: backend/Dockerfile
    http_port: 8000
    envs:
      - key: DEFAULT_THRESHOLD
        value: "10.0"
      - key: GROQ_API_KEY
        value: "your_key_here"
        type: SECRET
    health_check:
      http_path: /health
```

2. **Create `backend/Dockerfile`**:

```dockerfile
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

3. **Deploy via DigitalOcean CLI** or web interface

---

## 🎨 Frontend Deployment

### Option 1: Deploy to Vercel (Recommended - Free Tier)

#### Steps:

1. **Install Vercel CLI** (optional):
```bash
npm install -g vercel
```

2. **Update Frontend Environment**

Create `frontend/.env.production`:
```bash
VITE_API_URL=https://your-backend-url.onrender.com
```

3. **Deploy via Vercel Dashboard**:
   - Go to https://vercel.com
   - Import your GitHub repository
   - Root Directory: `frontend`
   - Framework Preset: Vite
   - Build Command: `npm run build`
   - Output Directory: `dist`
   - Add Environment Variable: `VITE_API_URL=https://your-backend-url.onrender.com`

4. **Or Deploy via CLI**:
```bash
cd frontend
vercel
```

5. **Update Backend CORS**: Add Vercel URL to `ALLOWED_ORIGINS`

---

### Option 2: Deploy to Netlify

#### Steps:

1. **Create `frontend/netlify.toml`**:

```toml
[build]
  command = "npm run build"
  publish = "dist"

[[redirects]]
  from = "/*"
  to = "/index.html"
  status = 200

[build.environment]
  NODE_VERSION = "18"
```

2. **Deploy via Netlify Dashboard**:
   - Connect GitHub repository
   - Base directory: `frontend`
   - Build command: `npm run build`
   - Publish directory: `dist`
   - Environment variables: `VITE_API_URL=https://your-backend-url.onrender.com`

3. **Or use Netlify CLI**:
```bash
npm install -g netlify-cli
cd frontend
netlify deploy --prod
```

---

### Option 3: Deploy to Cloudflare Pages

#### Steps:

1. **Go to Cloudflare Pages dashboard**

2. **Connect GitHub repository**
   - Build command: `npm run build`
   - Build output directory: `dist`
   - Root directory: `frontend`

3. **Set Environment Variables**:
   - `VITE_API_URL=https://your-backend-url.onrender.com`

---

## 🔐 Production Security Checklist

### Backend:
- [ ] Set strong `ADMIN_TOKEN` for `/reset` endpoint
- [ ] Configure proper `ALLOWED_ORIGINS` (no wildcards)
- [ ] Keep `GROQ_API_KEY` secret (use environment variables)
- [ ] Enable HTTPS only
- [ ] Set appropriate rate limits
- [ ] Configure file upload size limits
- [ ] Review and adjust storage quotas
- [ ] Set up monitoring/logging

### Frontend:
- [ ] Never put API keys in frontend code
- [ ] Use environment variables for API URL
- [ ] Enable CSP (Content Security Policy)
- [ ] Configure HTTPS
- [ ] Optimize bundle size
- [ ] Enable caching headers

---

## 📊 Database Considerations

### SQLite (Current - Good for MVP):
- ✅ Simple, file-based
- ✅ No separate DB server needed
- ⚠️ Not ideal for high concurrency
- ⚠️ File storage on ephemeral filesystems

### Upgrade to PostgreSQL (Production):

1. **Update `backend/app/storage.py`** to use PostgreSQL
2. **Install psycopg2**: Add to `requirements.txt`
3. **Set Database URL** environment variable
4. **Use Render/Railway PostgreSQL** addon

---

## 🔄 CI/CD Setup (Optional)

### GitHub Actions Deployment

Create `.github/workflows/deploy.yml`:

```yaml
name: Deploy DupLens

on:
  push:
    branches: [main]

jobs:
  deploy-backend:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - name: Deploy to Render
        run: |
          curl -X POST ${{ secrets.RENDER_DEPLOY_HOOK }}

  deploy-frontend:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - name: Deploy to Vercel
        run: |
          npm install -g vercel
          cd frontend
          vercel --prod --token=${{ secrets.VERCEL_TOKEN }}
```

---

## 📝 Post-Deployment Steps

1. **Test Health Endpoint**:
```bash
curl https://your-backend-url.onrender.com/health
```

2. **Test Frontend Connection**:
   - Visit your frontend URL
   - Check browser console for errors
   - Try uploading an image

3. **Update README** with production URLs

4. **Set up Monitoring**:
   - Render/Railway built-in monitoring
   - Sentry for error tracking
   - Uptime monitoring (UptimeRobot, etc.)

5. **Set up Backups** for SQLite database or use managed PostgreSQL

---

## 🌍 Environment-Specific URLs

### Local Development:
- Backend: `http://localhost:8001`
- Frontend: `http://localhost:5174`

### Production:
- Backend: `https://duplens-backend.onrender.com` (example)
- Frontend: `https://duplens.vercel.app` (example)

---

## 💰 Cost Estimates

### Free Tier (Good for MVP):
- **Render**: Free tier (sleeps after inactivity)
- **Vercel**: Free tier (100GB bandwidth/month)
- **Total**: $0/month

### Production (Recommended):
- **Render**: $7/month (always on)
- **Vercel**: Free or $20/month (Pro)
- **PostgreSQL**: $7/month (Render addon)
- **Total**: ~$14-34/month

---

## 🆘 Troubleshooting

### Backend not starting:
- Check environment variables are set
- Verify Python version (3.9+)
- Check logs in Render/Railway dashboard

### Frontend can't connect:
- Verify CORS settings in backend
- Check `VITE_API_URL` is correct
- Use HTTPS for both frontend and backend

### Database issues:
- Ensure write permissions for SQLite
- Consider upgrading to PostgreSQL

---

## 📚 Additional Resources

- [Render Docs](https://render.com/docs)
- [Vercel Docs](https://vercel.com/docs)
- [FastAPI Deployment](https://fastapi.tiangolo.com/deployment/)
- [Vite Deployment](https://vitejs.dev/guide/static-deploy.html)

---

**Need Help?** Open an issue on GitHub or contact the maintainer.
