"""FastAPI application for DupLens (hardened for deployment)."""

from __future__ import annotations

import hmac
import io
import json
import logging
import re
import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Header, HTTPException, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, UnidentifiedImageError

from app import config, storage
from app.core.cluster import find_clusters
from app.core.explain import clear_explain_cache, explain_cluster, explain_pair, explain_pair_template
from app.core.hashing import compute_hashes
from app.core.similarity import compare_records
from app.logging_config import configure_logging, redact_secrets
from app.schemas import (
    ClusterResponseItem,
    ClustersResponse,
    EvaluationResponse,
    ExplainResponse,
    HealthResponse,
    ImageRecord,
    LoadDemoResponse,
    PairResponse,
    ResetResponse,
    UploadResponse,
)

configure_logging()
logger = logging.getLogger("duplens.api")

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_FORMAT_TO_EXT = {
    "PNG": ".png",
    "JPEG": ".jpg",
    "WEBP": ".webp",
    "BMP": ".bmp",
    "TIFF": ".tiff",
}


def _ensure_evaluation_exists() -> dict[str, Any]:
    """Load data/eval_results.json, running dataset generation/evaluation if missing."""
    if config.EVAL_RESULTS_PATH.exists():
        return json.loads(config.EVAL_RESULTS_PATH.read_text(encoding="utf-8"))

    from eval.evaluate import run_evaluation
    from eval.make_variants import generate_dataset

    if not config.GROUND_TRUTH_PATH.exists():
        generate_dataset()
    return run_evaluation()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize directories, SQLite database, and evaluation results on startup."""
    config.ensure_directories()
    storage.init_db()
    if not config.EVAL_RESULTS_PATH.exists():
        try:
            logger.info("Evaluation results missing on startup; generating dataset/evaluation.")
            _ensure_evaluation_exists()
        except Exception:
            logger.exception("Startup evaluation generation failed; continuing without eval cache.")
    yield


app = FastAPI(
    title="DupLens API",
    description="Forensic Evidence Duplicate and Near-Duplicate Detector.",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Admin-Token"],
)

config.ensure_directories()
app.mount("/files", StaticFiles(directory=str(config.DATA_DIR)), name="files")


@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Emit structured request timing logs."""
    start = time.perf_counter()
    response = await call_next(request)
    duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
    logger.info(
        "HTTP request completed",
        extra={
            "method": request.method,
            "path": request.url.path,
            "status_code": response.status_code,
            "duration_ms": duration_ms,
            "client_ip": request.client.host if request.client else "unknown",
        },
    )
    return response


@app.exception_handler(HTTPException)
async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
    """Return consistent JSON responses for HTTPExceptions without leaking secrets."""
    message = redact_secrets(str(exc.detail))
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {"code": f"http_{exc.status_code}", "message": message},
            "detail": message,
        },
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    """Return consistent JSON responses for request validation errors."""
    return JSONResponse(
        status_code=422,
        content={
            "error": {"code": "validation_error", "message": "Invalid request parameters."},
            "detail": exc.errors(),
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, _exc: Exception) -> JSONResponse:
    """Catch-all handler returning safe JSON without exposing internal stack traces or keys."""
    logger.exception("Unhandled server exception")
    return JSONResponse(
        status_code=500,
        content={
            "error": {"code": "internal_error", "message": "An unexpected internal error occurred."},
            "detail": "An unexpected internal error occurred.",
        },
    )


# Simple sliding-window per-IP rate limiter for explain endpoints.
_RATE_LIMIT_WINDOW_SEC = 60.0
_EXPLAIN_REQUEST_LOG: dict[str, deque[float]] = defaultdict(deque)


def _enforce_explain_rate_limit(request: Request) -> None:
    """Reject excessive requests to LLM explanation endpoints with HTTP 429."""
    client_ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    bucket = _EXPLAIN_REQUEST_LOG[client_ip]
    while bucket and (now - bucket[0]) > _RATE_LIMIT_WINDOW_SEC:
        bucket.popleft()
    if len(bucket) >= config.EXPLAIN_RATE_LIMIT_PER_MIN:
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded for explanation endpoints. Please wait a moment and retry.",
        )
    bucket.append(now)


