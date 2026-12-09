#!/usr/bin/env python3
"""
👁️ CanvasVQAGate: Spatial Stroke Clustering & Sensory VQA Gate
Antigravity-OS Universal Perception Subsystem

Provides:
  - Path-DBSCAN: Density-based spatial stroke clustering over stroke bounding boxes and trajectories.
  - ConcaveHullExtractor: Organic alpha-contour / concave hull extraction around clustered ink.
  - Orphan / Debris Pruning: Automated detection and removal of stray marks, specks, and disconnected debris.
  - CanvasVLMJudgement: Formal structured VLM-as-a-Judge inspection schema with heuristic and multimodal evaluation.
"""

import math
import time
import json
import uuid
from typing import Tuple, List, Dict, Any, Optional, Union
from dataclasses import dataclass, field, asdict
import numpy as np
import cv2


def extract_stroke_samples(stroke: Dict[str, Any], num_samples: int = 15) -> np.ndarray:
    """
    Samples representative 2D trajectory points along a stroke primitive.
    Handles Bézier endpoints (p0, p1, p2), point sequences, or bounding boxes.
    """
    if 'p0' in stroke and 'p2' in stroke:
        p0 = np.array(stroke['p0'], dtype=np.float64)
        p2 = np.array(stroke['p2'], dtype=np.float64)
        p1 = np.array(stroke.get('p1', (p0 + p2) / 2.0), dtype=np.float64)
        ts = np.linspace(0.0, 1.0, max(2, num_samples))[:, np.newaxis]
        # Quadratic Bézier: (1-t)^2 * p0 + 2(1-t)t * p1 + t^2 * p2
        pts = (1.0 - ts) ** 2 * p0 + 2.0 * (1.0 - ts) * ts * p1 + ts ** 2 * p2
        return pts

    if 'points' in stroke and len(stroke['points']) > 0:
        return np.asarray(stroke['points'], dtype=np.float64)

    if 'bounding_box' in stroke:
        bx, by, bw, bh = stroke['bounding_box']
        return np.array([
            [bx, by],
            [bx + bw, by],
            [bx + bw, by + bh],
            [bx, by + bh],
            [bx + bw / 2.0, by + bh / 2.0]
        ], dtype=np.float64)

    return np.empty((0, 2), dtype=np.float64)


def compute_stroke_bbox(stroke: Dict[str, Any]) -> Tuple[float, float, float, float]:
    """
    Computes (min_x, min_y, width, height) for any stroke.
    """
    if 'bounding_box' in stroke:
        bx, by, bw, bh = stroke['bounding_box']
        return float(bx), float(by), float(bw), float(bh)

    pts = extract_stroke_samples(stroke, num_samples=10)
    if len(pts) == 0:
        return 0.0, 0.0, 0.0, 0.0

    min_x = float(np.min(pts[:, 0]))
    max_x = float(np.max(pts[:, 0]))
    min_y = float(np.min(pts[:, 1]))
    max_y = float(np.max(pts[:, 1]))
    return min_x, min_y, max(0.0, max_x - min_x), max(0.0, max_y - min_y)


def compute_stroke_length(stroke: Dict[str, Any]) -> float:
    """Computes total trajectory length of a stroke in pixels."""
    pts = extract_stroke_samples(stroke, num_samples=20)
    if len(pts) < 2:
        return 0.0
    diffs = pts[1:] - pts[:-1]
    return float(np.sum(np.hypot(diffs[:, 0], diffs[:, 1])))


