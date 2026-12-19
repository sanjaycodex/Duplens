"""Integration tests for dataset generation and evaluation."""

from __future__ import annotations

import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import EVAL_RESULTS_PATH, GROUND_TRUTH_PATH
from eval.evaluate import run_evaluation
from eval.make_variants import generate_dataset


def test_evaluation_pipeline_runs_and_beats_sha256_baseline() -> None:
    if not GROUND_TRUTH_PATH.exists():
        generate_dataset()

    results = run_evaluation(output_path=EVAL_RESULTS_PATH)
    assert EVAL_RESULTS_PATH.exists()

    saved = json.loads(EVAL_RESULTS_PATH.read_text(encoding="utf-8"))
    assert "overall" in saved
    assert "baseline_sha256" in saved
    assert "per_edit_type" in saved
    assert "threshold_sweep" in saved
    assert len(saved["threshold_sweep"]) > 0

    # Perceptual hashing should substantially improve recall over SHA-256 alone.
    assert results["overall"]["recall"] > results["baseline_sha256"]["recall"]
    assert results["overall"]["f1"] > results["baseline_sha256"]["f1"]
    assert results["per_edit_type"]["exact_copy_renamed"]["detection_rate"] == 1.0
