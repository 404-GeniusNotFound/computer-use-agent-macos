#!/usr/bin/env python3
"""
🎨 Test Suite: Canvas Application Scene Introspection & Anti-DOM-Hacking Guardrails
Antigravity-OS Perception Subsystem

Verifies that ClosedLoopVerifier:
  1. Inspects canvas scene text via JS_DOM_INTROSPECTION:
     - window.realAPI (getSceneElements, getElements, elements, store)
     - window.excalidrawAPI (getSceneElements, getSceneElementsIncludingDeleted, elements)
     - tldraw window editors (editor, tldraw, tldrawApp)
     - React Fiber stateNode on .excalidraw / canvas container
  2. Aggregates canvas_texts in JS_DOM_INTROSPECTION and verify_text_in_dom
  3. Correctly reports canvas_texts in mock mode and sensory-gated execution
  4. Passes end-to-end JavaScript evaluation in Node.js (when available)
"""

import os
import sys
import json
import shutil
import tempfile
import unittest
import subprocess
from unittest.mock import MagicMock, patch

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.perception.closed_loop_verifier import ClosedLoopVerifier


class TestCanvasIntrospection(unittest.TestCase):
    """Unit tests for canvas scene text introspection in ClosedLoopVerifier."""

    def setUp(self):
        self.mock_inspector = MagicMock()
        self.mock_actuator = MagicMock()
        self.verifier = ClosedLoopVerifier(
            cdp_inspector=self.mock_inspector,
            cdp_actuator=self.mock_actuator,
            mock=False
        )

    def test_01_js_dom_introspection_contains_canvas_step_and_keys(self):
        """JS_DOM_INTROSPECTION contains Step 5 for canvas scene introspection and exposes canvas_texts."""
        js = self.verifier.JS_DOM_INTROSPECTION
        self.assertIn("5. Canvas Application Scene Introspection", js)
        self.assertIn("window.realAPI", js)
        self.assertIn("window.excalidrawAPI", js)
        self.assertIn("reactFiber", js)
        self.assertIn("canvasTexts", js)
        self.assertIn("canvas_texts: canvasTexts", js)

    def test_02_verify_text_in_dom_extracts_canvas_texts(self):
        """verify_text_in_dom successfully verifies text present in canvas_texts."""
        self.mock_inspector.execute_cdp_js.return_value = {
            "count": 3,
            "svg_texts": [],
            "editable_texts": [],
            "input_texts": [],
            "canvas_texts": ["Architecture Blueprint", "Ingestion Gateway", "Worker Cluster"],
            "selection": "",
            "caret_selection": "",
            "all_texts": ["Architecture Blueprint", "Ingestion Gateway", "Worker Cluster"],
            "texts": ["Architecture Blueprint", "Ingestion Gateway", "Worker Cluster"],
            "joined": "Architecture Blueprint Ingestion Gateway Worker Cluster",
            "elapsed_ms": 0.42
        }

        res = self.verifier.verify_text_in_dom(
            expected_texts=["Architecture Blueprint", "Ingestion Gateway"]
        )

        self.assertTrue(res["verified"])
        self.assertEqual(res["tier"], 1)
        self.assertEqual(res["found_texts"], ["Architecture Blueprint", "Ingestion Gateway"])
        self.assertEqual(res["missing_texts"], [])
        self.assertIn("canvas_texts", res)
        self.assertEqual(
            res["canvas_texts"],
            ["Architecture Blueprint", "Ingestion Gateway", "Worker Cluster"]
        )
        self.assertIn("canvas_texts", res["sources"])
        self.assertEqual(
            res["sources"]["canvas_texts"],
            ["Architecture Blueprint", "Ingestion Gateway", "Worker Cluster"]
        )

    def test_03_verify_text_in_dom_partial_canvas_missing(self):
        """verify_text_in_dom correctly identifies missing texts when only partial match exists in canvas."""
        self.mock_inspector.execute_cdp_js.return_value = {
            "count": 1,
            "svg_texts": [],
            "editable_texts": [],
            "input_texts": [],
            "canvas_texts": ["System Overview"],
            "selection": "",
            "caret_selection": "",
            "all_texts": ["System Overview"],
            "texts": ["System Overview"],
            "joined": "System Overview",
            "elapsed_ms": 0.35
        }

        res = self.verifier.verify_text_in_dom(
            expected_texts=["System Overview", "NonExistent Canvas Node"]
        )

        self.assertFalse(res["verified"])
        self.assertIn("System Overview", res["found_texts"])
        self.assertIn("NonExistent Canvas Node", res["missing_texts"])
        self.assertEqual(res["canvas_texts"], ["System Overview"])

    def test_04_verify_text_in_dom_multi_source_aggregation(self):
        """verify_text_in_dom verifies across hybrid SVG, editable, input, and canvas text sources."""
        self.mock_inspector.execute_cdp_js.return_value = {
            "count": 4,
            "svg_texts": ["Slide Title 1"],
            "editable_texts": ["Notes Body"],
            "input_texts": ["Form Field"],
            "canvas_texts": ["Excalidraw Diagram Node"],
            "selection": "",
            "caret_selection": "",
            "all_texts": [
                "Slide Title 1",
                "Notes Body",
                "Form Field",
                "Excalidraw Diagram Node"
            ],
            "texts": [
                "Slide Title 1",
                "Notes Body",
                "Form Field",
                "Excalidraw Diagram Node"
            ],
            "joined": "Slide Title 1 Notes Body Form Field Excalidraw Diagram Node",
            "elapsed_ms": 0.55
        }

        res = self.verifier.verify_text_in_dom(
            expected_texts=["Slide Title 1", "Excalidraw Diagram Node", "Notes Body"]
        )

        self.assertTrue(res["verified"])
        self.assertEqual(len(res["missing_texts"]), 0)
        self.assertEqual(len(res["found_texts"]), 3)
        self.assertIn("canvas_texts", res)
        self.assertIn("canvas_texts", res["sources"])

    def test_05_mock_mode_contains_canvas_texts(self):
        """verify_text_in_dom in mock mode includes canvas_texts in return dict and sources."""
        mock_verifier = ClosedLoopVerifier(mock=True)
        res = mock_verifier.verify_text_in_dom(expected_texts=["Synthetic Slide"])

        self.assertTrue(res["verified"])
        self.assertIn("canvas_texts", res)
        self.assertIn("canvas_texts", res["sources"])
        self.assertIsInstance(res["canvas_texts"], list)
        self.assertIsInstance(res["sources"]["canvas_texts"], list)

    def test_06_node_execution_realapi_and_excalidrawapi(self):
        """When Node.js is available, verifies JS_DOM_INTROSPECTION parses realAPI and excalidrawAPI."""
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node binary not available in environment")

        js = self.verifier.JS_DOM_INTROSPECTION
        node_test_script = f"""
const window = {{
  realAPI: {{
    getSceneElements: () => [
      {{ text: "Component A: Ingestion" }},
      {{ props: {{ text: "Component B: Transformer" }} }}
    ]
  }},
  excalidrawAPI: {{
    getSceneElements: () => [
      {{ text: "Component C: Lakehouse" }}
    ]
  }}
}};
const document = {{
  querySelector: () => null,
  querySelectorAll: () => []
}};
const result = {js};
console.log(JSON.stringify(result));
"""
        proc = subprocess.run(
            [node_bin, "-e", node_test_script],
            capture_output=True,
            text=True,
            timeout=5
        )
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        data = json.loads(proc.stdout.strip())
        self.assertIn("canvas_texts", data)
        self.assertIn("Component A: Ingestion", data["canvas_texts"])
        self.assertIn("Component B: Transformer", data["canvas_texts"])
        self.assertIn("Component C: Lakehouse", data["canvas_texts"])
        self.assertIn("Component A: Ingestion", data["all_texts"])

    def test_07_node_execution_react_fiber_on_excalidraw(self):
        """When Node.js is available, verifies JS_DOM_INTROSPECTION inspects React Fiber on .excalidraw host."""
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node binary not available in environment")

        js = self.verifier.JS_DOM_INTROSPECTION
        node_test_script = f"""
const mockHost = {{
  '__reactFiber$testFiber123': {{
    stateNode: {{
      getSceneElements: () => [
        {{ text: "Fiber Element 1" }},
        {{ rawText: "Fiber Element 2" }}
      ]
    }}
  }}
}};
const window = {{}};
const document = {{
  querySelector: (sel) => sel === '.excalidraw' ? mockHost : null,
  querySelectorAll: () => []
}};
const result = {js};
console.log(JSON.stringify(result));
"""
        proc = subprocess.run(
            [node_bin, "-e", node_test_script],
            capture_output=True,
            text=True,
            timeout=5
        )
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        data = json.loads(proc.stdout.strip())
        self.assertIn("canvas_texts", data)
        self.assertIn("Fiber Element 1", data["canvas_texts"])
        self.assertIn("Fiber Element 2", data["canvas_texts"])
        self.assertIn("Fiber Element 1", data["all_texts"])


if __name__ == "__main__":
    unittest.main()
