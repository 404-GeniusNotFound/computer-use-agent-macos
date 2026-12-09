#!/usr/bin/env python3
"""
👁️ UnifiedSensor: Biological Perception Engine (The Eyes)
Antigravity-OS Clustered Sensory Subsystem

Ingests multi-source UI element boundaries across:
  1. In-Tab DOM: getBoundingClientRect() via ChromeCDPInspector
  2. Native macOS Accessibility: AXUIElement hierarchy via resident AXDaemon / AccessibilityInspector
  3. Canvas & Flattened Pixels: OpenCV Canny edge contours via SoMTagger

Clusters and deduplicates candidate boundaries via Non-Maximum Suppression (NMS),
stamps high-contrast numbered pill badges [1], [2], [3] using ImageSoMStamper,
and maintains a thread-safe process-wide cache for O(1) lookup by UnifiedActuator.

Supports:
  - mode="som": Visual Set-of-Marks annotation + tag_map dictionary
  - mode="dom": Zero-vision structured DOM/AX tree extraction + DOM-first verification (<2ms via CDP)
  - mode="verify": Sensory assertion gates + real DOM verification truthfulness (<2ms via CDP)
  - mode="prime": Semantic modal arbitration & canvas unobstruction
  - mode="query_ax": Fast targeted AXUIElement lookup without dumping full hierarchy
"""

import os
import sys
import copy
import time
import json
import logging
import threading
from typing import Dict, Any, List, Optional, Tuple, Union

# Candidate import roots for Antigravity-OS
_CUR_DIR = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.abspath(os.path.join(_CUR_DIR, "..", ".."))
_SRC_DIR = os.path.join(_REPO_ROOT, "src")
_PLUGIN_SERVER_DIR = os.path.join(_REPO_ROOT, "plugin", "server")
for p in [_CUR_DIR, _SRC_DIR, _REPO_ROOT, _PLUGIN_SERVER_DIR]:
    if os.path.exists(p) and p not in sys.path:
        sys.path.insert(0, p)

logger = logging.getLogger("UnifiedSensor")

# Optional PIL and OpenCV imports
try:
    from PIL import Image, ImageDraw, ImageFont, ImageStat
    _HAS_PIL = True
except ImportError:
    _HAS_PIL = False

try:
    import cv2
    import numpy as np
    _HAS_CV2 = True
except ImportError:
    _HAS_CV2 = False

# Import perception components with graceful fallbacks
try:
    from perception.screencap import capture_screen
except ImportError:
    try:
        from src.perception.screencap import capture_screen
    except ImportError:
        try:
            from screencap import capture_screen
        except ImportError:
            def capture_screen(*args, **kwargs):
                return {"ok": False, "error": "screencap module unavailable"}

try:
    from perception.som_tagger import SoMTagger, _compute_iou
except ImportError:
    try:
        from src.perception.som_tagger import SoMTagger, _compute_iou
    except ImportError:
        try:
            from som_tagger import SoMTagger, _compute_iou
        except ImportError:
            SoMTagger = None
            def _compute_iou(b1, b2):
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

try:
    from perception.som_highlighter import ImageSoMStamper, ColorPaletteGenerator
except ImportError:
    try:
        from src.perception.som_highlighter import ImageSoMStamper, ColorPaletteGenerator
    except ImportError:
        try:
            from som_highlighter import ImageSoMStamper, ColorPaletteGenerator
        except ImportError:
            ImageSoMStamper = None
            ColorPaletteGenerator = None

try:
    from perception.chrome_cdp import ChromeCDPInspector
except ImportError:
    try:
        from src.perception.chrome_cdp import ChromeCDPInspector
    except ImportError:
        try:
            from chrome_cdp import ChromeCDPInspector
        except ImportError:
            ChromeCDPInspector = None

try:
    from daemon.client import AXDaemonClient
except ImportError:
    try:
        from src.daemon.client import AXDaemonClient
    except ImportError:
        AXDaemonClient = None

try:
    from perception.closed_loop_verifier import SemanticModalArbiter, ClosedLoopVerifier, verify_text_in_dom, inspect_modals
except ImportError:
    try:
        from src.perception.closed_loop_verifier import SemanticModalArbiter, ClosedLoopVerifier, verify_text_in_dom, inspect_modals
    except ImportError:
        SemanticModalArbiter = None
        ClosedLoopVerifier = None
        verify_text_in_dom = None
        inspect_modals = None

try:
    from perception.accessibility import AccessibilityInspector
except ImportError:
    try:
        from src.perception.accessibility import AccessibilityInspector
    except ImportError:
        try:
            from accessibility import AccessibilityInspector
        except ImportError:
            AccessibilityInspector = None


# Process-wide thread-safe cache
_CACHE_LOCK = threading.RLock()
_LATEST_TAG_MAP: Dict[str, Dict[str, Any]] = {}
_LATEST_SENSOR_OUTPUT: Dict[str, Any] = {}
_LATEST_IMAGE_PATH: Optional[str] = None
_LATEST_CLEAN_IMAGE_PATH: Optional[str] = None
_IPC_TAG_MAP_FILE: str = "/tmp/antigravity_latest_tag_map.json"


