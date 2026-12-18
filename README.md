# EcoLens ♻️

**AI-assisted e-waste identification, safe reuse/repair guidance, and verified disposal routes in India, powered by Google Gemma 4.**

EcoLens helps people decide what to do with old electronics. Snap a photo, and a Gemma 4 model identifies the item, flags visible damage, and recommends whether to reuse, repair, or recycle it. Deterministic safety guardrails make sure the AI can never talk someone into reusing a dangerous device.

<p align="center"> <img src="frontend/src/assets/hero_section.png" alt="EcoLens AI Scanner identifying a damaged device with Gemma 4" width="850" /> </p>

---

## Table of contents

* [Features](#features)
* [Screenshots](#screenshots)
* [How Gemma 4 is used](#how-gemma-4-is-used)
* [Architecture](#architecture)
* [Tech stack](#tech-stack)
* [Project structure](#project-structure)
* [Getting started](#getting-started)
* [Deployment (Docker, Render & Vercel)](#deployment-docker-render--vercel)
* [Configuration](#configuration)
* [API reference](#api-reference)
* [Safety guardrails](#safety-guardrails)
* [Disposal data](#disposal-data)
* [Testing](#testing)
* [Evaluation on ETID](#evaluation-on-etid)
* [Troubleshooting](#troubleshooting)
* [Design decisions](#design-decisions)
* [Limitations](#limitations)
* [Roadmap](#roadmap)
* [Contributing](#contributing)
* [Acknowledgements](#acknowledgements)

---

## Features

| Page | What it does | Uses AI? |
| --- | --- | --- |
| **Overview** | Dashboard with live AI status and a summary of your confirmed actions | No |
| **AI Scanner** | Upload or capture a photo; Gemma 4 returns item name, category, condition, damage clues, confidence, and a recommended handover | **Yes** |
| **Reuse & Repair** | Guidance for reuse, repair, or recycling, with deterministic safety overrides. Mark an item as reused, repaired, or recycled | No |
| **Disposal Finder** | Search verified e-waste collection points and recyclers in India by location (or live browser GPS via **Use my location** + Nominatim), nearby MMR suburb matching, and item category, sorted nearest-first. Each entry cites its source and verification date | No (rule-based) |
| **My Impact** | Local ledger of confirmed actions, a personal goal tracker, and filterable history | No |

## Screenshots

| AI Scanner & Safety Guardrail | Reuse & Repair Guidance |
| :---: | :---: |
| <img src="frontend/src/assets/scanner%20output.png" alt="AI Scanner result flagging visible damage and triggering safety warnings" width="420" /> | <img src="frontend/src/assets/repair-reuse-recycle.png" alt="Reuse and Repair screen showing deterministic safety override" width="420" /> |
| **Disposal Finder (India)** | **My Impact Ledger** |
| <img src="frontend/src/assets/location.png" alt="Verified e-waste collection points and recyclers in India" width="420" /> | <img src="frontend/src/assets/impact%20stats.png" alt="Local impact ledger, goal tracker, and action history" width="420" /> |
| **Overview** | **AI Scanner Upload** |
| <img src="frontend/src/assets/pg1.png" alt="EcoLens Overview dashboard" width="420" /> | <img src="frontend/src/assets/ai%20scanner.png" alt="AI Scanner upload screen" width="420" /> |

## How Gemma 4 is used

Gemma 4 powers the **AI Scanner**, where it acts as a vision-language model that turns a photo into structured JSON.

1. The image and a constrained prompt are sent to Gemma 4.
2. The prompt includes the exact output schema, allowed enums, and rules such as *only describe what is visible* and *never output null*.
3. [ETID](#evaluation-on-etid) class names are passed as label hints so predictions can be scored against a public dataset.
4. The raw reply is parsed defensively (code fences and stray prose are stripped) and validated with Pydantic.
5. A deterministic [guardrail layer](#safety-guardrails) post-processes the result before it reaches the user.

One function, `run_gemma_vision`, automatically resizes images larger than `1024px` (preserving EXIF orientation) to save tokens and latency, and supports three providers via `GEMMA_PROVIDER`:

| Provider | `GEMMA_PROVIDER` | Default model | Notes |
| --- | --- | --- | --- |
| Local (Ollama) | `ollama` | `gemma4:e2b` | Runs on your machine; images never leave your device |
| Hosted (Gemini API) | `gemini_api` | `gemma-4-26b-a4b-it` | Requires `GEMMA_API_KEY`; retries `503`/`429` and falls back to `gemma-4-31b-it`, `gemini-2.5-flash`, Groq (if `GROQ_API_KEY` is set), or local Ollama |
| Hosted (Groq) | `groq` | `meta-llama/llama-4-scout-17b-16e-instruct` | Requires `GROQ_API_KEY`; also used as an automatic fallback for `gemini_api` |

To switch the primary provider, edit `GEMMA_PROVIDER` in `backend/.env` and restart the server.

Gemma 4 is deliberately **not** used for disposal facility lookup or safety decisions. Those need to be verifiable and predictable, so they are rule-based.

## Architecture

```mermaid
flowchart LR
    U[User] --> F["React + Vite frontend (Vercel / Nginx)"]
    F -- "POST /api/scan (image)" --> B["FastAPI backend (Render / Docker)"]
    B --> V[Validate type, size & resize <= 1024px]
    V --> P[Build prompt + ETID label hints]
    P --> G{GEMMA_PROVIDER}
    G -- ollama --> O[Local Gemma 4 via Ollama]
    G -- gemini_api --> H["Gemini API (with retry & Groq/Ollama fallback)"]
    G -- groq --> GQ[Groq Vision API]
    O --> J[Extract JSON]
    H --> J
    GQ --> J
    J --> S[Pydantic validation]
    S --> R[Safety guardrails]
    R --> DB[(PostgreSQL / SQLite: scanned_devices & activities)]
    R --> F
    F -- "Use my location (GPS)" --> N[OpenStreetMap Nominatim]
    N -- "Detected city / suburb" --> F
    F -- "POST /api/facilities/search (location, category, lat, lon)" --> D["MMR alias match + Haversine distance sort (facilities.json)"]
    D --> F
    F -- "GET / POST / DELETE /api/impact" --> B
    B --> DB
```

## Tech stack

**Backend:** Python, FastAPI, Uvicorn, Pydantic v2 / pydantic-settings, SQLAlchemy 2, `psycopg` v3, httpx, Pillow, `google-genai`, pytest

**Database:** PostgreSQL (Docker & Render) with SQLite local fallback (`DATABASE_URL`)

**Frontend:** React 19, Vite, Tailwind CSS v4, lucide-react

**Model:** Google Gemma 4 (local through Ollama, or hosted through the Gemini API)

**Geolocation:** Browser Geolocation API + OpenStreetMap Nominatim reverse geocoding

**Deployment:** Docker Compose (Nginx + Python), Render (backend), Vercel (frontend)

**Dataset (evaluation):** E-Tadweer Image Dataset (ETID)

## Project structure

```text
.
├── backend/
│   ├── app/
│   │   ├── main.py             # FastAPI app and routes
│   │   ├── config.py           # Settings (env-driven) and JSON loaders
│   │   ├── db.py               # SQLAlchemy models (scanned_devices, activities)
│   │   ├── gemma_client.py     # Provider-agnostic Gemma 4 vision call and health check
│   │   ├── prompts.py          # System prompt, user prompt, JSON extraction
│   │   ├── schemas.py          # Pydantic models and validators
│   │   ├── guardrails.py       # Deterministic safety overrides
│   │   ├── disposal.py         # Rule-based facility search
│   │   ├── facilities.json     # Verified facilities with sources (India)
│   │   └── dataset_labels.json # ETID class → EcoLens category mapping
│   ├── scripts/
│   │   ├── make_eval_split.py  # Build a reproducible ETID eval split
│   │   └── evaluate_etid.py    # Run Gemma 4 on the split and report metrics
│   ├── tests/
│   ├── .env.example            # Template for backend/.env (no secrets)
│   ├── Dockerfile              # FastAPI container image
│   ├── .dockerignore
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── App.tsx             # Pages: Overview, Scanner, Repair, Finder, Impact
│   │   ├── lib/api.ts          # Backend client
│   │   └── lib/types.ts        # Shared TypeScript types
│   ├── .env.example            # Template for frontend/.env (VITE_API_BASE_URL)
│   ├── Dockerfile              # Multi-stage Vite + Nginx container image
│   ├── .dockerignore
│   ├── nginx.conf              # SPA routing config for Nginx
│   ├── vercel.json             # Vercel Vite build & SPA rewrites
│   ├── index.html
│   └── package.json
├── docker-compose.yml          # Self-hosted frontend + backend + Postgres stack
├── render.yaml                 # Render Blueprint for FastAPI + PostgreSQL
├── vercel.json                 # Root Vercel config for Git-triggered builds
└── .gitignore                  # Ignores backend/.env, backend/ecolens.db, virtualenvs
```

## Getting started

### Prerequisites

* Python 3.10+
* Node.js 22 and npm or pnpm
* **One** of: [Ollama](https://ollama.com) installed locally, **or** a Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey)

### 1. Clone

```bash
git clone https://github.com/Rhea-15/<repo-name>.git
cd <repo-name>
```

### 2. Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Create your local settings file from the template:

```bash
cp .env.example .env             # Windows: Copy-Item .env.example .env
```

Then choose **one** provider in `backend/.env`.

**Option A: local Gemma 4 with Ollama (default, recommended)**

```bash
ollama pull gemma4:e2b
ollama run gemma4:e2b "Reply with the word OK"   # confirms the model loads
```

```env
GEMMA_PROVIDER=ollama
OLLAMA_MODEL=gemma4:e2b
```

`OLLAMA_MODEL` must match the name shown by `ollama list`, including the tag. A mismatch is the most common setup problem (see [Troubleshooting](#troubleshooting)).

**Option B: hosted Gemma 4 with the Gemini API**

```env
GEMMA_PROVIDER=gemini_api
GEMMA_API_KEY=your_key_here
GEMMA_API_MODEL=gemma-4-26b-a4b-it
```

Start the API:

```bash
uvicorn app.main:app --reload --port 8000
```

Check it: <http://localhost:8000/api/health> should report `"ai_status": "ready"` and a `detail` message. Interactive docs are at <http://localhost:8000/docs>.

### 3. Frontend

```bash
cd frontend
pnpm install
pnpm dev
```

By default the frontend calls `http://localhost:8000`. To change this, set `VITE_API_BASE_URL` in `frontend/.env`:

```env
VITE_API_BASE_URL=http://localhost:8000
```

> **CORS:** the backend allows `http://localhost:5173` by default. If your dev server runs on a different port, add it to `CORS_ORIGINS`.

### 4. Try it

1. Open the app and go to **AI Scanner**.
2. Upload a photo of a phone, cable, battery, keyboard, and so on.
3. Review the result, then continue to **Reuse & Repair** and mark an action.
4. Check **My Impact** to see it recorded.

## Deployment (Docker, Render & Vercel)

### Option 1: Docker Compose (self-hosting / local stack)

Validate and start all three containers (PostgreSQL 16 on port `5432`, FastAPI backend on port `8000`, Nginx-served Vite frontend on port `3000`):

```bash
docker compose config --quiet
docker compose up --build -d
```

* **Frontend:** <http://localhost:3000>
* **Backend API & health:** <http://localhost:8000/api/health>
* **PostgreSQL:** `postgres:16-alpine` with persistent `postgres_data` volume (`DATABASE_URL=postgresql+psycopg://ecolens:ecolens@db:5432/ecolens`)
* **Host Ollama:** `docker-compose.yml` configures `OLLAMA_BASE_URL=http://host.docker.internal:11434` so the containerized backend can reach Ollama running on your host machine.

To stop the stack:

```bash
docker compose down
```

### Option 2: Cloud hosting (Render + Vercel)

1. **Backend on Render** (`render.yaml`):
   * Create a new **Blueprint** in Render pointing to this repository (`rootDir: backend`). It provisions both the `ecolens-api` web service and the `ecolens-db` PostgreSQL database (wiring `DATABASE_URL` automatically).
   * Set the secret environment variables in the Render dashboard:
     * `GEMMA_API_KEY`: your Google AI Studio API key (`GEMMA_PROVIDER=gemini_api` is preconfigured)
     * `GROQ_API_KEY` *(optional)*: Groq API key for automatic fallback on Gemini `503`/`429`/`403` errors
     * `CORS_ORIGINS`: your deployed Vercel origin (e.g. `https://ecolens-iota.vercel.app`)
   * Verify `https://<your-render-service>.onrender.com/api/health` returns `"status": "ok"`.

2. **Frontend on Vercel** (`vercel.json` / `frontend/vercel.json`):
   * Import the repository in Vercel (root `vercel.json` builds `frontend/` automatically for Git-triggered deploys; `frontend/vercel.json` supports CLI deploys from `frontend/`).
   * Add `VITE_API_BASE_URL=https://<your-render-service>.onrender.com` in **Project Settings → Environment Variables**.
   * Deploy and verify **AI Scanner** and **Disposal Finder** on your Vercel URL.

## Configuration

All backend settings are environment variables, read from `backend/.env`. The file is read only at startup, so restart the server after every change.

| Variable | Default | Description |
| --- | --- | --- |
| `GEMMA_PROVIDER` | `ollama` | `ollama`, `gemini_api`, or `groq` |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama server URL |
| `OLLAMA_MODEL` | `gemma4:e2b` | Ollama model name, exactly as shown by `ollama list` |
| `GEMMA_API_KEY` | *(empty)* | Required when `GEMMA_PROVIDER=gemini_api`. Keep it only in `.env` |
| `GEMMA_API_MODEL` | `gemma-4-26b-a4b-it` | Hosted Gemini/Gemma model name |
| `GROQ_API_KEY` | *(empty)* | Optional Groq key (primary when `GEMMA_PROVIDER=groq`, or automatic fallback for `gemini_api`) |
| `GROQ_MODEL` | `meta-llama/llama-4-scout-17b-16e-instruct` | Groq vision model name |
| `CORS_ORIGINS` | `http://localhost:5173,http://localhost:5174` | Comma-separated allowed origins |
| `MAX_UPLOAD_MB` | `10` | Maximum upload size |
| `DATABASE_URL` | `sqlite:///./ecolens.db` | SQLAlchemy connection string (`postgresql+psycopg://...` in Docker/Render) |

Frontend: `VITE_API_BASE_URL` (default `http://localhost:8000`).

> **Never commit `backend/.env`.** It holds your API key. `.gitignore` excludes it, but check before every push.

## API reference

### `GET /api/health`

Returns service status, whether the active model is ready, and a human-readable reason.

```json
{
  "status": "ok",
  "ai_status": "ready",
  "detail": "Ollama model gemma4:e2b is ready",
  "provider": "ollama"
}
```

When the model is not ready, `ai_status` is `"unavailable"` and `detail` says why, for example that Ollama is not running or the model is not installed.

### `POST /api/scan`

`multipart/form-data` with a `file` field (JPEG, PNG, or WebP).

```bash
curl -X POST http://localhost:8000/api/scan -F "file=@phone.jpg"
```

Example response (illustrative):

```json
{
  "result": {
    "item_name": "Smartphone",
    "category": "phones",
    "condition": "needs_repair",
    "damage_clues": [{ "description": "Cracked screen", "severity": "medium" }],
    "confidence": 0.86,
    "uncertainty_note": "",
    "dataset_label": "Mobile",
    "recommended_handover": "repair",
    "handover_links": ["repair", "recycle"],
    "safety_warnings": []
  },
  "provider": "ollama",
  "model": "gemma4:e2b",
  "scan_id": 1
}
```

Persists the uploaded photo bytes and scan result to `scanned_devices` and returns `scan_id`. Use `GET /api/scans` to list recent scans and `GET /api/scans/{scan_id}/image` to retrieve the stored image.

| Status | Meaning |
| --- | --- |
| 413 | Image larger than `MAX_UPLOAD_MB` |
| 415 | Unsupported image type |
| 502 | The model provider could not answer (Ollama unreachable, model not installed, API error), or the model's reply could not be parsed or validated. The `detail` field explains which |

### `POST /api/facilities/search`

```json
{ "location": "Andheri", "category": "All items", "lat": 19.1159, "lon": 72.8542 }
```

`lat` and `lon` are optional. Returns `{ "results": [ ...facilities ] }`. `location` matches a facility's name, address, city, or state and expands nearby MMR/Maharashtra localities (e.g. `Andheri`, `Kurla`, `Ghatkopar`, `Vashi`, `Thane`). When coordinates are provided (or resolved for a typed locality), results include `distance_km` and are sorted nearest-first. Facilities with an empty `accepts` list (`[]`) are ranked after explicit category matches and marked to confirm accepted items by phone. See [Disposal data](#disposal-data).

### `GET /api/impact`, `POST /api/impact/log`, `DELETE /api/impact`

Manages the user's impact ledger (`Scanned`, `Reused`, `Repaired`, `Recycled`) in the `activities` table (with `localStorage` used as an offline fallback in the frontend). `GET /api/impact` lists entries newest-first, `POST /api/impact/log` records a new entry, and `DELETE /api/impact` clears the ledger.

## Safety guardrails

AI output is treated as a suggestion, not a verdict. After every scan, `apply_guardrails` checks the damage clues for hard-stop terms:

`swollen` · `bulging` · `exposed wire` · `exposed copper` · `burn` · `leak`

If any match, EcoLens:

* sets `condition` to `unsafe`
* forces `recommended_handover` to `recycle` and restricts handover links to recycling
* appends a fixed, human-written safety warning

An `unsafe` condition can never be downgraded by the model, so a hallucinated "this swollen battery is fine to reuse" cannot reach the user.

## Disposal data

`backend/app/facilities.json` is the single source of truth for the Disposal Finder. It currently contains 10 verified Maharashtra entries across Mumbai (Andheri East, Charkop/Kandivali West, Ghatkopar/Kurla), Navi Mumbai (Vashi, TTC Industrial Area/Pawane), Bhiwandi, Vasai East, and Pune, taken from MPCB registries and official company EPR pages. Each entry records:

* `lat` and `lon`: suburb/PIN-level coordinates used for nearest-first Haversine distance sorting
* `source_url` and `verified_source`: where the information came from
* `verified_on`: when it was checked
* `accepts`: the items the facility takes. **This is empty for every entry right now**, because the sources don't list accepted items. Entries with no listed items show "Accepted items: confirm by phone" and are still returned as candidates under category filters (ranked after any explicit matches).
* `consumer_access`: `open`, `confirm`, or `brand_customers_only`

Facilities should be confirmed by phone before they are shown to users, and `accepts` should be filled in once confirmed. Only a verified address should appear in the file. Do not guess missing details.

## Testing

From `backend/`:

```bash
pytest
```

Tests cover the API surface (health check, MIME validation, facility search), facility filtering, and the guardrail rules (forced recycling, no downgrade of unsafe items, clean items untouched). Tests don't call the model, so no Ollama or API key is needed.

## Evaluation on ETID

EcoLens is evaluated on the **E-Tadweer Image Dataset (ETID)**. `backend/app/dataset_labels.json` maps each ETID class to an EcoLens category:

| ETID class | EcoLens category |
| --- | --- |
| Battery | batteries |
| Cable | cables |
| Keyboard, Mouse | accessories |
| Laptop, PCB | computers |
| Mobile | phones |

**1. Build a reproducible held-out split** (40 random images per class, fixed seed). Keep the raw dataset outside the repo:

```bash
cd backend
python scripts/make_eval_split.py \
  --source "/path/to/E-Tadweer Image Dataset (ETID)" \
  --dest data/etid_eval --per-class 40 --seed 42
```

**2. Run Gemma 4 on the split:**

```bash
python scripts/evaluate_etid.py --data data/etid_eval --out etid_results.json
```

The script prints a summary and writes full results to `etid_results.json`:

* `label_accuracy`: predicted `dataset_label` vs. the ground-truth class
* `category_accuracy`: predicted `category` vs. the mapped EcoLens category
* `json_parse_failures`: replies that could not be parsed as JSON
* per-class accuracy and a confusion matrix

Don't tune the prompt on the images you report on. If you change the prompt, report results on the same split and say so.

### Results

<!-- Fill in after running the evaluation -->

| Model | Provider | Images | Label acc. | Category acc. | Parse failures |
| --- | --- | --- | --- | --- | --- |
| *TBD* | *TBD* | *TBD* | *TBD* | *TBD* | *TBD* |

## Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| Health says `Model '...' is not installed` | `OLLAMA_MODEL` doesn't match `ollama list` | Run `ollama pull <name>`, or correct the name in `.env` and restart |
| Health says `Cannot reach Ollama` | Ollama isn't running | Start Ollama, then retry |
| Scan says `Model ... not found in Ollama` | Same as above; the scan path reports it | Same as above |
| Scan says `Gemini API error` | Invalid key, model name, quota, or network issue | Check the message, the key in `.env`, and `GEMMA_API_MODEL` in AI Studio |
| Scan says `Model returned invalid JSON` | The model replied in prose or with malformed JSON | Check the `Invalid model output. Raw text` line in the server log and tighten the prompt |
| Changes to `.env` have no effect | Settings are read only at startup | Stop and restart uvicorn |
| Health response has no `detail` field | An old server process is still running | Stop every Python process on port 8000 and restart |

## Design decisions

* **AI where it helps, rules where it matters.** Perception is probabilistic, so Gemma 4 handles it. Safety and disposal are deterministic and auditable.
* **Provider abstraction, one provider at a time.** One function supports local and hosted Gemma 4. Choosing one provider explicitly makes it clear which model produced each result. Automatic failover is possible but is not implemented.
* **Defensive structured output.** The schema is in the prompt, JSON is extracted tolerantly, and Pydantic validators coerce `null` values models tend to emit.
* **Low temperature (0.1)** for consistent, schema-faithful answers.
* **Sourced facility data.** Each facility records its source URL and verification date. Uncertain details (accepted items, public access) are flagged to confirm before visiting rather than guessed.
* **Honest uncertainty.** The model is asked for a `confidence` score and an `uncertainty_note` instead of forcing a confident answer on unclear images.
* **Readable errors.** Model and provider failures return a 502 with a message that says what to fix, instead of an unhandled server error.

## Limitations

* Identification covers the categories in the schema and the ETID classes. Unusual devices may fall into `other`.
* Damage detection depends on image quality and what is visible. It is not a substitute for professional inspection.
* Guardrail matching is keyword-based, so unusual phrasing may slip past it. Treat all battery and wiring warnings seriously regardless.
* The facility list is a small, manually checked seed set covering a few cities in Maharashtra and Pune. Coverage elsewhere in India is not yet included, and accepted items are not yet listed. Always confirm details with the facility before visiting.
* The impact ledger lives in browser `localStorage`, so it is per-device and cleared with site data.
* The local model must accept image input. A text-only model will fail on scan.

## Roadmap

* Automatic fallback between providers (Ollama first, then the hosted API)
* Filling in accepted items and public-access status for each verified facility
* Wider facility coverage across India
* Completing the ETID evaluation and filling in the results table above

## Contributing

Contributions are welcome.

1. Fork the repo and create a branch from `main`.
2. Make your change with tests where relevant (`pytest` in `backend/`).
3. Never commit `backend/.env`, API keys, or dataset files.
4. Open a pull request with a concise description of what changed and why.

## Acknowledgements

* [Google Gemma 4](https://ai.google.dev/gemma) for the multimodal model
* [Ollama](https://ollama.com) for local inference
* E-Tadweer Image Dataset (ETID) for evaluation data
* Facility information sourced from the public pages cited in `backend/app/facilities.json`