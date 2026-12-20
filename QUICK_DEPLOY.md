# ⚡ Quick Deployment Guide

## 🚀 Deploy in 15 Minutes

### Step 1: Deploy Backend to Render (5 min)

1. **Go to** [render.com](https://render.com) and sign up
2. Click **"New +"** → **"Web Service"**
3. Connect your GitHub repository: `https://github.com/sanjaycodex/Duplens`
4. Configure:
   - **Name**: `duplens-backend`
   - **Root Directory**: `backend`
   - **Environment**: `Python 3`
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
5. **Add Environment Variables** (click "Advanced"):
   ```
   GROQ_API_KEY=your_actual_groq_api_key_here
   ADMIN_TOKEN=your_secure_random_token_here
   ALLOWED_ORIGINS=*
   ```
   (We'll update ALLOWED_ORIGINS after frontend deployment)

6. Click **"Create Web Service"**
7. **Wait 3-5 minutes** for deployment
8. **Copy your backend URL**: `https://duplens-backend-xxxx.onrender.com`

### Step 2: Deploy Frontend to Vercel (3 min)

1. **Go to** [vercel.com](https://vercel.com) and sign up
2. Click **"Add New..."** → **"Project"**
3. Import your GitHub repository
4. Configure:
   - **Framework Preset**: Vite
   - **Root Directory**: `frontend`
   - **Build Command**: `npm run build`
   - **Output Directory**: `dist`
5. **Add Environment Variable**:
   ```
   VITE_API_URL=https://duplens-backend-xxxx.onrender.com
   ```
   (Use YOUR backend URL from Step 1)
6. Click **"Deploy"**
7. **Wait 2-3 minutes** for deployment
8. **Copy your frontend URL**: `https://duplens-xxxx.vercel.app`

### Step 3: Update CORS (2 min)

1. Go back to **Render dashboard**
2. Open your **duplens-backend** service
3. Go to **Environment** tab
4. Update `ALLOWED_ORIGINS`:
   ```
   ALLOWED_ORIGINS=https://duplens-xxxx.vercel.app
   ```
   (Use YOUR Vercel URL from Step 2)
5. Click **"Save Changes"**
6. Backend will auto-restart

### Step 4: Test (2 min)

1. **Visit your Vercel URL**
2. **Upload a test image**
3. **Check the dashboard** - it should work!

---

## 🎉 You're Live!

- **Frontend**: https://duplens-xxxx.vercel.app
- **Backend**: https://duplens-backend-xxxx.onrender.com
- **API Docs**: https://duplens-backend-xxxx.onrender.com/docs

---

## 📝 Post-Deployment Tasks

### Update Your Repository:

```bash
# Update README with production URLs
git add .
git commit -m "🚀 Add deployment configuration"
git push origin main
```

### Monitor Your Services:
- **Render**: Check logs in dashboard
- **Vercel**: Check deployments tab

### Optional Upgrades:
- **Custom Domain**: Add in Vercel/Render settings
- **Always-On Backend**: Upgrade Render plan ($7/month)
- **PostgreSQL**: Add Render PostgreSQL addon

---

## 🔧 Troubleshooting

### Backend not responding:
- Check Render logs for errors
- Verify environment variables are set
- Render free tier sleeps after 15 min inactivity (first request will be slow)

### Frontend shows "API Offline":
- Check CORS settings in backend
- Verify VITE_API_URL is correct
- Hard refresh browser (Ctrl+Shift+R)

### CORS errors:
- Update `ALLOWED_ORIGINS` to include your exact Vercel URL
- Don't use wildcards in production
- Restart backend after updating

---

## 💡 Tips

1. **Free Tier Limitations**:
   - Render free tier sleeps after inactivity
   - First request after sleep takes ~30 seconds
   - Upgrade to $7/month for always-on

2. **Environment Variables**:
   - Never commit real API keys
   - Use Render/Vercel dashboards to set secrets
   - Update CORS after getting frontend URL

3. **Monitoring**:
   - Set up UptimeRobot for health checks
   - Configure Render alerts
   - Check Vercel analytics

---

## 🆘 Need Help?

- Check full **DEPLOYMENT.md** for detailed options
- Open an issue on GitHub
- Review Render/Vercel documentation
