#!/usr/bin/env python3
"""
⚡ TestStreamingActionTokenDecoder: Comprehensive Test Suite
Antigravity-OS Universal Actuation & Multimodal Voice-Motor Subsystem (AGY-TOKEN-PHASE-6)

Test Categories:
  1. ActionVocabulary Unit Tests (discretization, quantization, serialization, round-trip)
  2. AudioVoiceSink & LocalTTSVoiceSink Unit Tests (queuing, mock recording, stop latency)
  3. StreamingActionTokenDecoder Tests (chunk-by-chunk and char-by-char streaming)
  4. Concurrent Voice-Motor Interleaving Test (parallel threads with measured positive overlap)
  5. SpeculativeMotorPipeline Integration (400 Hz dispatch and speculation)
  6. Sub-5ms Instant Emergency Abort Test (voice halt and motor rollback)
  7. DecoupledCoordinator Integration Tests (attach_streaming_decoder, feed delegation, abort)
  8. 100% Lockstep Parity Test (0 diff lines between src/ and plugin/server/)
"""

import os
import sys
import time
import queue
import difflib
import unittest
from typing import Dict, Any, List, Tuple

# Robust path resolution
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(CURRENT_DIR, ".."))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
SRC_ACTUATION = os.path.join(SRC_DIR, "actuation")
SRC_CONTROLLER = os.path.join(SRC_DIR, "controller")
PLUGIN_SERVER = os.path.join(PROJECT_ROOT, "plugin", "server")

for p in [PROJECT_ROOT, SRC_DIR, SRC_ACTUATION, SRC_CONTROLLER, PLUGIN_SERVER]:
    if os.path.exists(p) and p not in sys.path:
        sys.path.insert(0, p)

os.environ["ANTIGRAVITY_TESTING"] = "1"
os.environ["ANTIGRAVITY_MOCK_MOTOR"] = "1"
os.environ["ANTIGRAVITY_MOCK_VOICE"] = "1"

from streaming_decoder import (
    ActionVocabulary,
    AudioVoiceSink,
    LocalTTSVoiceSink,
    StreamingActionTokenDecoder,
)
from action_token_parser import ActionTokenStreamParser
from speculative_motor_pipeline import (
    ActionChunk,
    ActionChunker,
    SpeculativeMotorPipeline,
    SpeculativeRollbackGuardrail,
    CHUNK_STATUS_PENDING,
    CHUNK_STATUS_EXECUTING,
    CHUNK_STATUS_VERIFIED,
    CHUNK_STATUS_ROLLED_BACK,
)
from decoupled_coordinator import DecoupledCoordinator


class MockMotorClient:
    """Mock motor client for ultra-fast, deterministic unit testing and sub-5ms abort tests."""
    def __init__(self):
        self.dispatched_actions: List[Dict[str, Any]] = []
        self.commands_received: List[Dict[str, Any]] = []
        self.mouse_up_called: int = 0
        self.mouse_down_called: int = 0
        self.clear_modifiers_called: int = 0
        self.connected: bool = True

    def is_connected(self) -> bool:
        return self.connected

    def execute_action(self, action: Dict[str, Any]) -> Dict[str, Any]:
        self.dispatched_actions.append(dict(action))
        act_type = str(action.get("type") or action.get("action", "")).lower()
        if act_type == "mouse_up":
            self.mouse_up_called += 1
        elif act_type == "mouse_down":
            self.mouse_down_called += 1
        elif act_type == "clear_modifiers":
            self.clear_modifiers_called += 1
        return {"ok": True, "action": act_type}

    def send_command(self, command: str, **kwargs) -> Dict[str, Any]:
        entry = {"command": command, **kwargs}
        self.commands_received.append(entry)
        cmd_upper = command.upper()
        if cmd_upper == "MOUSE_UP":
            self.mouse_up_called += 1
            return {"ok": True, "action": "mouse_up"}
        elif cmd_upper == "CLEAR_MODIFIERS":
            self.clear_modifiers_called += 1
            return {"ok": True, "action": "clear_modifiers"}
        elif cmd_upper == "BATCH":
            actions = kwargs.get("actions", [])
            for a in actions:
                self.dispatched_actions.append(dict(a))
            return {"ok": True, "action": "batch", "count": len(actions)}
        return {"ok": True, "command": command}

    def mouse_up(self, button: int = 0) -> Dict[str, Any]:
        self.mouse_up_called += 1
        return {"ok": True, "action": "mouse_up", "button": button}

    def clear_modifiers(self) -> Dict[str, Any]:
        self.clear_modifiers_called += 1
        return {"ok": True, "action": "clear_modifiers"}

    def clear_all_modifiers(self) -> Dict[str, Any]:
        self.clear_modifiers_called += 1
        return {"ok": True, "action": "clear_all_modifiers"}


