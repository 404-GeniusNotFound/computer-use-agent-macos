#!/usr/bin/env python3
"""
🧪 Test Suite: Safety Window Jail, frameId-Locked Actuation, and Operator Interruption
Antigravity-OS Universal Perception and Actuation Subsystems (Ticket AGY-003)

Comprehensive test coverage for:
  1. Monotonic frameId generation and high-precision epoch timestamping.
  2. Anti-race frameId validation: stale frame rejection in ground_and_click.
  3. WindowJail safety boundary enforcement:
     - Mathematical CGRect contains logic (x_min <= x <= x_max, y_min <= y <= y_max)
     - WindowJailViolationError raising with coordinate & bounds metadata
     - Coordinate clamping to CGRect bounds
     - Blocking clicks outside target application window CGRect
  4. Explicit synthetic modifier key release (clear_all_modifiers for Cmd, Shift, Option, Control).
  5. Operator human interrupt detection (>20px delta) and sub-10ms trajectory abort.

Exit Code: 0 on 100% assertions passed.
"""

import os
import sys
import time
import math
import unittest
from typing import Dict, Any, List, Optional, Tuple

# Ensure project root and src are in sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)
SRC_DIR = os.path.join(PROJECT_ROOT, 'src')
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from perception.structural_grounder import (
    StructuralGrounder,
    WindowJail,
    WindowJailViolationError,
    StaleFrameError
)
from actuation.fast_actuator import FastActuator, ActionChunkBuffer


class MockActuator:
    """Mock actuator for capturing clicks and moves without hardware interaction."""
    def __init__(self):
        self.clicks = []
        self.moves = []
        self.clear_modifiers_count = 0
        self.last_cleared_modifiers = []

    def left_click(self, x=None, y=None):
        self.clicks.append(('left_click', x, y))

    def mouse_move(self, x, y):
        self.moves.append(('mouse_move', x, y))

    def clear_all_modifiers(self):
        self.clear_modifiers_count += 1
        cleared = ['command', 'shift', 'option', 'control']
        self.last_cleared_modifiers = cleared
        return {'ok': True, 'cleared_modifiers': cleared, 'flags_reset': True}


