#!/usr/bin/env python3
"""
🧪 Automated Test Suite: Kinematic Rig, Canvas VQA Gate, & Hatching Engine
Antigravity-OS Universal Creative Subsystem

Validates:
  1. 0.0px collar and bell gap invariance in KinematicAnchorTree (SE(2) sockets & coincident subsegments).
  2. Orphan stroke detection and pruning in CanvasVQAGate (Path-DBSCAN & sensory VLM contract).
  3. Strict boundary containment in HatchingEngine (RK4 streamlines confined to closed polygons with 0 negative space clutter).
  4. End-to-end integration with HybridPaintingOrchestrator and MCP Server presets.

Exit Code: 0 on 100% green assertions.
"""

import sys
import os
import math
import unittest
import numpy as np
import cv2

# Ensure src is in sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SRC_DIR = os.path.join(PROJECT_ROOT, 'src')
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from creative.kinematic_rig import (
    SE2Transform,
    DockingSocket,
    KinematicNode,
    KinematicAnchorTree,
    create_cat_with_accessories_rig
)
from perception.canvas_vqa import (
    PathDBSCAN,
    ConcaveHullExtractor,
    CanvasVQAGate,
    CanvasVLMJudgement,
    compute_stroke_length,
    compute_stroke_bbox
)
from creative.hatching_engine import (
    DirectionalField,
    HatchingEngine
)
from creative.hybrid_painter import (
    HybridPaintingOrchestrator,
    create_synthetic_canvas
)
from mcp.server import (
    handle_tool_call,
    list_tools
)


