"""Unit tests for cryptographic and perceptual hashing."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from PIL import Image, ImageDraw

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.hashing import compute_dhash, compute_hashes, compute_phash, hamming, sha256_file
from app.core.similarity import similarity_score


def _create_sample_image(path: Path, bg: tuple[int, int, int] = (20, 80, 160)) -> Path:
    img = Image.new("RGB", (200, 160), color=bg)
    draw = ImageDraw.Draw(img)
    draw.rectangle([20, 20, 100, 90], fill=(240, 200, 40))
    draw.ellipse([90, 60, 180, 145], fill=(220, 60, 80))
    img.save(path, format="PNG")
    return path


def test_exact_copy_matches_sha256_and_scores_100(tmp_path: Path) -> None:
    orig = _create_sample_image(tmp_path / "orig.png")
    copy = tmp_path / "renamed_copy.png"
    shutil.copy2(orig, copy)

    assert sha256_file(orig) == sha256_file(copy)

    ph_a, ph_a_hex = compute_phash(orig)
    ph_b, ph_b_hex = compute_phash(copy)
    dh_a, dh_a_hex = compute_dhash(orig)
    dh_b, dh_b_hex = compute_dhash(copy)

    assert hamming(ph_a, ph_b) == 0
    assert hamming(ph_a_hex, ph_b_hex) == 0
    assert hamming(dh_a, dh_b) == 0
    assert hamming(dh_a_hex, dh_b_hex) == 0

    score = similarity_score(
        ph_a, ph_b, dh_a, dh_b, sha256_a=sha256_file(orig), sha256_b=sha256_file(copy)
    )
    assert score == 100.0


def test_corrupt_file_does_not_crash(tmp_path: Path) -> None:
    bad_file = tmp_path / "not_an_image.png"
    bad_file.write_bytes(b"this is definitely not valid image data")

    rec = compute_hashes(bad_file)
    assert rec["error"] is not None
    assert rec["sha256"] is not None
    assert rec["phash"] is None
    assert rec["dhash"] is None


def test_missing_file_returns_error_entry(tmp_path: Path) -> None:
    rec = compute_hashes(tmp_path / "does_not_exist.png")
    assert rec["error"] is not None
    assert rec["sha256"] is None
