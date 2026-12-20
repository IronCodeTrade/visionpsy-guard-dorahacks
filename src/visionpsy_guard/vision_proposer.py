"""Pure-pixel UI element detector and Set-of-Mark (SoM) overlay renderer.

This module operates strictly on RGB screenshot pixels (NumPy + Pillow).
It NEVER accesses the DOM, Playwright selectors, or hardcoded coordinates.
"""

from __future__ import annotations

from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .config import CandidateBox


def _find_horizontal_segments(
    edge_h: np.ndarray,
    min_len: int = 85,
    max_len: int = 580,
    min_y: int = 86,
) -> list[tuple[int, int, int]]:
    """Find contiguous horizontal edge runs (y, x1, x2) in a boolean edge mask."""
    h, w = edge_h.shape
    segments: list[tuple[int, int, int]] = []
    for y in range(min_y, h - 4):
        row = edge_h[y]
        if not np.any(row):
            continue
        padded = np.concatenate(([False], row, [False]))
        diffs = np.diff(padded.astype(np.int8))
        starts = np.flatnonzero(diffs == 1)
        ends = np.flatnonzero(diffs == -1) - 1
        for x1, x2 in zip(starts, ends):
            length = int(x2 - x1 + 1)
            if min_len <= length <= max_len:
                segments.append((y, int(x1), int(x2)))
    return segments


def _iou(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> float:
    ix1 = max(a[0], b[0])
    iy1 = max(a[1], b[1])
    ix2 = min(a[2], b[2])
    iy2 = min(a[3], b[3])
    iw = max(0, ix2 - ix1)
    ih = max(0, iy2 - iy1)
    inter = iw * ih
    if inter == 0:
        return 0.0
    area_a = max(1, (a[2] - a[0]) * (a[3] - a[1]))
    area_b = max(1, (b[2] - b[0]) * (b[3] - b[1]))
    return inter / float(area_a + area_b - inter)


def detect_ui_candidates(
    image: Image.Image,
    min_width: int = 90,
    max_width: int = 580,
    min_height: int = 30,
    max_height: int = 90,
    edge_threshold: int = 55,
) -> list[CandidateBox]:
    """Detect rectangular UI controls (cards, buttons, checkboxes) from raw RGB pixels."""
    rgb = np.asarray(image.convert("RGB"), dtype=np.int16)
    h, w, _ = rgb.shape

    grad_h = np.zeros((h, w), dtype=np.int16)
    grad_h[1:, :] = np.max(np.abs(rgb[1:, :, :] - rgb[:-1, :, :]), axis=2)

    grad_v = np.zeros((h, w), dtype=np.int16)
    grad_v[:, 1:] = np.max(np.abs(rgb[:, 1:, :] - rgb[:, :-1, :]), axis=2)

    edge_h = grad_h >= edge_threshold
    edge_v = grad_v >= edge_threshold

    edge_h_dil = edge_h.copy()
    edge_h_dil[:, 1:] |= edge_h[:, :-1]
    edge_h_dil[:, :-1] |= edge_h[:, 1:]

    segments = _find_horizontal_segments(
        edge_h_dil, min_len=min_width, max_len=max_width, min_y=86
    )

    merged_segs: list[tuple[int, int, int]] = []
    for y, x1, x2 in segments:
        if merged_segs:
            py, px1, px2 = merged_segs[-1]
            if abs(y - py) <= 4 and abs(x1 - px1) <= 10 and abs(x2 - px2) <= 10:
                continue
        merged_segs.append((y, x1, x2))

    raw_boxes: list[tuple[float, tuple[int, int, int, int]]] = []
    n = len(merged_segs)
    for i in range(n):
        y1, x1, x2 = merged_segs[i]
        for j in range(i + 1, n):
            y2, bx1, bx2 = merged_segs[j]
            dy = y2 - y1
            if dy < min_height:
                continue
            if dy > max_height:
                break
            if abs(x1 - bx1) > 14 or abs(x2 - bx2) > 14:
                continue

            rx1 = min(x1, bx1)
            rx2 = max(x2, bx2)
            rw = rx2 - rx1
            if not (min_width <= rw <= max_width):
                continue

            yl1 = min(h - 1, y1 + 4)
            yl2 = max(yl1 + 1, y2 - 4)
            left_band = edge_v[yl1:yl2, max(0, rx1 - 6):min(w, rx1 + 7)]
            right_band = edge_v[yl1:yl2, max(0, rx2 - 6):min(w, rx2 + 7)]
            if left_band.size == 0 or right_band.size == 0:
                continue
            left_cov = float(np.mean(np.any(left_band, axis=1)))
            right_cov = float(np.mean(np.any(right_band, axis=1)))

            if left_cov >= 0.65 and right_cov >= 0.65:
                score = (left_cov + right_cov) / 2.0
                raw_boxes.append((score, (rx1, y1, rx2, y2)))

    # Prefer highest edge-coverage and tighter (smaller-area) control boxes over outer spans
    raw_boxes.sort(
        key=lambda item: (round(item[0], 2), -((item[1][2] - item[1][0]) * (item[1][3] - item[1][1]))),
        reverse=True,
    )
    kept: list[tuple[int, int, int, int]] = []
    for _, box in raw_boxes:
        if any(_iou(box, prev) > 0.35 for prev in kept):
            continue
        # Reject outer boxes that strictly enclose an already-kept tighter UI control
        if any(
            prev[0] >= box[0] - 2 and prev[1] >= box[1] - 2 and prev[2] <= box[2] + 2 and prev[3] <= box[3] + 2
            for prev in kept
        ):
            continue
        kept.append(box)

    kept.sort(key=lambda b: (b[1] // 36, b[0]))

    return [
        CandidateBox(box_id=idx, x1=b[0], y1=b[1], x2=b[2], y2=b[3])
        for idx, b in enumerate(kept, start=1)
    ]


def draw_som_overlay(
    image: Image.Image,
    candidates: list[CandidateBox],
    output_path: str | Path | None = None,
) -> Image.Image:
    """Draw high-contrast Set-of-Mark (SoM) numbered badges onto a copy of the screenshot."""
    annotated = image.convert("RGB").copy()
    draw = ImageDraw.Draw(annotated)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 14)
    except Exception:
        font = ImageFont.load_default()

    for box in candidates:
        draw.rectangle([box.x1, box.y1, box.x2, box.y2], outline=(220, 38, 38), width=2)
        label = str(box.box_id)
        badge_w = 24 if len(label) == 1 else 32
        badge_h = 20
        bx2 = min(annotated.width - 1, box.x2)
        bx1 = max(0, bx2 - badge_w)
        by1 = max(0, box.y1 - 10)
        by2 = by1 + badge_h
        draw.rectangle([bx1, by1, bx2, by2], fill=(220, 38, 38), outline=(255, 255, 255), width=1)
        draw.text((bx1 + 6, by1 + 2), label, fill=(255, 255, 255), font=font)

    if output_path is not None:
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        annotated.save(output_path)
    return annotated
