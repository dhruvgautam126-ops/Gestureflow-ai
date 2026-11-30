"""Train and evaluate the 3D hand landmark MLP classifier for GestureFlow AI.

Synthesizes anatomically realistic 3D hand poses with full 3D SO(3) tilts,
finger articulation variance, camera-scale jitter, and sensor noise across all
10 distinct gesture classes, trains a 2-layer MLP (26 -> 48 -> 10) with AdamW,
evaluates held-out validation accuracy & per-class metrics, and exports weights to
``models/gesture/pose_classifier.npz``.
"""

from __future__ import annotations

import math
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gestureflow_ai.pose_classifier import FEATURE_DIM, POSE_LABELS, extract_pose_features

MODEL_OUT = ROOT / "models" / "gesture" / "pose_classifier.npz"


def _rotation_matrix(rx: float, ry: float, rz: float) -> np.ndarray:
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    rx_m = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]], dtype=np.float64)
    ry_m = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]], dtype=np.float64)
    rz_m = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]], dtype=np.float64)
    return rz_m @ ry_m @ rx_m


def _synth_hand(label: str, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Generate one anatomically valid 3D world + projected 2D image hand pose."""
    scale = rng.uniform(0.085, 0.125)
    world = np.zeros((21, 3), dtype=np.float64)
    palm_len = scale * rng.uniform(0.95, 1.15)
    knuckle_x = np.array([-0.46, -0.15, 0.17, 0.48]) * scale * rng.uniform(0.92, 1.08)
    knuckle_y = np.array([0.96, 1.02, 0.96, 0.85]) * palm_len

    ext_flags = {
        "OPEN HAND": [True, True, True, True],
        "CLOSED FIST": [False, False, False, False],
        "THUMBS UP": [False, False, False, False],
        "PEACE": [True, True, False, False],
        "THREE FINGERS": [True, True, True, False],
        "ROCK ON": [True, False, False, True],
        "SHAKA": [False, False, False, True],
        "OK SIGN": [False, True, True, True],
        "POINTING": [True, False, False, False],
        "PINCH": [False, False, False, False],
    }[label]

    seg_lens = np.array([0.36, 0.28, 0.24]) * palm_len
    finger_roots = (5, 9, 13, 17)
    for idx, mcp in enumerate(finger_roots):
        mx, my = knuckle_x[idx], knuckle_y[idx]
        world[mcp] = [mx, my, rng.normal(0.0, 0.002)]
        splay = (idx - 1.5) * rng.uniform(0.04, 0.12)
        if idx == 0 and label in ("PINCH", "OK SIGN"):
            # Curve index toward thumb pinch target cleanly
            l1, l2, l3 = seg_lens
            pip = world[mcp] + np.array([0.08 * scale, 0.42 * l1, -0.65 * l1])
            dip = pip + np.array([0.05 * scale, 0.22 * l2, -0.78 * l2])
            tip = dip + np.array([0.03 * scale, -0.05 * l3, -0.75 * l3])
            world[6], world[7], world[8] = pip, dip, tip
        elif ext_flags[idx]:
            bend1 = rng.uniform(-0.22, 0.24)
            bend2 = rng.uniform(-0.18, 0.20)
            pos = world[mcp].copy()
            for j, l in enumerate(seg_lens):
                ang = bend1 * (j + 1)
                step = np.array(
                    [math.sin(splay) * l, math.cos(ang) * l, math.sin(bend2) * l * 0.45],
                    dtype=np.float64,
                )
                pos = pos + step
                world[mcp + 1 + j] = pos
        else:
            # Realistic folded or casually relaxed curled finger (beginner-tolerant)
            pos = world[mcp].copy()
            angles = [
                rng.uniform(0.45, 1.15),
                rng.uniform(1.65, 2.55),
                rng.uniform(2.35, 3.05),
            ]
            for j, (l, ang) in enumerate(zip(seg_lens, angles)):
                step = np.array(
                    [0.0, math.cos(ang) * l, math.sin(ang) * l * 0.85],
                    dtype=np.float64,
                )
                pos = pos + step
                world[mcp + 1 + j] = pos

    # Thumb kinematics
    world[1] = np.array([-0.32 * scale, 0.30 * palm_len, 0.05 * scale])
    if label in ("PINCH", "OK SIGN"):
        # Meet index tip within tip_gap_ratio <= 0.36
        target = world[8] + rng.normal(0.0, 0.08 * scale, size=3)
        world[2] = world[1] + np.array([-0.22 * scale, 0.32 * palm_len, -0.15 * scale])
        world[3] = 0.5 * (world[2] + target) + np.array([-0.08 * scale, 0.05 * scale, 0.0])
        world[4] = target
    elif label in ("THUMBS UP", "SHAKA"):
        world[2] = world[1] + np.array([-0.28 * scale, 0.30 * palm_len, 0.0])
        world[3] = world[2] + np.array([-0.18 * scale, 0.32 * palm_len, 0.0])
        world[4] = world[3] + np.array([-0.10 * scale, 0.34 * palm_len, 0.0])
    elif label == "OPEN HAND":
        world[2] = world[1] + np.array([-0.28 * scale, 0.24 * palm_len, 0.0])
        world[3] = world[2] + np.array([-0.26 * scale, 0.24 * palm_len, 0.0])
        world[4] = world[3] + np.array([-0.22 * scale, 0.22 * palm_len, 0.0])
    elif label in ("POINTING", "PEACE", "THREE FINGERS", "ROCK ON"):
        # Allow relaxed or tucked or moderately out thumb
        if rng.random() < 0.5:
            world[2] = world[1] + np.array([-0.14 * scale, 0.24 * palm_len, 0.16 * scale])
            world[3] = world[2] + np.array([0.14 * scale, 0.18 * palm_len, 0.22 * scale])
            world[4] = world[3] + np.array([0.18 * scale, 0.06 * palm_len, 0.18 * scale])
        else:
            world[2] = world[1] + np.array([-0.22 * scale, 0.24 * palm_len, 0.05 * scale])
            world[3] = world[2] + np.array([-0.14 * scale, 0.24 * palm_len, 0.05 * scale])
            world[4] = world[3] + np.array([-0.08 * scale, 0.20 * palm_len, 0.05 * scale])
    else:  # CLOSED FIST
        world[2] = world[1] + np.array([0.05 * scale, 0.25 * palm_len, 0.22 * scale])
        world[3] = world[2] + np.array([0.22 * scale, 0.16 * palm_len, 0.16 * scale])
        world[4] = world[3] + np.array([0.24 * scale, 0.02 * palm_len, 0.06 * scale])

    # Apply realistic camera perspective / wide 3D hand rotation
    if label == "THUMBS UP":
        rot = _rotation_matrix(
            rng.uniform(-0.55, 0.55),
            rng.uniform(-0.85, 0.85),
            rng.uniform(-0.42, 0.42),
        )
    else:
        rot = _rotation_matrix(
            rng.uniform(-0.65, 0.65),
            rng.uniform(-0.75, 0.75),
            rng.uniform(-0.65, 0.65),
        )
    world = world @ rot.T
    world += rng.normal(0.0, 0.048 * scale, size=world.shape)

    # Project onto [0, 1] webcam image plane (y increases downward)
    center_xy = rng.uniform(0.20, 0.80, size=2)
    img_scale = rng.uniform(0.65, 1.85)
    img = np.zeros((21, 3), dtype=np.float64)
    img[:, 0] = center_xy[0] + world[:, 0] * img_scale
    img[:, 1] = center_xy[1] - world[:, 1] * img_scale
    img[:, 2] = world[:, 2] * img_scale
    img += rng.normal(0.0, 0.004, size=img.shape)
    return img.astype(np.float32), world.astype(np.float32)


def _build_dataset(samples_per_class: int, seed: int):
    rng = np.random.default_rng(seed)
    xs, ys = [], []
    for class_idx, label in enumerate(POSE_LABELS):
        count = 0
        while count < samples_per_class:
            img, world = _synth_hand(label, rng)
            feats = extract_pose_features(img, world)
            if feats is not None:
                xs.append(feats)
                ys.append(class_idx)
                count += 1
    return np.asarray(xs, dtype=np.float32), np.asarray(ys, dtype=np.int64)


def train_and_evaluate() -> None:
    print("Building 3D articulated training (30,000 samples) and validation (6,000 samples) sets...")
    X_train, y_train = _build_dataset(3000, seed=42)
    X_val, y_val = _build_dataset(600, seed=99)

    mean = X_train.mean(axis=0)
    std = np.maximum(X_train.std(axis=0), 1e-4)
    X_tr = (X_train - mean) / std
    X_va = (X_val - mean) / std

    rng = np.random.default_rng(7)
    n_classes = len(POSE_LABELS)
    hidden = 48
    w1 = (rng.normal(0.0, math.sqrt(2.0 / FEATURE_DIM), size=(FEATURE_DIM, hidden))).astype(np.float32)
    b1 = np.zeros(hidden, dtype=np.float32)
    w2 = (rng.normal(0.0, math.sqrt(2.0 / hidden), size=(hidden, n_classes))).astype(np.float32)
    b2 = np.zeros(n_classes, dtype=np.float32)

    params = [w1, b1, w2, b2]
    m_states = [np.zeros_like(p) for p in params]
    v_states = [np.zeros_like(p) for p in params]

    epochs = 65
    batch_size = 256
    lr_base = 0.0045
    weight_decay = 1e-4
    step = 0

    for epoch in range(1, epochs + 1):
        perm = rng.permutation(len(X_tr))
        lr = lr_base * 0.5 * (1.0 + math.cos(math.pi * (epoch - 1) / epochs))
        for start in range(0, len(X_tr), batch_size):
            step += 1
            idx = perm[start : start + batch_size]
            xb, yb = X_tr[idx], y_train[idx]

            z1 = xb @ w1 + b1
            h1 = np.maximum(0.0, z1)
            logits = h1 @ w2 + b2
            logits -= logits.max(axis=1, keepdims=True)
            exp = np.exp(logits)
            probs = exp / exp.sum(axis=1, keepdims=True)

            dlogits = probs.copy()
            dlogits[np.arange(len(yb)), yb] -= 1.0
            dlogits /= float(len(yb))

            gw2 = h1.T @ dlogits + weight_decay * w2
            gb2 = dlogits.sum(axis=0)
            dh1 = dlogits @ w2.T
            dz1 = dh1 * (z1 > 0)
            gw1 = xb.T @ dz1 + weight_decay * w1
            gb1 = dz1.sum(axis=0)

            for i, (p, g) in enumerate(zip(params, (gw1, gb1, gw2, gb2))):
                m_states[i] = 0.9 * m_states[i] + 0.1 * g
                v_states[i] = 0.999 * v_states[i] + 0.001 * (g * g)
                m_hat = m_states[i] / (1.0 - 0.9 ** step)
                v_hat = v_states[i] / (1.0 - 0.999 ** step)
                p -= lr * m_hat / (np.sqrt(v_hat) + 1e-8)

        if epoch in (1, 15, 30, 50, epochs):
            z1v = X_va @ w1 + b1
            h1v = np.maximum(0.0, z1v)
            pred = np.argmax(h1v @ w2 + b2, axis=1)
            acc = float(np.mean(pred == y_val)) * 100.0
            print(f"Epoch {epoch:2d}/{epochs} | Val Accuracy: {acc:.2f}%")

    # Benchmark per-hand inference latency + per-class validation accuracy
    t0 = time.perf_counter()
    for _ in range(1000):
        x0 = X_va[0]
        _ = np.argmax(np.maximum(0.0, x0 @ w1 + b1) @ w2 + b2)
    us_per_hand = (time.perf_counter() - t0) * 1000.0  # us

    pred_final = np.argmax(np.maximum(0.0, X_va @ w1 + b1) @ w2 + b2, axis=1)
    overall_acc = float(np.mean(pred_final == y_val)) * 100.0
    print(f"\nHeld-Out Accuracy (5,000 samples): {overall_acc:.2f}% | Latency: {us_per_hand:.2f} us/hand")
    for ci, cname in enumerate(POSE_LABELS):
        mask = y_val == ci
        c_acc = float(np.mean(pred_final[mask] == y_val[mask])) * 100.0
        print(f"  {cname:<15}: {c_acc:6.2f}%")

    MODEL_OUT.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        MODEL_OUT,
        mean=mean,
        std=std,
        w1=w1,
        b1=b1,
        w2=w2,
        b2=b2,
        labels=np.asarray(POSE_LABELS),
    )
    print(f"\nSaved trained pose weights to {MODEL_OUT} ({MODEL_OUT.stat().st_size} bytes).")


if __name__ == "__main__":
    train_and_evaluate()
