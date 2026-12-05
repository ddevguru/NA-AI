# NA AI — Indraprastha NEET Academy
### 100% Self-Hosted PDF + YouTube Grounded AI Biology Tutor (Zero External API Keys)

## Self-Hosted AI Architecture (No OpenAI API)
- **Local Embeddings**: `sentence-transformers/all-MiniLM-L6-v2` (384 dimensions, runs locally on your CPU/GPU).
- **Local Grounded AI Engine**: Built-in `LocalBiologyTutorEngine` in `backend/app/services/generation/lesson_generator.py` synthesizes structured whiteboard lessons strictly from retrieved PDF & YouTube chunks with page/timestamp citations and validated SVG diagrams. Optionally supports local **Ollama** (`AI_PROVIDER=ollama`) if you install Ollama (`llama3.2`).
- **Local Offline Voice (TTS)**: `pyttsx3` (Windows SAPI5 offline neural/system voice) generates `.wav` narration per whiteboard block, streamed via `/api/student/audio/{segment_id}`.
- **Database**: PostgreSQL (`na_ai_db`) with 19 tables, `TSVECTOR` GIN full-text search, and hybrid vector similarity.
- **Frontend**: Next.js + React + TypeScript + Plain CSS / CSS Modules (no Tailwind CSS).

---

## Installation & Startup 

### 1. Backend
```powershell
cd "c:\NA AI\na-ai\backend"
.\.venv\Scripts\uvicorn app.main:app --reload --port 8000
```
API Docs: `http://localhost:8000/docs`

### 2. Frontend
```powershell
cd "c:\NA AI\na-ai\frontend"
npm run dev
```
Open `http://localhost:3000`:
- **Admin Login**: `admin@indraprasthaneet.ac.in` / `Admin@NA2026!`
- **Student Login**: `student@indraprasthaneet.ac.in` / `Student@NA2026!`

---

## Ingesting Your Botany PDF (Chapter 1 Only) & YouTube Live URL
1. Log in to `/admin`.
2. Go to **PDF Knowledge Upload**:
   - Select **Biology → Class 11 → Ch 1: The Living World**.
   - Upload `Botany Allen Theory Module.pdf` and set **Page Range** to `1-18` (Chapter 1 only).
3. Go to **YouTube Video Upload**:
   - Paste `https://www.youtube.com/live/Iqjkt_mNgOM?si=1rBhmXaEG_KMTaKz`.
4. Test in **AI Testing Playground**, then click **Publish** in **Knowledge Library**.

---

## Deploying Live on Render (Blueprint)
1. Push `c:\NA AI\na-ai` to a GitHub repository.
2. Open [Render Dashboard](https://dashboard.render.com) → **New +** → **Blueprint** and select your repository.
3. Render automatically reads [render.yaml](file:///c:/NA%20AI/na-ai/render.yaml) and provisions:
   - `na-ai-db` (PostgreSQL)
   - `na-ai-backend` (FastAPI Python service)
   - `na-ai-frontend` (Next.js service)
4. After deployment, verify `NEXT_PUBLIC_API_URL` on `na-ai-frontend` and `CORS_ORIGINS` on `na-ai-backend` match your assigned `.onrender.com` URLs (trigger a manual redeploy of `na-ai-frontend` if Render appended a random suffix to `na-ai-backend`).
