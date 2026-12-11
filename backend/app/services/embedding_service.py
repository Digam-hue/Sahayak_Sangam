import base64
import io
import re

import numpy as np
from PIL import Image, ImageOps

from app.core.errors import AppError

_DATA_URL_RE = re.compile(r"^data:([^;]+);base64,(.+)$", re.DOTALL)


def extract_base64_bytes(raw_b64: str) -> tuple[str, bytes]:
    cleaned = raw_b64.strip()
    mime = "image/jpeg"
    m = _DATA_URL_RE.match(cleaned)
    if m:
        mime = m.group(1).strip() or mime
        cleaned = m.group(2).strip()
    try:
        raw_bytes = base64.b64decode(cleaned, validate=True)
    except Exception as exc:
        raise AppError("INVALID_IMAGE", "Uploaded image is not valid base64 data.", status_code=422) from exc
    return mime, raw_bytes


def compute_image_embedding(raw_b64: str) -> tuple[str, list[float]]:
    """
    Decode an uploaded pilgrim photo, normalize to a compact JPEG data URL,
    and extract a 128-dim L2-normalized spatial visual embedding vector
    combining center-weighted face/clothing RGB blocks, luminance histograms,
    and edge-gradient features.
    """
    _, raw_bytes = extract_base64_bytes(raw_b64)
    try:
        img = Image.open(io.BytesIO(raw_bytes))
        img = ImageOps.exif_transpose(img).convert("RGB")
    except Exception as exc:
        raise AppError("INVALID_IMAGE", "Could not decode image file.", status_code=422) from exc

    # Save compact normalized JPEG for DB storage & Gemini Vision comparisons
    thumb = img.copy()
    thumb.thumbnail((320, 320))
    buf = io.BytesIO()
    thumb.save(buf, format="JPEG", quality=84)
    norm_data_url = f"data:image/jpeg;base64,{base64.b64encode(buf.getvalue()).decode('ascii')}"

    # Feature extraction on standardized 64x64 grid
    small = img.resize((64, 64), Image.Resampling.BILINEAR)
    arr = np.asarray(small, dtype=np.float32) / 255.0  # shape (64, 64, 3)

    # 1. 4x4 grid RGB mean blocks -> 16 * 3 = 48 dims
    grid4 = arr.reshape(4, 16, 4, 16, 3).mean(axis=(1, 3)).reshape(-1)

    # 2. Center crop (inner 50% emphasizing face/upper body) 3x3 RGB -> 9 * 3 = 27 dims
    center = arr[16:48, 16:48, :]
    center3 = center[:30, :30, :].reshape(3, 10, 3, 10, 3).mean(axis=(1, 3)).reshape(-1)

    # 3. Color channel histograms (12 bins x 3 channels = 36 dims)
    hist_feats = []
    for ch in range(3):
        h, _ = np.histogram(arr[:, :, ch], bins=12, range=(0.0, 1.0))
        hist_feats.append(h.astype(np.float32) / max(1.0, float(arr.shape[0] * arr.shape[1])))
    hist_vec = np.concatenate(hist_feats)

    # 4. Horizontal & vertical gradient energy on luminance (17 dims total -> 48+27+36+17 = 128)
    luma = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    gx = np.abs(np.diff(luma, axis=1, prepend=luma[:, :1]))
    gy = np.abs(np.diff(luma, axis=0, prepend=luma[:1, :]))
    grad_mag = np.sqrt(gx * gx + gy * gy)
    grad_hist, _ = np.histogram(grad_mag, bins=16, range=(0.0, 0.8))
    grad_hist_norm = grad_hist.astype(np.float32) / max(1.0, float(grad_mag.size))
    aspect_ratio = np.array([min(2.0, img.width / max(1, img.height)) / 2.0], dtype=np.float32)

    vec = np.concatenate([grid4, center3, hist_vec, grad_hist_norm, aspect_ratio])
    norm = float(np.linalg.norm(vec))
    if norm > 1e-8:
        vec = vec / norm

    return norm_data_url, [round(float(x), 6) for x in vec.tolist()]


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    a = np.asarray(vec_a, dtype=np.float32)
    b = np.asarray(vec_b, dtype=np.float32)
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom <= 1e-8:
        return 0.0
    sim = float(np.dot(a, b) / denom)
    return max(0.0, min(1.0, sim))
