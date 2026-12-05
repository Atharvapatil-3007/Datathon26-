# FinSight — Financial Intelligence Platform

An enterprise-grade data intelligence platform: ingest any tabular dataset,
profile it automatically, and run financial analysis (self, merger, benchmark)
with an embedded AI assistant that reasons over your data.

- **Phase 1 — Data Ingestion** · FastAPI ingest pipeline for CSV / TSV / Excel / JSON / JSONL / Parquet / SQLite / external SQL / ZIP.
- **Phase 2 — Data Understanding** · Automatic profiling: schema, types, missing, duplicates, cardinality, distributions, statistics, correlations, quality score.
- **Phase 3 — Financial Intelligence** · Self analysis, Merger / Partnership analysis, Competitor & Market benchmarking.
- **AI Assistant** · Grounded chat that answers from your dataset's verified numbers on the server, with the evidence behind every answer. The AI Assistant page and the "Ask AI" button use the same assistant.

Stack: **FastAPI · Pandas · Supabase (optional) · React 18 · Vite · TypeScript · Tailwind · Recharts**

---

## 1. Prerequisites

- **Python 3.13** (the version CI tests; 3.12 should also work)
- **Node.js 20+** with **npm**. The repo uses npm's `package-lock.json`; don't use pnpm or yarn, or the lockfiles will drift.
- Windows PowerShell, macOS Terminal, or Linux shell — commands below use PowerShell syntax; adapt paths as needed.

Supabase is optional. If you don't configure it, the backend runs in local-storage fallback mode and writes uploaded files to `backend/.local_storage/`.

---

## 2. First-time setup

Clone the repo, then set up backend and frontend once.

```powershell
git clone https://github.com/<your-fork>/DataThon.git
cd DataThon
```

### 2.1 Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt

# Copy the env template
Copy-Item .env.example .env
```

Edit `backend/.env` if you have Supabase credentials. Otherwise leave the values blank — the backend will start in **local storage fallback** mode and the sidebar in the UI will show a yellow "Local storage" chip.

Main keys (all optional; the full list is in [section 6](#6-environment-variables-backend)):

```
SUPABASE_URL=
SUPABASE_ANON_KEY=
SUPABASE_SERVICE_ROLE_KEY=
GROQ_API_KEY=
```

With the Supabase keys left blank, the app runs as a single local user with local file storage. Add a Groq key to turn on the AI analyst.

### 2.2 Frontend

```powershell
cd ..\frontend
npm install
```

That's it — you never need to run this again unless dependencies change.

---

## 3. Running the app

Open **two terminals** — one for the API server, one for the UI.

### Terminal 1 — Backend

```powershell
cd C:\path\to\DataThon\backend
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload --reload-dir app
```

The backend listens on `http://127.0.0.1:8000`.

- Use `python -m uvicorn` so the virtualenv's uvicorn runs, even if another one is on your `PATH`.
- `--reload-dir app` only watches the source code. Without it, sync tools such as OneDrive touch files elsewhere in the folder (`.local_storage`, caches), which restarts the server and shows as brief "Backend offline" blips in the UI. Keeping the repo outside a synced folder avoids this altogether.

### Terminal 2 — Frontend

```powershell
cd C:\path\to\DataThon\frontend
npm run dev
```

Vite serves the UI on `http://localhost:5173` and proxies `/api` and `/health` to the backend, so **there is no CORS setup**.

### Open the app

Go to **http://localhost:5173** in your browser.

Endpoints worth knowing:

| URL | What it is |
| --- | --- |
| `http://localhost:5173/` | Landing page. Sign in, or open the app in local mode. |
| `http://127.0.0.1:8000/health` | Backend health probe |
| `http://127.0.0.1:8000/docs` | FastAPI Swagger docs |
| `http://127.0.0.1:8000/redoc` | ReDoc reference |

---

## 4. End-to-end walkthrough

The whole product flow, in order:

1. **Upload** — Sidebar → `Upload`. Drop a CSV / Excel / JSON / Parquet file. The step tracker shows `Upload → Detect → Validate → Understand → Ready`.
2. **Dataset intelligence** — The moment the profile is ready you land on the Dashboard. Six tabs cover Overview, Data quality, Columns, Distributions, Correlations, Outliers.
3. **Analysis picker** — Click `Run analysis →`. Choose one of three modes:
   - **Self analysis** — KPI hero row, trend charts, financial health score, ratios, risks & opportunities, recommendations.
   - **Merger / partnership** — Combine your dataset with another. Get a comparison table, attractiveness score, synergies and risks.
   - **Competitor & market benchmark** — Head-to-head comparison, priority gap matrix (impact × gap), and a reach-the-benchmark action plan.
4. **AI Assistant** — Sidebar → `AI Assistant`, or **Ask AI** on any analysis page; both use the same assistant. Ask questions about the active dataset in plain language. Every answer shows the exact values it used, each labelled `REPORTED / CALCULATED / ESTIMATED / SCENARIO`.

---

## 5. Project layout

```
DataThon/
├── backend/                      FastAPI service
│   ├── app/
│   │   ├── main.py               Entrypoint (uvicorn app.main:app)
│   │   ├── api/                  HTTP routes (ingestion, analysis, chat)
│   │   ├── ingestion/            Phase 1 pipeline + format loaders
│   │   ├── profiling/            Phase 2 profiling engine
│   │   ├── analysis/             Phase 3 self / merger / benchmark analyzers
│   │   ├── chatbot/              Chat router + query engine
│   │   ├── database/             Supabase facade + local-storage fallback
│   │   ├── config/               Pydantic settings
│   │   └── utils/                Logging
│   ├── tests/                    Pytest suite
│   ├── requirements.txt
│   ├── supabase_schema.sql
│   └── .env.example
├── frontend/                     Vite + React + Tailwind UI
│   ├── src/
│   │   ├── App.tsx
│   │   ├── main.tsx
│   │   ├── index.css             Tailwind base + component layer
│   │   ├── config/brand.ts       Brand constants (name, tagline)
│   │   ├── components/
│   │   │   ├── Shell.tsx         Sidebar + top bar layout
│   │   │   ├── ui/               Card, Button/LinkButton, Tabs, PageHeader, ScoreRing, InsightCard, StepTracker, Skeleton, MetricCard, States
│   │   │   ├── dashboard/        Phase 2 section components
│   │   │   ├── analysis/         Phase 3 view components
│   │   │   └── chat/             Assistant panel
│   │   ├── pages/                Upload, Datasets, Dashboard, AnalysisPicker, Self/Merger/Benchmark Analysis, Assistant
│   │   └── lib/                  api.ts (fetch client), auth.ts (Supabase sign-in), format.ts, types.ts, assistantContext.ts, domainCatalog.ts, a11y.ts
│   ├── tailwind.config.ts
│   └── vite.config.ts
├── AUDIT-2026-12-05.md         Latest audit and fix tracker
└── README.md
```

---

## 6. Environment variables (backend)

Read from `backend/.env` (start from `backend/.env.example`). Every variable is optional; the defaults suit local development. Names are case-insensitive.

**Server**

| Variable | Purpose | Default |
| --- | --- | --- |
| `APP_HOST` | Bind address. Keep loopback unless you put a reverse proxy in front. | `127.0.0.1` |
| `APP_PORT` | API port. | `8000` |
| `APP_LOG_LEVEL` | Log level. | `INFO` |
| `APP_NAME` | Service name in logs and the API docs. | `Predictive Insight Dashboard - Ingestion API` |
| `APP_ENV` | `development` or `production`. In `production` the local storage fallback is off unless `LOCAL_FALLBACK_ENABLED=true`, and `python -m app.main` doesn't auto-reload. | `development` |
| `APP_CORS_ORIGINS` | Comma-separated origins allowed to call the API. `*` is ignored. | `http://localhost:5173,http://127.0.0.1:5173` |