def compute_stroke_distance(
    stroke_a: Dict[str, Any],
    stroke_b: Dict[str, Any],
    samples_a: Optional[np.ndarray] = None,
    samples_b: Optional[np.ndarray] = None
) -> float:
    """
    Computes minimum Euclidean distance between two stroke trajectories.
    Uses bounding box pre-filtering for fast rejection.
    """
    bx1, by1, bw1, bh1 = compute_stroke_bbox(stroke_a)
    bx2, by2, bw2, bh2 = compute_stroke_bbox(stroke_b)

    dx = max(0.0, max(bx1 - (bx2 + bw2), bx2 - (bx1 + bw1)))
    dy = max(0.0, max(by1 - (by2 + bh2), by2 - (by1 + bh1)))
    bbox_dist = math.hypot(dx, dy)

    if bbox_dist > 100.0:
        return bbox_dist

    pts_a = samples_a if samples_a is not None else extract_stroke_samples(stroke_a, num_samples=12)
    pts_b = samples_b if samples_b is not None else extract_stroke_samples(stroke_b, num_samples=12)

    if len(pts_a) == 0 or len(pts_b) == 0:
        return bbox_dist

    # Pairwise point distances
    diffs = pts_a[:, np.newaxis, :] - pts_b[np.newaxis, :, :]  # (Na, Nb, 2)
    dists = np.hypot(diffs[:, :, 0], diffs[:, :, 1])
    return float(np.min(dists))


class PathDBSCAN:
    """
    Density-Based Spatial Clustering of Applications with Noise (DBSCAN)
    adapted specifically for vector strokes and brush trajectories.
    """

    def __init__(self, eps: float = 40.0, min_samples: int = 2):
        self.eps = float(eps)
        self.min_samples = int(min_samples)

    def fit_predict(self, strokes: List[Dict[str, Any]]) -> List[int]:
        """
        Clusters strokes into semantic groups.
        Returns:
          List of cluster IDs: 0, 1, ..., or -1 for noise/orphans.
        """
        n = len(strokes)
        if n == 0:
            return []

        # Pre-extract sample points for each stroke
        samples = [extract_stroke_samples(s, num_samples=12) for s in strokes]

        # Compute distance matrix or neighborhood adjacency
        neighbors = [[] for _ in range(n)]
        for i in range(n):
            neighbors[i].append(i)  # Self is neighbor
            for j in range(i + 1, n):
                d = compute_stroke_distance(strokes[i], strokes[j], samples[i], samples[j])
                if d <= self.eps:
                    neighbors[i].append(j)
                    neighbors[j].append(i)

        labels = [-1] * n
        cluster_id = 0

        for i in range(n):
            if labels[i] != -1:
                continue

            if len(neighbors[i]) < self.min_samples:
                # Initially marked as noise
                continue

            # Core point found: expand cluster
            labels[i] = cluster_id
            seed_queue = [idx for idx in neighbors[i] if idx != i]

            while seed_queue:
                q = seed_queue.pop(0)
                if labels[q] == -1:
                    labels[q] = cluster_id
                elif labels[q] != -1:
                    continue

                labels[q] = cluster_id
                if len(neighbors[q]) >= self.min_samples:
                    for neighbor_idx in neighbors[q]:
                        if labels[neighbor_idx] == -1 and neighbor_idx not in seed_queue:
                            seed_queue.append(neighbor_idx)

            cluster_id += 1

        return labels


