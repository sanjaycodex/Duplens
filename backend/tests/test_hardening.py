"""Security and hardening tests for uploads, reset endpoint, and secret redaction."""

from __future__ import annotations

import io
import sys
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import config, main, storage
from app.logging_config import redact_secrets


def _png_bytes(size: tuple[int, int] = (40, 40)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color=(50, 120, 200)).save(buf, format="PNG")
    return buf.getvalue()


def test_upload_rejects_fake_image_extension(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "hardening.db"
    uploads_dir = tmp_path / "uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(storage, "DB_PATH", db_file)
    monkeypatch.setattr(config, "UPLOADS_DIR", uploads_dir)

    client = TestClient(main.app)
    res = client.post(
        "/upload",
        files=[("files", ("fake.png", b"not really an image", "image/png"))],
    )
    assert res.status_code == 400
    assert "error" in res.json()


def test_upload_rejects_oversized_file(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "hardening.db"
    uploads_dir = tmp_path / "uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(storage, "DB_PATH", db_file)
    monkeypatch.setattr(config, "UPLOADS_DIR", uploads_dir)
    monkeypatch.setattr(config, "MAX_UPLOAD_FILE_BYTES", 100)

    client = TestClient(main.app)
    res = client.post(
        "/upload",
        files=[("files", ("big.png", _png_bytes((200, 200)), "image/png"))],
    )
    assert res.status_code == 413


def test_upload_default_limit_is_100_and_accepts_batch(tmp_path: Path, monkeypatch) -> None:
    assert config.MAX_FILES_PER_UPLOAD == 100
    db_file = tmp_path / "batch.db"
    uploads_dir = tmp_path / "uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(storage, "DB_PATH", db_file)
    monkeypatch.setattr(config, "UPLOADS_DIR", uploads_dir)
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)

    client = TestClient(main.app)
    png = _png_bytes((24, 24))
    files = [("files", (f"img_{i:03d}.png", png, "image/png")) for i in range(30)]
    res = client.post("/upload", files=files)
    assert res.status_code == 200
    assert res.json()["count"] == 30


def test_upload_rejects_too_many_files(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(config, "MAX_FILES_PER_UPLOAD", 2)
    client = TestClient(main.app)
    png = _png_bytes()
    res = client.post(
        "/upload",
        files=[
            ("files", ("a.png", png, "image/png")),
            ("files", ("b.png", png, "image/png")),
            ("files", ("c.png", png, "image/png")),
        ],
    )
    assert res.status_code == 400


def test_upload_sanitizes_path_traversal_and_reset_endpoint(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "hardening.db"
    uploads_dir = tmp_path / "uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(storage, "DB_PATH", db_file)
    monkeypatch.setattr(config, "UPLOADS_DIR", uploads_dir)
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)

    client = TestClient(main.app)
    res = client.post(
        "/upload",
        files=[("files", ("../../evil/..\\payload.png", _png_bytes(), "image/png"))],
    )
    assert res.status_code == 200
    saved_name = res.json()["images"][0]["filename"]
    assert "/" not in saved_name and "\\" not in saved_name and ".." not in saved_name
    assert (uploads_dir / saved_name).exists()

    # Reset disabled when ADMIN_TOKEN is empty.
    monkeypatch.setattr(config, "ADMIN_TOKEN", "")
    assert client.post("/reset").status_code == 503

    # Reset rejects wrong token.
    monkeypatch.setattr(config, "ADMIN_TOKEN", "secret-hackathon-token")
    assert client.post("/reset", headers={"X-Admin-Token": "wrong"}).status_code == 403

    # Reset succeeds with valid token and cleans uploads + DB.
    ok = client.post("/reset", headers={"X-Admin-Token": "secret-hackathon-token"})
    assert ok.status_code == 200
    assert ok.json()["deleted_uploads"] == 1
    assert ok.json()["stored_images"] == 0
    assert not (uploads_dir / saved_name).exists()


def test_redact_secrets_masks_groq_keys() -> None:
    masked = redact_secrets("Auth failed with key gsk_1234567890abcdefXYZ")
    assert "gsk_" not in masked
    assert "[REDACTED_GROQ_KEY]" in masked
