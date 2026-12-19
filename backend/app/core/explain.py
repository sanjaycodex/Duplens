"""Forensic explanation generator using Groq LLM with deterministic template fallback.

Hashes always decide matches; this module only explains the numeric/hash evidence.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from groq import Groq
from PIL import Image, UnidentifiedImageError

from app import config

logger = logging.getLogger(__name__)

# In-memory cache keyed by (kind, target_key, threshold, has_key) -> (explanation, source).
_EXPLAIN_CACHE: dict[tuple[str, str, float, bool], tuple[str, str]] = {}

_SYSTEM_PROMPT = (
    "You are a digital forensics assistant explaining image similarity metrics to an investigator. "
    "Hashes decide matches; you only explain. "
    "Perceptual hashes ignore color and are tolerant to scaling and compression. "
    "Never use the word 'identical' unless exact_match is true (SHA-256 equal). "
    "Describe any possible edits strictly as hypotheses using wording such as 'could be' or 'consistent with'. "
    "Do not invent facts beyond the numbers and file metadata provided. "
    "Be concise, objective, and stick strictly to the supplied measurements."
)


def clear_explain_cache() -> None:
    """Clear the in-memory explanation cache."""
    _EXPLAIN_CACHE.clear()


def _file_format(filename: str | None, fallback: str | None = None) -> str:
    if fallback:
        return str(fallback).upper()
    if not filename:
        return "unknown"
    suffix = Path(filename).suffix.lstrip(".").upper()
    return suffix or "unknown"


def _inspect_image_mode_and_format(path: str | Path | None) -> tuple[str | None, str | None]:
    """Read image color mode (e.g. 'L', 'RGB', 'RGBA') and format without loading pixels."""
    if not path:
        return None, None
    p = Path(path)
    if not p.exists():
        return None, None
    try:
        with Image.open(p) as img:
            return img.mode, (img.format or "").upper() or None
    except (UnidentifiedImageError, OSError, ValueError):
        return None, None


def _color_label(mode: str | None) -> str:
    if not mode:
        return "unknown"
    if mode in ("L", "1", "LA", "I", "F"):
        return f"grayscale ({mode})"
    return f"color ({mode})"


def explain_pair_template(
    filename_a: str,
    filename_b: str,
    exact_match: bool,
    phash_distance: int | None,
    dhash_distance: int | None,
    combined_distance: float | None,
    similarity_score: float,
    threshold: float = config.DEFAULT_THRESHOLD,
    color_mode_a: str | None = None,
    color_mode_b: str | None = None,
    linked: bool | None = None,
) -> str:
    """Return a deterministic template explanation for a pair of images."""
    if exact_match:
        return (
            f"Exact duplicate (SHA-256 match): '{filename_a}' and '{filename_b}' share the same "
            f"SHA-256 cryptographic digest (score: {similarity_score:.2f}/100, match_method: sha256). "
            f"Hashes decide matches; these are byte-for-byte identical files under different names or paths."
        )

    if combined_distance is None or phash_distance is None or dhash_distance is None:
        return (
            f"Incomparable pair: perceptual hashes are unavailable for "
            f"'{filename_a}' and/or '{filename_b}' (could be a corrupt or non-image file). "
            f"Hashes decide matches; verify the files directly."
        )

    relation = "within threshold (near-duplicate candidate)" if combined_distance < threshold else "above threshold (not directly linked)"
    if linked is False:
        relation = "above threshold (indirect match linked through other files)"

    color_note = ""
    if color_mode_a and color_mode_b and color_mode_a != color_mode_b:
        color_note = (
            f" Color mode differs ({_color_label(color_mode_a)} vs. {_color_label(color_mode_b)}); "
            f"perceptual hashes ignore color and are tolerant to scaling and compression."
        )
    else:
        color_note = " Note that perceptual hashes ignore color and are tolerant to scaling and compression."

    return (
        f"Look-alike pair ({relation}): '{filename_a}' and '{filename_b}' have "
        f"exact_match=false, pHash distance={phash_distance}, dHash distance={dhash_distance}, "
        f"combined distance={combined_distance:.2f} vs. threshold={threshold:.2f}, "
        f"perceptual look-alike score={min(99.0, similarity_score):.2f}/99. "
        f"Differences could be consistent with recompression, resizing, or color/format conversion.{color_note} "
        f"Hashes decide matches; this note only explains the numbers—verify visually before drawing conclusions."
    )


def explain_cluster_template(cluster_data: dict[str, Any]) -> str:
    """Return a deterministic template case-note paragraph for a cluster."""
    cluster_id = cluster_data.get("cluster_id", "?")
    cluster_type = cluster_data.get("cluster_type", "near-duplicate")
    size = cluster_data.get("size", 0)
    members = cluster_data.get("members", [])
    threshold = float(cluster_data.get("threshold", config.DEFAULT_THRESHOLD))
    pairwise = cluster_data.get("pairwise_scores", [])
    scores = [float(p["similarity_score"]) for p in pairwise if p.get("similarity_score") is not None]
    cohesion = cluster_data.get("cohesion", "tight")
    directly_linked_fraction = cluster_data.get("directly_linked_fraction")
    distinct_count = cluster_data.get("distinct_file_count")
    sub_groups = cluster_data.get("sub_groups") or []
    exact_groups_count = sum(1 for g in sub_groups if len(g) >= 2)

    sample_names = ", ".join(str(m) for m in members[:4])
    if len(members) > 4:
        sample_names += f", and {len(members) - 4} more"

    if cluster_type == "exact":
        return (
            f"Cluster #{cluster_id} groups {size} exact-duplicate files ({sample_names}) "
            f"sharing the same SHA-256 cryptographic digest (score: 100.00/100). "
            f"Hashes decide matches; these are byte-for-byte identical copies."
        )

    min_score = min(scores) if scores else 0.0
    max_score = max(scores) if scores else 0.0
    if cluster_type == "mixed":
        type_desc = (
            f"mixed cluster ({exact_groups_count} exact SHA-256 sub-group(s), "
            f"{distinct_count if distinct_count is not None else '?'} distinct byte-level files)"
        )
    else:
        type_desc = "near-duplicate cluster (no byte-identical pairs)"

    cohesion_note = ""
    if directly_linked_fraction is not None:
        cohesion_note = (
            f" Cohesion is '{cohesion}' ({directly_linked_fraction * 100:.0f}% of pairs are directly linked "
            f"under threshold {threshold:.2f})."
        )

    return (
        f"Cluster #{cluster_id} is a {type_desc} containing {size} files ({sample_names}), "
        f"with pairwise scores ranging from {min_score:.2f} to {max_score:.2f}.{cohesion_note} "
        f"Differences could be consistent with recompression, resizing, or cropping, and perceptual hashes "
        f"ignore color and are tolerant to scaling and compression. "
        f"Hashes decide matches; this note only explains the metrics—confirm visually before drawing conclusions."
    )


def _call_groq(user_prompt: str, client: Any | None = None) -> str | None:
    """Invoke Groq chat completions with strict timeout, temperature, and token limits."""
    api_key = config.GROQ_API_KEY
    if client is None and not api_key:
        return None

    groq_client = client if client is not None else Groq(api_key=api_key, timeout=8.0)
    try:
        kwargs: dict[str, Any] = {
            "model": config.GROQ_MODEL,
            "temperature": 0.2,
            "max_tokens": 600,
            "timeout": 8.0,
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
        }
        if "gpt-oss" in config.GROQ_MODEL.lower():
            kwargs["reasoning_effort"] = "low"
        response = groq_client.chat.completions.create(**kwargs)
        content = response.choices[0].message.content if response.choices else None
        return content.strip() if content and content.strip() else None
    except Exception as exc:
        logger.warning("Groq explanation call failed (%s); falling back to template.", type(exc).__name__)
        return None


def explain_pair(
    pair_data: dict[str, Any],
    client: Any | None = None,
) -> tuple[str, str]:
    """Generate a 2-3 sentence investigator note for a pair of images.

    Returns ``(explanation, source)`` where ``source`` is ``"groq"`` or ``"template"``.
    Results are cached in memory by pair filenames + threshold.
    """
    filename_a = str(pair_data.get("a") or pair_data.get("filename_a") or "")
    filename_b = str(pair_data.get("b") or pair_data.get("filename_b") or "")
    threshold = float(pair_data.get("threshold", config.DEFAULT_THRESHOLD))
    has_key = bool(config.GROQ_API_KEY) or client is not None

    sorted_names = tuple(sorted((filename_a, filename_b)))
    cache_key = ("pair", f"{sorted_names[0]}::{sorted_names[1]}", round(threshold, 4), has_key)
    if cache_key in _EXPLAIN_CACHE:
        return _EXPLAIN_CACHE[cache_key]

    exact_match = bool(pair_data.get("exact_match", pair_data.get("sha256_equal", False)))
    phash_dist = pair_data.get("phash_distance")
    dhash_dist = pair_data.get("dhash_distance")
    combined_dist = pair_data.get("combined_distance")
    score = float(pair_data.get("similarity_score", 0.0))
    perceptual_sim = pair_data.get("perceptual_similarity")
    if perceptual_sim is None:
        perceptual_sim = min(99.0, score)

    mode_a = pair_data.get("color_mode_a")
    fmt_a = pair_data.get("format_a")
    if mode_a is None or fmt_a is None:
        det_mode_a, det_fmt_a = _inspect_image_mode_and_format(pair_data.get("path_a"))
        mode_a = mode_a or det_mode_a
        fmt_a = fmt_a or det_fmt_a

    mode_b = pair_data.get("color_mode_b")
    fmt_b = pair_data.get("format_b")
    if mode_b is None or fmt_b is None:
        det_mode_b, det_fmt_b = _inspect_image_mode_and_format(pair_data.get("path_b"))
        mode_b = mode_b or det_mode_b
        fmt_b = fmt_b or det_fmt_b

    color_mode_differs: bool | str = (
        (mode_a != mode_b) if (mode_a and mode_b) else "unknown"
    )

    facts = {
        "file_a": {
            "filename": filename_a,
            "format": _file_format(filename_a, fmt_a),
            "color_mode": _color_label(mode_a),
            "dimensions": f"{pair_data.get('width_a')}x{pair_data.get('height_a')}"
            if pair_data.get("width_a") and pair_data.get("height_a")
            else "unknown",
            "file_size_bytes": pair_data.get("file_size_a"),
        },
        "file_b": {
            "filename": filename_b,
            "format": _file_format(filename_b, fmt_b),
            "color_mode": _color_label(mode_b),
            "dimensions": f"{pair_data.get('width_b')}x{pair_data.get('height_b')}"
            if pair_data.get("width_b") and pair_data.get("height_b")
            else "unknown",
            "file_size_bytes": pair_data.get("file_size_b"),
        },
        "exact_match": exact_match,
        "sha256_equal": exact_match,
        "match_method": "sha256" if exact_match else "hash",
        "color_mode_differs": color_mode_differs,
        "phash_distance": phash_dist,
        "dhash_distance": dhash_dist,
        "combined_distance": combined_dist,
        "perceptual_similarity_0_to_99": perceptual_sim,
        "similarity_score_0_to_100": score,
        "clustering_threshold": threshold,
    }

    prompt = (
        "Write a 2-3 sentence plain-language forensic investigator note explaining this image pair. "
        "Important rules:\n"
        "- Hashes decide matches; you only explain.\n"
        "- Perceptual hashes ignore color and are tolerant to scaling and compression.\n"
        "- Never say the images are 'identical' unless exact_match is true.\n"
        "- Describe likely edits (e.g., recompression, resize, grayscale/color conversion, crop) only as hypotheses using 'could be' or 'consistent with'.\n"
        "- Do not invent facts beyond the numbers and metadata below.\n"
        "- If color_mode_differs is true, explicitly note that difference.\n\n"
        f"Facts:\n{json.dumps(facts, indent=2)}"
    )

    groq_text = _call_groq(prompt, client=client)
    if groq_text is not None:
        result = (groq_text, "groq")
    else:
        result = (
            explain_pair_template(
                filename_a=filename_a,
                filename_b=filename_b,
                exact_match=exact_match,
                phash_distance=phash_dist,
                dhash_distance=dhash_dist,
                combined_distance=combined_dist,
                similarity_score=score,
                threshold=threshold,
                color_mode_a=mode_a,
                color_mode_b=mode_b,
                linked=pair_data.get("linked"),
            ),
            "template",
        )

    _EXPLAIN_CACHE[cache_key] = result
    return result


def explain_cluster(
    cluster_data: dict[str, Any],
    client: Any | None = None,
) -> tuple[str, str]:
    """Generate a short case-note paragraph for a duplicate/near-duplicate cluster.

    Returns ``(explanation, source)`` where ``source`` is ``"groq"`` or ``"template"``.
    Results are cached in memory by cluster_id + member signature + threshold.
    """
    cluster_id = cluster_data.get("cluster_id", 0)
    threshold = float(cluster_data.get("threshold", config.DEFAULT_THRESHOLD))
    members = sorted(str(m) for m in cluster_data.get("members", []))
    has_key = bool(config.GROQ_API_KEY) or client is not None

    cache_key = (
        "cluster",
        f"{cluster_id}::{'|'.join(members)}",
        round(threshold, 4),
        has_key,
    )
    if cache_key in _EXPLAIN_CACHE:
        return _EXPLAIN_CACHE[cache_key]

    pairwise = cluster_data.get("pairwise_scores", [])
    scores = [float(p["similarity_score"]) for p in pairwise if p.get("similarity_score") is not None]
    member_records = cluster_data.get("member_records", [])
    exact_match_cluster = cluster_data.get("cluster_type") == "exact"

    member_facts = []
    modes_seen: set[str] = set()
    for rec in member_records:
        mode = rec.get("color_mode")
        fmt = rec.get("format")
        if mode is None or fmt is None:
            det_mode, det_fmt = _inspect_image_mode_and_format(rec.get("path"))
            mode = mode or det_mode
            fmt = fmt or det_fmt
        if mode:
            modes_seen.add(mode)
        member_facts.append(
            {
                "filename": rec.get("filename"),
                "format": _file_format(rec.get("filename"), fmt),
                "color_mode": _color_label(mode),
                "dimensions": f"{rec.get('width')}x{rec.get('height')}"
                if rec.get("width") and rec.get("height")
                else "unknown",
                "file_size_bytes": rec.get("file_size"),
            }
        )

    pair_distance_summary = [
        {
            "a": p.get("a"),
            "b": p.get("b"),
            "exact_match": p.get("exact_match"),
            "linked": p.get("linked"),
            "combined_distance": p.get("combined_distance"),
            "phash_distance": p.get("phash_distance"),
            "dhash_distance": p.get("dhash_distance"),
        }
        for p in pairwise[:15]
    ]

    facts = {
        "cluster_id": cluster_id,
        "cluster_type": cluster_data.get("cluster_type"),
        "exact_match": exact_match_cluster,
        "size": cluster_data.get("size", len(members)),
        "distinct_file_count": cluster_data.get("distinct_file_count"),
        "sub_groups": cluster_data.get("sub_groups"),
        "cohesion": cluster_data.get("cohesion"),
        "directly_linked_fraction": cluster_data.get("directly_linked_fraction"),
        "weakest_link": cluster_data.get("weakest_link"),
        "color_mode_differs": len(modes_seen) > 1 if modes_seen else "unknown",
        "threshold": threshold,
        "min_similarity_score": round(min(scores), 2) if scores else None,
        "max_similarity_score": round(max(scores), 2) if scores else None,
        "avg_similarity_score": round(sum(scores) / len(scores), 2) if scores else None,
        "members": member_facts or [{"filename": m} for m in members],
        "pair_distances_sample": pair_distance_summary,
    }

    prompt = (
        "Write one short forensic case-note paragraph summarizing this cluster of images. "
        "Important rules:\n"
        "- Hashes decide matches; you only explain.\n"
        "- Perceptual hashes ignore color and are tolerant to scaling and compression.\n"
        "- Never say the images are 'identical' unless exact_match is true (cluster_type == 'exact'). "
        "For 'mixed' clusters, note that some sub-groups share identical SHA-256 digests while other files differ.\n"
        "- Describe likely edits (e.g., recompression, resizing, color conversion) only as hypotheses using 'could be' or 'consistent with'.\n"
        "- Do not invent facts beyond the numbers and metadata below.\n"
        "- If cohesion is 'chained', mention that some pairs are linked indirectly through neighbors.\n\n"
        f"Cluster facts:\n{json.dumps(facts, indent=2)}"
    )

    groq_text = _call_groq(prompt, client=client)
    if groq_text is not None:
        result = (groq_text, "groq")
    else:
        result = (explain_cluster_template(cluster_data), "template")

    _EXPLAIN_CACHE[cache_key] = result
    return result
