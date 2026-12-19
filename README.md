# DupLens — Evidence Duplicate & Near-Duplicate Detector

**DupLens** is a forensic triage tool that detects exact and near-duplicate images across different filenames, resolutions, and compression settings using **SHA-256**, **pHash + dHash**, graph clustering, and optional **Groq LLM** investigator notes with deterministic template fallback.

## Project Structure

```text
duplens/
  backend/
    app/
      main.py              # FastAPI app, CORS, static /files route, rate-limited explain endpoints
      config.py            # Environment-based configuration (python-dotenv)
      core/
        hashing.py         # sha256_file(), compute_phash(), compute_dhash(), hamming()
        similarity.py      # 0-100 similarity score from combined pHash + dHash distance
        cluster.py         # Threshold graph + connected-component clustering
        classify.py        # Labels clusters as "exact" or "near-duplicate"
        explain.py         # Groq LLM explanations with in-memory cache & template fallback
      storage.py           # SQLite persistence for images and hashes
      schemas.py           # Pydantic models
    eval/
      make_variants.py     # Generates synthetic dataset + ground_truth.json
      evaluate.py          # Computes precision/recall/F1 vs SHA-256 baseline + threshold sweep
    tests/
      test_hashing.py
      test_cluster.py
      test_eval.py
      test_explain.py
    data/                  # Generated base images, variants, decoys, ground_truth.json
    requirements.txt
    .env.example
  frontend/                # React 18 + Vite + TypeScript + Tailwind + Recharts UI
  README.md
```

## Quick Start

### 1. Backend (`duplens/backend`)

```bash
cd backend
pip install -r requirements.txt
cp .env.example .env
```

Generate the synthetic dataset and evaluation report (optional — `/evaluation` and `/load-demo` also trigger this if missing):

```bash
python eval/make_variants.py
python eval/evaluate.py
```

Run backend tests:

```bash
pytest -v
```

Start the FastAPI server:

```bash
uvicorn app.main:app --reload
```

API docs: `http://127.0.0.1:8000/docs`

### 2. Frontend (`duplens/frontend`)

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

## Environment Variables

### Backend (`backend/.env`)

| Variable | Default | Notes |
| --- | --- | --- |
| `GROQ_API_KEY` | *(empty)* | **Backend only** — never put this in `frontend/.env`. If empty or unreachable, `/pair/explain` and `/cluster/explain` fall back to deterministic templates (`source: "template"`). |
| `GROQ_MODEL` | `llama-3.3-70b-versatile` | **Verify the active model name in your Groq console** (`https://console.groq.com/docs/models`), as Groq model IDs change over time. |
| `DEFAULT_THRESHOLD` | `10.0` | Combined weighted Hamming distance threshold (`0`–`64`). Chosen from the threshold sweep on `data/ground_truth.json` (`eval/threshold_sweep.json`) as the highest threshold with `0` false positives (`precision = 1.0000`, `recall = 0.7284`, `F1 = 0.8429`, `40` clusters found, `0` decoy FPs). |
| `CLUSTER_MODE` | `connected` | Clustering linkage strategy: `connected` (connected components, default) or `average` (agglomerative average-linkage, stricter). At `threshold = 10.0`, `average` achieves `precision = 1.0000`, `recall = 0.6803`, `F1 = 0.8097`, `FP = 0`; at `threshold = 12.0`, `average` reaches `precision = 1.0000`, `recall = 0.7277`, `F1 = 0.8424`, `FP = 0` (vs. `121` FPs for `connected`). |
| `PHASH_WEIGHT` | `0.6` | Weight for pHash in combined distance. |
| `DHASH_WEIGHT` | `0.4` | Weight for dHash in combined distance. |
| `MAX_FILES_PER_UPLOAD` | `100` | Maximum number of image files accepted in a single `POST /upload` request (configurable; file type and size validation remain enforced). |
| `EXPLAIN_RATE_LIMIT_PER_MIN` | `30` | Per-IP requests/minute cap on `/pair/explain` and `/cluster/explain`. |
| `CORS_ORIGINS` | `http://localhost:5173` | Comma-separated allowed origins. |
| `ENABLE_VISION` | `false` | Reserved optional flag (disabled by default). |

### Frontend (`frontend/.env`)

| Variable | Default | Notes |
| --- | --- | --- |
| `VITE_API_URL` | `http://localhost:8000` | Base URL for the FastAPI backend. |

## API Endpoints

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/health` | Service status, version, and stored image count |
| `POST` | `/upload` | Upload multiple image files, save them, compute & store hashes |
| `GET` | `/images` | List all stored images with SHA-256, pHash, dHash, and static URL |
| `GET` | `/clusters?threshold=&cluster_mode=` | Cluster stored images into `exact`, `near-duplicate`, or `mixed` groups with `sub_groups`, `distinct_file_count`, `directly_linked_fraction`, `weakest_link`, `cohesion` (`tight`/`chained`), and `cluster_mode` |
| `GET` | `/pair?a=&b=&threshold=` | Compare two images (`exact_match`, `sha256_equal`, `match_method` (`sha256`/`hash`), `perceptual_similarity` (0–99), `similarity_score` (100 only for SHA-256 match), `linked`, `link_type`, `link_path`, and template note) |
| `GET` | `/pair/explain?a=&b=&threshold=` | Cached Groq investigator note (or template fallback) for a pair (`{explanation, source}`) |
| `GET` | `/cluster/explain?cluster_id=&threshold=` | Cached Groq case note (or template fallback) for a cluster (`{explanation, source}`) |
| `GET` | `/evaluation` | Return `data/eval_results.json` (runs evaluation automatically if missing) |
| `POST` | `/load-demo` | Load the generated demo dataset from `data/ground_truth.json` into SQLite |
| `GET` | `/files/{path}` | Static route serving stored/demo images |