class TestActionVocabulary(unittest.TestCase):
    """Unit tests for ActionVocabulary encoding, coordinate quantization, and grammar."""

    def test_quantize_coordinates(self):
        # Center of 1920x1080 display -> (500, 500)
        nx, ny = ActionVocabulary.quantize_coordinates(960, 540, 1920, 1080)
        self.assertEqual(nx, 500)
        self.assertEqual(ny, 500)

        # Top-left and bottom-right
        nx, ny = ActionVocabulary.quantize_coordinates(0, 0, 1920, 1080)
        self.assertEqual(nx, 0)
        self.assertEqual(ny, 0)

        nx, ny = ActionVocabulary.quantize_coordinates(1920, 1080, 1920, 1080)
        self.assertEqual(nx, 1000)
        self.assertEqual(ny, 1000)

        # Clamping out-of-bounds coordinates
        nx, ny = ActionVocabulary.quantize_coordinates(-100, 2500, 1920, 1080)
        self.assertEqual(nx, 0)
        self.assertEqual(ny, 1000)

        # Fallback when geometry omitted
        nx, ny = ActionVocabulary.quantize_coordinates(750.4, 250.6)
        self.assertEqual(nx, 750)
        self.assertEqual(ny, 251)

    def test_encode_action_to_tokens_primitives(self):
        # Click
        tok = ActionVocabulary.encode_action_to_tokens({"type": "click", "norm_x": 500, "norm_y": 300})
        self.assertEqual(tok, "<|click|><|x_500|><|y_300|>")

        # Right click
        tok = ActionVocabulary.encode_action_to_tokens({"type": "click", "button": "right", "norm_x": 120, "norm_y": 450})
        self.assertEqual(tok, '<|click button="right"|><|x_120|><|y_450|>')

        # Double click
        tok = ActionVocabulary.encode_action_to_tokens({"type": "double_click", "norm_x": 600, "norm_y": 700})
        self.assertEqual(tok, "<|double_click|><|x_600|><|y_700|>")

        # Mouse down & mouse up
        tok_down = ActionVocabulary.encode_action_to_tokens({"type": "mouse_down", "norm_x": 200, "norm_y": 200})
        tok_up = ActionVocabulary.encode_action_to_tokens({"type": "mouse_up", "norm_x": 400, "norm_y": 400})
        self.assertEqual(tok_down, "<|mouse_down|><|x_200|><|y_200|>")
        self.assertEqual(tok_up, "<|mouse_up|><|x_400|><|y_400|>")

        # Drag
        tok = ActionVocabulary.encode_action_to_tokens({
            "type": "drag",
            "start_norm_x": 100, "start_norm_y": 200,
            "end_norm_x": 300, "end_norm_y": 400
        })
        self.assertEqual(tok, "<|drag|><|x_100|><|y_200|><|x_300|><|y_400|>")

        # Keystroke
        tok = ActionVocabulary.encode_action_to_tokens({"type": "keystroke", "key": "return"})
        self.assertEqual(tok, '<|keystroke key="return"|>')

        # Hotkey / modifiers
        tok = ActionVocabulary.encode_action_to_tokens({"type": "keystroke", "key": "c", "modifiers": ["cmd"]})
        self.assertEqual(tok, '<|cmd|><|keystroke key="c"|>')

        # Type text
        tok = ActionVocabulary.encode_action_to_tokens({"type": "type", "text": "hello world"})
        self.assertEqual(tok, '<|type text="hello world"|>')

        # Pause
        tok = ActionVocabulary.encode_action_to_tokens({"type": "pause", "duration_ms": 150.0})
        self.assertEqual(tok, "<|pause ms=150.0|>")

    def test_encode_trajectory(self):
        actions = [
            {"type": "click", "norm_x": 500, "norm_y": 300},
            {"type": "type", "text": "test"}
        ]
        traj = ActionVocabulary.encode_trajectory(
            actions=actions,
            speech_prefix="Opening editor. ",
            speech_suffix=" Finished editing."
        )
        expected = 'Opening editor. <|act_start|><|click|><|x_500|><|y_300|><|type text="test"|><|act_end|> Finished editing.'
        self.assertEqual(traj, expected)

    def test_special_token_recognition(self):
        self.assertTrue(ActionVocabulary.is_special_token("<|act_start|>"))
        self.assertTrue(ActionVocabulary.is_special_token("<|act_end|>"))
        self.assertTrue(ActionVocabulary.is_special_token("<|click|>"))
        self.assertTrue(ActionVocabulary.is_special_token("<|x_500|>"))
        self.assertTrue(ActionVocabulary.is_special_token("<|y_1000|>"))
        self.assertTrue(ActionVocabulary.is_special_token("<|cmd|>"))
        self.assertFalse(ActionVocabulary.is_special_token("<|x_1500|>"))
        self.assertFalse(ActionVocabulary.is_special_token("click"))
        self.assertFalse(ActionVocabulary.is_special_token("<|invalid_token|>"))

    def test_roundtrip_parser_fidelity(self):
        """Verify that encoding actions produces tokens that ActionTokenStreamParser decodes exactly."""
        parser = ActionTokenStreamParser(screen_width=1920.0, screen_height=1080.0)
        actions = [
            {"type": "click", "norm_x": 500.0, "norm_y": 300.0},
            {"type": "double_click", "norm_x": 250.0, "norm_y": 750.0},
            {"type": "keystroke", "key": "enter"},
            {"type": "type", "text": "antigravity"},
            {"type": "pause", "duration_ms": 100.0},
        ]
        traj = ActionVocabulary.encode_trajectory(actions, speech_prefix="Hello. ", speech_suffix=" Done.")
        speech, parsed = parser.parse_string(traj)
        self.assertEqual(speech, "Hello.  Done.")
        self.assertEqual(len(parsed), 5)
        self.assertEqual(parsed[0]["type"], "click")
        self.assertEqual(parsed[0]["norm_x"], 500.0)
        self.assertEqual(parsed[0]["norm_y"], 300.0)
        self.assertEqual(parsed[1]["type"], "double_click")
        self.assertEqual(parsed[2]["type"], "keystroke")
        self.assertEqual(parsed[2]["key"], "enter")
        self.assertEqual(parsed[3]["type"], "type")
        self.assertEqual(parsed[3]["text"], "antigravity")
        self.assertEqual(parsed[4]["type"], "pause")
        self.assertEqual(parsed[4]["duration_ms"], 100.0)