class TestKinematicRig(unittest.TestCase):
    """Unit tests for SE(2) hierarchical transforms, docking sockets, and 0.0px gap invariance."""

    def test_01_se2_transform_algebra(self):
        """Verify SE(2) matrix composition, inversion, and point transformation properties."""
        # 1. Identity transform
        ident = SE2Transform()
        pt = (12.5, -45.0)
        self.assertAlmostEqual(ident.apply(pt)[0], pt[0], places=5)
        self.assertAlmostEqual(ident.apply(pt)[1], pt[1], places=5)

        # 2. 90-degree counter-clockwise rotation around origin + translation
        tf = SE2Transform(x=10.0, y=20.0, theta=math.pi / 2.0, scale=2.0)
        # Point (1, 0) rotated by 90° -> (0, 1), scaled by 2 -> (0, 2), translated -> (10, 22)
        res = tf.apply((1.0, 0.0))
        self.assertAlmostEqual(res[0], 10.0, places=5)
        self.assertAlmostEqual(res[1], 22.0, places=5)

        # 3. Composition: T1 @ T2
        tf1 = SE2Transform(x=50.0, y=100.0, theta=0.5, scale=1.2)
        tf2 = SE2Transform(x=20.0, y=-10.0, theta=-0.2, scale=0.8)
        tf_comp = tf1.compose(tf2)

        # Matrix composition must match analytical composition
        m_comp = tf1.to_matrix() @ tf2.to_matrix()
        tf_from_m = SE2Transform.from_matrix(m_comp)
        self.assertAlmostEqual(tf_comp.x, tf_from_m.x, places=5)
        self.assertAlmostEqual(tf_comp.y, tf_from_m.y, places=5)
        self.assertAlmostEqual(tf_comp.theta, tf_from_m.theta, places=5)
        self.assertAlmostEqual(tf_comp.scale, tf_from_m.scale, places=5)

        # 4. Inversion: T @ T^-1 = Identity
        tf_inv = tf1.inverse()
        tf_ident = tf1.compose(tf_inv)
        self.assertAlmostEqual(tf_ident.x, 0.0, places=5)
        self.assertAlmostEqual(tf_ident.y, 0.0, places=5)
        self.assertAlmostEqual(tf_ident.theta, 0.0, places=5)
        self.assertAlmostEqual(tf_ident.scale, 1.0, places=5)

    def test_02_parametric_docking_sockets(self):
        """Verify boundary arc-length sampling, tangent and outward normal orthogonal properties."""
        angles = np.linspace(0, 2 * math.pi, 50, endpoint=False)
        circle_pts = np.column_stack([100.0 * np.cos(angles), 100.0 * np.sin(angles)])
        node = KinematicNode(name="circular_hull", boundary_points=circle_pts)

        # Add sockets at quadrant points: u = 0.0, 0.25, 0.5, 0.75
        s0 = node.add_docking_socket("east_socket", 0.0)
        s1 = node.add_docking_socket("north_socket", 0.25)
        s2 = node.add_docking_socket("west_socket", 0.5)
        s3 = node.add_docking_socket("south_socket", 0.75)

        for s in (s0, s1, s2, s3):
            # Tangent and normal must be orthogonal: dot product == 0
            dot_prod = s.tangent[0] * s.normal[0] + s.tangent[1] * s.normal[1]
            self.assertAlmostEqual(dot_prod, 0.0, places=5)
            # Unit norm
            self.assertAlmostEqual(math.hypot(s.tangent[0], s.tangent[1]), 1.0, places=5)
            self.assertAlmostEqual(math.hypot(s.normal[0], s.normal[1]), 1.0, places=5)

    def test_03_zero_gap_collar_coincident_subsegment_invariance(self):
        """
        MANDATORY VALIDATION:
        Verify 0.0px collar gap invariance in KinematicAnchorTree.
        Coincident boundary subsegment must achieve mathematically zero air gap (0.000px).
        """
        rig = KinematicAnchorTree("test_rig")

        # Torso hull node with elliptical boundary
        angles = np.linspace(0, 2 * math.pi, 60, endpoint=False)
        torso_pts = np.column_stack([80.0 * np.cos(angles), 120.0 * np.sin(angles)])
        torso = KinematicNode(
            name="torso",
            local_transform=SE2Transform(x=350.0, y=280.0, theta=0.15),
            boundary_points=torso_pts
        )
        rig.add_node(torso)

        # Collar accessory attached via coincident subsegment
        collar = KinematicNode(name="collar", category="accessory")
        rig.add_node(collar, parent_name="torso")

        # Snap collar along arc-length interval [0.20, 0.45]
        subsegment = rig.attach_coincident_subsegment(
            child_name="collar",
            parent_name="torso",
            u_start=0.20,
            u_end=0.45,
            depth=15.0,
            num_samples=50,
            create_socket="collar_socket"
        )
        self.assertEqual(len(subsegment), 50)

        # Measure air gap in global coordinates
        gap = rig.measure_gap(parent_name="torso", child_name="collar")

        self.assertTrue(gap['is_zero_gap'], f"Collar failed zero-gap invariance: {gap}")
        self.assertAlmostEqual(gap['max_gap_px'], 0.0, places=5,
                               msg=f"Expected 0.0px max gap, got {gap['max_gap_px']}px")
        self.assertAlmostEqual(gap['mean_gap_px'], 0.0, places=5)

    def test_04_zero_gap_bell_docking_invariance(self):
        """
        MANDATORY VALIDATION:
        Verify 0.0px bell gap invariance in KinematicAnchorTree.
        Secondary accessory docked to socket must achieve zero air gap (0.000px).
        """
        rig = create_cat_with_accessories_rig(center=(420.0, 310.0))

        # 1. Verify collar to head zero gap
        head_collar_gap = rig.measure_gap("head", "collar")
        self.assertTrue(head_collar_gap['is_zero_gap'])
        self.assertAlmostEqual(head_collar_gap['max_gap_px'], 0.0, places=5)

        # 2. Verify bell to collar zero gap
        collar_bell_gap = rig.measure_gap("collar", "bell")
        self.assertTrue(collar_bell_gap['is_zero_gap'])
        self.assertAlmostEqual(collar_bell_gap['max_gap_px'], 0.0, places=5)

        # 3. Verify zero gap remains invariant after translating & rotating root transform
        rig.get_node("torso").local_transform = SE2Transform(x=500.0, y=400.0, theta=1.1, scale=1.25)

        head_collar_gap_transformed = rig.measure_gap("head", "collar")
        collar_bell_gap_transformed = rig.measure_gap("collar", "bell")

        self.assertTrue(head_collar_gap_transformed['is_zero_gap'])
        self.assertAlmostEqual(head_collar_gap_transformed['max_gap_px'], 0.0, places=5)
        self.assertTrue(collar_bell_gap_transformed['is_zero_gap'])
        self.assertAlmostEqual(collar_bell_gap_transformed['max_gap_px'], 0.0, places=5)

    def test_05_rig_scene_graph_stroke_generation(self):
        """Verify compilation of scene graph into executable Bézier strokes."""
        rig = create_cat_with_accessories_rig()
        strokes = rig.generate_all_strokes(canvas_origin=(50.0, 50.0))
        self.assertGreater(len(strokes), 15)

        # Check stroke schema
        for s in strokes:
            self.assertIn('name', s)
            self.assertIn('node', s)
            self.assertIn('p0', s)
            self.assertIn('p1', s)
            self.assertIn('p2', s)
            self.assertEqual(len(s['p0']), 2)
            self.assertEqual(len(s['p2']), 2)