def _static_url_for_path(file_path: Path) -> str | None:
    """Build a static /files/... URL for a file residing inside DATA_DIR."""
    try:
        rel = file_path.resolve().relative_to(config.DATA_DIR.resolve())
        return f"/files/{rel.as_posix()}"
    except ValueError:
        return None


def _current_uploads_bytes() -> int:
    """Return total byte size of files currently in UPLOADS_DIR."""
    if not config.UPLOADS_DIR.exists():
        return 0
    return sum(p.stat().st_size for p in config.UPLOADS_DIR.iterdir() if p.is_file())


def _safe_unique_upload_path(original_name: str, detected_format: str) -> tuple[str, Path]:
    """Sanitize filename (preventing path traversal) and generate a unique path in UPLOADS_DIR."""
    raw_name = Path(original_name or "upload").name
    raw_stem = Path(raw_name).stem.lstrip(".")
    clean_stem = _SAFE_NAME_RE.sub("_", raw_stem).strip("._") or "evidence"
    clean_stem = clean_stem[:64]

    ext = _FORMAT_TO_EXT.get(detected_format, ".png")
    unique_suffix = uuid.uuid4().hex[:8]
    candidate_name = f"{clean_stem}_{unique_suffix}{ext}"

    uploads_root = config.UPLOADS_DIR.resolve()
    dest_path = (uploads_root / candidate_name).resolve()
    if dest_path.parent != uploads_root:
        raise HTTPException(status_code=400, detail="Invalid filename.")
    return candidate_name, dest_path


def _validate_image_bytes(raw_bytes: bytes, filename: str) -> str:
    """Verify uploaded bytes represent a valid allowed image format (not just extension)."""
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img_format = (img.format or "").upper()
            img.verify()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise HTTPException(
            status_code=400,
            detail=f"File '{Path(filename).name}' is not a valid image: {exc}",
        ) from exc

    if img_format not in config.ALLOWED_IMAGE_FORMATS:
        allowed = ", ".join(sorted(config.ALLOWED_IMAGE_FORMATS))
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported image format '{img_format}' for '{Path(filename).name}'. Allowed: {allowed}.",
        )
    return img_format


@app.api_route("/health", methods=["GET", "HEAD"], response_model=HealthResponse, tags=["system"])
def health() -> HealthResponse:
    """Return service health and number of stored images."""
    return HealthResponse(status="ok", version="0.1.0", stored_images=storage.count_images())


@app.post("/upload", response_model=UploadResponse, tags=["images"])
async def upload_images(files: list[UploadFile] = File(...)) -> UploadResponse:
    """Validate, save, hash, and store one or more uploaded image files."""
    config.ensure_directories()

    if not files:
        raise HTTPException(status_code=400, detail="At least one file is required.")
    if len(files) > config.MAX_FILES_PER_UPLOAD:
        raise HTTPException(
            status_code=400,
            detail=f"Too many files in one request (max {config.MAX_FILES_PER_UPLOAD}).",
        )

    current_count = storage.count_images()
    if current_count + len(files) > config.MAX_STORED_IMAGES:
        raise HTTPException(
            status_code=507,
            detail=f"Storage image limit reached (max {config.MAX_STORED_IMAGES} stored images).",
        )

    current_bytes = _current_uploads_bytes()
    validated_items: list[tuple[str, str, bytes]] = []

    for upload in files:
        raw_name = upload.filename or "upload"
        chunks: list[bytes] = []
        total_read = 0
        while chunk := await upload.read(65536):
            total_read += len(chunk)
            if total_read > config.MAX_UPLOAD_FILE_BYTES:
                await upload.close()
                raise HTTPException(
                    status_code=413,
                    detail=f"File '{Path(raw_name).name}' exceeds max size of {config.MAX_UPLOAD_FILE_BYTES // (1024 * 1024)} MB.",
                )
            chunks.append(chunk)
        await upload.close()

        raw_bytes = b"".join(chunks)
        if not raw_bytes:
            raise HTTPException(status_code=400, detail=f"File '{Path(raw_name).name}' is empty.")

        if current_bytes + total_read > config.MAX_STORAGE_BYTES:
            raise HTTPException(
                status_code=507,
                detail="Upload storage byte quota exceeded. Reset or remove stored uploads first.",
            )
        current_bytes += total_read

        detected_format = _validate_image_bytes(raw_bytes, raw_name)
        validated_items.append((raw_name, detected_format, raw_bytes))

    stored: list[ImageRecord] = []
    for raw_name, detected_format, raw_bytes in validated_items:
        filename, dest_path = _safe_unique_upload_path(raw_name, detected_format)
        dest_path.write_bytes(raw_bytes)

        hashes = compute_hashes(dest_path, hash_size=config.HASH_SIZE, filename=filename)
        hashes["url"] = _static_url_for_path(dest_path)
        hashes["source"] = "upload"
        saved = storage.upsert_image(hashes)
        stored.append(ImageRecord(**saved))

    return UploadResponse(count=len(stored), images=stored)


