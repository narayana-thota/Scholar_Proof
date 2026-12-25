# Academic Integrity System — Full-Stack FastAPI Project

AI-powered academic integrity platform: students submit work, the **backend AI
engine checks similarity against all other users' submissions**, flagged work
auto-creates a review case with evidence, and reviewers manage cases,
decisions and appeals.

## LLM layer (Groq)

Hybrid AI: TF-IDF ensemble finds matches across all users; the LLM then
judges copied vs paraphrased vs original and explains why. Add your key:
copy `.env.example` to `.env` in the project root and paste
`GROQ_API_KEY=gsk_...` there (Docker reads it automatically; for local
uvicorn run use `backend/.env`). Default model `openai/gpt-oss-120b`
(fallback `openai/gpt-oss-20b`). No key = TF-IDF still works fully.
Never commit `.env` or paste the key in code/chat.

Login details ARE stored: `users` table holds name, email, role,
department and a PBKDF2 password **hash** (never the plain password).
Accounts survive restarts (SQLite file / Docker volume).

## What's inside

- **JWT authentication** — register, login, `/auth/me`, change password,
  role-based access (`student` / `reviewer` / `admin`), Swagger Authorize support
- **Full CRUD** — every core resource (learners, assessments, reviewers,
  integrity rules, submissions, similarity reports, cases, evidence,
  decisions, appeals, …) via `/api/v1/manage/{resource}`
- **Backend AI similarity** — TF-IDF word vectors + character trigrams +
  exact-phrase shingles, compared against **all users** in the database,
  with matched-sentence explanations. 40%+ auto-creates a case + evidence
- **React UI** — login/register, dashboard, Submit & AI Check (paste or
  upload .txt/.md/.pdf), My Submissions (edit/delete/re-check), Manage Data
  CRUD screen, cases, similarity reports, reviewers, decisions, appeals, audit
- **Zero-setup demo DB** — SQLite by default with seeded demo data;
  MySQL supported via `DATABASE_URL` (see `backend/.env.example`)

## Run it (2 terminals)

Backend — terminal 1:
```powershell
cd project\backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8001
```
Frontend — terminal 2:
```powershell
cd project\frontend
npm install
npm run dev
```
Open http://localhost:5173 · API docs: http://localhost:8001/docs

On Windows you can also double-click `start-backend.bat` and
`start-frontend.bat` in the project root (first run installs dependencies).

## Run with Docker (recommended if you already use Docker)

```powershell
cd project
docker compose up --build
```
Frontend: http://localhost:5173 · Backend: http://localhost:8001/docs
Stop with `Ctrl+C`, then `docker compose down`. Database persists in the
`backend_data` Docker volume. No LLM / API key is used anywhere: similarity
is a local TF-IDF + character-trigram + phrase-shingle ML ensemble.

## Demo accounts (seeded automatically)

| Role | Email | Password |
|---|---|---|
| Admin | admin@integrity.local | Admin@123 |
| Reviewer | reviewer@integrity.local | Reviewer@123 |
| Student | student@integrity.local | Student@123 |

Seed data also includes submissions from 4 other students, so the AI check
has real cross-user data to compare against immediately. Change these
passwords / `JWT_SECRET_KEY` before any real deployment.

## Key API endpoints

```
POST /api/v1/auth/register            POST /api/v1/auth/login
GET  /api/v1/auth/me                  PUT  /api/v1/auth/me/password
POST /api/v1/ai/analyze               (preview vs all users, no save)
POST /api/v1/ai/compare               (any Text A vs Text B, live)
GET  /api/v1/ai/corpus-stats          (live corpus size, grows per submission)
POST /api/v1/ai/submit                (save + AI report + case if flagged)
POST /api/v1/ai/upload-submit         (.txt/.md/.pdf)
GET/PUT/DELETE /api/v1/ai/my-submissions[/{id}]
GET/POST/PUT/PATCH/DELETE /api/v1/manage/{resource}[/{id}]
GET  /api/v1/dashboard/summary        GET /api/v1/cases[/{id}]
GET  /api/v1/similarity-reports[/{id}]
```
All endpoints except register/login/health require `Authorization: Bearer <JWT>`.

## Project structure

```
backend/app/
  main.py            FastAPI app, routers, CORS, startup seed
  models.py          SQLAlchemy models (all tables + users)
  database.py        SQLite default / MySQL via DATABASE_URL
  core/security.py   PBKDF2 password hashing + JWT create/verify
  core/deps.py       get_current_user, role guards
  api/v1/auth.py     register/login/me/admin user CRUD
  api/v1/ai.py       AI submit/analyze/my-submissions CRUD
  api/v1/crud.py     generic full CRUD for all resources
  api/v1/*.py        original cases/reports/reviewers/decisions/appeals…
  services/ai_similarity.py   TF-IDF + char + shingle ensemble engine
  seed.py            demo accounts + cross-user sample submissions
frontend/src/
  pages/Auth.jsx, SubmitCheck.jsx, MySubmissions.jsx, ManageData.jsx
  pages/Dashboard.jsx, Cases.jsx, SimilarityReports.jsx, … (original)
  context/AuthContext.jsx   JWT storage + login/logout state
database/schema.sql          original MySQL schema
database/schema_v2_additions.sql   users table + new columns
```

See **REVIEW_GUIDE.md** for the demo script and viva explanation.
