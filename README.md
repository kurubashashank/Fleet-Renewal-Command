# Renewal Intelligence — WorkElate Challenge Console (“Are the 12 buses booked?”)

Complete deterministic decision engine + FastAPI backend + React/TypeScript web console for the **WorkElate Renewal** track.

- **Official Deterministic Engine (`engine/` + `starter.py`)**: Python 3.9+ standard library only, zero network/LLM calls in the scored path, **20.00/20 PASS** on both Pilot (`1,000`) and Rollout (`10,000`).
- **Full-Stack Web Console (`backend/` + `frontend/`)**: Interactive dashboard, Question & Answer explorer, Evidence explorer, Point-in-Time Snapshot Timeline, Official Checker runner, and **Grok-first (`grok-4.7`) → Gemini-fallback (`gemini-4-hydrogen`)** AI Monitor.

---

## 1. Quick Start — Official CLI & Checker (No Extra Packages Required)

Run from the `Renewal/` directory:

```powershell
# Inspect dataset counts
python starter.py data/1000/renewal --inspect

# Generate Pilot output and run official checker
python starter.py data/1000/renewal --output pilot.jsonl
python check.py renewal 1000 pilot.jsonl

# Generate Rollout output and run official checker
python starter.py data/10000/renewal --output rollout.jsonl
python check.py renewal 10000 rollout.jsonl

# Run on any fresh input folder
python starter.py path\to\fresh_folder --output fresh_out.jsonl

# Human-readable opening Pune walkthrough (4:12 pm -> 5:01 pm)
python starter.py data/1000/renewal --demo

# Explain a single question ID with rejected evidence diagnostics
python starter.py data/1000/renewal --explain x29e267e6f08b
```

*(Note: `--output` writes UTF-8 JSONL cleanly across all Windows shells. Standard `python starter.py data/1000/renewal > pilot.jsonl` also works in UTF-8 shells.)*

---

## 2. Full-Stack Setup (Windows 11 PowerShell)

### A. Python virtual environment & backend dependencies
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

### B. Frontend dependencies
```powershell
cd frontend
npm install
cd ..
```

### C. Environment variables
Copy `.env.example` to `.env` (never commit `.env`):
```env
XAI_API_KEY=<your-xai-api-key>
GROK_MODEL=grok-4.7
GEMINI_API_KEY=<your-gemini-api-key>
GEMINI_MODEL=gemini-4-hydrogen
APP_ENV=development
API_HOST=127.0.0.1
API_PORT=8000
FRONTEND_ORIGIN=http://localhost:5173
```

### D. Launch Backend & Frontend
```powershell
# Option 1: Launch both in separate PowerShell windows
.\run_all.ps1

# Option 2: Launch individually
.\start_backend.ps1
.\start_frontend.ps1
```
- Frontend UI: `http://localhost:5173`
- Backend API & Swagger docs: `http://127.0.0.1:8000/docs`

---

## 3. Running Automated Tests & Benchmarks

```powershell
# Deterministic Renewal engine unit & regression tests (stdlib unittest)
python -m unittest discover -s tests -v

# Backend API & Grok->Gemini fallback tests (mocked providers, $0 API cost)
.\.venv\Scripts\python.exe -m pytest backend\app\tests -v

# Frontend TypeScript & Vite production build
cd frontend; npm run build; cd ..

# Baseline vs Indexed performance & peak memory benchmark
python scripts\benchmark.py
```

---

## 4. Architecture Overview

- `engine/` — Pure Python 3.9+ stdlib deterministic decision engine (`timeutils.py`, `loader.py`, `indexes.py`, `access.py`, `agreement.py`, `pricing.py`, `approval.py`, `followup.py`, `next_action.py`, `answer.py`).
- `starter.py` — Official CLI wrapper preserving `prepare()`, `answer()`, `--inspect`, and stdout/file JSONL generation.
- `backend/app/` — FastAPI server integrating `engine/`, official `check.py`, and `LLMService` (`grok_service.py` via xAI Responses API → `gemini_service.py` via `google-genai` SDK). Deterministic engine independently validates all facts and rejects unverified IDs.
- `frontend/src/` — React + TypeScript + Tailwind CSS + Lucide + Recharts console (`Overview`, `Workspace`, `Run Evaluation`, `Evidence Explorer`, `Timeline`, `AI Provider Monitor`, `Results`, `Settings`).