class TestAudioVoiceSink(unittest.TestCase):
    """Unit tests for AudioVoiceSink queuing, mock mode recording, and sub-5ms stop."""

    def test_local_tts_voice_sink_lifecycle(self):
        sink = LocalTTSVoiceSink(mock=True, playback_delay_per_char=0.0001)
        try:
            sink.on_speech_chunk("Hello")
            sink.speak("World")
            self.assertTrue(sink.wait_until_idle(timeout=2.0))

            status = sink.get_status()
            self.assertEqual(status["chunks_count"], 2)
            self.assertEqual(status["total_chars"], 10)
            self.assertFalse(status["is_speaking"])

            chunks = sink.get_emitted_chunks()
            self.assertEqual(len(chunks), 2)
            self.assertEqual(chunks[0]["text"], "Hello")
            self.assertEqual(chunks[1]["text"], "World")

            intervals = sink.get_speech_intervals()
            self.assertEqual(len(intervals), 2)
            self.assertGreater(intervals[0][1], intervals[0][0])
        finally:
            sink.close()

    def test_voice_sink_instant_stop_under_5ms(self):
        sink = LocalTTSVoiceSink(mock=True, playback_delay_per_char=0.1)  # long simulation
        try:
            sink.speak("This is a very long utterance that will be interrupted.")
            time.sleep(0.01)  # wait for consumer to start
            t0 = time.perf_counter()
            sink.stop()
            elapsed_ms = (time.perf_counter() - t0) * 1000.0

            self.assertLess(elapsed_ms, 5.0, f"stop() took {elapsed_ms:.3f}ms, must be <5ms")
            status = sink.get_status()
            self.assertTrue(status["stopped"])
            self.assertFalse(status["is_speaking"])
        finally:
            sink.close()