class TestCanvasVQA(unittest.TestCase):
    """Unit tests for Path-DBSCAN stroke clustering, orphan pruning, and VLM inspection contract."""

    def setUp(self):
        self.gate = CanvasVQAGate(dbscan_eps=35.0, dbscan_min_samples=2, min_stroke_length=5.0)

    def test_06_path_dbscan_clustering(self):
        """Verify Path-DBSCAN identifies coherent stroke clusters."""
        # Cluster A: triangle at (100, 100)
        cluster_a = [
            {'name': 'a1', 'p0': (100, 100), 'p1': (120, 100), 'p2': (140, 100)},
            {'name': 'a2', 'p0': (140, 100), 'p1': (130, 130), 'p2': (120, 150)},
            {'name': 'a3', 'p0': (120, 150), 'p1': (110, 120), 'p2': (100, 100)},
        ]
        # Cluster B: rectangle at (400, 400)
        cluster_b = [
            {'name': 'b1', 'p0': (400, 400), 'p1': (420, 400), 'p2': (440, 400)},
            {'name': 'b2', 'p0': (440, 400), 'p1': (440, 420), 'p2': (440, 440)},
            {'name': 'b3', 'p0': (440, 440), 'p1': (420, 440), 'p2': (400, 440)},
            {'name': 'b4', 'p0': (400, 440), 'p1': (400, 420), 'p2': (400, 400)},
        ]
        all_strokes = cluster_a + cluster_b
        labels = self.gate.dbscan.fit_predict(all_strokes)

        self.assertEqual(len(labels), 7)
        # First 3 strokes must share one cluster ID (non-negative)
        self.assertEqual(labels[0], labels[1])
        self.assertEqual(labels[1], labels[2])
        self.assertGreaterEqual(labels[0], 0)

        # Last 4 strokes must share a different cluster ID
        self.assertEqual(labels[3], labels[4])
        self.assertEqual(labels[4], labels[5])
        self.assertEqual(labels[5], labels[6])
        self.assertGreaterEqual(labels[3], 0)
        self.assertNotEqual(labels[0], labels[3])

    def test_07_orphan_stroke_detection_and_pruning(self):
        """
        MANDATORY VALIDATION:
        Verify orphan stroke detection and pruning in CanvasVQAGate.
        Stray clicks, specks, and disconnected noise must be cleanly detected and pruned.
        """
        # Primary semantic drawing (e.g. flower stem and petals)
        core_drawing = [
            {'name': 'stem', 'p0': (200, 200), 'p1': (200, 250), 'p2': (200, 300)},
            {'name': 'petal_1', 'p0': (200, 200), 'p1': (220, 180), 'p2': (210, 160)},
            {'name': 'petal_2', 'p0': (210, 160), 'p1': (190, 170), 'p2': (200, 200)},
            {'name': 'leaf', 'p0': (200, 260), 'p1': (230, 270), 'p2': (220, 280)}
        ]

        # Injected orphan / debris strokes
        debris = [
            {'name': 'stray_click_1', 'p0': (650, 80), 'p1': (651, 81), 'p2': (652, 82)},  # accidental click
            {'name': 'stray_click_2', 'p0': (50, 500), 'p1': (51, 501), 'p2': (52, 502)},  # isolated speck
            {'name': 'orphan_line', 'p0': (700, 450), 'p1': (720, 460), 'p2': (740, 470)}   # far distant stroke
        ]

        dirty_canvas = core_drawing + debris
        self.assertEqual(len(dirty_canvas), 7)

        # Execute pruning
        cleaned_strokes, orphan_strokes, report = self.gate.prune_orphan_strokes(dirty_canvas)

        # Assert all 3 orphans detected
        self.assertEqual(len(orphan_strokes), 3)
        orphan_names = {s['name'] for s in orphan_strokes}
        self.assertIn('stray_click_1', orphan_names)
        self.assertIn('stray_click_2', orphan_names)
        self.assertIn('orphan_line', orphan_names)

        # Assert 100% of legitimate core strokes retained
        self.assertEqual(len(cleaned_strokes), 4)
        clean_names = {s['name'] for s in cleaned_strokes}
        self.assertEqual(clean_names, {'stem', 'petal_1', 'petal_2', 'leaf'})

        # Verify audit report
        self.assertEqual(report['total_input_strokes'], 7)
        self.assertEqual(report['cleaned_strokes_count'], 4)
        self.assertEqual(report['orphans_pruned_count'], 3)

    def test_08_concave_hull_extraction(self):
        """Verify morphological concave hull extraction around clustered points."""
        # Crescent / U-shaped points
        thetas = np.linspace(0.1, math.pi - 0.1, 40)
        inner_pts = np.column_stack([200.0 + 80.0 * np.cos(thetas), 200.0 + 80.0 * np.sin(thetas)])
        outer_pts = np.column_stack([200.0 + 120.0 * np.cos(thetas), 200.0 + 120.0 * np.sin(thetas)])
        all_pts = np.vstack([inner_pts, outer_pts])

        hull = ConcaveHullExtractor.extract_concave_hull(all_pts, alpha_radius=20.0)
        self.assertGreater(len(hull), 3)
        area = abs(cv2.contourArea(hull.astype(np.float32)))
        self.assertGreater(area, 1000.0)

    def test_09_vlm_inspection_schema_and_criteria(self):
        """Verify structured VLM-as-a-Judge inspection schema and audit reporting."""
        strokes = [
            {'name': 's1', 'p0': (100, 100), 'p1': (120, 100), 'p2': (140, 100)},
            {'name': 's2', 'p0': (140, 100), 'p1': (140, 120), 'p2': (140, 140)},
            {'name': 's3', 'p0': (140, 140), 'p1': (120, 140), 'p2': (100, 140)},
            {'name': 's4', 'p0': (100, 140), 'p1': (100, 120), 'p2': (100, 100)},
        ]
        # Clean inspection
        clean_judgement = self.gate.evaluate_canvas(strokes, max_orphan_tolerance=0)
        self.assertTrue(clean_judgement.overall_passed)
        self.assertGreaterEqual(clean_judgement.aesthetic_score, 8.5)
        self.assertEqual(clean_judgement.orphan_count, 0)
        self.assertEqual(len(clean_judgement.violations), 0)

        # JSON serialization contract
        json_str = clean_judgement.to_json()
        self.assertIn('"overall_passed": true', json_str)
        self.assertIn('"aesthetic_score":', json_str)

        # Prompt formatting
        prompt = self.gate.generate_vlm_judge_prompt(clean_judgement, "Clean Square Shape")
        self.assertIn("VLM-as-a-Judge Canvas Visual Inspection Prompt", prompt)
        self.assertIn("Aesthetic Score:", prompt)