def get_latest_tag_map() -> Dict[str, Dict[str, Any]]:
    """Retrieve a thread-safe copy of the latest Set-of-Marks tag map (in-memory or IPC file)."""
    with _CACHE_LOCK:
        if _LATEST_TAG_MAP:
            return copy.deepcopy(_LATEST_TAG_MAP)
        # Fallback to filesystem cache for cross-process CLI invocations
        if os.path.exists(_IPC_TAG_MAP_FILE):
            try:
                with open(_IPC_TAG_MAP_FILE, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    return data
            except Exception:
                pass
        return {}


def set_latest_tag_map(
    tag_map: Dict[str, Dict[str, Any]],
    image_path: Optional[str] = None,
    clean_image_path: Optional[str] = None
):
    """Store the latest Set-of-Marks tag map and associated image paths in process cache and IPC file."""
    global _LATEST_TAG_MAP, _LATEST_IMAGE_PATH, _LATEST_CLEAN_IMAGE_PATH
    with _CACHE_LOCK:
        _LATEST_TAG_MAP = copy.deepcopy(tag_map)
        if image_path:
            _LATEST_IMAGE_PATH = image_path
        if clean_image_path:
            _LATEST_CLEAN_IMAGE_PATH = clean_image_path
        # Also persist to filesystem cache for cross-process access
        try:
            with open(_IPC_TAG_MAP_FILE, 'w', encoding='utf-8') as f:
                json.dump(tag_map, f)
        except Exception:
            pass


def get_latest_image_path() -> Optional[str]:
    """Retrieve the path to the most recent screenshot image."""
    with _CACHE_LOCK:
        return _LATEST_IMAGE_PATH


def get_latest_clean_image_path() -> Optional[str]:
    """Retrieve the path to the most recent clean (unstamped) screenshot image."""
    with _CACHE_LOCK:
        return _LATEST_CLEAN_IMAGE_PATH


def set_latest_clean_image_path(clean_image_path: Optional[str]):
    """Store the path to the most recent clean (unstamped) screenshot image."""
    global _LATEST_CLEAN_IMAGE_PATH
    with _CACHE_LOCK:
        _LATEST_CLEAN_IMAGE_PATH = clean_image_path


def clear_tag_map_cache():
    """Clear cached tag map, sensor output, and image paths."""
    global _LATEST_TAG_MAP, _LATEST_SENSOR_OUTPUT, _LATEST_IMAGE_PATH, _LATEST_CLEAN_IMAGE_PATH
    with _CACHE_LOCK:
        _LATEST_TAG_MAP = {}
        _LATEST_SENSOR_OUTPUT = {}
        _LATEST_IMAGE_PATH = None
        _LATEST_CLEAN_IMAGE_PATH = None
        if os.path.exists(_IPC_TAG_MAP_FILE):
            try:
                os.remove(_IPC_TAG_MAP_FILE)
            except Exception:
                pass


def deduplicate_boundaries(
    raw_candidates: List[Dict[str, Any]],
    iou_threshold: float = 0.35,
    min_area: int = 150,
    max_area: Optional[int] = None
) -> List[Dict[str, Any]]:
    """
    Cluster and deduplicate multi-source UI elements using Non-Maximum Suppression (NMS).
    Prioritizes sources with semantic rich metadata (DOM > AX > CONTOUR),
    and sorts surviving boxes into standard natural reading order (top-to-bottom, left-to-right).
    """
    if not raw_candidates:
        return []

    source_weights = {"dom": 3, "ax": 2, "contour": 1}

    valid_candidates = []
    for c in raw_candidates:
        x, y = int(c.get("x", 0)), int(c.get("y", 0))
        w, h = int(c.get("w", 0)), int(c.get("h", 0))
        area = w * h
        if w < 10 or h < 10 or area < min_area:
            continue
        if max_area and area > max_area:
            continue
        c["x"], c["y"], c["w"], c["h"] = x, y, w, h
        valid_candidates.append(c)

    if not valid_candidates:
        return []

    valid_candidates.sort(
        key=lambda c: (source_weights.get(c.get("source", "contour"), 0), c["w"] * c["h"]),
        reverse=True
    )

    kept: List[Dict[str, Any]] = []
    for cand in valid_candidates:
        b_cand = (cand["x"], cand["y"], cand["w"], cand["h"])
        overlap = False

        for k in kept:
            b_k = (k["x"], k["y"], k["w"], k["h"])
            iou = _compute_iou(b_cand, b_k)
            if iou > iou_threshold:
                overlap = True
                if not k.get("label") and cand.get("label"):
                    k["label"] = cand["label"]
                if not k.get("text") and cand.get("text"):
                    k["text"] = cand["text"]
                break

            cx, cy, cw, ch = b_cand
            kx, ky, kw, kh = b_k
            if cx >= kx - 4 and cy >= ky - 4 and (cx + cw) <= (kx + kw + 4) and (cy + ch) <= (ky + kh + 4):
                ratio = (cw * ch) / (kw * kh) if (kw * kh) > 0 else 0
                if ratio > 0.70:
                    overlap = True
                    break

        if not overlap:
            kept.append(cand)

    kept.sort(key=lambda c: (round(c["y"] / 25.0) * 25.0, c["x"]))
    return kept


class UnifiedSensor:
    """
    Biological Perception Engine (The Eyes).
    Fuses In-Tab DOM, Native macOS AX, and OpenCV Canny contours into an annotated
    Set-of-Marks visual representation with a process-wide cached tag_map.
    """

    _instance: Optional["UnifiedSensor"] = None

    def __init__(
        self,
        font_size: int = 12,
        mock: bool = False,
        verifier: Optional[Any] = None,
        arbiter: Optional[Any] = None,
        grounder: Optional[Any] = None,
        port: int = 9222,
        **kwargs: Any
    ):
        self.font_size = font_size
        self.mock = mock
        self.verifier = verifier
        self.arbiter = arbiter
        self.grounder = grounder
        self.port = port
        self._stamper: Optional[Any] = None
        if ImageSoMStamper is not None:
            try:
                self._stamper = ImageSoMStamper(font_size=font_size)
            except Exception:
                self._stamper = None

    @classmethod
    def get_sensor(cls) -> "UnifiedSensor":
        """Singleton accessor for UnifiedSensor."""
        if cls._instance is None:
            cls._instance = UnifiedSensor()
        return cls._instance

    @classmethod
    def get_latest_tag_map(cls) -> Dict[str, Dict[str, Any]]:
        """Retrieve thread-safe latest tag_map dictionary."""
        return get_latest_tag_map()

    @classmethod
    def set_latest_tag_map(
        cls,
        tag_map: Dict[str, Dict[str, Any]],
        image_path: Optional[str] = None,
        clean_image_path: Optional[str] = None
    ):
        """Update thread-safe process-wide tag_map cache."""
        set_latest_tag_map(tag_map, image_path, clean_image_path)

    @classmethod
    def get_latest_image_path(cls) -> Optional[str]:
        """Retrieve path to most recent screenshot image."""
        return get_latest_image_path()

    @classmethod
    def get_latest_clean_image_path(cls) -> Optional[str]:
        """Retrieve path to most recent clean (unstamped) screenshot image."""
        return get_latest_clean_image_path()

    @classmethod
    def set_latest_clean_image_path(cls, clean_image_path: Optional[str]):
        """Update thread-safe process-wide clean image path cache."""
        set_latest_clean_image_path(clean_image_path)

    @classmethod
    def clear_cache(cls):
        """Clear the process-wide cache."""
        clear_tag_map_cache()

    def _get_modal_context(
        self,
        tab_id: Optional[str] = None,
        mock: bool = False,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Inspects modals and dialogs using SemanticModalArbiter.inspect_modals.
        Returns structured modal context including dialog count, options, and unobstructed status.
        """
        if "modal_context" in kwargs and isinstance(kwargs["modal_context"], dict):
            ctx = dict(kwargs["modal_context"])
            if "has_gemini_sidebar" not in ctx:
                ctx["has_gemini_sidebar"] = False
            if "unobstructed" not in ctx:
                ctx["unobstructed"] = (
                    ctx.get("dialog_count", 0) == 0 and
                    not ctx.get("has_theme_sidebar", False) and
                    not ctx.get("has_gemini_sidebar", False) and
                    not ctx.get("has_dialog", False)
                )
            return ctx
        if "injected_modal_context" in kwargs and isinstance(kwargs["injected_modal_context"], dict):
            ctx = dict(kwargs["injected_modal_context"])
            if "has_gemini_sidebar" not in ctx:
                ctx["has_gemini_sidebar"] = False
            if "unobstructed" not in ctx:
                ctx["unobstructed"] = (
                    ctx.get("dialog_count", 0) == 0 and
                    not ctx.get("has_theme_sidebar", False) and
                    not ctx.get("has_gemini_sidebar", False) and
                    not ctx.get("has_dialog", False)
                )
            return ctx

        if self.arbiter is not None:
            try:
                res = self.arbiter.inspect_modals(tab_id=tab_id)
                if isinstance(res, dict):
                    if "unobstructed" not in res:
                        res["unobstructed"] = (
                            res.get("dialog_count", 0) == 0 and
                            not res.get("has_theme_sidebar", False) and
                            not res.get("has_gemini_sidebar", False) and
                            not res.get("has_dialog", False)
                        )
                    return res
            except Exception as e:
                logger.debug("UnifiedSensor arbiter.inspect_modals failed: %s", e)

        if SemanticModalArbiter is not None:
            try:
                arb = SemanticModalArbiter(port=self.port, mock=mock)
                res = arb.inspect_modals(tab_id=tab_id)
                if isinstance(res, dict):
                    if "unobstructed" not in res:
                        res["unobstructed"] = (
                            res.get("dialog_count", 0) == 0 and
                            not res.get("has_theme_sidebar", False) and
                            not res.get("has_gemini_sidebar", False) and
                            not res.get("has_dialog", False)
                        )
                    return res
            except Exception as e:
                logger.debug("UnifiedSensor SemanticModalArbiter failed: %s", e)

        return {
            "dialog_count": 0,
            "modal_count": 0,
            "has_dialog": False,
            "has_modal": False,
            "dialogs": [],
            "modals": [],
            "has_useful_choice": False,
            "has_theme_sidebar": False,
            "has_gemini_sidebar": False,
            "unobstructed": True
        }

    def _get_verifier(self, mock: bool = False, **kwargs) -> Optional[Any]:
        """Obtains a ClosedLoopVerifier instance."""
        if "verifier" in kwargs and kwargs["verifier"] is not None:
            return kwargs["verifier"]
        if self.verifier is not None:
            return self.verifier
        if ClosedLoopVerifier is not None:
            try:
                return ClosedLoopVerifier(port=self.port, mock=mock)
            except Exception as e:
                logger.debug("ClosedLoopVerifier instantiation failed: %s", e)
        return None

    def _collect_dom_boundaries(
        self,
        app_name: Optional[str],
        target_id_or_url: Optional[str],
        visible_only: bool = True,
        include_offscreen: bool = False,
        grounder: Optional[Any] = None
    ) -> List[Dict[str, Any]]:
        candidates = []
        if grounder is not None and hasattr(grounder, "extract_dom_elements"):
            try:
                raw_elements = grounder.extract_dom_elements(
                    app_name=app_name or "Google Chrome",
                    visible_only=visible_only,
                    include_offscreen=include_offscreen
                )
                for el in raw_elements:
                    rect = el.get("rect") or el.get("bounds", {})
                    w = rect.get("w", 0)
                    h = rect.get("h", 0)
                    if w > 0 and h > 0:
                        text_val = el.get("text") or el.get("id") or ""
                        candidates.append({
                            "x": int(rect.get("x", 0)),
                            "y": int(rect.get("y", 0)),
                            "w": int(w),
                            "h": int(h),
                            "role": el.get("role", "element"),
                            "label": text_val[:60],
                            "text": text_val[:60],
                            "id": str(el.get("id", "")),
                            "source": "dom"
                        })
                if candidates:
                    return candidates
            except Exception as e:
                logger.debug("grounder.extract_dom_elements error: %s", e)

        if ChromeCDPInspector is None:
            return candidates

        try:
            inspector = ChromeCDPInspector()
            if app_name and not any(k in app_name.lower() for k in ["chrome", "browser", "chromium", "brave", "edge"]):
                return candidates

            if hasattr(inspector, "extract_interactive_elements"):
                raw_elements = inspector.extract_interactive_elements(
                    tab_url_pattern=target_id_or_url,
                    visible_only=visible_only,
                    include_offscreen=include_offscreen
                )
            else:
                raw_elements = inspector.inspect(
                    tab_url_pattern=target_id_or_url,
                    visible_only=visible_only,
                    include_offscreen=include_offscreen
                )
            for el in raw_elements:
                b = el.get("bounds") or el.get("viewport_bounds", {})
                w = b.get("w", 0)
                h = b.get("h", 0)
                if w > 0 and h > 0:
                    text_val = el.get("text") or el.get("id") or ""
                    candidates.append({
                        "x": int(b.get("x", 0)),
                        "y": int(b.get("y", 0)),
                        "w": int(w),
                        "h": int(h),
                        "role": el.get("role", "element"),
                        "label": text_val[:60],
                        "text": text_val[:60],
                        "id": str(el.get("id", "")),
                        "source": "dom"
                    })
        except Exception as e:
            logger.debug("DOM boundary collection encountered exception: %s", e)

        return candidates

    def _collect_ax_boundaries(
        self,
        app_name: Optional[str],
        visible_only: bool = True,
        include_offscreen: bool = False,
        grounder: Optional[Any] = None
    ) -> List[Dict[str, Any]]:
        candidates = []
        if grounder is not None and hasattr(grounder, "extract_ax_elements"):
            try:
                raw_elements = grounder.extract_ax_elements(
                    app_name=app_name or "System",
                    visible_only=visible_only,
                    include_offscreen=include_offscreen
                )
                for el in raw_elements:
                    rect = el.get("rect") or el.get("bounds", {})
                    w = rect.get("w", 0)
                    h = rect.get("h", 0)
                    if w > 0 and h > 0:
                        text_val = el.get("text") or el.get("id") or ""
                        candidates.append({
                            "x": int(rect.get("x", 0)),
                            "y": int(rect.get("y", 0)),
                            "w": int(w),
                            "h": int(h),
                            "role": el.get("role", "element"),
                            "label": text_val[:60],
                            "text": text_val[:60],
                            "id": str(el.get("id", "")),
                            "source": "ax"
                        })
                if candidates:
                    return candidates
            except Exception as e:
                logger.debug("grounder.extract_ax_elements error: %s", e)

        if AXDaemonClient is not None:
            client = None
            try:
                client = AXDaemonClient(auto_spawn=False)
                if client.is_connected() or client.connect():
                    res = client.inspect_som(app_name=app_name)
                    if res.get("ok"):
                        marks = res.get("marks") or res.get("elements") or []
                        for m in marks:
                            b = m.get("bounds", [0, 0, 0, 0])
                            if len(b) >= 4 and b[2] > 0 and b[3] > 0:
                                label_val = m.get("label") or m.get("title") or m.get("name") or ""
                                candidates.append({
                                    "x": int(b[0]),
                                    "y": int(b[1]),
                                    "w": int(b[2]),
                                    "h": int(b[3]),
                                    "role": m.get("role", "element"),
                                    "label": label_val[:60],
                                    "text": (m.get("value") or label_val)[:60],
                                    "id": str(m.get("id", "")),
                                    "source": "ax"
                                })
                        if candidates:
                            return candidates
            except Exception as e:
                logger.debug("AXDaemon boundary inspection skipped: %s", e)
            finally:
                if client is not None:
                    try:
                        client.close()
                    except Exception:
                        pass

        if AccessibilityInspector is not None:
            try:
                inspector = AccessibilityInspector()
                pid = inspector.get_pid_for_name(app_name) if app_name else inspector.get_frontmost_pid()
                if pid:
                    raw_items: List[Dict[str, Any]] = []
                    app_ref = inspector._ax.AXUIElementCreateApplication(pid) if hasattr(inspector, "_ax") else None
                    if app_ref:
                        inspector.traverse_node(app_ref, depth=0, max_depth=6, elements=raw_items, max_elements=30, visible_only=visible_only, include_offscreen=include_offscreen)
                    for item in raw_items:
                        b = item.get("bounds", [0, 0, 0, 0])
                        if len(b) >= 4 and b[2] > 0 and b[3] > 0:
                            candidates.append({
                                "x": int(b[0]),
                                "y": int(b[1]),
                                "w": int(b[2]),
                                "h": int(b[3]),
                                "role": item.get("role", "element"),
                                "label": item.get("title", "")[:60],
                                "text": item.get("value", "")[:60],
                                "id": str(item.get("title", "")),
                                "source": "ax"
                            })
            except Exception as e:
                logger.debug("AccessibilityInspector boundary inspection skipped: %s", e)

        return candidates

    def _query_ax_targeted(
        self,
        app_name: Optional[str] = None,
        role: Optional[str] = None,
        title: Optional[str] = None,
        query: Optional[str] = None,
        max_results: int = 10,
        target_pid: Optional[int] = None,
        max_depth: int = 8,
        **kwargs
    ) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []

        if AccessibilityInspector is not None:
            try:
                inspector = AccessibilityInspector()
                pid = target_pid
                if not pid and app_name:
                    pid = inspector.get_pid_for_name(app_name)
                elif not pid:
                    pid = inspector.get_frontmost_pid()

                if pid:
                    if max_results == 1:
                        node = inspector.find_element(
                            target_pid=pid,
                            role=role,
                            title=title,
                            query=query,
                            max_depth=max_depth
                        )
                        if node:
                            b = node.get("bounds", [0, 0, 0, 0])
                            results.append({
                                "x": int(b[0]), "y": int(b[1]), "w": int(b[2]), "h": int(b[3]),
                                "role": node.get("role", "element"),
                                "title": node.get("title", ""),
                                "label": node.get("title", ""),
                                "value": node.get("value", ""),
                                "text": node.get("value", "") or node.get("title", ""),
                                "source": "ax"
                            })
                    else:
                        nodes = inspector.find_elements(
                            target_pid=pid,
                            role=role,
                            title=title,
                            query=query,
                            max_depth=max_depth,
                            max_elements=max_results
                        )
                        for node in nodes:
                            b = node.get("bounds", [0, 0, 0, 0])
                            results.append({
                                "x": int(b[0]), "y": int(b[1]), "w": int(b[2]), "h": int(b[3]),
                                "role": node.get("role", "element"),
                                "title": node.get("title", ""),
                                "label": node.get("title", ""),
                                "value": node.get("value", ""),
                                "text": node.get("value", "") or node.get("title", ""),
                                "source": "ax"
                            })
            except Exception as e:
                logger.debug("AccessibilityInspector targeted query failed: %s", e)

        if not results and AXDaemonClient is not None:
            client = None
            try:
                client = AXDaemonClient(auto_spawn=False)
                if client.is_connected() or client.connect():
                    res = client.inspect_som(app_name=app_name, pid=target_pid, max_depth=max_depth, max_elements=max_results * 3)
                    if res.get("ok"):
                        marks = res.get("marks") or res.get("elements") or []
                        for m in marks:
                            m_role = str(m.get("role", "")).lower()
                            m_title = str(m.get("title") or m.get("label") or m.get("name") or "").lower()
                            m_val = str(m.get("value") or "").lower()
                            m_matches = True
                            if role and role.lower() not in m_role:
                                m_matches = False
                            if title and title.lower() not in m_title:
                                m_matches = False
                            if query:
                                q = query.lower()
                                if q not in m_role and q not in m_title and q not in m_val:
                                    m_matches = False
                            if m_matches:
                                b = m.get("bounds", [0, 0, 0, 0])
                                results.append({
                                    "x": int(b[0]), "y": int(b[1]), "w": int(b[2]), "h": int(b[3]),
                                    "role": m.get("role", "element"),
                                    "title": m.get("title", m.get("label", "")),
                                    "label": m.get("label", m.get("title", "")),
                                    "text": m.get("value", m.get("title", "")),
                                    "source": "ax"
                                })
                                if len(results) >= max_results:
                                    break
            except Exception as e:
                logger.debug("AXDaemon targeted query failed: %s", e)
            finally:
                if client is not None:
                    try:
                        client.close()
                    except Exception:
                        pass

        return results

    def _collect_contour_boundaries(self, img_pil: Any) -> List[Dict[str, Any]]:
        candidates = []
        if img_pil is None:
            return candidates

        if SoMTagger is not None:
            try:
                tagger = SoMTagger()
                raw_boxes = tagger.detect_boxes(img_pil)
                for idx, b in enumerate(raw_boxes):
                    candidates.append({
                        "x": int(b[0]),
                        "y": int(b[1]),
                        "w": int(b[2]),
                        "h": int(b[3]),
                        "role": "contour",
                        "label": f"contour_{idx + 1}",
                        "text": "",
                        "id": f"contour_{idx + 1}",
                        "source": "contour"
                    })
            except Exception as e:
                logger.debug("SoMTagger contour detection skipped: %s", e)

        return candidates

    def _stamp_badges(
        self,
        img_pil: Any,
        elements: List[Dict[str, Any]],
        output_path: Optional[str] = None,
        quality: int = 75,
        format: Optional[str] = None
    ) -> Tuple[Any, Dict[str, Dict[str, Any]]]:
        tag_map: Dict[str, Dict[str, Any]] = {}
        if img_pil is None:
            return None, tag_map

        if self._stamper is not None:
            try:
                boxes = [(e["x"], e["y"], e["w"], e["h"]) for e in elements]
                annotated_img, mark_map = self._stamper.stamp_boxes(img_pil, boxes, start_index=1)

                for idx, el in enumerate(elements, start=1):
                    tag_key = str(idx)
                    cx = el["x"] + el["w"] // 2
                    cy = el["y"] + el["h"] // 2
                    tag_map[tag_key] = {
                        "id": tag_key,
                        "tag": f"[{tag_key}]",
                        "x": el["x"],
                        "y": el["y"],
                        "w": el["w"],
                        "h": el["h"],
                        "center_x": cx,
                        "center_y": cy,
                        "center": [cx, cy],
                        "role": el.get("role", "element"),
                        "label": el.get("label", ""),
                        "text": el.get("text", ""),
                        "source": el.get("source", "unknown")
                    }

                if output_path:
                    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
                    target_fmt = "JPEG"
                    if format:
                        target_fmt = "PNG" if format.lower() == "png" else "JPEG"
                    elif output_path.lower().endswith(".png"):
                        target_fmt = "PNG"

                    if hasattr(annotated_img, "save"):
                        if target_fmt == "JPEG":
                            annotated_img.convert("RGB").save(output_path, "JPEG", quality=quality, optimize=True)
                        else:
                            annotated_img.save(output_path, "PNG", optimize=True)
                    elif _HAS_CV2 and isinstance(annotated_img, np.ndarray):
                        if target_fmt == "JPEG":
                            cv2.imwrite(output_path, annotated_img, [cv2.IMWRITE_JPEG_QUALITY, quality])
                        else:
                            cv2.imwrite(output_path, annotated_img)

                return annotated_img, tag_map
            except Exception as e:
                logger.debug("ImageSoMStamper failed, falling back to built-in PIL stamper: %s", e)

        img = img_pil.copy().convert("RGB")
        draw = ImageDraw.Draw(img)

        pill_fill = (225, 29, 72)
        pill_outline = (255, 255, 255)
        text_color = (255, 255, 255)

        font = None
        if _HAS_PIL:
            font = ImageFont.load_default()

        for idx, el in enumerate(elements, start=1):
            tag_key = str(idx)
            x, y, w, h = el["x"], el["y"], el["w"], el["h"]
            cx, cy = x + w // 2, y + h // 2

            tag_map[tag_key] = {
                "id": tag_key,
                "tag": f"[{tag_key}]",
                "x": x,
                "y": y,
                "w": w,
                "h": h,
                "center_x": cx,
                "center_y": cy,
                "center": [cx, cy],
                "role": el.get("role", "element"),
                "label": el.get("label", ""),
                "text": el.get("text", ""),
                "source": el.get("source", "unknown")
            }

            draw.rectangle([x, y, x + w, y + h], outline=pill_fill, width=2)

            tag_text = f"[{tag_key}]"
            tw, th = 22, 12
            if font and hasattr(font, "getbbox"):
                try:
                    bb = font.getbbox(tag_text)
                    tw, th = bb[2] - bb[0], bb[3] - bb[1]
                except Exception:
                    pass

            pad_x, pad_y = 4, 1
            pw, ph = tw + (pad_x * 2), th + (pad_y * 2)
            px0, py0 = max(0, x), max(0, y - ph - 1)
            px1, py1 = px0 + pw, py0 + ph

            draw.rounded_rectangle([px0, py0, px1, py1], radius=3, fill=pill_fill, outline=pill_outline, width=1)
            draw.text((px0 + pad_x, py0 + pad_y - 1), tag_text, fill=text_color, font=font)

        if output_path:
            os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
            target_fmt = "JPEG"
            if format:
                target_fmt = "PNG" if format.lower() == "png" else "JPEG"
            elif output_path.lower().endswith(".png"):
                target_fmt = "PNG"

            if target_fmt == "JPEG":
                img.convert("RGB").save(output_path, "JPEG", quality=quality, optimize=True)
            else:
                img.save(output_path, "PNG", optimize=True)

        return img, tag_map

    def sense(
        self,
        app_name: str = "Google Chrome",
        mode: str = "som",
        output_path: str = "/tmp/antigravity_som.jpg",
        rect: Optional[Union[List[float], Tuple[float, ...]]] = None,
        engine: str = "auto",
        target_id_or_url: Optional[str] = None,
        mock: Optional[bool] = None,
        injected_elements: Optional[List[Dict[str, Any]]] = None,
        injected_image: Optional[Any] = None,
        clean_image_path: str = "/tmp/antigravity_clean.jpg",
        crop_rect: Optional[Union[List[float], Tuple[float, ...]]] = None,
        max_dimension: Optional[int] = None,
        quality: int = 75,
        format: Optional[str] = None,
        detect_blank_canvas: bool = False,
        blank_threshold: float = 1.0,
        visible_only: bool = True,
        include_offscreen: bool = False,
        **kwargs
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        mode_normalized = (mode or "som").strip().lower()
        is_mock = self.mock if mock is None else mock
        visible_only = kwargs.get("visible_only", visible_only)
        include_offscreen = kwargs.get("include_offscreen", include_offscreen)
        active_grounder = kwargs.get("grounder") or self.grounder
        clean_path = kwargs.get("clean_image_path") or clean_image_path or "/tmp/antigravity_clean.jpg"

        crop_rect = crop_rect if crop_rect is not None else kwargs.get("crop_rect")
        max_dimension = max_dimension if max_dimension is not None else kwargs.get("max_dimension")
        quality = quality if quality != 75 else kwargs.get("quality", 75)
        format = format if format is not None else kwargs.get("format")
        detect_blank = bool(
            detect_blank_canvas
            or kwargs.get("detect_blank_canvas", False)
            or kwargs.get("check_blank", False)
            or kwargs.get("detect_blank", False)
        )
        blank_thresh = float(
            kwargs.get("blank_threshold")
            if kwargs.get("blank_threshold") is not None
            else (blank_threshold if blank_threshold is not None else 1.0)
        )

        if crop_rect is not None:
            rect = crop_rect

        if kwargs.get("dismiss_modals") and SemanticModalArbiter is not None and not is_mock:
            try:
                arbiter = self.arbiter or SemanticModalArbiter(port=self.port, mock=is_mock, use_jev=True)
                if hasattr(arbiter, "arbitrate_modals"):
                    arbiter.arbitrate_modals(tab_id=target_id_or_url)
                else:
                    arbiter.resolve_modals(tab_id=target_id_or_url)
            except Exception:
                pass

        # Populate modal context via SemanticModalArbiter.inspect_modals(tab_id)
        modal_context = self._get_modal_context(tab_id=target_id_or_url, mock=is_mock, **kwargs)

        if mode_normalized == "query_ax":
            query = kwargs.get("query") or kwargs.get("search_query") or kwargs.get("text") or kwargs.get("target")
            role = kwargs.get("role")
            title = kwargs.get("title") or kwargs.get("label")
            max_results = int(kwargs.get("max_results") or kwargs.get("max_elements") or 10)
            target_pid = kwargs.get("target_pid") or kwargs.get("pid")
            first_only = bool(kwargs.get("first_only", False))
            if first_only:
                max_results = 1

            matched_elements: List[Dict[str, Any]] = []

            if injected_elements is not None:
                for el in injected_elements:
                    el_role = str(el.get("role", "")).lower()
                    el_title = str(el.get("title") or el.get("label") or el.get("text") or "").lower()
                    el_val = str(el.get("value") or "").lower()
                    m = True
                    if role and role.lower() not in el_role:
                        m = False
                    if title and title.lower() not in el_title:
                        m = False
                    if query:
                        q = query.lower()
                        if q not in el_role and q not in el_title and q not in el_val:
                            m = False
                    if m:
                        matched_elements.append(copy.deepcopy(el))
                        if len(matched_elements) >= max_results:
                            break
            elif is_mock:
                matched_elements.append({
                    "x": 100, "y": 100, "w": 80, "h": 30,
                    "center_x": 140, "center_y": 115, "center": [140, 115],
                    "role": role or "AXButton",
                    "title": title or query or "Mock Target",
                    "label": title or query or "Mock Target",
                    "text": title or query or "Mock Target",
                    "id": "mock-ax-01",
                    "source": "ax"
                })
            else:
                matched_elements = self._query_ax_targeted(
                    app_name=app_name,
                    role=role,
                    title=title,
                    query=query,
                    max_results=max_results,
                    target_pid=target_pid,
                    **kwargs
                )

            tag_map: Dict[str, Dict[str, Any]] = {}
            normalized_elements: List[Dict[str, Any]] = []
            for idx, el in enumerate(matched_elements, start=1):
                tag_key = str(idx)
                b_x = int(el.get("x", 0))
                b_y = int(el.get("y", 0))
                b_w = int(el.get("w", el.get("bounds", [0, 0, 0, 0])[2] if "bounds" in el else 0))
                b_h = int(el.get("h", el.get("bounds", [0, 0, 0, 0])[3] if "bounds" in el else 0))
                cx = int(el.get("center_x", b_x + b_w // 2))
                cy = int(el.get("center_y", b_y + b_h // 2))
                entry = {
                    "id": tag_key,
                    "tag": f"[{tag_key}]",
                    "x": b_x,
                    "y": b_y,
                    "w": b_w,
                    "h": b_h,
                    "center_x": cx,
                    "center_y": cy,
                    "center": [cx, cy],
                    "role": el.get("role", "element"),
                    "title": el.get("title", el.get("label", "")),
                    "label": el.get("label", el.get("title", ""))[:60],
                    "text": (el.get("text") or el.get("value") or el.get("title") or "")[:60],
                    "source": "ax"
                }
                tag_map[tag_key] = entry
                normalized_elements.append(entry)

            set_latest_tag_map(tag_map, None, clean_path)

            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return {
                "ok": True,
                "mode": "query_ax",
                "app_name": app_name,
                "query": query,
                "role": role,
                "title": title,
                "count": len(normalized_elements),
                "elements": normalized_elements,
                "tag_map": tag_map,
                "elapsed_ms": round(elapsed_ms, 2),
                **({"mock": True} if is_mock else {})
            }

        if mode_normalized == "prime":
            if is_mock:
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                return {
                    "ok": True,
                    "mode": "prime",
                    "unobstructed": modal_context.get("unobstructed", True),
                    "dialogs_cleared": 0,
                    "modal_context": modal_context,
                    "clean_image_path": clean_path,
                    "elapsed_ms": round(elapsed_ms, 2),
                    "mock": True
                }
            if SemanticModalArbiter is not None:
                try:
                    arbiter = self.arbiter or SemanticModalArbiter(port=self.port, mock=is_mock)
                    res = arbiter.resolve_modals(tab_id=target_id_or_url)
                    res["mode"] = "prime"
                    res["modal_context"] = self._get_modal_context(tab_id=target_id_or_url, mock=is_mock, **kwargs)
                    res["clean_image_path"] = clean_path
                    res["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
                    return res
                except Exception as e:
                    return {
                        "ok": False,
                        "mode": "prime",
                        "error": str(e),
                        "modal_context": modal_context,
                        "clean_image_path": clean_path,
                        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2)
                    }
            return {
                "ok": True,
                "mode": "prime",
                "unobstructed": modal_context.get("unobstructed", True),
                "modal_context": modal_context,
                "clean_image_path": clean_path,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2)
            }

        if mode_normalized == "verify":
            expected_texts = kwargs.get("expected_texts")
            capture_requested = kwargs.get("capture_screenshot") or kwargs.get("capture") or kwargs.get("capture_image")

            # Clean screenshot generation if requested or mock
            if capture_requested:
                if is_mock:
                    if _HAS_PIL:
                        w, h = 800, 600
                        if rect and len(rect) == 4 and rect[2] > 0 and rect[3] > 0:
                            w, h = int(rect[2]), int(rect[3])
                        if max_dimension and max(w, h) > max_dimension:
                            scale = max_dimension / float(max(w, h))
                            w, h = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
                        mock_img = Image.new("RGB", (w, h), color=(240, 240, 245))
                        target_fmt = "PNG" if (format and format.lower() == "png") or clean_path.lower().endswith(".png") else "JPEG"

                        if kwargs.get("clean_image_path") or clean_path != "/tmp/antigravity_clean.jpg":
                            os.makedirs(os.path.dirname(os.path.abspath(clean_path)), exist_ok=True)
                            if target_fmt == "JPEG":
                                mock_img.save(clean_path, "JPEG", quality=quality, optimize=True)
                            else:
                                mock_img.save(clean_path, "PNG", optimize=True)
                            set_latest_clean_image_path(clean_path)
                        if output_path and output_path != clean_path:
                            os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
                            out_fmt = "PNG" if (format and format.lower() == "png") or output_path.lower().endswith(".png") else "JPEG"
                            if out_fmt == "JPEG":
                                mock_img.save(output_path, "JPEG", quality=quality, optimize=True)
                            else:
                                mock_img.save(output_path, "PNG", optimize=True)
                else:
                    capture_screen(
                        output_path=clean_path,
                        app_name=app_name,
                        rect=rect,
                        crop_rect=crop_rect,
                        max_dimension=max_dimension,
                        quality=quality,
                        format=format,
                        engine=engine,
                        target_id_or_url=target_id_or_url,
                        mock=mock
                    )
                    if output_path and output_path != clean_path and os.path.exists(clean_path):
                        try:
                            import shutil
                            shutil.copyfile(clean_path, output_path)
                        except Exception:
                            pass
                    if os.path.exists(clean_path):
                        set_latest_clean_image_path(clean_path)
            elif is_mock and output_path and not os.path.exists(output_path) and _HAS_PIL:
                if output_path != "/tmp/antigravity_clean.jpg":
                    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
                    w, h = 800, 600
                    if rect and len(rect) == 4 and rect[2] > 0 and rect[3] > 0:
                        w, h = int(rect[2]), int(rect[3])
                    if max_dimension and max(w, h) > max_dimension:
                        scale = max_dimension / float(max(w, h))
                        w, h = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
                    mock_img = Image.new("RGB", (w, h), color=(240, 240, 245))
                    out_fmt = "PNG" if (format and format.lower() == "png") or output_path.lower().endswith(".png") else "JPEG"
                    if out_fmt == "JPEG":
                        mock_img.save(output_path, "JPEG", quality=quality, optimize=True)
                    else:
                        mock_img.save(output_path, "PNG", optimize=True)

            # Evaluate canvas obstruction
            is_canvas_obstructed = (
                modal_context.get("has_dialog", False) or
                modal_context.get("dialog_count", 0) > 0 or
                modal_context.get("has_theme_sidebar", False) or
                modal_context.get("has_gemini_sidebar", False) or
                not modal_context.get("unobstructed", True)
            )

            is_error = False
            error_msg = None

            # Eliminate default verified=True when expected_texts is missing or canvas is obstructed
            is_expected_missing = (
                expected_texts is None or
                (isinstance(expected_texts, (list, tuple, str)) and len(expected_texts) == 0)
            )
            expected_list = [expected_texts] if isinstance(expected_texts, str) else list(expected_texts) if expected_texts is not None else []

            if is_expected_missing:
                verified = False
                verification_info = {
                    "verified": False,
                    "tier": 1,
                    "tier_name": "dom_svg_caret_readback",
                    "reason": "Missing expected_texts for verification",
                    "found_texts": [],
                    "missing_texts": [],
                    "elapsed_ms": 0.0
                }
                missing_texts = []
                found_texts = []
            elif is_canvas_obstructed:
                verified = False
                verification_info = {
                    "verified": False,
                    "tier": 1,
                    "tier_name": "dom_svg_caret_readback",
                    "reason": "Canvas is obstructed by modal dialog, theme sidebar, or Gemini sidebar",
                    "modal_context": modal_context,
                    "found_texts": [],
                    "missing_texts": expected_list,
                    "elapsed_ms": 0.0
                }
                missing_texts = expected_list
                found_texts = []
            else:
                # DOM-first verification via ClosedLoopVerifier.verify_text_in_dom (<2ms without capturing/stamping images)
                verifier = self._get_verifier(mock=is_mock, **kwargs)

                if "injected_dom_texts" in kwargs:
                    dom_texts = kwargs["injected_dom_texts"]
                    found_texts = [t for t in expected_list if any(t.lower() in str(d).lower() for d in dom_texts)]
                    missing_texts = [t for t in expected_list if t not in found_texts]
                    verified = (len(missing_texts) == 0)
                    verification_info = {
                        "verified": verified,
                        "tier": 1,
                        "tier_name": "dom_svg_caret_readback",
                        "found_texts": found_texts,
                        "missing_texts": missing_texts,
                        "all_texts": dom_texts,
                        "elapsed_ms": 0.42,
                        "mock": is_mock
                    }
                elif verifier is not None:
                    try:
                        v_res = verifier.verify_text_in_dom(tab_id=target_id_or_url, expected_texts=expected_list)
                        verified = bool(v_res.get("verified", False))
                        verification_info = v_res
                        missing_texts = v_res.get("missing_texts", [])
                        found_texts = v_res.get("found_texts", [])
                        if v_res.get("error"):
                            is_error = True
                            error_msg = v_res.get("error")
                        elif not verified and ("unreachable" in v_res.get("reason", "").lower() or "cdp" in v_res.get("reason", "").lower()):
                            is_error = True
                            error_msg = v_res.get("reason", "CDP unreachable")
                    except Exception as e:
                        logger.debug("ClosedLoopVerifier.verify_text_in_dom error: %s", e)
                        verified = False
                        is_error = True
                        error_msg = f"CDP unreachable: {e}"
                        verification_info = {
                            "verified": False,
                            "error": error_msg,
                            "reason": f"CDP connection failed: {e}",
                            "found_texts": [],
                            "missing_texts": expected_list
                        }
                        missing_texts = expected_list
                        found_texts = []
                else:
                    verified = False
                    is_error = True
                    error_msg = "ClosedLoopVerifier module or CDP unavailable"
                    verification_info = {
                        "verified": False,
                        "error": error_msg,
                        "reason": "ClosedLoopVerifier module or CDP unavailable",
                        "found_texts": [],
                        "missing_texts": expected_list
                    }
                    missing_texts = expected_list
                    found_texts = []

            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            ret = {
                "ok": not is_error,
                "mode": "verify",
                "verified": verified,
                "verification": verification_info,
                "missing_texts": missing_texts,
                "found_texts": found_texts,
                "expected_texts": expected_list,
                "image_path": output_path,
                "clean_image_path": clean_path,
                "modal_context": modal_context,
                "app_name": app_name,
                "elapsed_ms": round(elapsed_ms, 2),
                "quality": quality,
                **({"crop_rect": crop_rect} if crop_rect is not None else {}),
                **({"max_dimension": max_dimension} if max_dimension is not None else {}),
                **({"format": format} if format is not None else {}),
                **({"mock": True} if is_mock else {})
            }
            if is_error and error_msg:
                ret["error"] = error_msg
            return ret

        img_pil = None
        if injected_image is not None:
            img_pil = injected_image if hasattr(injected_image, "convert") else Image.fromarray(injected_image)
            if img_pil is not None:
                # Apply crop if rect/crop_rect provided
                if rect and len(rect) == 4 and rect[2] > 0 and rect[3] > 0:
                    cx0 = max(0, int(rect[0]))
                    cy0 = max(0, int(rect[1]))
                    cx1 = min(img_pil.width, int(rect[0] + rect[2]))
                    cy1 = min(img_pil.height, int(rect[1] + rect[3]))
                    if cx1 > cx0 and cy1 > cy0:
                        img_pil = img_pil.crop((cx0, cy0, cx1, cy1))
                # Apply max_dimension
                if max_dimension and max_dimension > 0 and max(img_pil.width, img_pil.height) > max_dimension:
                    scale = max_dimension / float(max(img_pil.width, img_pil.height))
                    nw = max(1, int(round(img_pil.width * scale)))
                    nh = max(1, int(round(img_pil.height * scale)))
                    resample = getattr(Image, "Resampling", Image).LANCZOS
                    img_pil = img_pil.resize((nw, nh), resample=resample)

            # Save clean unstamped capture (zero SOM bounding boxes/numbers)
            if _HAS_PIL and img_pil is not None:
                if kwargs.get("clean_image_path") or clean_path != "/tmp/antigravity_clean.jpg" or not is_mock:
                    os.makedirs(os.path.dirname(os.path.abspath(clean_path)), exist_ok=True)
                    target_fmt = "PNG" if (format and format.lower() == "png") or clean_path.lower().endswith(".png") else "JPEG"
                    if target_fmt == "JPEG":
                        img_pil.convert("RGB").save(clean_path, "JPEG", quality=quality, optimize=True)
                    else:
                        img_pil.save(clean_path, "PNG", optimize=True)
                    set_latest_clean_image_path(clean_path)
        elif mode_normalized == "som" or detect_blank:
            if is_mock:
                if os.path.exists(clean_path) and _HAS_PIL:
                    try:
                        img_pil = Image.open(clean_path).convert("RGB")
                    except Exception:
                        img_pil = None
                if img_pil is None and _HAS_PIL:
                    w, h = 800, 600
                    if rect and len(rect) == 4 and rect[2] > 0 and rect[3] > 0:
                        w, h = int(rect[2]), int(rect[3])
                    if max_dimension and max(w, h) > max_dimension:
                        scale = max_dimension / float(max(w, h))
                        w, h = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
                    img_pil = Image.new("RGB", (w, h), color=(240, 240, 245))
                    if kwargs.get("clean_image_path") or clean_path != "/tmp/antigravity_clean.jpg":
                        os.makedirs(os.path.dirname(os.path.abspath(clean_path)), exist_ok=True)
                        target_fmt = "PNG" if (format and format.lower() == "png") or clean_path.lower().endswith(".png") else "JPEG"
                        if target_fmt == "JPEG":
                            img_pil.save(clean_path, "JPEG", quality=quality, optimize=True)
                        else:
                            img_pil.save(clean_path, "PNG", optimize=True)
                        set_latest_clean_image_path(clean_path)
            else:
                # Capture clean screenshot first via ScreenCaptureKit
                cap_res = capture_screen(
                    output_path=clean_path,
                    app_name=app_name,
                    rect=rect,
                    crop_rect=crop_rect,
                    max_dimension=max_dimension,
                    quality=quality,
                    format=format,
                    engine=engine,
                    target_id_or_url=target_id_or_url,
                    mock=mock
                )
                if os.path.exists(clean_path) and _HAS_PIL:
                    try:
                        img_pil = Image.open(clean_path).convert("RGB")
                    except Exception:
                        img_pil = None
                # Purge synthetic placeholder image creation when not in mock mode!
                # Live execution must NEVER generate or return fake colored/blank rectangles.
                if os.path.exists(clean_path):
                    set_latest_clean_image_path(clean_path)
                else:
                    set_latest_clean_image_path(None)

        # Compute pixel variance in <2ms using PIL ImageStat or np.var
        variance = 0.0
        if img_pil is not None:
            try:
                if _HAS_PIL and hasattr(img_pil, "convert"):
                    stat = ImageStat.Stat(img_pil.convert("L"))
                    variance = float(stat.var[0]) if stat and stat.var else 0.0
                elif _HAS_CV2 and isinstance(img_pil, np.ndarray):
                    gray = cv2.cvtColor(img_pil, cv2.COLOR_BGR2GRAY) if len(img_pil.shape) == 3 else img_pil
                    variance = float(np.var(gray))
            except Exception as e:
                logger.debug("UnifiedSensor variance calculation error: %s", e)
                variance = 0.0

        if detect_blank and variance < blank_thresh:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            set_latest_tag_map({}, None, clean_path)
            return {
                "ok": True,
                "status": "SUCCESS",
                "canvas_state": "blank",
                "is_blank": True,
                "variance": round(float(variance), 4),
                "elements_detected": 0,
                "count": 0,
                "elements": [],
                "tag_map": {},
                "mode": mode_normalized,
                "clean_image_path": clean_path,
                "image_path": None,
                "elapsed_ms": round(elapsed_ms, 2)
            }

        candidates: List[Dict[str, Any]] = []

        if injected_elements is not None:
            candidates.extend(copy.deepcopy(injected_elements))
        else:
            dom_boxes = self._collect_dom_boundaries(
                app_name,
                target_id_or_url,
                visible_only=visible_only,
                include_offscreen=include_offscreen,
                grounder=active_grounder
            )
            candidates.extend(dom_boxes)

            ax_boxes = self._collect_ax_boundaries(
                app_name,
                visible_only=visible_only,
                include_offscreen=include_offscreen,
                grounder=active_grounder
            )
            candidates.extend(ax_boxes)

            if img_pil is not None:
                cv_boxes = self._collect_contour_boundaries(img_pil)
                candidates.extend(cv_boxes)

        deduped = deduplicate_boundaries(candidates)

        if mode_normalized == "dom":
            tag_map: Dict[str, Dict[str, Any]] = {}
            for idx, el in enumerate(deduped, start=1):
                tag_key = str(idx)
                cx = el["x"] + el["w"] // 2
                cy = el["y"] + el["h"] // 2
                tag_map[tag_key] = {
                    "id": tag_key,
                    "tag": f"[{tag_key}]",
                    "x": el["x"],
                    "y": el["y"],
                    "w": el["w"],
                    "h": el["h"],
                    "center_x": cx,
                    "center_y": cy,
                    "center": [cx, cy],
                    "role": el.get("role", "element"),
                    "label": el.get("label", ""),
                    "text": el.get("text", ""),
                    "source": el.get("source", "unknown")
                }

            set_latest_tag_map(tag_map, None, clean_path)

            # Optional DOM verification if expected_texts provided
            expected_texts = kwargs.get("expected_texts")
            v_res = None
            verified = None
            if expected_texts is not None:
                exp_list = [expected_texts] if isinstance(expected_texts, str) else list(expected_texts)
                if "injected_dom_texts" in kwargs:
                    dom_texts = kwargs["injected_dom_texts"]
                    found_texts = [t for t in exp_list if any(t.lower() in str(d).lower() for d in dom_texts)]
                    missing_texts = [t for t in exp_list if t not in found_texts]
                    verified = (len(missing_texts) == 0)
                    v_res = {
                        "verified": verified,
                        "tier": 1,
                        "tier_name": "dom_svg_caret_readback",
                        "found_texts": found_texts,
                        "missing_texts": missing_texts,
                        "all_texts": dom_texts,
                        "elapsed_ms": 0.42,
                        "mock": is_mock
                    }
                else:
                    verifier = self._get_verifier(mock=is_mock, **kwargs)
                    if verifier is not None:
                        try:
                            v_res = verifier.verify_text_in_dom(tab_id=target_id_or_url, expected_texts=exp_list)
                            verified = bool(v_res.get("verified", False))
                        except Exception as e:
                            logger.debug("DOM text verification in mode='dom' failed: %s", e)
                            verified = False
                            v_res = {"verified": False, "error": str(e)}

            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            ret = {
                "ok": True,
                "mode": "dom",
                "count": len(tag_map),
                "tag_map": tag_map,
                "elements": list(tag_map.values()),
                "modal_context": modal_context,
                "clean_image_path": clean_path,
                "app_name": app_name,
                "visible_only": visible_only,
                "include_offscreen": include_offscreen,
                "elapsed_ms": round(elapsed_ms, 2)
            }
            if v_res is not None:
                ret["verification"] = v_res
                ret["verified"] = verified
                ret["found_texts"] = v_res.get("found_texts", [])
                ret["missing_texts"] = v_res.get("missing_texts", [])
            if detect_blank:
                ret["status"] = "SUCCESS"
                ret["canvas_state"] = "active"
                ret["is_blank"] = False
                ret["variance"] = round(float(variance), 4)
                ret["elements_detected"] = len(tag_map)
            return ret

        tagged_img, tag_map = self._stamp_badges(
            img_pil, deduped, output_path=output_path,
            quality=quality, format=format
        )

        set_latest_tag_map(tag_map, output_path, clean_path)

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        ret = {
            "ok": True,
            "mode": "som",
            "image_path": output_path,
            "clean_image_path": clean_path,
            "count": len(tag_map),
            "tag_map": tag_map,
            "elements": list(tag_map.values()),
            "modal_context": modal_context,
            "app_name": app_name,
            "visible_only": visible_only,
            "include_offscreen": include_offscreen,
            "elapsed_ms": round(elapsed_ms, 2),
            "quality": quality,
            **({"crop_rect": crop_rect} if crop_rect is not None else {}),
            **({"max_dimension": max_dimension} if max_dimension is not None else {}),
            **({"format": format} if format is not None else {})
        }
        if detect_blank:
            ret["status"] = "SUCCESS"
            ret["canvas_state"] = "active"
            ret["is_blank"] = False
            ret["variance"] = round(float(variance), 4)
            ret["elements_detected"] = len(tag_map)
        return ret


_SENSOR = UnifiedSensor.get_sensor()


def sense(**kwargs) -> Dict[str, Any]:
    """Convenience function routing directly to the UnifiedSensor singleton."""
    return _SENSOR.sense(**kwargs)


def get_sensor() -> UnifiedSensor:
    """Return the UnifiedSensor process-wide singleton."""
    return UnifiedSensor.get_sensor()
