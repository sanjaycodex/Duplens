"""Unit and endpoint tests for Groq explanations, fallback, caching, and rate limiting."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import config, main, storage
from app.core.explain import clear_explain_cache, explain_cluster, explain_pair
from app.core.hashing import compute_hashes


def _mock_groq_client(text: str = "Mocked Groq investigator note.") -> MagicMock:
    client = MagicMock()
    choice = SimpleNamespace(message=SimpleNamespace(content=text))
    client.chat.completions.create.return_value = SimpleNamespace(choices=[choice])
    return client


def _sample_pair_data() -> dict:
    return {
        "a": "evidence_01.png",
        "b": "evidence_01__jpeg_q30.jpg",
        "sha256_equal": False,
        "phash_distance": 2,
        "dhash_distance": 3,
        "combined_distance": 2.4,
        "similarity_score": 96.25,
        "threshold": 12.0,
        "width_a": 320,
        "height_a": 240,
        "file_size_a": 48120,
        "width_b": 320,
        "height_b": 240,
        "file_size_b": 14200,
    }


def _sample_cluster_data() -> dict:
    return {
        "cluster_id": 1,
        "cluster_type": "near-duplicate",
        "size": 2,
        "threshold": 12.0,
        "members": ["evidence_01.png", "evidence_01__jpeg_q30.jpg"],
        "member_records": [
            {"filename": "evidence_01.png", "width": 320, "height": 240, "file_size": 48120},
            {"filename": "evidence_01__jpeg_q30.jpg", "width": 320, "height": 240, "file_size": 14200},
        ],
        "pairwise_scores": [
            {
                "a": "evidence_01.png",
                "b": "evidence_01__jpeg_q30.jpg",
                "linked": True,
                "exact_match": False,
                "phash_distance": 2,
                "dhash_distance": 3,
                "combined_distance": 2.4,
                "similarity_score": 96.25,
            }
        ],
    }


def test_explain_pair_groq_success_and_cache() -> None:
    clear_explain_cache()
    client = _mock_groq_client("Likely JPEG recompression with high perceptual similarity. Verify visually.")
    pair_data = _sample_pair_data()

    text1, source1 = explain_pair(pair_data, client=client)
    text2, source2 = explain_pair(pair_data, client=client)

    assert source1 == "groq"
    assert source2 == "groq"
    assert text1 == text2
    assert "recompression" in text1
    # Cache hit must not invoke Groq a second time.
    assert client.chat.completions.create.call_count == 1


def test_explain_pair_prompt_contains_color_caveat_and_no_identical_rule() -> None:
    clear_explain_cache()
    client = _mock_groq_client("Consistent with a grayscale conversion; verify visually.")
    pair_data = _sample_pair_data()
    pair_data["color_mode_a"] = "RGB"
    pair_data["color_mode_b"] = "L"

    text, source = explain_pair(pair_data, client=client)
    assert source == "groq"
    assert text

    call_kwargs = client.chat.completions.create.call_args.kwargs
    messages = call_kwargs["messages"]
    combined_prompt = "\n".join(m["content"] for m in messages).lower()
    assert "ignore color" in combined_prompt
    assert "identical" in combined_prompt
    assert "exact_match" in combined_prompt
    assert "hashes decide" in combined_prompt
    assert "could be" in combined_prompt
    assert "consistent with" in combined_prompt
    assert "color_mode_differs" in combined_prompt
    assert call_kwargs["temperature"] == 0.2


def test_explain_pair_failure_falls_back_to_template() -> None:
    clear_explain_cache()
    client = MagicMock()
    client.chat.completions.create.side_effect = RuntimeError("429 rate limit exceeded")

    text, source = explain_pair(_sample_pair_data(), client=client)
    assert source == "template"
    assert "near-duplicate" in text.lower()


def test_explain_pair_missing_key_falls_back_to_template(monkeypatch) -> None:
    clear_explain_cache()
    monkeypatch.setattr(config, "GROQ_API_KEY", "")

    text, source = explain_pair(_sample_pair_data())
    assert source == "template"
    assert "96.25/99" in text


def test_explain_cluster_success_and_cache() -> None:
    clear_explain_cache()
    client = _mock_groq_client("Cluster shows two visually consistent copies likely from JPEG recompression.")
    cluster_data = _sample_cluster_data()

    text1, source1 = explain_cluster(cluster_data, client=client)
    text2, source2 = explain_cluster(cluster_data, client=client)

    assert source1 == "groq"
    assert source2 == "groq"
    assert text1 == text2
    assert client.chat.completions.create.call_count == 1


def test_explain_endpoints_and_rate_limit(tmp_path: Path, monkeypatch) -> None:
    clear_explain_cache()
    main._EXPLAIN_REQUEST_LOG.clear()

    db_file = tmp_path / "test.db"
    monkeypatch.setattr(storage, "DB_PATH", db_file)
    monkeypatch.setattr(config, "GROQ_API_KEY", "")

    img_a = tmp_path / "a.png"
    img_b = tmp_path / "b.png"
    img = Image.new("RGB", (120, 120), color=(30, 80, 160))
    draw = ImageDraw.Draw(img)
    draw.rectangle([10, 10, 80, 80], fill=(220, 180, 40))
    img.save(img_a, format="PNG")
    shutil.copy2(img_a, img_b)

    storage.upsert_image(compute_hashes(img_a, filename="a.png"), db_path=db_file)
    storage.upsert_image(compute_hashes(img_b, filename="b.png"), db_path=db_file)

    client = TestClient(main.app)

    res_pair = client.get("/pair/explain", params={"a": "a.png", "b": "b.png"})
    assert res_pair.status_code == 200
    assert res_pair.json()["source"] == "template"

    res_cluster = client.get("/cluster/explain", params={"cluster_id": 1, "threshold": 12.0})
    assert res_cluster.status_code == 200
    assert res_cluster.json()["source"] == "template"

    # Verify per-IP rate limiting returns 429 when cap is exceeded.
    monkeypatch.setattr(config, "EXPLAIN_RATE_LIMIT_PER_MIN", 2)
    main._EXPLAIN_REQUEST_LOG.clear()
    assert client.get("/pair/explain", params={"a": "a.png", "b": "b.png"}).status_code == 200
    assert client.get("/pair/explain", params={"a": "a.png", "b": "b.png"}).status_code == 200
    assert client.get("/pair/explain", params={"a": "a.png", "b": "b.png"}).status_code == 429
