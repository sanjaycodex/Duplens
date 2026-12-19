"""Unit tests for similarity clustering and classification."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from PIL import Image, ImageDraw

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.cluster import find_clusters
from app.core.explain import explain_pair_template
from app.core.hashing import compute_hashes
from app.core.similarity import compare_records


def _make_base_image(path: Path) -> Path:
    img = Image.new("RGB", (320, 240), color=(30, 60, 120))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 140, 320, 240], fill=(40, 150, 70))
    draw.ellipse([210, 25, 285, 100], fill=(250, 220, 60))
    draw.polygon([(40, 180), (120, 70), (200, 180)], fill=(190, 80, 60))
    img.save(path, format="PNG")
    return path


def _make_decoy_image(path: Path) -> Path:
    img = Image.new("RGB", (320, 240), color=(240, 230, 210))
    draw = ImageDraw.Draw(img)
    for i in range(0, 320, 40):
        draw.rectangle([i, 0, i + 20, 240], fill=(20, 20, 25) if (i // 40) % 2 == 0 else (200, 40, 120))
    draw.rectangle([0, 0, 320, 60], fill=(10, 10, 10))
    img.save(path, format="PNG")
    return path


def test_exact_cluster_classification(tmp_path: Path) -> None:
    orig = _make_base_image(tmp_path / "base.png")
    copy = tmp_path / "copy.png"
    shutil.copy2(orig, copy)

    records = [compute_hashes(orig), compute_hashes(copy)]
    clusters = find_clusters(records, threshold=12.0)

    assert len(clusters) == 1
    assert clusters[0]["cluster_type"] == "exact"
    assert set(clusters[0]["members"]) == {"base.png", "copy.png"}


def test_resized_and_recompressed_cluster_and_decoy_isolated(tmp_path: Path) -> None:
    base_path = _make_base_image(tmp_path / "base.png")
    resized_path = tmp_path / "resized.png"
    jpeg_path = tmp_path / "recompressed.jpg"
    decoy_path = _make_decoy_image(tmp_path / "decoy.png")

    with Image.open(base_path) as img:
        img.resize((160, 120), Image.Resampling.LANCZOS).save(resized_path, format="PNG")
        img.convert("RGB").save(jpeg_path, format="JPEG", quality=30)

    records = [
        compute_hashes(base_path),
        compute_hashes(resized_path),
        compute_hashes(jpeg_path),
        compute_hashes(decoy_path),
    ]
    clusters = find_clusters(records, threshold=12.0)

    assert len(clusters) == 1
    cluster = clusters[0]
    assert cluster["cluster_type"] == "near-duplicate"
    assert set(cluster["members"]) == {"base.png", "resized.png", "recompressed.jpg"}
    assert "decoy.png" not in cluster["members"]


def test_explain_stub_returns_template_string(tmp_path: Path) -> None:
    a = _make_base_image(tmp_path / "a.png")
    b = tmp_path / "b.png"
    shutil.copy2(a, b)
    rec_a, rec_b = compute_hashes(a), compute_hashes(b)
    metrics = compare_records(rec_a, rec_b)

    text = explain_pair_template(
        "a.png",
        "b.png",
        metrics["exact_match"],
        metrics["phash_distance"],
        metrics["dhash_distance"],
        metrics["combined_distance"],
        metrics["similarity_score"],
    )
    assert "Exact duplicate" in text
    assert "SHA-256" in text


def test_grayscale_and_recompressed_capped_at_99(tmp_path: Path) -> None:
    base_path = _make_base_image(tmp_path / "base.png")
    gray_path = tmp_path / "gray.png"
    with Image.open(base_path) as img:
        img.convert("L").save(gray_path, format="PNG")

    rec_base = compute_hashes(base_path)
    rec_gray = compute_hashes(gray_path)
    metrics = compare_records(rec_base, rec_gray)

    assert metrics["exact_match"] is False
    assert metrics["sha256_equal"] is False
    assert metrics["match_method"] == "hash"
    assert metrics["similarity_score"] <= 99.0
    assert metrics["perceptual_similarity"] <= 99.0


def test_mixed_cluster_classification_and_sub_groups(tmp_path: Path) -> None:
    base_path = _make_base_image(tmp_path / "base.png")
    copy_path = tmp_path / "copy.png"
    resized_path = tmp_path / "resized.png"
    shutil.copy2(base_path, copy_path)
    with Image.open(base_path) as img:
        img.resize((160, 120), Image.Resampling.LANCZOS).save(resized_path, format="PNG")

    records = [compute_hashes(base_path), compute_hashes(copy_path), compute_hashes(resized_path)]
    clusters = find_clusters(records, threshold=12.0)

    assert len(clusters) == 1
    cluster = clusters[0]
    assert cluster["cluster_type"] == "mixed"
    assert cluster["distinct_file_count"] == 2
    assert any(sorted(g) == ["base.png", "copy.png"] for g in cluster["sub_groups"])
    assert "directly_linked_fraction" in cluster
    assert cluster["cohesion"] in ("tight", "chained")
    assert cluster["weakest_link"] is not None


def test_chaining_metadata_and_average_linkage_mode() -> None:
    # A (0x0) -- B (0xFF -> 8 bits) -- C (0xFFFF -> 8 bits from B, 16 bits from A)
    # With threshold=10, A-B and B-C are linked, but A-C (dist 16) is NOT directly linked.
    records = [
        {"filename": "a.png", "sha256": "1" * 64, "phash_hex": "0000000000000000", "dhash_hex": "0000000000000000"},
        {"filename": "b.png", "sha256": "2" * 64, "phash_hex": "00000000000000ff", "dhash_hex": "00000000000000ff"},
        {"filename": "c.png", "sha256": "3" * 64, "phash_hex": "000000000000ffff", "dhash_hex": "000000000000ffff"},
    ]
    conn = find_clusters(records, threshold=10.0, cluster_mode="connected")
    assert len(conn) == 1
    assert conn[0]["cohesion"] == "chained"
    assert conn[0]["directly_linked_fraction"] == round(2 / 3, 4)
    ac_pair = next(p for p in conn[0]["pairwise_scores"] if {p["a"], p["b"]} == {"a.png", "c.png"})
    assert ac_pair["linked"] is False
    assert ac_pair["link_type"] == "indirect match (linked through other files)"
    assert ac_pair["link_path"] == ["a.png", "b.png", "c.png"]

    avg = find_clusters(records, threshold=10.0, cluster_mode="average")
    assert len(avg) == 1
    assert avg[0]["cluster_mode"] == "average"
    assert avg[0]["size"] == 2