**Storage (Supabase is optional)**

| Variable | Purpose | Default |
| --- | --- | --- |
| `SUPABASE_URL` | Supabase project URL. Blank → local storage fallback. | *empty* |
| `SUPABASE_SERVICE_ROLE_KEY` | Server-side key for the database and storage. Never expose it to the browser. | *empty* |
| `SUPABASE_ANON_KEY` | Public key, also used for sign-in. | *empty* |
| `SUPABASE_STORAGE_BUCKET` | Storage bucket for uploaded files. | `datasets` |
| `LOCAL_STORAGE_DIR` | Where uploads go when Supabase isn't configured. | `./.local_storage` |
| `LOCAL_FALLBACK_ENABLED` | Force the local fallback on or off. Unset → on unless `APP_ENV=production`. | *unset* |

**Sign-in (Supabase Auth)**

| Variable | Purpose | Default |
| --- | --- | --- |
| `AUTH_REQUIRED` | Require a signed-in user. Only takes effect once `SUPABASE_URL` and `SUPABASE_ANON_KEY` are set; otherwise the app runs in single-user local mode. | `true` |
| `SUPABASE_JWT_SECRET` | Optional. Verifies tokens locally (faster). Without it, tokens are checked with Supabase and cached for up to 5 minutes. | *empty* |

**Limits and safety**

| Variable | Purpose | Default |
| --- | --- | --- |
| `MAX_UPLOAD_SIZE_MB` | Largest accepted upload. | `200` |
| `MAX_ZIP_UNCOMPRESSED_SIZE_MB` | Zip-bomb guard. | `1024` |
| `MAX_ZIP_FILE_COUNT` | Most files read from one ZIP. | `200` |
| `SQL_INGESTION_ENABLED` | Allow `POST /ingestion/sql` (read-only `SELECT`s only; SQLite URLs are always refused). | `false` |
| `RATE_LIMIT_ENABLED` | Per-user (or per-IP) request limits; over-limit calls get 429. | `true` |
| `RATE_LIMIT_AI_PER_MINUTE` | AI routes (Groq). | `20` |
| `RATE_LIMIT_HEAVY_PER_MINUTE` | Uploads and analysis runs. | `60` |
| `RATE_LIMIT_DEFAULT_PER_MINUTE` | Everything else. | `300` |

**AI analyst (Groq, optional)**

| Variable | Purpose | Default |
| --- | --- | --- |
| `GROQ_API_KEY` | Turns on the AI briefing and AI chat explanations. Blank → rule-based answers only. Groq is the only LLM provider. | *empty* |
| `GROQ_BASE_URL` | Groq API endpoint. | `https://api.groq.com/openai/v1` |
| `GROQ_MODEL` | Main model. | `openai/gpt-oss-120b` |
| `GROQ_FALLBACK_MODELS` | Comma-separated models tried when the main one is rate-limited or down. | `llama-3.3-70b-versatile,openai/gpt-oss-20b` |
| `GROQ_FAST_MODEL` | Model for the data-understanding agent. It runs alongside the analyst on a separate rate limit. | `openai/gpt-oss-20b` |
| `GROQ_REASONING_EFFORT` | Reasoning effort for models that support it. | `low` |
| `GROQ_TIMEOUT_SECONDS` | Per-request timeout. | `45` |
| `GROQ_CONNECT_TIMEOUT_SECONDS` | Connection timeout. | `8` |
| `GROQ_PROXY` | Optional HTTP(S) proxy for Groq calls. | *empty* |
| `AI_CHAT_ENABLED` | Let the chat use the AI analyst when a key is set. | `true` |

If Supabase is not configured, uploads land in `backend/.local_storage/` and metadata lives in `backend/.local_storage/datasets.json`. Both are gitignored.