@app.get("/images", response_model=list[ImageRecord], tags=["images"])
def get_images() -> list[ImageRecord]:
    """List all stored images along with their cryptographic and perceptual hashes."""
    return [ImageRecord(**row) for row in storage.list_images()]


@app.get("/clusters", response_model=ClustersResponse, tags=["analysis"])
def get_clusters(
    threshold: float = Query(
        default=config.DEFAULT_THRESHOLD,
        ge=0.0,
        le=64.0,
        description="Combined weighted Hamming distance threshold for clustering.",
    ),
    cluster_mode: str = Query(
        default=config.CLUSTER_MODE,
        description='Clustering mode: "connected" (default) or "average".',
    ),
) -> ClustersResponse:
    """Cluster stored images into exact, near-duplicate, or mixed groups."""
    mode = cluster_mode.strip().lower()
    if mode not in ("connected", "average"):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid cluster_mode '{cluster_mode}'. Expected 'connected' or 'average'.",
        )
    records = storage.list_images()
    raw_clusters = find_clusters(
        records,
        threshold=threshold,
        phash_weight=config.PHASH_WEIGHT,
        dhash_weight=config.DHASH_WEIGHT,
        hash_size=config.HASH_SIZE,
        cluster_mode=mode,
    )
    items = [ClusterResponseItem(**cluster) for cluster in raw_clusters]
    return ClustersResponse(
        threshold=threshold,
        cluster_mode=mode,
        total_images=len(records),
        total_clusters=len(items),
        clusters=items,
    )


