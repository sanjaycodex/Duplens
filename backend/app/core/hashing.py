"""Cryptographic (SHA-256) and perceptual (pHash, dHash) hashing utilities."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import imagehash
from PIL import Image, UnidentifiedImageError

HASH_BITS_DEFAULT = 8  # 8x8 = 64-bit hash


def sha256_file(path: str | Path, chunk_size: int = 65536) -> str:
    """Compute the SHA-256 hex digest of a file by streaming it in chunks.

    Args:
        path: Path to the target file.
        chunk_size: Number of bytes to read per chunk.

    Returns:
        Lowercase 64-character hexadecimal SHA-256 digest.
    """
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def _open_image(path_or_image: str | Path | Image.Image) -> Image.Image:
    """Open an image path as RGB or convert an existing PIL Image to RGB."""
    if isinstance(path_or_image, Image.Image):
        return path_or_image.convert("RGB")
    with Image.open(Path(path_or_image)) as img:
        return img.convert("RGB")


def compute_phash(
    path_or_image: str | Path | Image.Image,
    hash_size: int = HASH_BITS_DEFAULT,
) -> tuple[imagehash.ImageHash, str]:
    """Compute the perceptual hash (pHash) of an image.

    Args:
        path_or_image: Filesystem path or PIL Image object.
        hash_size: Hash grid dimension (default 8 produces a 64-bit hash).

    Returns:
        Tuple of ``(ImageHash object, hex string)``.
    """
    img = _open_image(path_or_image)
    hash_obj = imagehash.phash(img, hash_size=hash_size)
    return hash_obj, str(hash_obj)


def compute_dhash(
    path_or_image: str | Path | Image.Image,
    hash_size: int = HASH_BITS_DEFAULT,
) -> tuple[imagehash.ImageHash, str]:
    """Compute the difference hash (dHash) of an image.

    Args:
        path_or_image: Filesystem path or PIL Image object.
        hash_size: Hash grid dimension (default 8 produces a 64-bit hash).

    Returns:
        Tuple of ``(ImageHash object, hex string)``.
    """
    img = _open_image(path_or_image)
    hash_obj = imagehash.dhash(img, hash_size=hash_size)
    return hash_obj, str(hash_obj)


def hamming(
    a: imagehash.ImageHash | str,
    b: imagehash.ImageHash | str,
) -> int:
    """Compute the integer Hamming distance between two perceptual hashes.

    Accepts either ``imagehash.ImageHash`` instances or hexadecimal hash strings.
    """
    int_a = int(a if isinstance(a, str) else str(a), 16)
    int_b = int(b if isinstance(b, str) else str(b), 16)
    return (int_a ^ int_b).bit_count()


def compute_hashes(
    path: str | Path,
    hash_size: int = HASH_BITS_DEFAULT,
    filename: str | None = None,
) -> dict[str, Any]:
    """Compute SHA-256, pHash, dHash, and basic metadata for an image file.

    Corrupt or non-image files are handled gracefully by returning an error
    entry dictionary instead of raising an exception.
    """
    file_path = Path(path)
    display_name = filename or file_path.name
    entry: dict[str, Any] = {
        "filename": display_name,
        "path": str(file_path),
        "sha256": None,
        "phash": None,
        "phash_hex": None,
        "dhash": None,
        "dhash_hex": None,
        "width": None,
        "height": None,
        "file_size": None,
        "error": None,
    }

    if not file_path.exists():
        entry["error"] = f"File not found: {file_path}"
        return entry

    try:
        entry["file_size"] = file_path.stat().st_size
        entry["sha256"] = sha256_file(file_path)
    except OSError as exc:
        entry["error"] = f"Could not read file: {exc}"
        return entry

    try:
        with Image.open(file_path) as img:
            rgb_img = img.convert("RGB")
            entry["width"], entry["height"] = img.size
            phash_obj, phash_hex = compute_phash(rgb_img, hash_size=hash_size)
            dhash_obj, dhash_hex = compute_dhash(rgb_img, hash_size=hash_size)
            entry["phash"] = phash_obj
            entry["phash_hex"] = phash_hex
            entry["dhash"] = dhash_obj
            entry["dhash_hex"] = dhash_hex
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        entry["error"] = f"Invalid or corrupt image: {exc}"

    return entry