class TestHatchingEngine(unittest.TestCase):
    """Unit tests for bounded directional field Runge-Kutta 4 impasto streamline synthesis."""

    def setUp(self):
        self.engine = HatchingEngine(step_size=3.0, max_steps=40)

    def test_10_directional_field_evaluation(self):
        """Verify directional vector fields generate normalized unit vectors."""
        # 1. Diagonal field
        diag = DirectionalField(field_type="diagonal", base_angle=math.pi / 4.0)
        vx, vy = diag.evaluate(100.0, 200.0)
        self.assertAlmostEqual(vx, math.sqrt(0.5), places=5)
        self.assertAlmostEqual(vy, math.sqrt(0.5), places=5)
        self.assertAlmostEqual(math.hypot(vx, vy), 1.0, places=5)

        # 2. Van Gogh Swirl field
        vortex = DirectionalField(field_type="van_gogh", centroid=(300.0, 300.0))
        for pt in [(350.0, 300.0), (300.0, 350.0), (250.0, 250.0)]:
            vx, vy = vortex.evaluate(*pt)
            self.assertAlmostEqual(math.hypot(vx, vy), 1.0, places=5)

    def test_11_boundary_containment_invariance(self):
        """
        MANDATORY VALIDATION:
        Verify 100.0% boundary containment invariance in HatchingEngine.
        RK4 streamlines must be strictly confined inside the polygon with 0 negative space clutter.
        """
        # Complex 8-point star / concave closed polygon
        cx, cy = 400.0, 300.0
        r_outer = 180.0
        r_inner = 90.0
        pts = []
        for i in range(16):
            angle = i * (2 * math.pi / 16)
            r = r_outer if i % 2 == 0 else r_inner
            pts.append((cx + r * math.cos(angle), cy + r * math.sin(angle)))
        star_polygon = np.array(pts, dtype=np.float64)

        # Synthesize Van Gogh vortex hatching inside the star
        strokes = self.engine.synthesize_hatching(
            boundary_polygon=star_polygon,
            field_type="van_gogh",
            seed_spacing=18.0,
            step_size=3.0,
            max_steps=35
        )
        self.assertGreater(len(strokes), 15, "Expected dense hatching strokes.")

        # Exhaustive containment audit across all synthesized trajectory points
        audit = self.engine.verify_containment(strokes, star_polygon, tolerance_px=1e-3)

        self.assertTrue(audit['clean'], f"Containment breached: {audit}")
        self.assertEqual(audit['containment_pct'], 100.0)
        self.assertEqual(audit['points_outside'], 0)
        self.assertAlmostEqual(audit['max_leakage_px'], 0.0, places=4)
        self.assertGreater(audit['total_points'], 500)