@app.get("/pair", response_model=PairResponse, tags=["analysis"])
def get_pair(
    a: str = Query(..., description="Filename of the first image."),
    b: str = Query(..., description="Filename of the second image."),
    threshold: float = Query(
        default=config.DEFAULT_THRESHOLD,
        ge=0.0,
        le=64.0,
        description="Combined distance threshold used for the template explanation.",
    ),
) -> PairResponse:
    """Compare two stored images and return hashes, distances, score, and template explanation."""
    rec_a = storage.get_image_by_filename(a)
    if rec_a is None:
        raise HTTPException(status_code=404, detail=f"Image not found: {a}")
    rec_b = storage.get_image_by_filename(b)
    if rec_b is None:
        raise HTTPException(status_code=404, detail=f"Image not found: {b}")

    metrics = compare_records(
        rec_a,
        rec_b,
        phash_weight=config.PHASH_WEIGHT,
        dhash_weight=config.DHASH_WEIGHT,
        hash_size=config.HASH_SIZE,
    )
    is_linked = bool(
        metrics["exact_match"]
        or (metrics["combined_distance"] is not None and metrics["combined_distance"] < threshold)
    )
    link_path: list[str] = [a, b] if is_linked else []
    if not is_linked:
        clusters = find_clusters(
            storage.list_images(),
            threshold=threshold,
            phash_weight=config.PHASH_WEIGHT,
            dhash_weight=config.DHASH_WEIGHT,
            hash_size=config.HASH_SIZE,
            cluster_mode=config.CLUSTER_MODE,
        )
        for cluster in clusters:
            if a in cluster["members"] and b in cluster["members"]:
                for p in cluster["pairwise_scores"]:
                    if {p["a"], p["b"]} == {a, b}:
                        link_path = p.get("link_path", [])
                        break
                break

    link_type = (
        "direct match"
        if is_linked
        else ("indirect match (linked through other files)" if link_path else "not linked")
    )
    explanation = explain_pair_template(
        filename_a=a,
        filename_b=b,
        exact_match=metrics["exact_match"],
        phash_distance=metrics["phash_distance"],
        dhash_distance=metrics["dhash_distance"],
        combined_distance=metrics["combined_distance"],
        similarity_score=metrics["similarity_score"],
        threshold=threshold,
        linked=is_linked if (is_linked or link_path) else None,
    )
    return PairResponse(
        a=a,
        b=b,
        sha256_equal=metrics["exact_match"],
        exact_match=metrics["exact_match"],
        match_method=metrics["match_method"],
        perceptual_similarity=metrics["perceptual_similarity"],
        phash_distance=metrics["phash_distance"],
        dhash_distance=metrics["dhash_distance"],
        combined_distance=metrics["combined_distance"],
        similarity_score=metrics["similarity_score"],
        threshold=threshold,
        linked=is_linked,
        link_type=link_type,
        link_path=link_path,
        explanation=explanation,
    )


@app.get("/pair/explain", response_model=ExplainResponse, tags=["analysis"])
def get_pair_explain(
    request: Request,
    a: str = Query(..., description="Filename of the first image."),
    b: str = Query(..., description="Filename of the second image."),
    threshold: float = Query(
        default=config.DEFAULT_THRESHOLD,
        ge=0.0,
        le=64.0,
        description="Combined distance threshold used for context.",
    ),
) -> ExplainResponse:
    """Return a Groq-generated (or template fallback) investigator note for an image pair."""
    _enforce_explain_rate_limit(request)

    rec_a = storage.get_image_by_filename(a)
    if rec_a is None:
        raise HTTPException(status_code=404, detail=f"Image not found: {a}")
    rec_b = storage.get_image_by_filename(b)
    if rec_b is None:
        raise HTTPException(status_code=404, detail=f"Image not found: {b}")

    metrics = compare_records(
        rec_a,
        rec_b,
        phash_weight=config.PHASH_WEIGHT,
        dhash_weight=config.DHASH_WEIGHT,
        hash_size=config.HASH_SIZE,
    )
    is_linked = bool(
        metrics["exact_match"]
        or (metrics["combined_distance"] is not None and metrics["combined_distance"] < threshold)
    )
    pair_data = {
        "a": a,
        "b": b,
        "path_a": rec_a.get("path"),
        "path_b": rec_b.get("path"),
        "sha256_equal": metrics["exact_match"],
        "exact_match": metrics["exact_match"],
        "match_method": metrics["match_method"],
        "perceptual_similarity": metrics["perceptual_similarity"],
        "phash_distance": metrics["phash_distance"],
        "dhash_distance": metrics["dhash_distance"],
        "combined_distance": metrics["combined_distance"],
        "similarity_score": metrics["similarity_score"],
        "threshold": threshold,
        "linked": is_linked,
        "width_a": rec_a.get("width"),
        "height_a": rec_a.get("height"),
        "file_size_a": rec_a.get("file_size"),
        "width_b": rec_b.get("width"),
        "height_b": rec_b.get("height"),
        "file_size_b": rec_b.get("file_size"),
    }
    explanation, source = explain_pair(pair_data)
    return ExplainResponse(explanation=explanation, source=source)


