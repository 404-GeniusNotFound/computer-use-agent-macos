#!/usr/bin/env python3
"""
Set-of-Marks (SoM) Color Bounding Box Highlighter
Antigravity-OS Universal Perception Subsystem

Provides:
1. HighlighterMode Enum: VISIBLE_BOXES, EPHEMERAL_FLASH, OFFSCREEN_BUFFER, ZERO_VISION_DOM
2. ColorPaletteGenerator: Golden-ratio hue spacing (i * 137.5 deg mod 360) and pre-computed HSV ranges
3. DOMSoMInjector: Generates JS injecting singleton div#antigravity-som-container (pointer-events: none,
   z-index: 2147483647) over 100% strictly interactive elements only with 2px borders and [1], [2] badges,
   plus clear_highlights()
4. ImageSoMStamper: Stamps colored boxes onto offscreen image buffers
"""

import os
import sys
import json
import enum
import math
import colorsys
from dataclasses import dataclass, field
from typing import List, Dict, Tuple, Optional, Union, Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

try:
    import cv2
    _HAS_CV2 = True
except ImportError:
    _HAS_CV2 = False


class HighlighterMode(str, enum.Enum):
    """Modes of operation for the Set-of-Marks highlighter."""
    VISIBLE_BOXES = "VISIBLE_BOXES"          # Injects persistent visible boxes & badges into DOM
    EPHEMERAL_FLASH = "EPHEMERAL_FLASH"      # Injects temporary boxes that auto-dismiss or dismiss on trigger
    OFFSCREEN_BUFFER = "OFFSCREEN_BUFFER"    # Zero DOM pollution; stamps annotations directly to image buffer
    ZERO_VISION_DOM = "ZERO_VISION_DOM"      # Pure DOM-level interactive grounding without visual badges


@dataclass
class MarkColor:
    """Represents a discrete color in the golden-ratio palette with pre-computed HSV ranges."""
    index: int
    hue_deg: float
    rgb: Tuple[int, int, int]
    bgr: Tuple[int, int, int]
    hex: str
    hsv_cv: Tuple[int, int, int]       # OpenCV format: H: 0..179, S: 0..255, V: 0..255
    hsv_lower: Tuple[int, int, int]    # Primary lower HSV bound
    hsv_upper: Tuple[int, int, int]    # Primary upper HSV bound
    hsv_ranges: List[Tuple[Tuple[int, int, int], Tuple[int, int, int]]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "index": self.index,
            "hue_deg": self.hue_deg,
            "rgb": list(self.rgb),
            "bgr": list(self.bgr),
            "hex": self.hex,
            "hsv_cv": list(self.hsv_cv),
            "hsv_lower": list(self.hsv_lower),
            "hsv_upper": list(self.hsv_upper),
            "hsv_ranges": [(list(low), list(high)) for low, high in self.hsv_ranges]
        }