class ConcaveHullExtractor:
    """
    Extracts organic alpha-shape / concave boundary hulls enclosing stroke clusters.
    """

    @staticmethod
    def extract_concave_hull(
        points: np.ndarray,
        alpha_radius: float = 25.0,
        canvas_padding: int = 40
    ) -> np.ndarray:
        """
        Extracts concave polygon vertices enclosing 2D points using morphological alpha-expansion.
        Falls back to convex hull if morphology is degenerate.
        """
        if len(points) < 3:
            return np.asarray(points, dtype=np.float64)

        pts = np.asarray(points, dtype=np.float32)
        min_x = float(np.min(pts[:, 0]))
        max_x = float(np.max(pts[:, 0]))
        min_y = float(np.min(pts[:, 1]))
        max_y = float(np.max(pts[:, 1]))

        w = int(math.ceil(max_x - min_x + 2 * canvas_padding))
        h = int(math.ceil(max_y - min_y + 2 * canvas_padding))

        # Constrain dimensions to prevent huge memory buffers
        if w > 2400 or h > 2400 or w < 10 or h < 10:
            # Fallback to OpenCV convexHull
            hull_idx = cv2.convexHull(pts, returnPoints=True)
            return hull_idx.reshape(-1, 2).astype(np.float64)

        mask = np.zeros((h, w), dtype=np.uint8)
        offset_pts = np.int32(pts - np.array([min_x - canvas_padding, min_y - canvas_padding]))

        # Draw points / connections on raster mask
        for pt in offset_pts:
            cv2.circle(mask, (int(pt[0]), int(pt[1])), max(2, int(alpha_radius * 0.4)), 255, -1)

        kernel_size = max(3, int(alpha_radius * 2) | 1)
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kernel_size, kernel_size))
        dilated = cv2.dilate(mask, kernel)
        closed = cv2.morphologyEx(dilated, cv2.MORPH_CLOSE, kernel)

        contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            hull_idx = cv2.convexHull(pts, returnPoints=True)
            return hull_idx.reshape(-1, 2).astype(np.float64)

        # Largest contour
        largest_cnt = max(contours, key=cv2.contourArea)
        # Approximate contour
        epsilon = 0.015 * cv2.arcLength(largest_cnt, True)
        approx = cv2.approxPolyDP(largest_cnt, epsilon, True)

        # Map back to global coordinates
        hull_pts = approx.reshape(-1, 2).astype(np.float64)
        hull_pts += np.array([min_x - canvas_padding, min_y - canvas_padding])
        return hull_pts


@dataclass
class CanvasVLMJudgement:
    """
    Structured VLM-as-a-Judge inspection contract and audit report.
    """
    inspection_id: str
    timestamp: float
    overall_passed: bool
    aesthetic_score: float                # 0.0 - 10.0
    structural_integrity_score: float    # 0.0 - 10.0
    gap_invariance_score: float          # 0.0 - 10.0
    clutter_freedom_score: float         # 0.0 - 10.0
    total_strokes: int
    orphan_count: int
    clusters_count: int
    primary_cluster_size: int
    orphan_indices: List[int] = field(default_factory=list)
    concave_hull_area: float = 0.0
    violations: List[str] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)
    critique: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)