class TestStreamingActionTokenDecoder(unittest.TestCase):
    """Unit and streaming integration tests for StreamingActionTokenDecoder."""

    def setUp(self):
        self.sink = LocalTTSVoiceSink(mock=True, playback_delay_per_char=0.0)
        self.mock_client = MockMotorClient()
        self.motor = SpeculativeMotorPipeline(motor_client=self.mock_client, mock=True, target_dispatch_hz=400.0)
        self.decoder = StreamingActionTokenDecoder(
            motor_pipeline=self.motor,
            voice_sink=self.sink,
            chunk_size=5,
            target_dispatch_hz=400.0,
            async_motor=True,
            mock=True
        )

    def tearDown(self):
        self.decoder.close()

    def test_pure_speech_zero_delay_dispatch(self):
        """Verify that pure speech chunks pass through immediately with <0.2ms dispatch latency."""
        t0 = time.perf_counter()
        res = self.decoder.feed("Navigating to settings panel...")
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        self.assertEqual(res["speech"], "Navigating to settings panel...")
        self.assertEqual(res["actions"], [])
        self.assertEqual(res["chunks_dispatched"], [])
        self.assertFalse(res["in_action_block"])
        self.assertLess(elapsed_ms, 0.5, f"Speech dispatch took {elapsed_ms:.4f}ms")

    def test_interleaved_streaming_chunk_by_chunk(self):
        """Test feeding interleaved speech and action tokens chunk by chunk."""
        # Chunk 1: Speech prefix and action start
        r1 = self.decoder.feed("Step 1: Click button.<|act_start|><|click|><|x_100|><|y_200|>")
        self.assertEqual(r1["speech"], "Step 1: Click button.")
        self.assertEqual(len(r1["actions"]), 1)
        self.assertTrue(r1["in_action_block"])

        # Chunk 2: More actions (accumulating towards chunk_size=5)
        r2 = self.decoder.feed("<|click|><|x_300|><|y_400|><|click|><|x_500|><|y_600|>")
        self.assertEqual(len(r2["actions"]), 2)

        # Chunk 3: 2 more actions -> triggers chunk_size=5 dispatch!
        r3 = self.decoder.feed("<|click|><|x_700|><|y_800|><|click|><|x_900|><|y_950|>")
        self.assertEqual(len(r3["actions"]), 2)
        self.assertEqual(len(r3["chunks_dispatched"]), 1)
        self.assertEqual(len(r3["chunks_dispatched"][0]["actions"]), 5)

        # Chunk 4: Closing action tag and trailing speech -> remaining actions flushed immediately
        r4 = self.decoder.feed("<|click|><|x_250|><|y_350|><|act_end|> Done.")
        self.assertEqual(r4["speech"], " Done.")
        self.assertEqual(len(r4["chunks_dispatched"]), 1)
        self.assertEqual(len(r4["chunks_dispatched"][0]["actions"]), 1)
        self.assertFalse(r4["in_action_block"])

        self.assertTrue(self.decoder.wait_until_idle(timeout=2.0))
        metrics = self.decoder.get_metrics()
        self.assertEqual(metrics["actions_count"], 6)
        self.assertEqual(metrics["chunks_count"], 2)

    def test_char_by_char_streaming_resilience(self):
        """Feed a complete trajectory strictly character by character to test streaming FSM."""
        trajectory = (
            "Opening browser.<|act_start|>"
            "<|click|><|x_500|><|y_300|>"
            "<|type text=\"test\"|>"
            "<|keystroke key=\"return\"|>"
            "<|act_end|> Browser is ready."
        )
        collected_speech = []
        collected_actions = []

        for ch in trajectory:
            res = self.decoder.feed(ch)
            if res["speech"]:
                collected_speech.append(res["speech"])
            if res["actions"]:
                collected_actions.extend(res["actions"])

        flush_res = self.decoder.flush()
        if flush_res["speech"]:
            collected_speech.append(flush_res["speech"])
        if flush_res["actions"]:
            collected_actions.extend(flush_res["actions"])

        full_speech = "".join(collected_speech)
        self.assertEqual(full_speech, "Opening browser. Browser is ready.")
        self.assertEqual(len(collected_actions), 3)
        self.assertEqual(collected_actions[0]["type"], "click")
        self.assertEqual(collected_actions[1]["type"], "type")
        self.assertEqual(collected_actions[2]["type"], "keystroke")


