"""Fast NumPy 3D landmark feature extractor and trained MLP pose classifier."""

from __future__ import annotations

import functools
import math
from pathlib import Path

import numpy as np

from gestureflow_ai.paths import get_resource_path

POSE_LABELS: tuple[str, ...] = (
    "OPEN HAND",
    "CLOSED FIST",
    "THUMBS UP",
    "PEACE",
    "THREE FINGERS",
    "ROCK ON",
    "SHAKA",
    "OK SIGN",
    "POINTING",
    "PINCH",
)

FEATURE_DIM = 26
_FINGER_CHAINS = (
    (5, 6, 7, 8),     # Index
    (9, 10, 11, 12),  # Middle
    (13, 14, 15, 16), # Ring
    (17, 18, 19, 20), # Pinky
)


def _cosine_at(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> float:
    """Return cos(angle ABC) in [-1.0, 1.0]; -1 means straight (180 deg), +1 means folded."""
    v1 = a - b
    v2 = c - b
    denom = float(math.sqrt(float(np.dot(v1, v1) * np.dot(v2, v2))))
    if denom < 1e-8:
        return 0.0
    return float(max(-1.0, min(1.0, float(np.dot(v1, v2)) / denom)))


def extract_pose_features(
    image_points: np.ndarray,
    world_points: np.ndarray,
) -> np.ndarray | None:
    """Extract a scale-invariant 26-float biomechanical feature vector from 21 3D landmarks."""
    image = np.asarray(image_points, dtype=np.float64)
    world = np.asarray(world_points, dtype=np.float64)
    if (
        image.ndim != 2
        or world.ndim != 2
        or image.shape[0] < 21
        or world.shape[0] < 21
        or image.shape[1] < 2
        or world.shape[1] < 3
        or not np.all(np.isfinite(image[:21, :2]))
        or not np.all(np.isfinite(world[:21, :3]))
    ):
        return None

    palm_width = float(np.linalg.norm(world[5] - world[17]))
    if not math.isfinite(palm_width) or palm_width < 1e-5:
        return None
    palm_center = np.mean(world[[0, 5, 9, 13, 17]], axis=0)
    inv_palm = 1.0 / palm_width

    feats: list[float] = []
    for mcp, pip, dip, tip in _FINGER_CHAINS:
        pip_cos = _cosine_at(world[mcp], world[pip], world[dip])
        dip_cos = _cosine_at(world[pip], world[dip], world[tip])
        tip_palm = min(3.2, float(np.linalg.norm(world[tip] - palm_center)) * inv_palm)
        pip_palm = min(3.2, float(np.linalg.norm(world[pip] - palm_center)) * inv_palm)
        ext_margin = max(-1.5, min(2.0, tip_palm - pip_palm))
        feats.extend((pip_cos, dip_cos, tip_palm, pip_palm, ext_margin))

    thumb_cos = _cosine_at(world[2], world[3], world[4])
    thumb_reach = min(3.2, float(np.linalg.norm(world[4] - world[5])) * inv_palm)
    thumb_palm = min(3.2, float(np.linalg.norm(world[4] - palm_center)) * inv_palm)
    tip_gap = min(3.2, float(np.linalg.norm(world[4] - world[8])) * inv_palm)

    # Image-plane thumb verticality normalized by palm scale
    palm_px = max(1e-3, float(np.linalg.norm(image[9, :2] - image[0, :2])))
    thumb_vertical_up = float(
        max(-3.0, min(3.0, -(image[4, 1] - image[2, 1]) / palm_px))
    )
    thumb_pinky_span = min(3.5, float(np.linalg.norm(world[4] - world[17])) * inv_palm)

    feats.extend(
        (
            thumb_cos,
            thumb_reach,
            thumb_palm,
            tip_gap,
            thumb_vertical_up,
            thumb_pinky_span,
        )
    )
    return np.asarray(feats, dtype=np.float32)


@functools.lru_cache(maxsize=2)
def _load_weights(weights_path: str | None = None):
    path = (
        Path(weights_path)
        if weights_path is not None
        else get_resource_path("models", "gesture", "pose_classifier.npz")
    )
    if not path.is_file():
        return None
    data = np.load(str(path), allow_pickle=False)
    labels = tuple(str(x) for x in data["labels"])
    return (
        data["mean"].astype(np.float32),
        data["std"].astype(np.float32),
        data["w1"].astype(np.float32),
        data["b1"].astype(np.float32),
        data["w2"].astype(np.float32),
        data["b2"].astype(np.float32),
        labels,
    )


def predict_trained_pose(
    image_points: np.ndarray,
    world_points: np.ndarray,
    *,
    min_confidence: float = 0.72,
    weights_path: str | None = None,
) -> tuple[str | None, float]:
    """Classify 3D landmarks with the trained NumPy MLP, returning (label, confidence)."""
    bundle = _load_weights(weights_path)
    if bundle is None:
        return None, 0.0
    feats = extract_pose_features(image_points, world_points)
    if feats is None:
        return None, 0.0
    mean, std, w1, b1, w2, b2, labels = bundle
    x = (feats - mean) / std
    h = np.maximum(0.0, x @ w1 + b1)
    logits = h @ w2 + b2
    logits = logits - float(np.max(logits))
    exp = np.exp(logits)
    probs = exp / float(np.sum(exp))
    best_idx = int(np.argmax(probs))
    conf = float(probs[best_idx])
    if conf < min_confidence:
        return None, conf
    return labels[best_idx], conf