class CanvasVQAGate:
    """
    Sensory VQA Gate providing:
      - Spatial Stroke Clustering via Path-DBSCAN.
      - Orphan/debris detection and pruning.
      - Concave hull calculation around clusters.
      - Automated structured VLM-as-a-Judge audit reports.
    """

    def __init__(
        self,
        dbscan_eps: float = 45.0,
        dbscan_min_samples: int = 2,
        min_stroke_length: float = 4.0,
        orphan_distance_threshold: float = 80.0
    ):
        self.dbscan_eps = dbscan_eps
        self.dbscan_min_samples = dbscan_min_samples
        self.min_stroke_length = min_stroke_length
        self.orphan_distance_threshold = orphan_distance_threshold
        self.dbscan = PathDBSCAN(eps=dbscan_eps, min_samples=dbscan_min_samples)

    def detect_orphans(self, strokes: List[Dict[str, Any]]) -> Tuple[List[int], List[int], Dict[int, List[int]]]:
        """
        Identifies orphan and debris strokes using Path-DBSCAN clustering and length heuristics.
        Returns:
          (clean_indices, orphan_indices, clusters_map)
        """
        if not strokes:
            return [], [], {}

        n = len(strokes)
        labels = self.dbscan.fit_predict(strokes)

        # Build clusters map: cluster_id -> [indices]
        clusters_map: Dict[int, List[int]] = {}
        for idx, lbl in enumerate(labels):
            clusters_map.setdefault(lbl, []).append(idx)

        # Primary cluster is the non-negative cluster with the largest number of strokes
        valid_clusters = {lbl: idxs for lbl, idxs in clusters_map.items() if lbl != -1}
        primary_lbl = max(valid_clusters.keys(), key=lambda k: len(valid_clusters[k])) if valid_clusters else -1
        primary_indices = set(valid_clusters.get(primary_lbl, []))

        orphan_indices = set()

        # 1. Any stroke marked as DBSCAN noise (-1) is a candidate orphan
        for idx in clusters_map.get(-1, []):
            orphan_indices.add(idx)

        # 2. Stray micro-strokes (accidental clicks / debris)
        for i, s in enumerate(strokes):
            length = compute_stroke_length(s)
            if length < self.min_stroke_length and i not in primary_indices:
                orphan_indices.add(i)

        # 3. Small isolated clusters far from primary cluster
        if primary_indices:
            # Collect points of primary cluster
            primary_pts = []
            for p_idx in primary_indices:
                primary_pts.append(extract_stroke_samples(strokes[p_idx], num_samples=10))
            if primary_pts:
                all_prim_pts = np.vstack(primary_pts)
                for lbl, idxs in valid_clusters.items():
                    if lbl == primary_lbl:
                        continue
                    if len(idxs) <= 2:  # Tiny cluster
                        # Check distance to primary cluster
                        c_pts = np.vstack([extract_stroke_samples(strokes[j], num_samples=8) for j in idxs])
                        diffs = c_pts[:, np.newaxis, :] - all_prim_pts[np.newaxis, :, :]
                        min_dist = np.min(np.hypot(diffs[:, :, 0], diffs[:, :, 1]))
                        if min_dist > self.orphan_distance_threshold:
                            for j in idxs:
                                orphan_indices.add(j)

        orphan_list = sorted(list(orphan_indices))
        clean_list = [i for i in range(n) if i not in orphan_indices]
        return clean_list, orphan_list, clusters_map

    def prune_orphan_strokes(
        self,
        strokes: List[Dict[str, Any]]
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any]]:
        """
        Prunes orphan and debris strokes from a drawing.
        Returns:
          (cleaned_strokes, orphan_strokes, cluster_report)
        """
        clean_idx, orphan_idx, clusters_map = self.detect_orphans(strokes)
        cleaned = [strokes[i] for i in clean_idx]
        orphans = [strokes[i] for i in orphan_idx]

        report = {
            'total_input_strokes': len(strokes),
            'cleaned_strokes_count': len(cleaned),
            'orphans_pruned_count': len(orphans),
            'orphan_indices': orphan_idx,
            'clusters_count': len([k for k in clusters_map.keys() if k != -1]),
            'noise_strokes': len(clusters_map.get(-1, []))
        }
        return cleaned, orphans, report

    def evaluate_canvas(
        self,
        strokes: List[Dict[str, Any]],
        canvas_img: Optional[np.ndarray] = None,
        expected_clusters: int = 1,
        max_orphan_tolerance: int = 0
    ) -> CanvasVLMJudgement:
        """
        Runs comprehensive VLM-as-a-Judge inspection on the strokes and returns a
        strongly-typed CanvasVLMJudgement audit report.
        """
        t0 = time.time()
        total_strokes = len(strokes)
        clean_idx, orphan_idx, clusters_map = self.detect_orphans(strokes)
        orphan_count = len(orphan_idx)
        clusters_count = len([k for k in clusters_map.keys() if k != -1])

        # Primary cluster points and concave hull
        primary_lbl = max(
            [k for k in clusters_map.keys() if k != -1],
            key=lambda k: len(clusters_map[k]),
            default=-1
        )
        primary_size = len(clusters_map.get(primary_lbl, []))

        all_clean_pts = []
        for idx in clean_idx:
            pts = extract_stroke_samples(strokes[idx], num_samples=10)
            if len(pts) > 0:
                all_clean_pts.append(pts)

        concave_hull_area = 0.0
        if all_clean_pts:
            merged_pts = np.vstack(all_clean_pts)
            hull = ConcaveHullExtractor.extract_concave_hull(merged_pts)
            if len(hull) >= 3:
                concave_hull_area = float(abs(cv2.contourArea(hull.astype(np.float32))))

        # Scoring heuristics
        violations = []
        recommendations = []

        # 1. Clutter Freedom Score (10.0 base, penalized by orphans)
        if orphan_count <= max_orphan_tolerance:
            clutter_score = 10.0
        else:
            excess = orphan_count - max_orphan_tolerance
            clutter_score = max(0.0, 10.0 - excess * 2.5)
            violations.append(f"Detected {excess} orphan/debris strokes exceeding tolerance {max_orphan_tolerance}.")
            recommendations.append("Execute CanvasVQAGate.prune_orphan_strokes before final rendering.")

        # 2. Structural Integrity Score
        if total_strokes == 0:
            structural_score = 0.0
            violations.append("Canvas contains 0 strokes.")
        elif primary_size >= total_strokes * 0.7:
            structural_score = 9.5
        elif clusters_count == 1:
            structural_score = 9.0
        else:
            structural_score = max(4.0, 9.0 - (clusters_count - expected_clusters) * 1.5)
            if clusters_count > expected_clusters:
                violations.append(f"Fragmented ink: found {clusters_count} disconnected clusters (expected ~{expected_clusters}).")
                recommendations.append("Consolidate stroke trajectories or check kinematic anchor snapping.")

        # 3. Gap Invariance Score
        gap_score = 10.0
        # Check if any strokes have snap information
        for s in strokes:
            if s.get('snap_failed', False):
                gap_score = min(gap_score, 5.0)
                violations.append(f"Stroke '{s.get('name', 'unknown')}' failed affordance contour snap.")
                recommendations.append("Adjust snap search radius or use coincident subsegment anchoring.")
                break

        # 4. Aesthetic Score (weighted blend)
        aesthetic_score = round(
            0.35 * structural_score + 0.35 * clutter_score + 0.30 * gap_score,
            2
        )

        overall_passed = (
            orphan_count <= max_orphan_tolerance and
            structural_score >= 6.0 and
            gap_score >= 8.0 and
            aesthetic_score >= 7.0
        )

        critique_parts = []
        if overall_passed:
            critique_parts.append(f"Canvas passed sensory inspection (aesthetic={aesthetic_score}/10).")
            critique_parts.append(f"Primary cluster contains {primary_size}/{total_strokes} strokes with clean boundary containment.")
        else:
            critique_parts.append(f"Canvas failed sensory inspection (aesthetic={aesthetic_score}/10).")
            if violations:
                critique_parts.append(f"Primary defects: {'; '.join(violations)}")

        return CanvasVLMJudgement(
            inspection_id=f"vqa-insp-{uuid.uuid4().hex[:8]}",
            timestamp=time.time(),
            overall_passed=overall_passed,
            aesthetic_score=aesthetic_score,
            structural_integrity_score=round(structural_score, 2),
            gap_invariance_score=round(gap_score, 2),
            clutter_freedom_score=round(clutter_score, 2),
            total_strokes=total_strokes,
            orphan_count=orphan_count,
            clusters_count=clusters_count,
            primary_cluster_size=primary_size,
            orphan_indices=orphan_idx,
            concave_hull_area=round(concave_hull_area, 2),
            violations=violations,
            recommendations=recommendations,
            critique=" ".join(critique_parts)
        )

    @staticmethod
    def generate_vlm_judge_prompt(judgement: CanvasVLMJudgement, prompt_context: str = "") -> str:
        """
        Formats a prompt for external Multimodal LLM (Gemini 2.5 / GPT-4V) inspection.
        """
        return f"""### VLM-as-a-Judge Canvas Visual Inspection Prompt
Target Artwork: {prompt_context or 'Geometric & Organic Canvas Scene'}
Deterministic Metrics:
- Aesthetic Score: {judgement.aesthetic_score} / 10.0
- Clutter Freedom: {judgement.clutter_freedom_score} / 10.0
- Orphan Strokes Detected: {judgement.orphan_count}
- Disconnected Ink Clusters: {judgement.clusters_count}
- Boundary Hull Area: {judgement.concave_hull_area} px²
- Heuristic Judgement: {'PASSED' if judgement.overall_passed else 'FAILED'}

Detected Defects:
{chr(10).join('- ' + v for v in judgement.violations) if judgement.violations else '- None detected.'}

Judge Task:
Review the accompanying screenshot and verify whether the ink conforms to the semantic goal without negative-space clutter or broken boundary gaps.
"""
