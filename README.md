# LegalEase AI – Intelligent Legal Information Assistant

> **Legal Disclaimer:** LegalEase AI provides legal information and plain-language document explanations only — **not** professional legal advice. It does not determine legal validity, guarantee legal outcomes, or replace a qualified lawyer.

## Technology Stack

- **Frontend:** React.js 19 (JavaScript), Vite 6, Tailwind CSS 4, React Router 7, Lucide React, browser Fetch API, native Web Speech API (optional voice query)
- **Backend:** Python `3.12.10`, FastAPI, Uvicorn
- **Vector Search & Embeddings:** FAISS (`faiss-cpu`), Hugging Face Sentence Transformers (`sentence-transformers/all-MiniLM-L6-v2`)
- **Database:** MongoDB Atlas (`pymongo`)
- **LLM & Monitoring:** Groq Cloud API, Langfuse v5 (metadata-only tracing — raw confidential document text is never logged), Prometheus (`prometheus-fastapi-instrumentator`), Grafana (`monitoring/`)
- **Document Processing (user-approved):** `pypdf`, `python-docx`, `pymupdf<2`, `pillow`, `pytesseract`
- **Testing:** `pytest` + FastAPI `TestClient`, Vitest + React Testing Library
- **Hosting:** Vercel (`frontend/vercel.json`) for frontend, Render (`render.yaml`) for backend, GitHub for source control

## Project Structure

```text
LegalEaseAI/
├── frontend/               # React + Vite + Tailwind CSS (deployed to Vercel)
│   ├── vercel.json         # SPA rewrite rules
│   ├── .env.example        # VITE_API_BASE_URL placeholder
│   └── src/
├── backend/                # FastAPI + FAISS + Groq + Langfuse + MongoDB (deployed to Render)
│   ├── main.py             # Entry point, CORS, /health, /metrics
│   ├── requirements.txt
│   ├── .env.example
│   ├── app/
│   └── tests/
├── monitoring/             # Prometheus & Grafana starter configs
├── render.yaml             # Render Blueprint configuration
└── README.md
```

## Local Development

**Backend (Windows PowerShell):**
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```
- API root: http://127.0.0.1:8000/
- Health check: http://127.0.0.1:8000/health
- Swagger docs: http://127.0.0.1:8000/docs
- Prometheus metrics: http://127.0.0.1:8000/metrics

**Frontend (Windows PowerShell):**
```powershell
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173
```
- Local URL: http://127.0.0.1:5173/ (Vite proxies `/api` to `http://127.0.0.1:8000`)

**Tests & Production Build:**
```powershell
# Backend tests
cd backend
.\.venv\Scripts\python.exe -m pytest -v

# Frontend tests & build
cd frontend
npm test
npm run build
```

## Deployment (GitHub + Render + Vercel)

### 1. Push to GitHub
Make sure `.env`, `.venv/`, `node_modules/`, `dist/`, `uploads/*`, `*.faiss`, and `*.index` are ignored (already configured in `.gitignore`).
```powershell
git config user.name "Your Name"
git add .
git commit -m "Configure Vercel frontend and Render backend deployment"
git remote add origin https://github.com/<your-username>/<your-repo>.git
git push -u origin main
```

### 2. Deploy Backend on Render (https://render.com)
- Create a new **Blueprint** (auto-reads `render.yaml`) or a **Web Service** connected to your GitHub repo.
- **Root Directory:** `backend`
- **Runtime:** Python (`PYTHON_VERSION=3.12.10`)
- **Build Command:** `pip install --upgrade pip && pip install torch --index-url https://download.pytorch.org/whl/cpu && pip install -r requirements.txt`
- **Start Command:** `uvicorn main:app --host 0.0.0.0 --port $PORT`
- **Health Check Path:** `/health`
- **Environment Variables:**
  - `PYTHON_VERSION` = `3.12.10`
  - `GROQ_API_KEY` = *(your Groq API key)*
  - `GROQ_MODEL` = `openai/gpt-oss-20b`
  - `LANGFUSE_PUBLIC_KEY` = *(your Langfuse public key)*
  - `LANGFUSE_SECRET_KEY` = *(your Langfuse secret key)*
  - `LANGFUSE_HOST` = `https://cloud.langfuse.com` *(also accepts `LANGFUSE_BASE_URL`)*
  - `MONGODB_URI` = *(your MongoDB Atlas connection string)*
  - `MONGODB_DATABASE` = `legalease_ai` *(also accepts `MONGODB_DB`)*
  - `FRONTEND_URL` = *(your deployed Vercel URL, e.g. `https://your-app.vercel.app`)*

> **Render Free-Tier Limitations:**
> - **Ephemeral disk:** Raw uploaded files (`backend/uploads/`) and local FAISS index files (`backend/uploads/indexes/*.faiss`) are cleared on redeploy/restart. MongoDB Atlas keeps user accounts, extracted document text, summaries, Q&A history, drafts, reminders, and Verified Knowledge Base entries, so indexes can be rebuilt from MongoDB after restarts.
> - **Memory limit (512 MB):** Loading `sentence-transformers` + `torch` + `faiss-cpu` (`all-MiniLM-L6-v2`) can exceed 512 MB RAM on the Free plan. Upgrade to Starter/Standard only if out-of-memory errors occur.
> - **OCR binary:** Render's native Python runtime does not include Tesseract OCR (`tesseract`). Digital PDFs (`pypdf` / `pymupdf`) and `.docx` work normally; scanned-image OCR requires a Dockerfile with Tesseract installed.
> - **Cold starts:** Free Render services sleep when idle; the first request may take 30–60 seconds.

### 3. Deploy Frontend on Vercel (https://vercel.com)
- Click **Add New → Project** and import the same GitHub repository.
- **Root Directory:** `frontend`
- **Framework Preset:** `Vite`
- **Build Command:** `npm run build`
- **Output Directory:** `dist`
- **Environment Variable:**
  - `VITE_API_BASE_URL` = `https://<your-render-service>.onrender.com` *(no trailing slash; `VITE_API_URL` is also supported as a fallback)*
- After Vercel deploys, copy the live Vercel HTTPS URL back into Render's `FRONTEND_URL` environment variable and redeploy Render so CORS allows it.

## Security Notes

- Never commit `backend/.env`, `backend/uploads/*`, `*.faiss`, `*.index`, `.venv/`, or `node_modules/`.
- All external AI calls require explicit user consent (`consent: true`).
- Langfuse tracing records **metadata and token counts only** (no private document text, questions, or draft bodies).
- Public Verified Knowledge Base browsing works without login; personal documents, drafts, comparisons, and reminders require Bearer authentication.
