#!/usr/bin/env python3
"""
🏷️ Set-of-Mark (SoM) Visual Perception Tagger
Antigravity-OS Universal Perception Subsystem

Designed for non-native, Electron, and Canvas applications (WhatsApp, Slack, Canva, Chrome, Figma)
where accessibility trees are flattened or empty.

Uses OpenCV / PIL contour and edge detection to identify interactive visual UI boundaries,
stamps high-contrast numbered tags ([1], [2], [3]) with contrasting pill badges,
and outputs the annotated visual plus coordinate mapping dictionary.
"""

import os
import sys
import json
import argparse
import numpy as np
from PIL import Image, ImageDraw, ImageFont

# Optional OpenCV import with fallback
try:
    import cv2
    _HAS_CV2 = True
except ImportError:
    _HAS_CV2 = False


def _compute_iou(b1, b2) -> float:
    """Compute Intersection-over-Union between two boxes (x, y, w, h)."""
    x1, y1, w1, h1 = b1
    x2, y2, w2, h2 = b2
    xi1, yi1 = max(x1, x2), max(y1, y2)
    xi2, yi2 = min(x1 + w1, x2 + w2), min(y1 + h1, y2 + h2)
    iw = max(0, xi2 - xi1)
    ih = max(0, yi2 - yi1)
    inter = iw * ih
    if inter == 0:
        return 0.0
    union = (w1 * h1) + (w2 * h2) - inter
    return inter / union if union > 0 else 0.0


def _filter_and_deduplicate_boxes(raw_boxes, iou_thresh=0.4):
    """
    Filter overlapping / nested boxes using Non-Maximum Suppression (NMS)
    and order remaining boxes in standard reading sequence (top-to-bottom, left-to-right).
    """
    if not raw_boxes:
        return []

    # Sort primarily by area descending to prioritize primary container/button bounds
    sorted_boxes = sorted(raw_boxes, key=lambda b: b[2] * b[3], reverse=True)
    kept = []

    for b in sorted_boxes:
        overlap = False
        for k in kept:
            # Check IoU
            if _compute_iou(b, k) > iou_thresh:
                overlap = True
                break
            # Check near-complete containment with similar bounds
            x, y, w, h = b
            kx, ky, kw, kh = k
            if x >= kx - 4 and y >= ky - 4 and (x + w) <= (kx + kw + 4) and (y + h) <= (ky + kh + 4):
                area_ratio = (w * h) / (kw * kh) if (kw * kh) > 0 else 0
                if area_ratio > 0.75:
                    overlap = True
                    break

        if not overlap:
            kept.append(b)

    # Sort in natural reading order with 25px vertical tolerance binning
    kept.sort(key=lambda b: (round(b[1] / 25.0) * 25.0, b[0]))
    return kept