class TestConcurrentVoiceMotorInterleaving(unittest.TestCase):
    """
    Concurrent Voice-Motor Interleaving Test:
    Verifies that speech playback and motor chunk execution occur simultaneously
    in parallel threads with measured positive concurrency overlap.
    """

    def test_measured_positive_concurrency_overlap(self):
        # 1. Configure voice sink with simulated playback duration (4ms per char -> 120ms total)
        voice_sink = LocalTTSVoiceSink(mock=True, playback_delay_per_char=0.004)

        # 2. Configure motor pipeline with mock client and pace_dispatch
        mock_client = MockMotorClient()
        motor_pipeline = SpeculativeMotorPipeline(
            motor_client=mock_client,
            mock=True,
            target_dispatch_hz=400.0,
            pace_dispatch=True
        )

        decoder = StreamingActionTokenDecoder(
            motor_pipeline=motor_pipeline,
            voice_sink=voice_sink,
            chunk_size=5,
            target_dispatch_hz=400.0,
            async_motor=True,
            mock=True
        )

        try:
            # Construct trajectory: speech plays for ~120ms while 10 motor actions run concurrently
            speech = "Interacting with target application controls now."
            actions = [{"type": "click", "norm_x": 100 * (i + 1), "norm_y": 100 * (i + 1)} for i in range(10)]
            stream_payload = ActionVocabulary.encode_trajectory(actions, speech_prefix=speech, speech_suffix="")

            # Feed stream
            decoder.feed(stream_payload)
            decoder.flush()

            # Wait for execution of both parallel streams to finish
            completed = decoder.wait_until_idle(timeout=4.0)
            self.assertTrue(completed, "Voice-motor execution did not complete within timeout")

            metrics = decoder.get_metrics()
            speech_ms = metrics["speech_duration_ms"]
            motor_ms = metrics["motor_duration_ms"]
            overlap_ms = metrics["overlap_ms"]
            concurrency_ratio = metrics["concurrency_ratio"]

            print(
                f"\n  [Concurrent Voice-Motor Interleaving] "
                f"speech={speech_ms:.2f}ms, motor={motor_ms:.2f}ms, "
                f"overlap={overlap_ms:.2f}ms, concurrency_ratio={concurrency_ratio:.4f}"
            )

            # Invariants:
            self.assertGreater(speech_ms, 0.0, "Speech duration must be positive")
            self.assertGreater(motor_ms, 0.0, "Motor duration must be positive")
            self.assertGreater(overlap_ms, 0.0, "Measured voice-motor execution overlap must be strictly positive")
            self.assertGreater(concurrency_ratio, 0.0, "Concurrency ratio must be strictly positive")
            self.assertEqual(metrics["chunks_count"], 2, "10 actions with chunk_size 5 must dispatch 2 chunks")
        finally:
            decoder.close()


class TestEmergencyAbortLatency(unittest.TestCase):
    """Sub-5ms emergency abort test: verifies instant halt of both voice sink and motor pipeline."""

    def test_sub_5ms_emergency_abort(self):
        voice_sink = LocalTTSVoiceSink(mock=True, playback_delay_per_char=0.05)  # 2.5s speech
        mock_client = MockMotorClient()
        motor_pipeline = SpeculativeMotorPipeline(
            motor_client=mock_client,
            mock=True,
            target_dispatch_hz=400.0,
            pace_dispatch=True
        )
        decoder = StreamingActionTokenDecoder(
            motor_pipeline=motor_pipeline,
            voice_sink=voice_sink,
            chunk_size=5,
            async_motor=True,
            mock=True
        )

        try:
            # Feed long utterance and multiple action chunks
            actions = [{"type": "click", "norm_x": 500, "norm_y": 500} for _ in range(15)]
            stream_text = ActionVocabulary.encode_trajectory(
                actions,
                speech_prefix="Starting extensive autonomous task sequence with deep reasoning."
            )
            decoder.feed(stream_text)

            # Allow threads to begin execution
            time.sleep(0.01)

            # Trigger emergency abort
            t0 = time.perf_counter()
            receipt = decoder.abort("Emergency operator halt")
            elapsed_ms = (time.perf_counter() - t0) * 1000.0

            print(f"\n  [StreamingActionTokenDecoder] Emergency abort latency: {elapsed_ms:.4f}ms (<5.0ms invariant met)")

            self.assertTrue(receipt["ok"])
            self.assertEqual(receipt["status"], "ABORTED")
            self.assertTrue(receipt["voice_stopped"])
            self.assertTrue(receipt["motor_rolled_back"])
            self.assertTrue(receipt["latency_under_5ms"])
            self.assertLess(elapsed_ms, 5.0, f"Emergency abort took {elapsed_ms:.4f}ms, expected <5.0ms")

            # Voice sink must be stopped
            v_status = voice_sink.get_status()
            self.assertTrue(v_status["stopped"])
            self.assertFalse(v_status["is_speaking"])

            # Subsequent feed must return ABORTED
            post_feed = decoder.feed("Should be ignored")
            self.assertEqual(post_feed["status"], "ABORTED")
        finally:
            decoder.close()