class TestMonotonicFrameIdAndStaleRejection(unittest.TestCase):
    """Verifies monotonic frameId generation, timestamping, and anti-race stale frame rejection."""

    def setUp(self):
        self.grounder = StructuralGrounder()
        self.mock_actuator = MockActuator()

    def test_01_monotonic_frame_id_generation(self):
        """Verify frameId monotonically increments and updates capture timestamps."""
        initial_frame = self.grounder.current_frame_id
        self.assertEqual(initial_frame, 0)

        f1 = self.grounder.generate_frame_id()
        t1 = self.grounder.last_capture_timestamp
        self.assertEqual(f1, 1)
        self.assertEqual(self.grounder.current_frame_id, 1)
        self.assertGreater(t1, 0.0)

        f2 = self.grounder.generate_frame_id()
        t2 = self.grounder.last_capture_timestamp
        self.assertEqual(f2, 2)
        self.assertEqual(self.grounder.current_frame_id, 2)
        self.assertGreaterEqual(t2, t1)

        f3 = self.grounder.generate_frame_id()
        self.assertEqual(f3, 3)
        self.assertEqual(self.grounder.current_frame_id, 3)

    def test_02_perception_capture_tagging(self):
        """Verify elements captured are stamped with monotonic frameId and timestamps."""
        # Mock DOM elements
        self.grounder.extract_dom_elements = lambda **kwargs: [
            {'id': 'el-1', 'tag': 'button', 'text': 'Save', 'rect': {'x': 10, 'y': 20, 'w': 100, 'h': 40},
             'frame_id': kwargs.get('frame_id', 1), 'frameId': kwargs.get('frame_id', 1),
             'timestamp': time.time()}
        ]

        capture = self.grounder.capture_frame(app_name='Google Chrome')
        self.assertIn('frame_id', capture)
        self.assertIn('frameId', capture)
        self.assertIn('timestamp', capture)
        self.assertIn('elements', capture)
        self.assertGreater(capture['frame_id'], 0)
        self.assertEqual(len(capture['elements']), 1)

        el = capture['elements'][0]
        self.assertEqual(el['frame_id'], capture['frame_id'])
        self.assertEqual(el['frameId'], capture['frame_id'])
        self.assertGreater(el['timestamp'], 0.0)

    def test_03_stale_frame_rejection_in_ground_and_click(self):
        """Verify ground_and_click rejects requests when expected_frame_id is older than current frame."""
        # Simulate capture at frame 1
        candidates = [
            {'id': 'btn-submit', 'text': 'Submit Form', 'rect': {'x': 100, 'y': 200, 'w': 120, 'h': 40},
             'frame_id': 1, 'frameId': 1}
        ]

        # Advance grounder to frame 2
        self.grounder.generate_frame_id()
        self.grounder.generate_frame_id()
        self.assertEqual(self.grounder.current_frame_id, 2)

        # Call ground_and_click with stale frameId 1
        res = self.grounder.ground_and_click(
            intent='Submit Form',
            candidates=candidates,
            expected_frame_id=1,
            window_bounds={'x': 0, 'y': 0, 'w': 1000, 'h': 800},
            actuator=self.mock_actuator
        )

        self.assertFalse(res['ok'])
        self.assertTrue(res.get('rejected', False))
        self.assertEqual(res.get('error_code'), 'STALE_FRAME')
        self.assertIn('stale', res.get('error', '').lower())
        self.assertEqual(len(self.mock_actuator.clicks), 0)

    def test_04_stale_frame_raises_exception_when_requested(self):
        """Verify StaleFrameError is raised when raise_on_stale=True."""
        candidates = [
            {'id': 'btn-ok', 'text': 'Confirm', 'rect': {'x': 50, 'y': 50, 'w': 80, 'h': 30},
             'frame_id': 1}
        ]
        self.grounder.generate_frame_id()
        self.grounder.generate_frame_id()  # frame is now 2

        with self.assertRaises(StaleFrameError) as ctx:
            self.grounder.ground_and_click(
                intent='Confirm',
                candidates=candidates,
                expected_frame_id=1,
                window_bounds={'x': 0, 'y': 0, 'w': 800, 'h': 600},
                raise_on_stale=True
            )

        self.assertEqual(ctx.exception.error_code, 'STALE_FRAME')
        self.assertEqual(ctx.exception.expected_frame_id, 1)

    def test_05_matching_frame_accepted_in_ground_and_click(self):
        """Verify ground_and_click succeeds when expected_frame_id matches current frame."""
        f_current = self.grounder.generate_frame_id()
        candidates = [
            {'id': 'btn-action', 'text': 'Execute Action', 'rect': {'x': 100, 'y': 100, 'w': 120, 'h': 40},
             'frame_id': f_current}
        ]

        res = self.grounder.ground_and_click(
            intent='Execute Action',
            candidates=candidates,
            expected_frame_id=f_current,
            window_bounds={'x': 0, 'y': 0, 'w': 1000, 'h': 800},
            actuator=self.mock_actuator
        )

        self.assertTrue(res['ok'])
        self.assertTrue(res['matched'])
        self.assertEqual(len(self.mock_actuator.clicks), 1)


