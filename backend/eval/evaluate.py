"""Evaluate DupLens duplicate/near-duplicate clustering against ground truth.

Run from ``duplens/backend``:
    python eval/evaluate.py
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from itertools import combinations
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import (  # noqa: E402
    DATA_DIR,
    DEFAULT_THRESHOLD,
    DHASH_WEIGHT,
    EVAL_RESULTS_PATH,
    GROUND_TRUTH_PATH,
    HASH_SIZE,
    PHASH_WEIGHT,
)
from app.core.cluster import find_clusters  # noqa: E402
from app.core.hashing import compute_hashes  # noqa: E402

SWEEP_THRESHOLDS: list[float] = [4.0, 6.0, 8.0, 10.0, 12.0, 14.0, 16.0, 18.0, 20.0, 22.0, 24.0]
THRESHOLD_SWEEP_PATH: Path = Path(__file__).resolve().parent / "threshold_sweep.json"
RESULTS_CURRENT_PATH: Path = Path(__file__).resolve().parent / "results_current.json"


def _pair_key(a: str, b: str) -> tuple[str, str]:
    return (a, b) if a < b else (b, a)


def _clusters_to_pairs(clusters: list[dict[str, Any]]) -> set[tuple[str, str]]:
    """Expand clusters into the set of all intra-cluster unordered filename pairs."""
    pairs: set[tuple[str, str]] = set()
    for cluster in clusters:
        members = cluster["members"]
        for a, b in combinations(members, 2):
            pairs.add(_pair_key(a, b))
    return pairs


def _compute_metrics(
    predicted_pairs: set[tuple[str, str]],
    true_pairs: set[tuple[str, str]],
    total_pairs: int,
) -> dict[str, Any]:
    tp = len(predicted_pairs & true_pairs)
    fp = len(predicted_pairs - true_pairs)
    fn = len(true_pairs - predicted_pairs)
    tn = total_pairs - tp - fp - fn

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "false_positives": fp,
    }


def _sha256_baseline_pairs(records: list[dict[str, Any]]) -> set[tuple[str, str]]:
    """Predict positive pairs solely when two files share an identical SHA-256."""
    by_digest: dict[str, list[str]] = defaultdict(list)
    for rec in records:
        if rec.get("sha256"):
            by_digest[rec["sha256"]].append(rec["filename"])

    pairs: set[tuple[str, str]] = set()
    for names in by_digest.values():
        if len(names) >= 2:
            for a, b in combinations(names, 2):
                pairs.add(_pair_key(a, b))
    return pairs


def _per_edit_detection(
    predicted_pairs: set[tuple[str, str]],
    meta_by_filename: dict[str, dict[str, str]],
) -> dict[str, dict[str, Any]]:
    """Compute detection rate per edit type (variant clustered with its base image)."""
    base_by_id: dict[str, str] = {}
    for fname, meta in meta_by_filename.items():
        if meta["edit_type"] == "base":
            base_by_id[meta["base_id"]] = fname

    totals: dict[str, int] = defaultdict(int)
    detected: dict[str, int] = defaultdict(int)

    for fname, meta in meta_by_filename.items():
        edit_type = meta["edit_type"]
        if edit_type in ("base", "decoy"):
            continue
        base_fname = base_by_id.get(meta["base_id"])
        if not base_fname:
            continue
        totals[edit_type] += 1
        if _pair_key(base_fname, fname) in predicted_pairs:
            detected[edit_type] += 1

    report: dict[str, dict[str, Any]] = {}
    for edit_type in sorted(totals):
        n_total = totals[edit_type]
        n_det = detected[edit_type]
        report[edit_type] = {
            "detected": n_det,
            "total": n_total,
            "detection_rate": round(n_det / n_total, 4) if n_total else 0.0,
        }
    return report


def _missed_variants(
    predicted_pairs: set[tuple[str, str]],
    meta_by_filename: dict[str, dict[str, str]],
) -> list[dict[str, str]]:
    """Return list of variant files not clustered with their base image."""
    base_by_id: dict[str, str] = {}
    for fname, meta in meta_by_filename.items():
        if meta["edit_type"] == "base":
            base_by_id[meta["base_id"]] = fname

    missed: list[dict[str, str]] = []
    for fname in sorted(meta_by_filename):
        meta = meta_by_filename[fname]
        edit_type = meta["edit_type"]
        if edit_type in ("base", "decoy"):
            continue
        base_fname = base_by_id.get(meta["base_id"])
        if not base_fname:
            continue
        if _pair_key(base_fname, fname) not in predicted_pairs:
            missed.append({"filename": fname, "base_id": meta["base_id"], "edit_type": edit_type})
    return missed


def run_evaluation(
    threshold: float = DEFAULT_THRESHOLD,
    ground_truth_path: Path = GROUND_TRUTH_PATH,
    output_path: Path = EVAL_RESULTS_PATH,
    cluster_mode: str = "connected",
    save_eval_artifacts: bool = True,
) -> dict[str, Any]:
    """Run the full DupLens pipeline on the test dataset and save eval results."""
    if not ground_truth_path.exists():
        raise FileNotFoundError(
            f"Ground truth not found at {ground_truth_path}. Run eval/make_variants.py first."
        )

    ground_truth: dict[str, dict[str, str]] = json.loads(ground_truth_path.read_text(encoding="utf-8"))
    records: list[dict[str, Any]] = []
    meta_by_filename: dict[str, dict[str, str]] = {}

    for rel_path, meta in sorted(ground_truth.items()):
        full_path = DATA_DIR / rel_path
        filename = Path(rel_path).name
        rec = compute_hashes(full_path, hash_size=HASH_SIZE, filename=filename)
        records.append(rec)
        meta_by_filename[filename] = meta

    # Ground-truth positive pairs: any two files sharing the same base_id.
    by_base_id: dict[str, list[str]] = defaultdict(list)
    for fname, meta in meta_by_filename.items():
        by_base_id[meta["base_id"]].append(fname)

    true_pairs: set[tuple[str, str]] = set()
    for names in by_base_id.values():
        if len(names) >= 2:
            for a, b in combinations(names, 2):
                true_pairs.add(_pair_key(a, b))

    n_files = len(records)
    total_pairs = n_files * (n_files - 1) // 2

    # SHA-256-only baseline.
    baseline_pairs = _sha256_baseline_pairs(records)
    baseline_metrics = _compute_metrics(baseline_pairs, true_pairs, total_pairs)

    # Full perceptual + cryptographic pipeline at default threshold.
    clusters = find_clusters(
        records,
        threshold=threshold,
        phash_weight=PHASH_WEIGHT,
        dhash_weight=DHASH_WEIGHT,
        hash_size=HASH_SIZE,
        cluster_mode=cluster_mode,
    )
    pred_pairs = _clusters_to_pairs(clusters)
    overall_metrics = _compute_metrics(pred_pairs, true_pairs, total_pairs)
    overall_metrics["clusters_found"] = len(clusters)

    per_edit = _per_edit_detection(pred_pairs, meta_by_filename)
    missed = _missed_variants(pred_pairs, meta_by_filename)

    # Check decoy isolation (any predicted pair involving a decoy is a false positive).
    decoy_names = {fname for fname, meta in meta_by_filename.items() if meta["edit_type"] == "decoy"}
    decoy_fps = sum(1 for a, b in pred_pairs if a in decoy_names or b in decoy_names)
    overall_metrics["decoy_false_positives"] = decoy_fps

    # Threshold sweep for PR curve plotting.
    sweep: list[dict[str, Any]] = []
    for t in SWEEP_THRESHOLDS:
        t_clusters = find_clusters(
            records,
            threshold=t,
            phash_weight=PHASH_WEIGHT,
            dhash_weight=DHASH_WEIGHT,
            hash_size=HASH_SIZE,
            cluster_mode=cluster_mode,
        )
        t_pairs = _clusters_to_pairs(t_clusters)
        t_metrics = _compute_metrics(t_pairs, true_pairs, total_pairs)
        t_decoy_fps = sum(1 for a, b in t_pairs if a in decoy_names or b in decoy_names)
        sweep.append(
            {
                "threshold": t,
                "precision": t_metrics["precision"],
                "recall": t_metrics["recall"],
                "f1": t_metrics["f1"],
                "tp": t_metrics["tp"],
                "fp": t_metrics["fp"],
                "fn": t_metrics["fn"],
                "false_positives": t_metrics["false_positives"],
                "decoy_false_positives": t_decoy_fps,
                "clusters_found": len(t_clusters),
            }
        )

    n_base = sum(1 for m in meta_by_filename.values() if m["edit_type"] == "base")
    n_decoy = len(decoy_names)
    n_errors = sum(1 for r in records if r.get("error"))

    results: dict[str, Any] = {
        "dataset": {
            "source": str(ground_truth_path.name),
            "total_files": n_files,
            "base_images": n_base,
            "variants": n_files - n_base - n_decoy,
            "decoys": n_decoy,
            "hash_errors": n_errors,
            "total_pairs": total_pairs,
            "positive_pairs": len(true_pairs),
        },
        "default_threshold": threshold,
        "cluster_mode": cluster_mode,
        "weights": {"phash": PHASH_WEIGHT, "dhash": DHASH_WEIGHT},
        "overall": overall_metrics,
        "baseline_sha256": baseline_metrics,
        "per_edit_type": per_edit,
        "missed_variants": missed,
        "threshold_sweep": sweep,
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(results, indent=2), encoding="utf-8")

    if save_eval_artifacts:
        RESULTS_CURRENT_PATH.write_text(json.dumps(results, indent=2), encoding="utf-8")
        THRESHOLD_SWEEP_PATH.write_text(json.dumps(sweep, indent=2), encoding="utf-8")

    return results


def print_summary(results: dict[str, Any]) -> None:
    """Print a readable summary of the evaluation results."""
    ds = results["dataset"]
    ov = results["overall"]
    bl = results["baseline_sha256"]

    print("=== DupLens Evaluation Summary ===")
    print(
        f"Dataset: {ds['total_files']} files ({ds['base_images']} base, "
        f"{ds['variants']} variants, {ds['decoys']} decoys) | "
        f"{ds['positive_pairs']}/{ds['total_pairs']} positive pairs"
    )
    print(
        f"Threshold: {results['default_threshold']} "
        f"(weights: pHash={results['weights']['phash']}, dHash={results['weights']['dhash']})"
    )
    print()
    print(f"{'Method':<22} {'Precision':>10} {'Recall':>10} {'F1':>10} {'FP':>8}")
    print("-" * 64)
    print(
        f"{'SHA-256 baseline':<22} {bl['precision']:>10.4f} {bl['recall']:>10.4f} "
        f"{bl['f1']:>10.4f} {bl['false_positives']:>8d}"
    )
    print(
        f"{'DupLens (pHash+dHash)':<22} {ov['precision']:>10.4f} {ov['recall']:>10.4f} "
        f"{ov['f1']:>10.4f} {ov['false_positives']:>8d}"
    )
    print(f"\nClusters found: {ov['clusters_found']} | Decoy FPs: {ov['decoy_false_positives']}")

    print("\nPer-edit-type detection rate:")
    for edit_type, stats in results["per_edit_type"].items():
        print(
            f"  {edit_type:<20} {stats['detected']:>3d}/{stats['total']:<3d} "
            f"({stats['detection_rate'] * 100:5.1f}%)"
        )

    print("\nThreshold sweep:")
    print(f"  {'Thresh':>6} {'Precision':>10} {'Recall':>10} {'F1':>10} {'FP':>8}")
    for row in results["threshold_sweep"]:
        print(
            f"  {row['threshold']:>6.1f} {row['precision']:>10.4f} {row['recall']:>10.4f} "
            f"{row['f1']:>10.4f} {row['false_positives']:>8d}"
        )


if __name__ == "__main__":
    eval_results = run_evaluation()
    print_summary(eval_results)
    print(f"\nSaved evaluation report to: {EVAL_RESULTS_PATH}")