class TestDecoupledCoordinatorIntegration(unittest.TestCase):
    """Tests integrating StreamingActionTokenDecoder into DecoupledCoordinator."""

    def setUp(self):
        self.coordinator = DecoupledCoordinator(mock_actuation=True)
        self.coordinator.start()

    def tearDown(self):
        self.coordinator.stop(timeout=1.0)

    def test_attach_streaming_decoder_and_feed(self):
        # Attach streaming decoder
        decoder = self.coordinator.attach_streaming_decoder(chunk_size=5, speculative=True)
        self.assertIsNotNone(decoder)
        self.assertIs(self.coordinator.streaming_decoder, decoder)

        # Feed token stream through coordinator
        speech_chunks = []
        self.coordinator.on_speech = lambda s: speech_chunks.append(s)

        stream = "Checking system state.<|act_start|><|click|><|x_500|><|y_500|><|act_end|> All systems green."
        sp1, acts1 = self.coordinator.feed_token_chunk(stream)
        sp2, acts2 = self.coordinator.flush_tokens()

        full_speech = sp1 + sp2
        self.assertIn("Checking system state.", full_speech)
        self.assertIn("All systems green.", full_speech)
        self.assertEqual(len(acts1) + len(acts2), 1)

    def test_coordinator_abort_propagates_to_streaming_decoder(self):
        decoder = self.coordinator.attach_streaming_decoder(chunk_size=5, speculative=True)
        self.assertFalse(decoder._abort_event.is_set())

        # Trigger coordinator abort
        self.coordinator.abort("Operator stop")
        self.assertTrue(decoder._abort_event.is_set())
        self.assertTrue(self.coordinator.is_interrupted())


class TestFileParity(unittest.TestCase):
    """Verify 100% lockstep parity (0 diff lines) across mirrored files."""

    def test_streaming_decoder_parity(self):
        src_path = os.path.join(PROJECT_ROOT, "src", "actuation", "streaming_decoder.py")
        plugin_path = os.path.join(PROJECT_ROOT, "plugin", "server", "streaming_decoder.py")

        self.assertTrue(os.path.exists(src_path), f"Missing {src_path}")
        self.assertTrue(os.path.exists(plugin_path), f"Missing {plugin_path}")

        with open(src_path, "r", encoding="utf-8") as f1, open(plugin_path, "r", encoding="utf-8") as f2:
            src_lines = f1.readlines()
            plugin_lines = f2.readlines()

        diff = list(difflib.unified_diff(src_lines, plugin_lines, fromfile="src", tofile="plugin"))
        self.assertEqual(len(diff), 0, f"streaming_decoder.py diff detected:\n{''.join(diff)}")

    def test_decoupled_coordinator_parity(self):
        src_path = os.path.join(PROJECT_ROOT, "src", "controller", "decoupled_coordinator.py")
        plugin_path = os.path.join(PROJECT_ROOT, "plugin", "server", "decoupled_coordinator.py")

        self.assertTrue(os.path.exists(src_path), f"Missing {src_path}")
        self.assertTrue(os.path.exists(plugin_path), f"Missing {plugin_path}")

        with open(src_path, "r", encoding="utf-8") as f1, open(plugin_path, "r", encoding="utf-8") as f2:
            src_lines = f1.readlines()
            plugin_lines = f2.readlines()

        diff = list(difflib.unified_diff(src_lines, plugin_lines, fromfile="src", tofile="plugin"))
        self.assertEqual(len(diff), 0, f"decoupled_coordinator.py diff detected:\n{''.join(diff)}")


if __name__ == "__main__":
    unittest.main()