class ColorPaletteGenerator:
    """
    Generates high-contrast, visually distinguishable colors using golden-ratio hue spacing:
    hue = (seed_hue + i * 137.5) % 360.0
    Pre-computes exact HSV ranges (including hue-wraparound handling) for real-time OpenCV segmentation.
    """

    GOLDEN_RATIO_ANGLE = 137.507764  # Golden angle in degrees

    def __init__(
        self,
        seed_hue: float = 0.0,
        saturation: float = 0.95,
        value: float = 0.95,
        hue_tolerance: int = 8,
        min_saturation: int = 120,
        min_value: int = 120,
    ):
        self.seed_hue = float(seed_hue)
        self.saturation = float(saturation)
        self.value = float(value)
        self.hue_tolerance = int(hue_tolerance)
        self.min_saturation = int(min_saturation)
        self.min_value = int(min_value)
        self._cache: Dict[int, MarkColor] = {}

    def get_color(self, index: int) -> MarkColor:
        """Computes or retrieves pre-computed MarkColor for a given mark index (1-indexed or 0-indexed)."""
        if index in self._cache:
            return self._cache[index]

        # Golden-ratio hue calculation: (seed_hue + i * 137.5) % 360.0
        hue_deg = (self.seed_hue + (index * self.GOLDEN_RATIO_ANGLE)) % 360.0

        # RGB calculation
        r_f, g_f, b_f = colorsys.hsv_to_rgb(hue_deg / 360.0, self.saturation, self.value)
        r = int(round(r_f * 255.0))
        g = int(round(g_f * 255.0))
        b = int(round(b_f * 255.0))
        rgb = (r, g, b)
        bgr = (b, g, r)
        hex_code = f"#{r:02X}{g:02X}{b:02X}"

        # OpenCV HSV (H: 0..179, S: 0..255, V: 0..255)
        h_cv = int(round((hue_deg / 360.0) * 179.0)) % 180
        s_cv = int(round(self.saturation * 255.0))
        v_cv = int(round(self.value * 255.0))
        hsv_cv = (h_cv, s_cv, v_cv)

        # Pre-compute HSV ranges with wraparound handling
        hsv_ranges: List[Tuple[Tuple[int, int, int], Tuple[int, int, int]]] = []
        low_h = h_cv - self.hue_tolerance
        high_h = h_cv + self.hue_tolerance

        if low_h < 0:
            # Wrap around 0/180
            hsv_ranges.append(((0, self.min_saturation, self.min_value), (high_h, 255, 255)))
            hsv_ranges.append(((180 + low_h, self.min_saturation, self.min_value), (179, 255, 255)))
            primary_lower = (0, self.min_saturation, self.min_value)
            primary_upper = (high_h, 255, 255)
        elif high_h > 179:
            # Wrap around 180/0
            hsv_ranges.append(((low_h, self.min_saturation, self.min_value), (179, 255, 255)))
            hsv_ranges.append(((0, self.min_saturation, self.min_value), (high_h - 180, 255, 255)))
            primary_lower = (low_h, self.min_saturation, self.min_value)
            primary_upper = (179, 255, 255)
        else:
            primary_lower = (low_h, self.min_saturation, self.min_value)
            primary_upper = (high_h, 255, 255)
            hsv_ranges.append((primary_lower, primary_upper))

        color = MarkColor(
            index=index,
            hue_deg=hue_deg,
            rgb=rgb,
            bgr=bgr,
            hex=hex_code,
            hsv_cv=hsv_cv,
            hsv_lower=primary_lower,
            hsv_upper=primary_upper,
            hsv_ranges=hsv_ranges,
        )
        self._cache[index] = color
        return color

    def get_palette(self, count: int, start_index: int = 1) -> List[MarkColor]:
        """Returns a list of MarkColor objects for a batch of elements."""
        return [self.get_color(i) for i in range(start_index, start_index + count)]

    def create_mask(self, hsv_frame: np.ndarray, color_or_index: Union[MarkColor, int]) -> np.ndarray:
        """
        Applies pre-computed HSV ranges using cv2.inRange and bitwise OR across wrapped ranges.
        Executes in microsecond timeframes on Apple Silicon.
        """
        if not _HAS_CV2:
            raise RuntimeError("OpenCV (cv2) is required for create_mask")

        if isinstance(color_or_index, int):
            color = self.get_color(color_or_index)
        else:
            color = color_or_index

        mask = np.zeros(hsv_frame.shape[:2], dtype=np.uint8)
        for lower, upper in color.hsv_ranges:
            sub_mask = cv2.inRange(
                hsv_frame,
                np.array(lower, dtype=np.uint8),
                np.array(upper, dtype=np.uint8),
            )
            mask = cv2.bitwise_or(mask, sub_mask)
        return mask