@app.get("/cluster/explain", response_model=ExplainResponse, tags=["analysis"])
def get_cluster_explain(
    request: Request,
    cluster_id: int = Query(..., ge=1, description="1-based cluster ID from GET /clusters."),
    threshold: float = Query(
        default=config.DEFAULT_THRESHOLD,
        ge=0.0,
        le=64.0,
        description="Combined distance threshold used to form clusters.",
    ),
) -> ExplainResponse:
    """Return a Groq-generated (or template fallback) case-note paragraph for a cluster."""
    _enforce_explain_rate_limit(request)

    records = storage.list_images()
    clusters = find_clusters(
        records,
        threshold=threshold,
        phash_weight=config.PHASH_WEIGHT,
        dhash_weight=config.DHASH_WEIGHT,
        hash_size=config.HASH_SIZE,
        cluster_mode=config.CLUSTER_MODE,
    )
    target = next((c for c in clusters if c["cluster_id"] == cluster_id), None)
    if target is None:
        raise HTTPException(
            status_code=404,
            detail=f"Cluster {cluster_id} not found at threshold {threshold}.",
        )

    target_with_threshold = {**target, "threshold": threshold}
    explanation, source = explain_cluster(target_with_threshold)
    return ExplainResponse(explanation=explanation, source=source)


@app.get("/evaluation", response_model=EvaluationResponse, tags=["evaluation"])
def get_evaluation() -> EvaluationResponse:
    """Return evaluation metrics from data/eval_results.json (generates if missing)."""
    results = _ensure_evaluation_exists()
    return EvaluationResponse(**results)


@app.post("/load-demo", response_model=LoadDemoResponse, tags=["evaluation"])
def load_demo() -> LoadDemoResponse:
    """Load the generated demo dataset listed in data/ground_truth.json into storage."""
    if not config.GROUND_TRUTH_PATH.exists():
        from eval.make_variants import generate_dataset

        generate_dataset()

    ground_truth = json.loads(config.GROUND_TRUTH_PATH.read_text(encoding="utf-8"))
    existing = {row["filename"] for row in storage.list_images()}

    loaded = 0
    skipped = 0
    errors = 0

    for rel_path, meta in ground_truth.items():
        file_path = config.DATA_DIR / rel_path
        filename = Path(rel_path).name
        if filename in existing:
            skipped += 1
            continue
        if storage.count_images() >= config.MAX_STORED_IMAGES:
            break
        hashes = compute_hashes(file_path, hash_size=config.HASH_SIZE, filename=filename)
        if hashes.get("error"):
            errors += 1
        hashes["url"] = _static_url_for_path(file_path)
        hashes["source"] = f"demo:{meta.get('edit_type', 'unknown')}"
        storage.upsert_image(hashes)
        loaded += 1

    return LoadDemoResponse(
        loaded=loaded,
        skipped_existing=skipped,
        errors=errors,
        total_stored=storage.count_images(),
    )


@app.post("/reset", response_model=ResetResponse, tags=["system"])
def reset_storage(
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
) -> ResetResponse:
    """Clear stored image records, explanation cache, and uploaded files (admin-protected)."""
    if not config.ADMIN_TOKEN:
        raise HTTPException(
            status_code=503,
            detail="Reset endpoint is disabled because ADMIN_TOKEN is not configured.",
        )
    if not x_admin_token or not hmac.compare_digest(x_admin_token, config.ADMIN_TOKEN):
        raise HTTPException(status_code=403, detail="Invalid or missing X-Admin-Token.")

    deleted_uploads = 0
    if config.UPLOADS_DIR.exists():
        for item in config.UPLOADS_DIR.iterdir():
            if item.is_file():
                item.unlink()
                deleted_uploads += 1

    storage.clear_images()
    clear_explain_cache()
    logger.info("Storage reset completed", extra={"deleted_uploads": deleted_uploads})
    return ResetResponse(status="reset", deleted_uploads=deleted_uploads, stored_images=0)