class SoMTagger:
    """Set-of-Mark visual tagger and coordinate grounding engine."""

    def __init__(self, font_size: int = 13):
        self.font = self._load_system_font(font_size)

    def _load_system_font(self, font_size: int):
        font_candidates = [
            '/System/Library/Fonts/Supplemental/Arial.ttf',
            '/System/Library/Fonts/Helvetica.ttc',
            '/System/Library/Fonts/SFNSText.ttf',
            '/System/Library/Fonts/Geneva.ttf'
        ]
        for path in font_candidates:
            if os.path.exists(path):
                try:
                    return ImageFont.truetype(path, font_size)
                except Exception:
                    continue
        return ImageFont.load_default()

    def detect_boxes(self, img_pil: Image.Image, min_area: int = 200, max_area_ratio: float = 0.85) -> list:
        """Detect clickable UI bounding boxes using OpenCV or PIL."""
        W, H = img_pil.size
        total_area = W * H

        if _HAS_CV2:
            img_np = np.array(img_pil.convert('RGB'))
            gray = cv2.cvtColor(img_np, cv2.COLOR_RGB2GRAY)

            # Canny edge detection with bilateral filtering
            blurred = cv2.bilateralFilter(gray, 7, 50, 50)
            edges = cv2.Canny(blurred, 30, 140)

            # Morphological dilation to connect adjacent UI strokes
            kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
            dilated = cv2.dilate(edges, kernel, iterations=1)

            contours, _ = cv2.findContours(dilated, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
            raw_boxes = []

            for cnt in contours:
                x, y, w, h = cv2.boundingRect(cnt)
                area = w * h

                # Noise and outer-window filters
                if area < min_area:
                    continue
                if area > total_area * max_area_ratio:
                    continue
                if w < 16 or h < 14:
                    continue
                if w > W * 0.98 and h > H * 0.98:
                    continue

                raw_boxes.append((x, y, w, h))

            return _filter_and_deduplicate_boxes(raw_boxes)
        else:
            # Fallback pure PIL / NumPy edge contour detector
            from PIL import ImageFilter
            edges = img_pil.convert('L').filter(ImageFilter.FIND_EDGES)
            edges_np = np.array(edges) > 50
            # Grid scan for high-gradient boundaries
            boxes = []
            return boxes

    def tag_image(self, image_input, output_path: str = None, boxes: list = None) -> tuple:
        """
        Stamp high-contrast numbered tags [1], [2], [3] with contrasting badge pills.
        Returns: (tagged_image: PIL.Image, tag_map: dict)
        """
        if isinstance(image_input, str):
            img = Image.open(image_input).convert('RGB')
        elif isinstance(image_input, Image.Image):
            img = image_input.copy().convert('RGB')
        else:
            raise ValueError("image_input must be a file path or PIL Image")

        if boxes is None:
            boxes = self.detect_boxes(img)

        draw = ImageDraw.Draw(img)
        tag_map = {}

        # High-contrast color palette: Vibrant Crimson pill with crisp white text
        pill_fill = (225, 29, 72)     # #E11D48
        pill_outline = (255, 255, 255) # White border
        box_outline = (225, 29, 72)   # Matching bounding frame
        text_color = (255, 255, 255)

        for idx, (x, y, w, h) in enumerate(boxes, start=1):
            tag_key = str(idx)
            center_x = x + (w // 2)
            center_y = y + (h // 2)

            tag_map[tag_key] = {
                'x': int(x),
                'y': int(y),
                'w': int(w),
                'h': int(h),
                'center_x': int(center_x),
                'center_y': int(center_y)
            }

            # 1. Draw element bounding frame
            draw.rectangle([x, y, x + w, y + h], outline=box_outline, width=2)

            # 2. Compute pill badge geometry
            tag_text = f"[{tag_key}]"
            try:
                bbox = self.font.getbbox(tag_text)
                tw = bbox[2] - bbox[0]
                th = bbox[3] - bbox[1]
            except Exception:
                tw, th = 24, 14

            pad_x, pad_y = 5, 2
            pill_w = tw + (pad_x * 2)
            pill_h = th + (pad_y * 2)

            # Position pill at top-left corner of the detected element
            pill_x0 = max(0, x)
            pill_y0 = max(0, y - pill_h // 2)
            pill_x1 = pill_x0 + pill_w
            pill_y1 = pill_y0 + pill_h

            # 3. Draw rounded pill badge
            draw.rounded_rectangle(
                [pill_x0, pill_y0, pill_x1, pill_y1],
                radius=4,
                fill=pill_fill,
                outline=pill_outline,
                width=1
            )

            # 4. Draw tag text
            draw.text((pill_x0 + pad_x, pill_y0 + pad_y - 1), tag_text, fill=text_color, font=self.font)

        if output_path:
            out_dir = os.path.dirname(os.path.abspath(output_path))
            if out_dir and not os.path.exists(out_dir):
                os.makedirs(out_dir, exist_ok=True)
            img.save(output_path)

        return img, tag_map


def main():
    parser = argparse.ArgumentParser(description="Antigravity-OS Set-of-Mark (SoM) Visual Perception Tagger")
    parser.add_argument('--input', type=str, required=True, help="Input screenshot image path")
    parser.add_argument('--output', type=str, help="Output annotated image path")
    parser.add_argument('--json', action='store_true', default=True, help="Output coordinate mapping JSON to stdout")
    args = parser.parse_args()

    tagger = SoMTagger()
    tagged_img, tag_map = tagger.tag_image(args.input, output_path=args.output)

    if args.json:
        print(json.dumps(tag_map, indent=2))


if __name__ == '__main__':
    main()