class DOMSoMInjector:
    """
    Generates JavaScript to inject singleton container `div#antigravity-som-container`
    (pointer-events: none, z-index: 2147483647) over strictly interactive elements only.
    Supports mode toggling (VISIBLE_BOXES, EPHEMERAL_FLASH, OFFSCREEN_BUFFER, ZERO_VISION_DOM)
    and teardown via clear_highlights().
    """

    CONTAINER_ID = "antigravity-som-container"

    # Strictly interactive DOM selector matching user requirements
    INTERACTIVE_SELECTORS = (
        "button, a[href], input:not([type='hidden']), textarea, select, "
        "[role='button'], [role='link'], [role='checkbox'], [role='radio'], "
        "[role='switch'], [role='menuitem'], [role='tab'], [role='combobox'], "
        "[role='searchbox'], [contenteditable='true'], [tabindex]:not([tabindex='-1'])"
    )

    def __init__(self, palette_generator: Optional[ColorPaletteGenerator] = None):
        self.palette = palette_generator or ColorPaletteGenerator()

    def generate_injection_script(
        self,
        mode: Union[HighlighterMode, str] = HighlighterMode.VISIBLE_BOXES,
        max_elements: int = 150,
        flash_duration_ms: int = 400,
        container_id: Optional[str] = None,
    ) -> str:
        """
        Generates self-executing JavaScript IIFE string to evaluate in the browser / CDP session.
        Returns a JSON string of detected interactive element bounding boxes and mark assignments.
        """
        c_id = container_id or self.CONTAINER_ID
        mode_str = mode.value if isinstance(mode, HighlighterMode) else str(mode)

        # Pre-generate colors JSON for up to max_elements
        palette_list = [self.palette.get_color(i).to_dict() for i in range(1, max_elements + 1)]
        palette_json = json.dumps(palette_list)

        js_script = f"""
(function() {{
  const CONTAINER_ID = '{c_id}';
  const MODE = '{mode_str}';
  const MAX_ELEMENTS = {max_elements};
  const FLASH_DURATION_MS = {flash_duration_ms};
  const PALETTE = {palette_json};

  // Helper to remove any existing container for singleton invariant
  function removeExistingContainer() {{
    const old = document.getElementById(CONTAINER_ID);
    if (old && old.parentNode) {{
      old.parentNode.removeChild(old);
    }}
  }}

  // 1. Offscreen Buffer Mode: Zero DOM manipulation
  if (MODE === 'OFFSCREEN_BUFFER') {{
    return JSON.stringify({{
      mode: MODE,
      container_id: CONTAINER_ID,
      elements_marked: 0,
      elements: []
    }});
  }}

  // Always clean up existing container first
  removeExistingContainer();

  // 2. Query strictly interactive elements
  const selector = "{self.INTERACTIVE_SELECTORS}";
  const rawElements = Array.from(document.querySelectorAll(selector));

  const validElements = [];
  for (let i = 0; i < rawElements.length; i++) {{
    const el = rawElements[i];

    // Filter disabled elements
    if (el.disabled || el.getAttribute('aria-disabled') === 'true') continue;

    // Filter hidden or collapsed elements
    const rect = el.getBoundingClientRect();
    if (rect.width < 4 || rect.height < 4) continue;

    const style = window.getComputedStyle(el);
    if (style.display === 'none' || style.visibility === 'hidden' || parseFloat(style.opacity || '1') <= 0) continue;
    if (style.pointerEvents === 'none') continue;

    // Viewport visibility check
    const inViewport = (
      rect.bottom > 0 &&
      rect.right > 0 &&
      rect.top < (window.innerHeight || document.documentElement.clientHeight) &&
      rect.left < (window.innerWidth || document.documentElement.clientWidth)
    );
    if (!inViewport) continue;

    // Deduplication check: Avoid duplicate marks if child/parent are both in interactive list
    let isDuplicate = false;
    for (let j = 0; j < validElements.length; j++) {{
      const other = validElements[j].element;
      if (other.contains(el) && (other.tagName === 'BUTTON' || other.tagName === 'A')) {{
        isDuplicate = true;
        break;
      }}
    }}
    if (isDuplicate) continue;

    validElements.push({{ element: el, rect: rect }});
    if (validElements.length >= MAX_ELEMENTS) break;
  }}

  // 3. ZERO_VISION_DOM Mode: Extract coordinates without DOM visual injection
  if (MODE === 'ZERO_VISION_DOM') {{
    const results = validElements.map((item, idx) => {{
      const index = idx + 1;
      const rect = item.rect;
      const color = PALETTE[idx % PALETTE.length];
      const text = (item.element.innerText || item.element.getAttribute('aria-label') || item.element.value || '').trim().slice(0, 60);
      return {{
        index: index,
        tag: item.element.tagName.toLowerCase(),
        text: text,
        rect: {{
          x: Math.round(rect.left),
          y: Math.round(rect.top),
          w: Math.round(rect.width),
          h: Math.round(rect.height)
        }},
        center: {{
          x: Math.round(rect.left + rect.width / 2),
          y: Math.round(rect.top + rect.height / 2)
        }},
        color: color
      }};
    }});

    return JSON.stringify({{
      mode: MODE,
      container_id: null,
      elements_marked: results.length,
      elements: results
    }});
  }}

  // 4. VISIBLE_BOXES or EPHEMERAL_FLASH: Inject singleton overlay container
  const container = document.createElement('div');
  container.id = CONTAINER_ID;
  container.style.position = 'fixed';
  container.style.top = '0px';
  container.style.left = '0px';
  container.style.width = '100vw';
  container.style.height = '100vh';
  container.style.pointerEvents = 'none';
  container.style.zIndex = '2147483647';
  container.style.margin = '0';
  container.style.padding = '0';
  container.style.boxSizing = 'border-box';
  container.style.overflow = 'hidden';

  const results = [];

  for (let idx = 0; idx < validElements.length; idx++) {{
    const item = validElements[idx];
    const index = idx + 1;
    const rect = item.rect;
    const color = PALETTE[idx % PALETTE.length];
    const hex = color.hex;

    // High-contrast 2px bounding box
    const box = document.createElement('div');
    box.id = 'som-box-' + index;
    box.style.position = 'absolute';
    box.style.left = rect.left + 'px';
    box.style.top = rect.top + 'px';
    box.style.width = rect.width + 'px';
    box.style.height = rect.height + 'px';
    box.style.border = '2px solid ' + hex;
    box.style.boxSizing = 'border-box';
    box.style.pointerEvents = 'none';
    box.style.backgroundColor = 'transparent';

    // High-contrast badge [1], [2]
    const badge = document.createElement('div');
    badge.textContent = '[' + index + ']';
    badge.style.position = 'absolute';
    badge.style.top = '-14px';
    badge.style.left = '-2px';
    badge.style.backgroundColor = hex;
    badge.style.color = '#FFFFFF';
    badge.style.fontSize = '10px';
    badge.style.fontFamily = 'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace';
    badge.style.fontWeight = 'bold';
    badge.style.lineHeight = '12px';
    badge.style.padding = '1px 3px';
    badge.style.borderRadius = '3px';
    badge.style.boxShadow = '0px 1px 3px rgba(0,0,0,0.6)';
    badge.style.pointerEvents = 'none';
    badge.style.whiteSpace = 'nowrap';

    box.appendChild(badge);
    container.appendChild(box);

    const text = (item.element.innerText || item.element.getAttribute('aria-label') || item.element.value || '').trim().slice(0, 60);
    results.push({{
      index: index,
      tag: item.element.tagName.toLowerCase(),
      text: text,
      rect: {{
        x: Math.round(rect.left),
        y: Math.round(rect.top),
        w: Math.round(rect.width),
        h: Math.round(rect.height)
      }},
      center: {{
        x: Math.round(rect.left + rect.width / 2),
        y: Math.round(rect.top + rect.height / 2)
      }},
      color: color
    }});
  }}

  document.body.appendChild(container);

  // If EPHEMERAL_FLASH, schedule auto-removal
  if (MODE === 'EPHEMERAL_FLASH') {{
    setTimeout(function() {{
      removeExistingContainer();
    }}, FLASH_DURATION_MS);
  }}

  return JSON.stringify({{
    mode: MODE,
    container_id: CONTAINER_ID,
    elements_marked: results.length,
    elements: results
  }});
}})();
"""
        return js_script.strip()

    def generate_cleanup_script(self, container_id: Optional[str] = None) -> str:
        """Generates JS script to remove singleton container from DOM."""
        c_id = container_id or self.CONTAINER_ID
        return f"""
(function() {{
  const c = document.getElementById('{c_id}');
  if (c && c.parentNode) {{
    c.parentNode.removeChild(c);
    return true;
  }}
  return false;
}})();
""".strip()

    def clear_highlights(self, runner_fn=None) -> bool:
        """
        Executes or validates cleanup. If a runner callable (like page.evaluate or cdp_client.eval)
        is provided, runs the cleanup script.
        """
        script = self.generate_cleanup_script()
        if runner_fn is not None:
            try:
                res = runner_fn(script)
                return bool(res)
            except Exception:
                return False
        return True

    def parse_injection_result(self, raw_result: Union[str, Dict[str, Any]]) -> Dict[str, Any]:
        """Parses the return value from executing the injection script."""
        if isinstance(raw_result, str):
            try:
                return json.loads(raw_result)
            except Exception as e:
                return {"error": str(e), "elements": []}
        elif isinstance(raw_result, dict):
            return raw_result
        return {"error": "Invalid result format", "elements": []}


