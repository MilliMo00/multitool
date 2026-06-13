import io
import math
import random
from typing import Callable

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter


# ─── individual effects ───────────────────────────────────────────────────────

def apply_color_tone(img: Image.Image) -> Image.Image:
    """Random hue/saturation/brightness shift."""
    img = ImageEnhance.Color(img).enhance(random.uniform(0.90, 1.10))
    img = ImageEnhance.Brightness(img).enhance(random.uniform(0.95, 1.05))

    arr = np.array(img, dtype=np.float32)
    ch = random.randint(0, 2)
    arr[:, :, ch] = np.clip(arr[:, :, ch] + random.uniform(-10, 10), 0, 255)
    return Image.fromarray(arr.astype(np.uint8))


def apply_stripes(img: Image.Image) -> Image.Image:
    """Overlay faint horizontal or vertical lines."""
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    alpha = random.randint(8, 22)
    spacing = random.randint(10, 30)
    vertical = random.choice((True, False))
    size = img.width if vertical else img.height
    for pos in range(0, size, spacing):
        if vertical:
            draw.line([(pos, 0), (pos, img.height)], fill=(0, 0, 0, alpha), width=1)
        else:
            draw.line([(0, pos), (img.width, pos)], fill=(0, 0, 0, alpha), width=1)
    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")


def apply_sunflare(img: Image.Image) -> Image.Image:
    """White radial gradient in a random corner."""
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    corner = random.choice(("tl", "tr", "bl", "br"))
    cx = 0 if corner[1] == "l" else img.width
    cy = 0 if corner[0] == "t" else img.height
    radius = int(min(img.width, img.height) * random.uniform(0.3, 0.55))
    for r in range(radius, 0, -3):
        a = int(55 * (1 - r / radius))
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255, a))
    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")


def apply_vignette(img: Image.Image) -> Image.Image:
    """Darken edges with a radial gradient."""
    w, h = img.size
    X = np.linspace(-1, 1, w)
    Y = np.linspace(-1, 1, h)
    xv, yv = np.meshgrid(X, Y)
    mask = np.clip(1.0 - np.sqrt(xv**2 + yv**2) * 0.55, 0.0, 1.0)
    arr = np.array(img, dtype=np.float32)
    arr *= mask[:, :, np.newaxis]
    return Image.fromarray(arr.astype(np.uint8))


def apply_geometry(img: Image.Image) -> Image.Image:
    """Slight random crop + resize back to original dimensions."""
    w, h = img.size
    shift = random.randint(4, 18)
    left   = random.randint(0, shift)
    upper  = random.randint(0, shift)
    right  = w - random.randint(0, shift)
    lower  = h - random.randint(0, shift)
    return img.crop((left, upper, right, lower)).resize((w, h), Image.LANCZOS)


def apply_noise(img: Image.Image) -> Image.Image:
    """Add Gaussian noise."""
    arr = np.array(img, dtype=np.float32)
    noise = np.random.normal(0, random.uniform(3, 8), arr.shape)
    return Image.fromarray(np.clip(arr + noise, 0, 255).astype(np.uint8))


def apply_glare(img: Image.Image) -> Image.Image:
    """Bright point glares (stars)."""
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    for _ in range(random.randint(3, 7)):
        x = random.randint(0, img.width)
        y = random.randint(0, img.height)
        r = random.randint(2, 7)
        a = random.randint(100, 200)
        draw.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, a))
        ray = r * 3
        for angle in (0, 45, 90, 135):
            dx = int(ray * math.cos(math.radians(angle)))
            dy = int(ray * math.sin(math.radians(angle)))
            draw.line([(x - dx, y - dy), (x + dx, y + dy)],
                      fill=(255, 255, 255, a // 2), width=1)
    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")


def apply_blur(img: Image.Image) -> Image.Image:
    """Slight Gaussian blur."""
    return img.filter(ImageFilter.GaussianBlur(radius=random.uniform(0.3, 0.8)))


def apply_chroma(img: Image.Image) -> Image.Image:
    """Chromatic aberration: shift R channel vs B channel."""
    arr = np.array(img)
    sx = random.randint(1, 3)
    sy = random.randint(0, 2)
    result = arr.copy()
    if sx:
        result[:, sx:, 0] = arr[:, :-sx, 0]
    if sy:
        result[sy:, :, 2] = arr[:-sy, :, 2]
    return Image.fromarray(result)


def apply_flip(img: Image.Image) -> Image.Image:
    """Random horizontal or vertical flip."""
    method = Image.FLIP_LEFT_RIGHT if random.choice((True, False)) else Image.FLIP_TOP_BOTTOM
    return img.transpose(method)


# ─── registry & main entry ───────────────────────────────────────────────────

_EFFECTS: dict[str, Callable[[Image.Image], Image.Image]] = {
    "color":    apply_color_tone,
    "stripes":  apply_stripes,
    "sunflare": apply_sunflare,
    "vignette": apply_vignette,
    "geometry": apply_geometry,
    "noise":    apply_noise,
    "glare":    apply_glare,
    "blur":     apply_blur,
    "chroma":   apply_chroma,
    "flip":     apply_flip,
}


def _process_once(image_data: bytes, settings: dict) -> bytes:
    img = Image.open(io.BytesIO(image_data)).convert("RGB")
    for key, fn in _EFFECTS.items():
        if settings.get(key):
            img = fn(img)
    fmt = settings.get("format", "JPEG")
    out = io.BytesIO()
    if fmt == "PNG":
        img.save(out, format="PNG")
    else:
        img.save(out, format="JPEG", quality=95)
    return out.getvalue()


def uniqualize_photo(image_data: bytes, settings: dict) -> list[bytes]:
    """Return `copies` uniqualized versions of the image (sync, call via to_thread)."""
    copies = settings.get("copies", 1)
    return [_process_once(image_data, settings) for _ in range(copies)]
