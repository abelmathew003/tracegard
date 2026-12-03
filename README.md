# TRACEGUARD
### Multimodal Behavioural Intelligence for Real-Time Bot Detection

TraceGuard is a full-stack academic cybersecurity data collection platform designed to capture, validate, preprocess, store, and export multimodal behavioural telemetry for training machine learning models (**BiLSTM**, **Random Forest**, and multimodal architectures) that distinguish **real human users (`HUMAN`)** from **automated browser bots (`BOT`)**.

---

## Key Capabilities

1. **Four Behavioural Modalities**
   - **Mouse Dynamics (Module A):** Coordinates `(x, y)`, timestamps, time deltas, Euclidean distance, instantaneous speed, acceleration, jerk, movement direction, unwrapped path curvature, clicks, click intervals, and scroll events across 5 structured spatial tasks.
   - **Keyboard Dynamics (Module B):** Key press/release timestamps, key hold durations, inter-keystroke intervals, cognitive pauses (`>= 500 ms`), and typing cadence. **Zero-Content Privacy Guarantee:** actual key characters, key codes, and typed words are never recorded, transmitted, or stored.
   - **Browser Interaction (Module C):** Button clicks, click intervals, in-app tab navigation, scroll distance/speed, non-sensitive form interaction timing, task duration, and interaction sequences (without collecting browsing history).
   - **Session Behaviour (Module D):** Unique `session_id`, start/end timestamps, duration, per-modality event counts, total interactions, completion status, and data quality diagnostics.

2. **Consent-First Human Data Collection**
   - Auto-generated anonymous `participant_id` (`P-...`), explicit **18+ age verification**, and **informed consent** required before any tracker attaches.
   - Instant participant **Withdraw & Delete Data** support (by `session_id` or `participant_id`) cascading across all raw and feature tables.

3. **Controlled Playwright Bot Simulation Suite**
   - Executes real headless Chromium sessions across the exact same UI tasks for 7 distinct bot paradigms:
     1. `straight_line`
     2. `bezier_curve`
     3. `random_jitter`
     4. `constant_speed`
     5. `automated_clicking`
     6. `replay_based`
     7. `automated_keyboard`
   - Explicitly tagged with `session_label = 'BOT'`, `session_type = 'AUTOMATED_BOT'`, and `data_origin = 'SCRIPTED_BOT'`.

4. **Supabase PostgreSQL Storage & Leak-Free Preprocessing**
   - Raw tables (`sessions`, `mouse_events`, `keyboard_events`, `browser_events`) stay strictly separated from `extracted_features`.
   - NumPy/SciPy preprocessing pipeline checks data quality (`missing_timestamps`, `invalid_coordinates`, `duplicate_events`, `incomplete_session`, `incorrect_label`, `too_few_events`, `invalid_event_sequence`) without silently discarding raw records and without applying global scaling prior to ML train/test splits.

5. **Protected Administrator Dashboard & ML Exports**
   - JWT-authenticated dashboard displaying real Supabase statistics, 6 interactive Recharts distributions, session filtering, session inspector, live Playwright bot runner, and CSV/JSON/Metadata exports (with `ALL`, `HUMAN`, and `BOT` splits).

---

## Project Structure

```text
TraceGuard/
├── frontend/                  # React + Vite + Tailwind CSS + Recharts
│   ├── src/
│   │   ├── components/        # Navbar, Footer, TelemetryHUD
│   │   ├── pages/             # HomePage, ConsentPage, CollectionTasksPage
│   │   ├── dashboard/         # AdminLogin, AdminDashboard
│   │   ├── trackers/          # mouseTracker, keyboardTracker, browserTracker, sessionManager
│   │   └── App.jsx
│   └── package.json
├── backend/                   # FastAPI + WebSockets + Pandas/NumPy/SciPy + Supabase
│   ├── main.py
│   ├── database.py
│   ├── models.py
│   ├── schemas.py
│   ├── auth.py
│   ├── mouse_tracker.py
│   ├── keyboard_tracker.py
│   ├── browser_tracker.py
│   ├── preprocessing.py
│   ├── feature_extraction.py
│   ├── bot_simulator.py
│   ├── export.py
│   └── tests/
├── sql/
│   └── schema.sql             # Supabase PostgreSQL DDL + RLS
├── dataset/                   # Synced raw, processed, human, and bot CSV/JSON exports
├── scripts/
│   └── run_bot_simulation.py  # CLI runner for Playwright bots
├── documentation/
│   └── DATASET_METADATA.md    # Feature definitions, units & ML split protocol
├── .env.example
└── README.md
```

---

## Installation & Running Locally

### 1. Environment Configuration
Copy `.env.example` to `.env` (already pre-configured in this workspace for your Supabase project) and adjust `ADMIN_PASSWORD` / `JWT_SECRET_KEY` for production deployments:
```bash
cp .env.example .env
```

### 2. Apply Database Schema (Supabase PostgreSQL)
Execute `sql/schema.sql` inside your Supabase SQL Editor (or via the Supabase Management API).

### 3. Start the Backend API
```bash
cd TraceGuard/backend
.venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```
- API Docs: `http://localhost:8000/docs`
- Health Check: `http://localhost:8000/api/health`

### 4. Start the Frontend Web App
```bash
cd TraceGuard/frontend
npm run dev
```
- Web App: `http://localhost:5173`
- Administrator Login: `http://localhost:5173/admin` (credentials configured in `.env`)

### 5. Run Controlled Bot Simulations (CLI or Admin UI)
```bash
cd TraceGuard
backend/.venv/bin/python scripts/run_bot_simulation.py --type bezier_curve --count 1
# Or run all 7 bot categories:
backend/.venv/bin/python scripts/run_bot_simulation.py --all --count 1
```

### 6. Run Unit Tests
```bash
cd TraceGuard/backend
.venv/bin/pytest -v
```

---

## Deploying to Vercel (Multi-Service SSR + FastAPI)

TraceGuard is configured for **Vercel Services** via [`vercel.json`](vercel.json):

- **`frontend`** (`root: "frontend"`, `framework: "express"`, `entrypoint: "index.js"`): Builds the Vite client bundle into `public/assets` and the Vite SSR bundle into `dist/server/entry-server.js`, rendering `/`, `/consent`, `/collect`, and `/admin` server-side and hydrating on the client. Includes a service binding (`BACKEND_URL`) to `backend`.
- **`backend`** (`root: "backend"`, `framework: "fastapi"`, `entrypoint: "main:app"`): Serves `/api/*` using the lightweight [`backend/requirements.txt`](backend/requirements.txt) dependencies. For full local ML preprocessing (`pandas`, `numpy`, `scipy`) and Playwright bot automation, also install [`backend/requirements-ml.txt`](backend/requirements-ml.txt).

1. Import `abelmathew003/tracegard` into Vercel as a multi-service project from the repository root (`.`).
2. Add the following **Environment Variables** in Vercel Project Settings:
   - `SUPABASE_URL`
   - `SUPABASE_ANON_KEY`
   - `SUPABASE_SERVICE_ROLE_KEY`
   - `ADMIN_USERNAME`
   - `ADMIN_PASSWORD`
   - `JWT_SECRET_KEY`
3. Deploy (or test locally with `vercel dev`). *(Headless Playwright bot simulations require Chromium and should be run against your deployed URL using `python scripts/run_bot_simulation.py --frontend-url https://your-app.vercel.app`.)*