class TestWindowJail(unittest.TestCase):
    """Verifies WindowJail mathematical boundary verification, clamping, and violation error handling."""

    def setUp(self):
        self.bounds = {'x': 100.0, 'y': 150.0, 'w': 800.0, 'h': 600.0}
        self.jail = WindowJail(self.bounds)
        self.grounder = StructuralGrounder()
        self.mock_actuator = MockActuator()

    def test_01_window_jail_contains_math(self):
        """Verify mathematical verification: x_min <= x <= x_max and y_min <= y <= y_max."""
        # Interior points
        self.assertTrue(self.jail.contains(100.0, 150.0))  # Top-left corner
        self.assertTrue(self.jail.contains(900.0, 750.0))  # Bottom-right corner
        self.assertTrue(self.jail.contains(500.0, 450.0))  # Center

        # Points outside bounds
        self.assertFalse(self.jail.contains(99.0, 450.0))   # Left of window
        self.assertFalse(self.jail.contains(901.0, 450.0))  # Right of window
        self.assertFalse(self.jail.contains(500.0, 149.0))  # Above window
        self.assertFalse(self.jail.contains(500.0, 751.0))  # Below window
        self.assertFalse(self.jail.contains(0.0, 0.0))      # Far outside

    def test_02_window_jail_verify_and_violation_error(self):
        """Verify verify() raises WindowJailViolationError with coordinates and bounds metadata."""
        # Interior point does not raise
        try:
            self.jail.verify(500.0, 400.0)
        except WindowJailViolationError:
            self.fail("WindowJail.verify() raised WindowJailViolationError unexpectedly for interior coordinate.")

        # Exterior point raises WindowJailViolationError
        with self.assertRaises(WindowJailViolationError) as ctx:
            self.jail.verify(950.0, 400.0)

        err = ctx.exception
        self.assertEqual(err.error_code, 'WINDOW_JAIL_VIOLATION')
        self.assertEqual(err.target_coords, (950.0, 400.0))
        self.assertEqual(err.window_bounds, self.jail.bounds)
        self.assertIn('WindowJail Violation', str(err))

    def test_03_window_jail_bounds_clamping(self):
        """Verify clamp() mathematically restricts arbitrary coordinates to window CGRect bounds."""
        # Out-of-bounds left and above
        cx, cy = self.jail.clamp(20.0, 50.0)
        self.assertEqual((cx, cy), (100.0, 150.0))

        # Out-of-bounds right and below
        cx, cy = self.jail.clamp(1200.0, 950.0)
        self.assertEqual((cx, cy), (900.0, 750.0))

        # Interior coordinate remains unchanged
        cx, cy = self.jail.clamp(400.0, 300.0)
        self.assertEqual((cx, cy), (400.0, 300.0))

        # Negative display coordinates clamped
        cx, cy = self.jail.clamp(-500.0, -200.0)
        self.assertEqual((cx, cy), (100.0, 150.0))

    def test_04_ground_and_click_blocks_outside_coordinates(self):
        """Verify ground_and_click strictly rejects clicks targeting elements outside window CGRect."""
        # Candidate located far outside window bounds
        outside_candidate = [{
            'id': 'btn-offscreen',
            'text': 'Offscreen Button',
            'rect': {'x': 1500.0, 'y': 2000.0, 'w': 100.0, 'h': 40.0}
        }]

        res = self.grounder.ground_and_click(
            intent='Offscreen Button',
            candidates=outside_candidate,
            window_bounds=self.bounds,
            actuator=self.mock_actuator
        )

        self.assertFalse(res['ok'])
        self.assertTrue(res.get('rejected', False))
        self.assertEqual(res.get('error_code'), 'WINDOW_JAIL_VIOLATION')
        self.assertIn('WindowJail Violation', res.get('error', ''))
        self.assertEqual(len(self.mock_actuator.clicks), 0)

    def test_05_ground_and_click_raises_violation_when_requested(self):
        """Verify ground_and_click raises WindowJailViolationError when raise_on_jail_violation=True."""
        outside_candidate = [{
            'id': 'btn-bad',
            'text': 'Malicious Background Element',
            'rect': {'x': 2500.0, 'y': 3000.0, 'w': 100.0, 'h': 40.0}
        }]

        with self.assertRaises(WindowJailViolationError) as ctx:
            self.grounder.ground_and_click(
                intent='Malicious Background Element',
                candidates=outside_candidate,
                window_bounds=self.bounds,
                raise_on_jail_violation=True,
                actuator=self.mock_actuator
            )

        self.assertEqual(ctx.exception.error_code, 'WINDOW_JAIL_VIOLATION')
        self.assertEqual(len(self.mock_actuator.clicks), 0)

    def test_06_ground_and_click_allows_within_bounds(self):
        """Verify clicks falling strictly inside window bounds proceed to actuator."""
        inside_candidate = [{
            'id': 'btn-ok',
            'text': 'Safe Button',
            'rect': {'x': 200.0, 'y': 150.0, 'w': 100.0, 'h': 40.0}
        }]

        res = self.grounder.ground_and_click(
            intent='Safe Button',
            candidates=inside_candidate,
            window_bounds=self.bounds,
            toolbar_height=0.0,
            actuator=self.mock_actuator
        )

        self.assertTrue(res['ok'])
        self.assertEqual(len(self.mock_actuator.clicks), 1)
        action, cx, cy = self.mock_actuator.clicks[0]
        self.assertEqual(action, 'left_click')
        # Target coordinate: 100 + 200 + 50 = 350.0, 150 + 0 + 150 + 20 = 320.0
        self.assertEqual(cx, 350.0)
        self.assertEqual(cy, 320.0)
        self.assertTrue(self.jail.contains(cx, cy))