--- | --- | --- |
| `SUPABASE_URL` | Supabase project URL. Blank → local storage fallback. | *empty* |
| `SUPABASE_ANON_KEY` | Supabase anon key (used by the client-facing SDK). | *empty* |
| `SUPABASE_SERVICE_ROLE_KEY` | Supabase service role key (server-side ops). | *empty* |
| `SUPABASE_BUCKET` | Bucket name for dataset storage. | `datasets` |
| `LOG_LEVEL` | Uvicorn log level. | `INFO` |
| `MAX_UPLOAD_MB` | Reject uploads larger than this. | `100` |
| `GROQ_API_KEY` | Optional — enables the AI analyst and AI chat explanations (Groq is the only LLM provider). | *empty* |
| `AI_CHAT_ENABLED` | Let the chat use the AI analyst when `GROQ_API_KEY` is set. | `true` |

If Supabase is not configured, uploads land in `backend/.local_storage/` and metadata lives in `backend/.local_storage/datasets.json`. Both are gitignored.

---

## 7. Running tests

### Backend (pytest)

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python -m pytest -q
```

Runs the ingestion, profiling and analysis test suites.

### Frontend (typecheck + build)

```powershell
cd frontend
npm run build
```

`npm run build` runs `tsc --noEmit && vite build` — a strict typecheck followed by a production bundle. Any TypeScript error, unused import or unresolved import fails the build.

```powershell
npm run test:run   # Vitest unit/component tests
npm run lint       # strict type-check (no ESLint is set up)
```

CI (`.github/workflows/ci.yml`) runs the backend tests on Python 3.13, and the frontend tests, lint and build on Node 20.

---

## 8. Troubleshooting

| Symptom | Fix |
| --- | --- |
| Sidebar says **Backend offline** | Uvicorn isn't running, or it's on a port other than 8000. Check Terminal 1. |
| **Backend offline** blinks on and off | The reloader is restarting on files synced by OneDrive or similar. Start uvicorn with `--reload-dir app` (see section 3), or move the repo out of the synced folder. |
| An error shows a reference id | Server errors show a generic message plus a reference. Search the uvicorn terminal for that id to see the full error. |
| Uploads land but never process | Ensure `pandas`, `polars`, `pyarrow`, `openpyxl` are installed (`pip install -r requirements.txt`). |
| Frontend hot-reload doesn't pick up new Tailwind classes | Restart `npm run dev`. Tailwind does not hot-reload `tailwind.config.ts`. |
| Port already in use | `netstat -ano \| findstr :8000` (or `:5173`) → `Stop-Process -Id <pid>`. |
| Windows blocks `.venv\Scripts\Activate.ps1` | One-time: `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`. |
| Type error `Cannot find module '@/...'` in the frontend | Path aliases are defined in `frontend/tsconfig.json` and `vite.config.ts`. Restart `npm run dev` after editing either. |

---

## 9. What NOT to commit

`.gitignore` already covers these; listed here so you know.

- `backend/.env` — real secrets live here
- `backend/.venv/` — Python virtualenv
- `backend/.local_storage/` — uploaded datasets in fallback mode
- `frontend/node_modules/` — npm packages
- `frontend/dist/` — production build output
- Any file matching `*.log`, `*.pyc`, `.DS_Store`, `Thumbs.db`

Only `.env.example` (the template) is tracked.

---

## 10. Design principles (short version)

- **Provenance-first** — every metric declares whether it's `REPORTED`, `CALCULATED`, `ESTIMATED` or `SCENARIO`. Users always know where numbers came from.
- **Hypothetical, not forecast** — merger and benchmark figures are analytical scenarios, never predictions.
- **Data-dense but readable** — dark navy palette, restrained accent colors, tabular-nums for financial numbers.
- **Grounded assistant** — answers are computed from your data on the server. The AI only explains them, and an explanation whose numbers can't be traced to the evidence is discarded.

---

## 11. License

Internal / hackathon use. Add a `LICENSE` file at the root if this repo goes public.
