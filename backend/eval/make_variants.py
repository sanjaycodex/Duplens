"""Generate synthetic base images, edited variants, decoys, and ground_truth.json.

Run from ``duplens/backend``:
    python eval/make_variants.py
"""

from __future__ import annotations

import json
import random
import shutil
import sys
from pathlib import Path
from typing import Callable

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import (  # noqa: E402
    BASE_IMAGES_DIR,
    DATA_DIR,
    DECOYS_DIR,
    GROUND_TRUTH_PATH,
    VARIANTS_DIR,
    ensure_directories,
)

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tiff"}
NUM_SYNTHETIC_BASE = 40
NUM_DECOYS = 20
DEFAULT_SIZE = (320, 240)


def _rand_color(rng: random.Random, low: int = 20, high: int = 240) -> tuple[int, int, int]:
    return (rng.randint(low, high), rng.randint(low, high), rng.randint(low, high))


def _make_synthetic_image(seed: int, size: tuple[int, int] = DEFAULT_SIZE) -> Image.Image:
    """Create a distinct synthetic image using gradients, shapes, and patterns.

    The mix of low- and high-frequency structure gives realistic perceptual
    hashes that stay well separated across different base images and decoys.
    """
    rng = random.Random(seed)
    np_rng = np.random.default_rng(seed)
    w, h = size

    # Create a random directional multi-color gradient background.
    angle = rng.uniform(0, 2 * np.pi)
    c1 = np.array(_rand_color(rng, 10, 245), dtype=np.float32)
    c2 = np.array(_rand_color(rng, 10, 245), dtype=np.float32)
    xs = np.linspace(-1.0, 1.0, w, dtype=np.float32)
    ys = np.linspace(-1.0, 1.0, h, dtype=np.float32)
    grid_x, grid_y = np.meshgrid(xs, ys)
    t = 0.5 + 0.5 * (grid_x * np.cos(angle) + grid_y * np.sin(angle))
    t = np.clip(t, 0.0, 1.0)[..., None]

    # Add a distinct radial wave component to improve hash entropy.
    cx, cy = rng.uniform(-0.8, 0.8), rng.uniform(-0.8, 0.8)
    freq = rng.uniform(2.0, 7.0)
    radial = np.sqrt((grid_x - cx) ** 2 + (grid_y - cy) ** 2)
    wave = (0.5 + 0.5 * np.sin(radial * freq * np.pi))[..., None]
    c3 = np.array(_rand_color(rng, 0, 255), dtype=np.float32)

    base = c1 * (1.0 - t) + c2 * t
    blend_alpha = rng.uniform(0.15, 0.45)
    base = base * (1.0 - blend_alpha) + (c3 * wave) * blend_alpha

    # Optional subtle block noise texture.
    if rng.random() < 0.7:
        noise = np_rng.normal(0.0, rng.uniform(3.0, 12.0), size=(h, w, 3))
        base = base + noise

    img = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), mode="RGB")
    draw = ImageDraw.Draw(img)

    style = seed % 4
    if style == 0:
        # Geometric collage scene.
        for _ in range(rng.randint(5, 10)):
            x1 = rng.randint(0, w - 40)
            y1 = rng.randint(0, h - 40)
            x2 = min(w, x1 + rng.randint(25, 130))
            y2 = min(h, y1 + rng.randint(25, 110))
            color = _rand_color(rng)
            outline = _rand_color(rng)
            kind = rng.choice(["rect", "ellipse", "triangle"])
            if kind == "rect":
                draw.rectangle([x1, y1, x2, y2], fill=color, outline=outline, width=2)
            elif kind == "ellipse":
                draw.ellipse([x1, y1, x2, y2], fill=color, outline=outline, width=2)
            else:
                pts = [(x1, y2), ((x1 + x2) // 2, y1), (x2, y2)]
                draw.polygon(pts, fill=color, outline=outline)
    elif style == 1:
        # Simple landscape-like scene (horizon, sun, hills/buildings).
        horizon = int(h * rng.uniform(0.35, 0.7))
        sky_color = _rand_color(rng, 60, 240)
        ground_color = _rand_color(rng, 20, 180)
        draw.rectangle([0, 0, w, horizon], fill=sky_color)
        draw.rectangle([0, horizon, w, h], fill=ground_color)
        sun_x = rng.randint(30, w - 30)
        sun_y = rng.randint(20, max(25, horizon - 25))
        sun_r = rng.randint(15, 38)
        draw.ellipse(
            [sun_x - sun_r, sun_y - sun_r, sun_x + sun_r, sun_y + sun_r],
            fill=_rand_color(rng, 180, 255),
        )
        for _ in range(rng.randint(3, 7)):
            bx = rng.randint(0, w - 30)
            bw = rng.randint(20, 70)
            bh = rng.randint(30, max(35, h - 40))
            draw.rectangle(
                [bx, horizon - bh // 2, min(w, bx + bw), h],
                fill=_rand_color(rng, 20, 200),
            )
    elif style == 2:
        # Bold striped / checkerboard / diagonal pattern.
        stripe_count = rng.randint(4, 12)
        horizontal = rng.choice([True, False])
        for i in range(stripe_count):
            color = _rand_color(rng)
            if horizontal:
                y1 = int(i * h / stripe_count)
                y2 = int((i + 1) * h / stripe_count)
                draw.rectangle([0, y1, w, y2], fill=color)
            else:
                x1 = int(i * w / stripe_count)
                x2 = int((i + 1) * w / stripe_count)
                draw.rectangle([x1, 0, x2, h], fill=color)
        # Overlay a high-contrast focal shape for asymmetry.
        fx = rng.randint(20, w - 100)
        fy = rng.randint(20, h - 90)
        draw.ellipse([fx, fy, fx + rng.randint(45, 95), fy + rng.randint(45, 90)], fill=_rand_color(rng))
    else:
        # Concentric rings + diagonal lines.
        cx_px = rng.randint(int(w * 0.15), int(w * 0.85))
        cy_px = rng.randint(int(h * 0.15), int(h * 0.85))
        for r in range(rng.randint(120, 170), 15, -rng.randint(18, 30)):
            draw.ellipse([cx_px - r, cy_px - r, cx_px + r, cy_px + r], fill=_rand_color(rng))
        for _ in range(rng.randint(3, 6)):
            p1 = (rng.randint(0, w), rng.randint(0, h))
            p2 = (rng.randint(0, w), rng.randint(0, h))
            draw.line([p1, p2], fill=_rand_color(rng), width=rng.randint(3, 9))

    return img


def _crop_center(img: Image.Image, remove_fraction: float) -> Image.Image:
    w, h = img.size
    dx = int(round(w * remove_fraction / 2.0))
    dy = int(round(h * remove_fraction / 2.0))
    return img.crop((dx, dy, w - dx, h - dy))


def _save_variant(
    src_path: Path,
    img: Image.Image,
    out_dir: Path,
    base_id: str,
    edit_type: str,
) -> Path:
    """Apply a single named edit transform and save it to ``out_dir``."""
    if edit_type == "exact_copy_renamed":
        dest = out_dir / f"{base_id}__renamed_evidence_copy{src_path.suffix.lower()}"
        shutil.copy2(src_path, dest)
        return dest

    transforms: dict[str, tuple[str, Callable[[Image.Image], Image.Image], dict]] = {
        "resize_50": (
            ".png",
            lambda im: im.resize((max(1, im.width // 2), max(1, im.height // 2)), Image.Resampling.LANCZOS),
            {},
        ),
        "resize_150": (
            ".png",
            lambda im: im.resize((int(im.width * 1.5), int(im.height * 1.5)), Image.Resampling.LANCZOS),
            {},
        ),
        "jpeg_q30": (".jpg", lambda im: im.convert("RGB"), {"format": "JPEG", "quality": 30}),
        "jpeg_q70": (".jpg", lambda im: im.convert("RGB"), {"format": "JPEG", "quality": 70}),
        "crop_5pct": (".png", lambda im: _crop_center(im, 0.05), {}),
        "crop_15pct": (".png", lambda im: _crop_center(im, 0.15), {}),
        "brightness_up": (".png", lambda im: ImageEnhance.Brightness(im).enhance(1.35), {}),
        "brightness_down": (".png", lambda im: ImageEnhance.Brightness(im).enhance(0.65), {}),
        "rotate_90": (".png", lambda im: im.rotate(90, expand=True), {}),
        "grayscale": (".png", lambda im: im.convert("L").convert("RGB"), {}),
    }

    ext, fn, save_kwargs = transforms[edit_type]
    dest = out_dir / f"{base_id}__{edit_type}{ext}"
    transformed = fn(img)
    transformed.save(dest, **save_kwargs)
    return dest


EDIT_TYPES: list[str] = [
    "exact_copy_renamed",
    "resize_50",
    "resize_150",
    "jpeg_q30",
    "jpeg_q70",
    "crop_5pct",
    "crop_15pct",
    "brightness_up",
    "brightness_down",
    "rotate_90",
    "grayscale",
]


def generate_dataset(
    num_base: int = NUM_SYNTHETIC_BASE,
    num_decoys: int = NUM_DECOYS,
    clean_variants: bool = True,
) -> dict[str, dict[str, str]]:
    """Generate base images (if absent), variants, decoys, and ground_truth.json."""
    ensure_directories()

    existing_base = sorted(
        p for p in BASE_IMAGES_DIR.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
    )
    if not existing_base:
        for i in range(1, num_base + 1):
            img = _make_synthetic_image(seed=1000 + i * 37)
            path = BASE_IMAGES_DIR / f"evidence_{i:02d}.png"
            img.save(path, format="PNG")
            existing_base.append(path)

    if clean_variants:
        for folder in (VARIANTS_DIR, DECOYS_DIR):
            for existing in folder.iterdir():
                if existing.is_file():
                    existing.unlink()

    ground_truth: dict[str, dict[str, str]] = {}

    for base_path in existing_base:
        base_id = base_path.stem
        rel_base = base_path.relative_to(DATA_DIR).as_posix()
        ground_truth[rel_base] = {"base_id": base_id, "edit_type": "base"}

        with Image.open(base_path) as img:
            rgb_img = img.convert("RGB")
            for edit_type in EDIT_TYPES:
                variant_path = _save_variant(base_path, rgb_img, VARIANTS_DIR, base_id, edit_type)
                rel_var = variant_path.relative_to(DATA_DIR).as_posix()
                ground_truth[rel_var] = {"base_id": base_id, "edit_type": edit_type}

    for j in range(1, num_decoys + 1):
        decoy_id = f"decoy_{j:02d}"
        decoy_img = _make_synthetic_image(seed=9000 + j * 97)
        decoy_path = DECOYS_DIR / f"{decoy_id}.png"
        decoy_img.save(decoy_path, format="PNG")
        rel_decoy = decoy_path.relative_to(DATA_DIR).as_posix()
        ground_truth[rel_decoy] = {"base_id": decoy_id, "edit_type": "decoy"}

    GROUND_TRUTH_PATH.write_text(json.dumps(ground_truth, indent=2), encoding="utf-8")
    return ground_truth


if __name__ == "__main__":
    gt = generate_dataset()
    n_base = sum(1 for v in gt.values() if v["edit_type"] == "base")
    n_decoy = sum(1 for v in gt.values() if v["edit_type"] == "decoy")
    n_var = len(gt) - n_base - n_decoy
    print(f"Generated dataset: {n_base} base, {n_var} variants, {n_decoy} decoys ({len(gt)} total).")
    print(f"Ground truth written to: {GROUND_TRUTH_PATH}")