class TestIntegrationHybridPainterAndMCP(unittest.TestCase):
    """End-to-end integration tests connecting KinematicRig and Hatching with HybridPainter and MCP."""

    def test_12_hybrid_painter_orchestrator_kinematic_demo(self):
        """Verify HybridPaintingOrchestrator executes the kinematic_rig preset cleanly in dry-run."""
        orchestrator = HybridPaintingOrchestrator(dry_run=True, default_speed_mode='instant')
        canvas_path = "/tmp/test_kinematic_canvas.png"
        create_synthetic_canvas(shape_type="kinematic_rig", width=800, height=600, path=canvas_path)

        report = orchestrator.ground_and_execute_chunk(
            semantic_goals="kinematic_rig",
            canvas_img_or_path=canvas_path,
            speed_mode="instant"
        )
        self.assertTrue(report['ok'])
        self.assertFalse(report['aborted'])
        self.assertGreater(report['strokes_total'], 10)
        self.assertEqual(report['strokes_executed'], report['strokes_total'])

    def test_13_hybrid_painter_orchestrator_hatching_with_vqa_gate(self):
        """Verify Hatching infill combined with CanvasVQAGate sensory evaluation."""
        orchestrator = HybridPaintingOrchestrator(dry_run=True, default_speed_mode='instant')
        canvas_path = "/tmp/test_hatching_canvas.png"
        create_synthetic_canvas(shape_type="hatching", width=800, height=600, path=canvas_path)

        report = orchestrator.ground_and_execute_chunk(
            semantic_goals="hatching",
            canvas_img_or_path=canvas_path,
            speed_mode="instant",
            enable_vqa_gate=True
        )
        self.assertTrue(report['ok'])
        self.assertIsNotNone(report.get('vqa_judgement'))
        vqa = report['vqa_judgement']
        self.assertTrue(vqa['overall_passed'])
        self.assertGreaterEqual(vqa['aesthetic_score'], 8.0)
        self.assertEqual(vqa['orphan_count'], 0)

    def test_14_mcp_server_presets_and_tool_contract(self):
        """Verify MCP server exposes new presets and executes correctly."""
        tools = list_tools()
        draw_tool = next(t for t in tools if t['name'] == 'antigravity_draw_canvas')
        presets = draw_tool['inputSchema']['properties']['preset']['enum']
        self.assertIn('kinematic_rig', presets)
        self.assertIn('hatching', presets)
        self.assertIn('van_gogh', presets)

        # Execute kinematic_rig preset via MCP tool call
        resp_rig = handle_tool_call('antigravity_draw_canvas', {
            'preset': 'kinematic_rig',
            'dry_run': True
        })
        self.assertIn('content', resp_rig)
        self.assertIn("Completed drawing 'kinematic_rig'", resp_rig['content'][0]['text'])

        # Execute hatching preset via MCP tool call
        resp_hatch = handle_tool_call('antigravity_draw_canvas', {
            'preset': 'hatching',
            'dry_run': True,
            'vqa_gate': True
        })
        self.assertIn('content', resp_hatch)
        self.assertIn("Completed drawing 'hatching'", resp_hatch['content'][0]['text'])


if __name__ == '__main__':
    unittest.main()