class ImageSoMStamper:
    """
    Stamps colored boxes and [1], [2] badges directly onto offscreen image buffers.
    Supports both PIL.Image and NumPy (OpenCV BGR/RGB) arrays.
    """

    def __init__(self, palette_generator: Optional[ColorPaletteGenerator] = None, font_size: int = 12):
        self.palette = palette_generator or ColorPaletteGenerator()
        self.font = self._load_system_font(font_size)

    def _load_system_font(self, font_size: int):
        candidates = [
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
            "/System/Library/Fonts/SFNSText.ttf",
            "/System/Library/Fonts/Geneva.ttf",
        ]
        for path in candidates:
            if os.path.exists(path):
                try:
                    return ImageFont.truetype(path, font_size)
                except Exception:
                    continue
        return ImageFont.load_default()

    def stamp_boxes(
        self,
        image_input: Union[str, Image.Image, np.ndarray],
        boxes: List[Union[Tuple[int, int, int, int], Dict[str, Any]]],
        start_index: int = 1,
    ) -> Tuple[Union[Image.Image, np.ndarray], Dict[int, Dict[str, Any]]]:
        """
        Stamps bounding boxes with 2px borders and [idx] pill badges.
        Returns:
            annotated_image (in same format as input: PIL Image or np.ndarray)
            mark_mapping {index: {"rect": (x, y, w, h), "center": (cx, cy), "color": MarkColor, "tag": "[1]"}}
        """
        is_numpy = isinstance(image_input, np.ndarray)
        if isinstance(image_input, str):
            img_pil = Image.open(image_input).convert("RGB")
        elif isinstance(image_input, Image.Image):
            img_pil = image_input.copy().convert("RGB")
        elif is_numpy:
            # Assume OpenCV BGR ndarray
            if len(image_input.shape) == 2:
                rgb_arr = cv2.cvtColor(image_input, cv2.COLOR_GRAY2RGB)
            elif image_input.shape[2] == 3:
                rgb_arr = cv2.cvtColor(image_input, cv2.COLOR_BGR2RGB)
            else:
                rgb_arr = cv2.cvtColor(image_input, cv2.COLOR_BGRA2RGB)
            img_pil = Image.fromarray(rgb_arr)
        else:
            raise ValueError("Unsupported image input type")

        draw = ImageDraw.Draw(img_pil)
        mark_map: Dict[int, Dict[str, Any]] = {}

        for idx_offset, box in enumerate(boxes):
            mark_index = start_index + idx_offset
            color = self.palette.get_color(mark_index)

            if isinstance(box, dict):
                x = int(box.get("x", 0))
                y = int(box.get("y", 0))
                w = int(box.get("w", box.get("width", 0)))
                h = int(box.get("h", box.get("height", 0)))
            else:
                x, y, w, h = [int(v) for v in box]

            center_x = x + (w // 2)
            center_y = y + (h // 2)

            mark_map[mark_index] = {
                "index": mark_index,
                "tag": f"[{mark_index}]",
                "rect": (x, y, w, h),
                "center": (center_x, center_y),
                "color": color,
                "hex": color.hex,
                "rgb": color.rgb,
                "bgr": color.bgr,
            }

            # 1. 2px Bounding box rectangle
            border_color = color.rgb
            draw.rectangle([x, y, x + w, y + h], outline=border_color, width=2)

            # 2. Pill badge [mark_index]
            tag_text = f"[{mark_index}]"
            try:
                bbox = self.font.getbbox(tag_text)
                tw = bbox[2] - bbox[0]
                th = bbox[3] - bbox[1]
            except Exception:
                tw, th = 22, 12

            pad_x, pad_y = 4, 1
            pill_w = tw + (pad_x * 2)
            pill_h = th + (pad_y * 2)

            pill_x0 = max(0, x)
            pill_y0 = max(0, y - pill_h - 1)
            pill_x1 = pill_x0 + pill_w
            pill_y1 = pill_y0 + pill_h

            # Draw rounded pill badge with color fill
            draw.rounded_rectangle(
                [pill_x0, pill_y0, pill_x1, pill_y1],
                radius=3,
                fill=color.rgb,
                outline=(255, 255, 255),
                width=1,
            )

            # High-contrast badge text
            draw.text(
                (pill_x0 + pad_x, pill_y0 + pad_y - 1),
                tag_text,
                fill=(255, 255, 255),
                font=self.font,
            )

        if is_numpy:
            # Convert back to OpenCV BGR numpy array
            annotated_arr = np.array(img_pil)
            return cv2.cvtColor(annotated_arr, cv2.COLOR_RGB2BGR), mark_map
        return img_pil, mark_map
