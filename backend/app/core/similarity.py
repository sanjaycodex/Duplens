"""Similarity scoring combining pHash and dHash Hamming distances."""

from __future__ import annotations

from typing import Any

import imagehash

from app.config import DHASH_WEIGHT, HASH_SIZE, PHASH_WEIGHT
from app.core.hashing import hamming


def combined_distance(
    phash_dist: int,
    dhash_dist: int,
    phash_weight: float = PHASH_WEIGHT,
    dhash_weight: float = DHASH_WEIGHT,
) -> float:
    """Compute a weighted combination of pHash and dHash Hamming distances.

    Formula:
        ``D = w_p * d_phash + w_d * d_dhash``

    where weights are normalized so ``w_p + w_d == 1.0`` (default ``0.6`` for
    pHash and ``0.4`` for dHash). The resulting distance lies in ``[0, N]``
    where ``N = hash_size * hash_size`` (64 for default 8x8 hashes).
    """
    total_weight = phash_weight + dhash_weight
    if total_weight <= 0:
        raise ValueError("Sum of phash_weight and dhash_weight must be positive.")
    norm_p = phash_weight / total_weight
    norm_d = dhash_weight / total_weight
    return norm_p * phash_dist + norm_d * dhash_dist


def similarity_score(
    phash_a: imagehash.ImageHash | str | None,
    phash_b: imagehash.ImageHash | str | None,
    dhash_a: imagehash.ImageHash | str | None,
    dhash_b: imagehash.ImageHash | str | None,
    sha256_a: str | None = None,
    sha256_b: str | None = None,
    phash_weight: float = PHASH_WEIGHT,
    dhash_weight: float = DHASH_WEIGHT,
    hash_size: int = HASH_SIZE,
) -> float:
    """Compute a visual similarity score in ``[0.0, 100.0]``.

    Formula:
        1. If ``sha256_a`` and ``sha256_b`` are both present and identical,
           return ``100.0`` (exact cryptographic duplicate).
        2. Otherwise, compute Hamming distances ``d_phash`` and ``d_dhash`` and
           the weighted combined distance:
               ``D = (w_p * d_phash + w_d * d_dhash) / (w_p + w_d)``
           with default ``w_p = 0.6`` and ``w_d = 0.4`` (giving slightly higher
           emphasis to pHash's frequency-domain robustness against resizing and
           JPEG recompression while retaining dHash's sensitivity to gradient and
           structural changes).
        3. Normalize to a 0–99 percentage for perceptual-only comparison:
               ``score = clamp((1 - D / (hash_size ** 2)) * 100, 0.0, 99.0)``
           ``100.0`` is strictly reserved for identical SHA-256 digests.

    Returns:
        Similarity score rounded to two decimal places (0.0 to 100.0, capped at 99.0 unless exact SHA-256 match).
    """
    if sha256_a and sha256_b and sha256_a == sha256_b:
        return 100.0

    if phash_a is None or phash_b is None or dhash_a is None or dhash_b is None:
        return 0.0

    max_bits = hash_size * hash_size
    d_p = hamming(phash_a, phash_b)
    d_d = hamming(dhash_a, dhash_b)
    dist = combined_distance(d_p, d_d, phash_weight=phash_weight, dhash_weight=dhash_weight)
    score = (1.0 - dist / max_bits) * 100.0
    return round(max(0.0, min(99.0, score)), 2)


def perceptual_similarity_score(
    phash_a: imagehash.ImageHash | str | None,
    phash_b: imagehash.ImageHash | str | None,
    dhash_a: imagehash.ImageHash | str | None,
    dhash_b: imagehash.ImageHash | str | None,
    phash_weight: float = PHASH_WEIGHT,
    dhash_weight: float = DHASH_WEIGHT,
    hash_size: int = HASH_SIZE,
) -> float:
    """Compute perceptual-only similarity in ``[0.0, 99.0]`` (never 100.0)."""
    if phash_a is None or phash_b is None or dhash_a is None or dhash_b is None:
        return 0.0
    max_bits = hash_size * hash_size
    d_p = hamming(phash_a, phash_b)
    d_d = hamming(dhash_a, dhash_b)
    dist = combined_distance(d_p, d_d, phash_weight=phash_weight, dhash_weight=dhash_weight)
    score = (1.0 - dist / max_bits) * 100.0
    return round(max(0.0, min(99.0, score)), 2)


def compare_records(
    rec_a: dict[str, Any],
    rec_b: dict[str, Any],
    phash_weight: float = PHASH_WEIGHT,
    dhash_weight: float = DHASH_WEIGHT,
    hash_size: int = HASH_SIZE,
) -> dict[str, Any]:
    """Compare two image hash records and return detailed similarity metrics."""
    sha_a = rec_a.get("sha256")
    sha_b = rec_b.get("sha256")
    exact_match = bool(sha_a and sha_b and sha_a == sha_b)

    phash_a = rec_a.get("phash") or rec_a.get("phash_hex")
    phash_b = rec_b.get("phash") or rec_b.get("phash_hex")
    dhash_a = rec_a.get("dhash") or rec_a.get("dhash_hex")
    dhash_b = rec_b.get("dhash") or rec_b.get("dhash_hex")

    if phash_a is not None and phash_b is not None and dhash_a is not None and dhash_b is not None:
        d_p: int | None = hamming(phash_a, phash_b)
        d_d: int | None = hamming(dhash_a, dhash_b)
        c_dist: float | None = round(
            combined_distance(d_p, d_d, phash_weight=phash_weight, dhash_weight=dhash_weight),
            3,
        )
    else:
        d_p = None
        d_d = None
        c_dist = 0.0 if exact_match else None

    score = similarity_score(
        phash_a,
        phash_b,
        dhash_a,
        dhash_b,
        sha256_a=sha_a,
        sha256_b=sha_b,
        phash_weight=phash_weight,
        dhash_weight=dhash_weight,
        hash_size=hash_size,
    )

    p_sim = perceptual_similarity_score(
        phash_a,
        phash_b,
        dhash_a,
        dhash_b,
        phash_weight=phash_weight,
        dhash_weight=dhash_weight,
        hash_size=hash_size,
    )

    return {
        "exact_match": exact_match,
        "sha256_equal": exact_match,
        "match_method": "sha256" if exact_match else "hash",
        "perceptual_similarity": p_sim,
        "phash_distance": d_p,
        "dhash_distance": d_d,
        "combined_distance": c_dist,
        "similarity_score": score,
    }
