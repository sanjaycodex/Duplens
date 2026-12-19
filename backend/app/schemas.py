"""Pydantic request/response schemas for the DupLens API."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Health check response payload."""

    status: str = "ok"
    version: str = "0.1.0"
    stored_images: int = 0


class ImageRecord(BaseModel):
    """Stored image metadata and computed hashes."""

    id: int | None = None
    filename: str
    path: str
    url: str | None = None
    source: str = "upload"
    sha256: str | None = None
    phash_hex: str | None = None
    dhash_hex: str | None = None
    width: int | None = None
    height: int | None = None
    file_size: int | None = None
    error: str | None = None
    created_at: str | None = None


class UploadResponse(BaseModel):
    """Response returned by POST /upload."""

    count: int
    images: list[ImageRecord]


class PairwiseScore(BaseModel):
    """Pairwise comparison metrics inside a cluster."""

    a: str
    b: str
    linked: bool
    link_type: str | None = None
    link_path: list[str] = Field(default_factory=list)
    exact_match: bool
    sha256_equal: bool | None = None
    match_method: str | None = None
    perceptual_similarity: float | None = None
    phash_distance: int | None = None
    dhash_distance: int | None = None
    combined_distance: float | None = None
    similarity_score: float


class WeakestLink(BaseModel):
    """Bottleneck edge and largest direct pair distance inside a cluster."""

    a: str
    b: str
    combined_distance: float | None = None
    phash_distance: int | None = None
    dhash_distance: int | None = None
    max_direct_distance: float | None = None
    max_direct_a: str | None = None
    max_direct_b: str | None = None


class ClusterResponseItem(BaseModel):
    """A single duplicate or near-duplicate cluster."""

    cluster_id: int
    cluster_type: str = Field(..., description='"exact", "near-duplicate", or "mixed"')
    size: int
    members: list[str]
    member_records: list[ImageRecord]
    pairwise_scores: list[PairwiseScore]
    sub_groups: list[list[str]] = Field(default_factory=list)
    distinct_file_count: int | None = None
    directly_linked_fraction: float | None = None
    weakest_link: WeakestLink | None = None
    cohesion: str | None = Field(default=None, description='"tight" or "chained"')
    cluster_mode: str | None = None


class ClustersResponse(BaseModel):
    """Response returned by GET /clusters."""

    threshold: float
    cluster_mode: str = "connected"
    total_images: int
    total_clusters: int
    clusters: list[ClusterResponseItem]


class PairResponse(BaseModel):
    """Detailed comparison between two stored images."""

    a: str
    b: str
    sha256_equal: bool
    exact_match: bool | None = None
    match_method: str | None = None
    perceptual_similarity: float | None = None
    phash_distance: int | None = None
    dhash_distance: int | None = None
    combined_distance: float | None = None
    similarity_score: float
    threshold: float
    linked: bool | None = None
    link_type: str | None = None
    link_path: list[str] = Field(default_factory=list)
    explanation: str


class ExplainResponse(BaseModel):
    """Response returned by GET /pair/explain and GET /cluster/explain."""

    explanation: str
    source: str = Field(..., description='"groq" or "template"')


class LoadDemoResponse(BaseModel):
    """Response returned by POST /load-demo."""

    loaded: int
    skipped_existing: int
    errors: int
    total_stored: int


class ResetResponse(BaseModel):
    """Response returned by POST /reset."""

    status: str = "reset"
    deleted_uploads: int
    stored_images: int = 0


class EvaluationResponse(BaseModel):
    """Evaluation report loaded from data/eval_results.json."""

    dataset: dict[str, Any]
    default_threshold: float
    cluster_mode: str | None = "connected"
    weights: dict[str, float]
    overall: dict[str, Any]
    baseline_sha256: dict[str, Any]
    per_edit_type: dict[str, Any]
    missed_variants: list[dict[str, str]] = Field(default_factory=list)
    threshold_sweep: list[dict[str, Any]]