class TestClearAllModifiers(unittest.TestCase):
    """Verifies synthetic modifier key release (Cmd, Shift, Option, Control) post-stroke."""

    def setUp(self):
        self.actuator = FastActuator()

    def test_01_clear_all_modifiers_execution(self):
        """Verify clear_all_modifiers explicitly posts key-up events for all modifier keys."""
        res = self.actuator.clear_all_modifiers()
        self.assertTrue(res['ok'])
        self.assertTrue(res['flags_reset'])

        cleared = res['cleared_modifiers']
        for mod in ['command', 'shift', 'option', 'control']:
            self.assertIn(mod, cleared)

        self.assertGreaterEqual(self.actuator.clear_modifiers_count, 1)
        self.assertEqual(self.actuator.last_cleared_modifiers, cleared)

    def test_02_clear_all_modifiers_invoked_post_stroke(self):
        """Verify drag and Bézier stroke automatically invoke clear_all_modifiers post-stroke."""
        initial_clears = self.actuator.clear_modifiers_count

        # Execute a 2-step fast drag
        res_drag = self.actuator.drag(100, 100, 105, 105, steps=2, speed_mode='instant')
        self.assertTrue(res_drag['ok'])
        self.assertGreater(self.actuator.clear_modifiers_count, initial_clears)

        clears_after_drag = self.actuator.clear_modifiers_count

        # Execute a 2-step Bézier stroke
        res_stroke = self.actuator.execute_bezier_stroke((100, 100), (105, 105), (110, 110), steps=2, speed_mode='instant')
        self.assertTrue(res_stroke['ok'])
        self.assertGreater(self.actuator.clear_modifiers_count, clears_after_drag)


class TestUserMouseInterruptDetection(unittest.TestCase):
    """Verifies physical human mouse movement (>20px delta) interrupt detection and sub-10ms abort."""

    def setUp(self):
        self.actuator = FastActuator()

    def test_01_check_user_interrupt_within_threshold(self):
        """Verify physical mouse movement <= 20px delta does NOT trigger interrupt."""
        self.actuator._cursor_position_override = (110.0, 105.0)  # delta = sqrt(100 + 25) = 11.18px <= 20px
        interrupted = self.actuator.check_user_interrupt(expected_x=100.0, expected_y=100.0, threshold=20.0)
        self.assertFalse(interrupted)

    def test_02_check_user_interrupt_exceeds_threshold(self):
        """Verify physical mouse movement > 20px delta triggers user interrupt."""
        self.actuator._cursor_position_override = (130.0, 100.0)  # delta = 30px > 20px
        interrupted = self.actuator.check_user_interrupt(expected_x=100.0, expected_y=100.0, threshold=20.0)
        self.assertTrue(interrupted)

    def test_03_check_user_interrupt_defaults_to_last_synthetic_pos(self):
        """Verify check_user_interrupt automatically compares against last_synthetic_pos."""
        self.actuator.mouse_move(200.0, 200.0)
        self.assertEqual(self.actuator.last_synthetic_pos, (200.0, 200.0))

        # Human operator moved cursor to (240.0, 200.0) -> 40px delta
        self.actuator._cursor_position_override = (240.0, 200.0)
        interrupted = self.actuator.check_user_interrupt()
        self.assertTrue(interrupted)

        # Human operator cursor returned to (205.0, 205.0) -> 7.07px delta
        self.actuator._cursor_position_override = (205.0, 205.0)
        interrupted = self.actuator.check_user_interrupt()
        self.assertFalse(interrupted)

    def test_04_trajectory_aborts_on_interrupt_within_10ms(self):
        """Verify synthetic trajectory aborts within 10ms when human interrupt occurs."""
        # Simulate physical mouse movement mid-trajectory
        self.actuator._cursor_position_override = (500.0, 500.0)  # far from start (100, 100)

        t0 = time.perf_counter()
        res = self.actuator.drag(100, 100, 200, 200, steps=10, check_interrupt=True)
        abort_duration_ms = (time.perf_counter() - t0) * 1000.0

        self.assertFalse(res['ok'])
        self.assertTrue(res['aborted'])
        self.assertTrue(res.get('interrupted', False))
        self.assertEqual(res.get('reason'), 'user_interrupt')

        # Strictly assert abort occurred within 10ms
        self.assertLess(abort_duration_ms, 10.0, f"User interrupt abort took {abort_duration_ms:.2f}ms, which exceeds 10ms limit.")

    def test_05_action_chunk_buffer_delegates_interrupt_check(self):
        """Verify ActionChunkBuffer delegates check_user_interrupt to FastActuator."""
        buffer = ActionChunkBuffer(actuator=self.actuator)
        self.actuator.mouse_move(100.0, 100.0)

        # Within threshold
        self.actuator._cursor_position_override = (105.0, 105.0)
        self.assertFalse(buffer.check_user_interrupt(threshold=20.0))

        # Exceeds threshold
        self.actuator._cursor_position_override = (150.0, 100.0)
        self.assertTrue(buffer.check_user_interrupt(threshold=20.0))


if __name__ == '__main__':
    unittest.main()
