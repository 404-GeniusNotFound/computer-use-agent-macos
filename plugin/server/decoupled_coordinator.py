#!/usr/bin/env python3
"""
⚡ DecoupledCoordinator: Dual-Loop Perception-Actuation Architecture
Antigravity-OS Universal Multimodal Controller Subsystem (v2.1.0)

Implements:
  1. Parallel Dual-Loop Architecture:
     - Loop 1 (Fast Perception Overseer, 5-10 Hz): Reads frames from zero-copy
       SharedMemoryFrameReader, monitors cursor position via FastActuator, detects
       human operator mouse movement (>12px delta threshold during autonomous execution)
       or Escape key (keyCode 53), and triggers instant abort signal (threading.Event).
     - Loop 2 (Actuation Executor): Consumes motor primitives and batch macros from a
       thread-safe PriorityQueue, checks abort_event before each dispatch, and dispatches
       via MotorSocketClient or FastActuator with sub-millisecond latency.
  2. Instant AbortController Pattern:
     - Sub-20ms interrupt response (<2ms typical).
     - Instantly drains and flushes pending action queue.
     - Releases pressed mouse buttons (mouse_up).
     - Clears modifier flag masks via FastActuator.clear_all_modifiers() to prevent stuck keys.
     - Invokes on_abort callback with structured interruption reason.
  3. Integrated Streaming Token Consumer:
     - Feeds streaming token chunks to ActionTokenStreamParser.
     - Routes clean conversational speech immediately to on_speech callback.
     - Queues parsed action primitives (<|click|>, <|drag|>, <|keystroke|>, etc.) for execution.
  4. Telemetry and Operational Observability:
     - High-resolution timing metrics, queue depth, frame index, and execution counters.
"""

import os
import sys
import time
import math
import queue
import logging
import threading
from typing import Optional, Dict, Any, List, Tuple, Callable, Union

# Set up module logger
logger = logging.getLogger("DecoupledCoordinator")
if not logger.handlers:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("[%(asctime)s] [%(name)s] [%(levelname)s] %(message)s"))
    logger.addHandler(handler)
logger.setLevel(logging.INFO)

# Robust path resolution across repository root, src/, and plugin/ directories
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if os.path.basename(CURRENT_DIR) in ("controller", "server", "actuation", "perception"):
    PROJECT_ROOT = os.path.abspath(os.path.join(CURRENT_DIR, "..", ".."))
else:
    PROJECT_ROOT = CURRENT_DIR

SRC_DIR = os.path.join(PROJECT_ROOT, "src")
SRC_ACTUATION = os.path.join(SRC_DIR, "actuation")
SRC_PERCEPTION = os.path.join(SRC_DIR, "perception")
SRC_CONTROLLER = os.path.join(SRC_DIR, "controller")
PLUGIN_SERVER = os.path.join(PROJECT_ROOT, "plugin", "server")

for p in [CURRENT_DIR, PROJECT_ROOT, SRC_DIR, SRC_ACTUATION, SRC_PERCEPTION, SRC_CONTROLLER, PLUGIN_SERVER]:
    if os.path.exists(p) and p not in sys.path:
        sys.path.insert(0, p)

# Fast Actuator & Motor Client imports
try:
    from fast_actuator import (
        FastActuator,
        MotorSocketClient,
        FastActuatorDaemon,
        DEFAULT_MOTOR_SOCKET_PATH,
        KEY_CODES,
        _cg
    )
except ImportError:
    try:
        from src.actuation.fast_actuator import (
            FastActuator,
            MotorSocketClient,
            FastActuatorDaemon,
            DEFAULT_MOTOR_SOCKET_PATH,
            KEY_CODES,
            _cg
        )
    except ImportError:
        FastActuator = None
        MotorSocketClient = None
        FastActuatorDaemon = None
        DEFAULT_MOTOR_SOCKET_PATH = "/tmp/antigravity_motor.sock"
        KEY_CODES = {}
        _cg = None

# Action Token Stream Parser imports
try:
    from action_token_parser import (
        ActionTokenStreamParser,
        to_physical_coords,
        to_normalized_coords,
        get_screen_dimensions
    )
except ImportError:
    try:
        from src.actuation.action_token_parser import (
            ActionTokenStreamParser,
            to_physical_coords,
            to_normalized_coords,
            get_screen_dimensions
        )
    except ImportError:
        ActionTokenStreamParser = None
        to_physical_coords = None
        to_normalized_coords = None
        get_screen_dimensions = None

# Streaming Action Token Decoder imports
try:
    from streaming_decoder import (
        StreamingActionTokenDecoder,
        ActionVocabulary,
        AudioVoiceSink,
        LocalTTSVoiceSink,
    )
except ImportError:
    try:
        from src.actuation.streaming_decoder import (
            StreamingActionTokenDecoder,
            ActionVocabulary,
            AudioVoiceSink,
            LocalTTSVoiceSink,
        )
    except ImportError:
        StreamingActionTokenDecoder = None
        ActionVocabulary = None
        AudioVoiceSink = None
        LocalTTSVoiceSink = None

# Speculative Motor Pipeline imports
try:
    from speculative_motor_pipeline import (
        SpeculativeMotorPipeline,
        ActionChunker,
    )
except ImportError:
    try:
        from src.actuation.speculative_motor_pipeline import (
            SpeculativeMotorPipeline,
            ActionChunker,
        )
    except ImportError:
        SpeculativeMotorPipeline = None
        ActionChunker = None

# ScreenCap Zero-Copy SHM imports
try:
    from screencap import (
        SharedMemoryFrameReader,
        SHM_DEFAULT_NAME,
        ANTIGRAVITY_MAGIC
    )
except ImportError:
    try:
        from src.perception.screencap import (
            SharedMemoryFrameReader,
            SHM_DEFAULT_NAME,
            ANTIGRAVITY_MAGIC
        )
    except ImportError:
        SharedMemoryFrameReader = None
        SHM_DEFAULT_NAME = "/antigravity_frame_shm"
        ANTIGRAVITY_MAGIC = 0x41475953

# CoreGraphics keyboard state query binding for Escape key (keyCode 53)
if _cg is not None and hasattr(_cg, "CGEventSourceKeyState"):
    import ctypes
    _cg.CGEventSourceKeyState.restype = ctypes.c_bool
    _cg.CGEventSourceKeyState.argtypes = [ctypes.c_int32, ctypes.c_ushort]

# Antigravity Grind Tool imports
try:
    from grind_tool import (
        GoalBudget,
        GrindSession,
        PrematureExitInterceptor,
        HypothesisEscalator,
        SensoryAssertionResult
    )
except ImportError:
    try:
        from src.controller.grind_tool import (
            GoalBudget,
            GrindSession,
            PrematureExitInterceptor,
            HypothesisEscalator,
            SensoryAssertionResult
        )
    except ImportError:
        GoalBudget = None
        GrindSession = None
        PrematureExitInterceptor = None
        HypothesisEscalator = None
        SensoryAssertionResult = None

# Ephemeral Subagent Dispatcher & Sandbox Pool imports
try:
    from ephemeral_dispatcher import (
        SandboxType,
        SandboxStatus,
        SandboxInstance,
        EphemeralSandboxPool,
        EphemeralTaskEnvelope,
        EphemeralDispatcher
    )
except ImportError:
    try:
        from src.controller.ephemeral_dispatcher import (
            SandboxType,
            SandboxStatus,
            SandboxInstance,
            EphemeralSandboxPool,
            EphemeralTaskEnvelope,
            EphemeralDispatcher
        )
    except ImportError:
        SandboxType = None
        SandboxStatus = None
        SandboxInstance = None
        EphemeralSandboxPool = None
        EphemeralTaskEnvelope = None
        EphemeralDispatcher = None


class DecoupledCoordinator:
    """
    Parallel Dual-Loop Perception-Actuation Coordinator.

    Loop 1: Fast Perception Overseer (5-10 Hz frame polling, ~100 Hz interrupt detection).
            Continuously monitors cursor position and Escape key, instantly triggering
            AbortController if human interaction is detected.
    Loop 2: Actuation Executor (PriorityQueue-driven motor dispatcher).
            Dispatches motor primitives and batch macros via MotorSocketClient or FastActuator,
            checking the abort signal before every single action.
    """

    def __init__(
        self,
        screen_width: Optional[float] = None,
        screen_height: Optional[float] = None,
        motor_socket_path: str = DEFAULT_MOTOR_SOCKET_PATH,
        shm_name: str = SHM_DEFAULT_NAME,
        on_abort: Optional[Callable[[str], None]] = None,
        on_speech: Optional[Callable[[str], None]] = None,
        on_action_complete: Optional[Callable[[Dict[str, Any], Dict[str, Any]], None]] = None,
        on_frame: Optional[Callable[[Dict[str, Any]], None]] = None,
        mouse_interrupt_threshold: float = 12.0,
        perception_hz: float = 10.0,
        interrupt_check_interval: float = 0.005,
        mock_actuation: bool = False,
        actuator: Optional[Any] = None,
        motor_client: Optional[Any] = None,
        frame_reader: Optional[Any] = None,
    ):
        # Resolve screen dimensions
        if screen_width is None or screen_height is None:
            if get_screen_dimensions is not None:
                dw, dh = get_screen_dimensions()
                self.screen_width = float(screen_width or dw)
                self.screen_height = float(screen_height or dh)
            else:
                self.screen_width = float(screen_width or 1920.0)
                self.screen_height = float(screen_height or 1080.0)
        else:
            self.screen_width = float(screen_width)
            self.screen_height = float(screen_height)

        self.motor_socket_path = motor_socket_path
        self.shm_name = shm_name
        self.on_abort = on_abort
        self.on_speech = on_speech
        self.on_action_complete = on_action_complete
        self.on_frame = on_frame
        self.mouse_interrupt_threshold = float(mouse_interrupt_threshold)
        self.perception_hz = float(perception_hz)
        self.interrupt_check_interval = float(interrupt_check_interval)
        self.mock_actuation = bool(mock_actuation)

        # Initialize ActionTokenStreamParser
        if ActionTokenStreamParser is not None:
            self.token_parser = ActionTokenStreamParser(
                screen_width=self.screen_width,
                screen_height=self.screen_height
            )
        else:
            self.token_parser = None

        self.streaming_decoder: Optional[Any] = None

        # Actuation engines
        if motor_client is not None:
            self.motor_client = motor_client
        elif MotorSocketClient is not None and not self.mock_actuation:
            self.motor_client = MotorSocketClient(
                socket_path=self.motor_socket_path,
                fallback_to_ctypes=True
            )
        else:
            self.motor_client = None

        if actuator is not None:
            self.actuator = actuator
        elif self.motor_client is not None:
            act_val = getattr(self.motor_client, "in_process_actuator", None)
            self.actuator = act_val() if callable(act_val) else act_val
        elif FastActuator is not None and not self.mock_actuation:
            self.actuator = FastActuator()
        else:
            self.actuator = None

        # Frame reader for Loop 1
        if frame_reader is not None:
            self.frame_reader = frame_reader
        elif SharedMemoryFrameReader is not None:
            try:
                self.frame_reader = SharedMemoryFrameReader(shm_name=self.shm_name)
            except Exception as e:
                logger.debug(f"SharedMemoryFrameReader init fallback: {e}")
                self.frame_reader = None
        else:
            self.frame_reader = None

        # Thread-safe PriorityQueue for Loop 2: items are (priority, sequence_id, action_or_batch)
        self._action_queue: queue.PriorityQueue = queue.PriorityQueue()
        self._sequence_counter: int = 0
        self._sequence_lock: threading.Lock = threading.Lock()

        # Concurrency primitives
        self._stop_event = threading.Event()
        self._abort_event = threading.Event()
        self._is_running = False
        self._is_autonomous_active = False

        # State tracking
        self._expected_cursor_pos: Optional[Tuple[float, float]] = None
        self._current_cursor_pos: Tuple[float, float] = (0.0, 0.0)
        self._abort_reason: Optional[str] = None
        self._last_abort_latency_ms: Optional[float] = None

        # Observability & telemetry counters
        self._actions_submitted: int = 0
        self._actions_executed: int = 0
        self._actions_drained: int = 0
        self._frames_read: int = 0
        self._latest_frame_index: int = -1
        self._latest_frame: Optional[Dict[str, Any]] = None

        # Thread references
        self._perception_thread: Optional[threading.Thread] = None
        self._actuation_thread: Optional[threading.Thread] = None

        # Simulation / override hooks for automated testing
        self._simulated_cursor_pos: Optional[Tuple[float, float]] = None
        self._simulated_escape_pressed: bool = False
        self.dispatched_actions: List[Dict[str, Any]] = []

        # Grind Tool & Non-Surrender Session state
        self._grind_session: Optional[Any] = None
        self._grind_interceptor: Optional[Any] = None

        # Ephemeral Subagent Dispatcher & Sandbox Pool
        self._sandbox_pool: Optional[Any] = (
            EphemeralSandboxPool() if EphemeralSandboxPool is not None else None
        )
        self._ephemeral_dispatcher: Optional[Any] = (
            EphemeralDispatcher(pool=self._sandbox_pool)
            if (EphemeralDispatcher is not None and self._sandbox_pool is not None)
            else None
        )

    # =========================================================================
    # Lifecycle Management
    # =========================================================================

    def start(self) -> "DecoupledCoordinator":
        """
        Starts both Loop 1 (Perception Overseer) and Loop 2 (Actuation Executor)
        in background daemon threads.
        """
        if self._is_running:
            return self

        self._is_running = True
        self._stop_event.clear()
        self._abort_event.clear()
        self._abort_reason = None
        self._is_autonomous_active = False

        # Initialize expected cursor position to current cursor location
        self._expected_cursor_pos = self.get_cursor_position()

        # Start Loop 1: Fast Perception Overseer
        self._perception_thread = threading.Thread(
            target=self._perception_loop,
            name="DecoupledCoordinator-PerceptionOverseer",
            daemon=True
        )
        self._perception_thread.start()

        # Start Loop 2: Actuation Executor
        self._actuation_thread = threading.Thread(
            target=self._actuation_loop,
            name="DecoupledCoordinator-ActuationExecutor",
            daemon=True
        )
        self._actuation_thread.start()

        logger.info("DecoupledCoordinator started successfully (Dual-Loop active)")
        return self

    def stop(self, drain: bool = False, timeout: float = 2.0) -> None:
        """
        Stops the coordinator and joins worker threads cleanly.
        If drain is False (default), pending queued actions are immediately flushed.
        """
        if not self._is_running and self._stop_event.is_set():
            return

        logger.info("DecoupledCoordinator stopping...")
        self._is_running = False
        self._stop_event.set()

        if not drain:
            self._drain_queue()

        # Join worker threads
        if self._perception_thread and self._perception_thread.is_alive():
            self._perception_thread.join(timeout=timeout)
        if self._actuation_thread and self._actuation_thread.is_alive():
            self._actuation_thread.join(timeout=timeout)

        # Release frame reader resources
        if self.frame_reader:
            try:
                self.frame_reader.close()
            except Exception:
                pass

        # Teardown sandbox pool instances
        if self._sandbox_pool is not None:
            try:
                self._sandbox_pool.teardown_all()
            except Exception:
                pass

        # Close streaming decoder if attached
        if getattr(self, "streaming_decoder", None) is not None:
            try:
                self.streaming_decoder.close()
            except Exception:
                pass

        logger.info("DecoupledCoordinator stopped cleanly")

    def is_running(self) -> bool:
        """Returns True if the coordinator dual-loop is active."""
        return self._is_running and not self._stop_event.is_set()

    # =========================================================================
    # Action Enqueuing and Token Streaming
    # =========================================================================

    def submit_action(self, action: Dict[str, Any], priority: int = 10) -> bool:
        """
        Submits an individual action primitive dictionary to Loop 2.
        Lower priority value executes first (default 10).
        Returns True if enqueued, False if rejected (aborted or stopped).
        """
        if self._abort_event.is_set():
            logger.debug("Action submission rejected: Coordinator is currently aborted")
            return False
        if not self._is_running and self._stop_event.is_set():
            logger.debug("Action submission rejected: Coordinator is stopped")
            return False

        with self._sequence_lock:
            self._sequence_counter += 1
            seq = self._sequence_counter

        self._actions_submitted += 1
        self._action_queue.put((priority, seq, dict(action)))
        return True

    def submit_batch(self, actions: List[Dict[str, Any]], priority: int = 10) -> bool:
        """
        Submits a batch macro (sequence of action primitives) to Loop 2.
        All actions execute atomically in order unless interrupted by abort.
        """
        if self._abort_event.is_set():
            return False
        if not self._is_running and self._stop_event.is_set():
            return False

        batch_item = {
            "type": "batch",
            "actions": [dict(a) for a in actions]
        }

        with self._sequence_lock:
            self._sequence_counter += 1
            seq = self._sequence_counter

        self._actions_submitted += len(actions)
        self._action_queue.put((priority, seq, batch_item))
        return True

    def attach_streaming_decoder(
        self,
        voice_sink: Optional[Any] = None,
        chunk_size: int = 5,
        speculative: bool = True,
    ) -> Any:
        """
        Attach a StreamingActionTokenDecoder to the coordinator.
        Binds ActionTokenStreamParser, ActionChunker, SpeculativeMotorPipeline,
        and AudioVoiceSink for high-speed streaming token decoding and parallel
        voice-motor actuation.
        """
        if StreamingActionTokenDecoder is None:
            raise RuntimeError("StreamingActionTokenDecoder module is unavailable")

        # 1. Voice sink setup
        if voice_sink is None and LocalTTSVoiceSink is not None:
            voice_sink = LocalTTSVoiceSink(
                mock=self.mock_actuation,
                hud_endpoint=getattr(self, "hud_endpoint", None)
            )

        # 2. Speculative motor pipeline setup
        motor_pipe = None
        if speculative and SpeculativeMotorPipeline is not None:
            motor_pipe = SpeculativeMotorPipeline(
                motor_client=self.motor_client,
                target_dispatch_hz=400.0,
                coordinator=self,
                mock=self.mock_actuation,
            )

        # 3. Chunker setup
        chunker = ActionChunker(default_chunk_size=chunk_size) if ActionChunker is not None else None

        # 4. Initialize StreamingActionTokenDecoder
        decoder = StreamingActionTokenDecoder(
            parser=self.token_parser,
            chunker=chunker,
            motor_pipeline=motor_pipe,
            motor_client=self.motor_client,
            voice_sink=voice_sink,
            chunk_size=chunk_size,
            target_dispatch_hz=400.0,
            async_motor=True,
            on_speech=self.on_speech,
            screen_width=self.screen_width,
            screen_height=self.screen_height,
            mock=self.mock_actuation,
        )

        self.streaming_decoder = decoder
        return decoder

    def feed_token_chunk(self, chunk: str) -> Tuple[str, List[Dict[str, Any]]]:
        """
        Feeds a streaming text chunk into the integrated ActionTokenStreamParser.
        When streaming_decoder is attached, seamlessly delegates to it.
        - Immediately dispatches clean speech text to on_speech callback.
        - Immediately queues parsed action primitives for execution.
        Returns (speech, actions).
        """
        if self._abort_event.is_set():
            return ("", [])

        if getattr(self, "streaming_decoder", None) is not None:
            res = self.streaming_decoder.feed(chunk)
            return (res.get("speech", ""), res.get("actions", []))

        if self.token_parser is None:
            return (chunk, [])

        speech, actions = self.token_parser.feed(chunk)
        if speech and self.on_speech:
            try:
                self.on_speech(speech)
            except Exception as e:
                logger.error(f"Error in on_speech callback: {e}")

        for act in actions:
            self.submit_action(act)

        return (speech, actions)

    def flush_tokens(self) -> Tuple[str, List[Dict[str, Any]]]:
        """
        Flushes buffered partial tokens at the end of a stream.
        """
        if self._abort_event.is_set():
            return ("", [])

        if getattr(self, "streaming_decoder", None) is not None:
            res = self.streaming_decoder.flush()
            return (res.get("speech", ""), res.get("actions", []))

        if self.token_parser is None:
            return ("", [])

        speech, actions = self.token_parser.flush()
        if speech and self.on_speech:
            try:
                self.on_speech(speech)
            except Exception as e:
                logger.error(f"Error in on_speech callback: {e}")

        for act in actions:
            self.submit_action(act)

        return (speech, actions)

    # =========================================================================
    # Instant AbortController Pattern (<20ms Guarantee)
    # =========================================================================

    def abort(self, reason: str = "manual_abort") -> None:
        """
        Instant AbortController:
          1. Sets abort_event to halt further dispatches immediately.
          2. Drains and flushes all queued actions from PriorityQueue.
          3. Releases pressed mouse buttons (mouse_up).
          4. Calls FastActuator.clear_all_modifiers() to prevent stuck keys.
          5. Invokes on_abort callback.
        Guaranteed execution latency: strictly <20ms (typically <2ms).
        """
        t0 = time.perf_counter()

        # 1. Set abort signal
        self._abort_event.set()
        self._abort_reason = reason
        self._is_autonomous_active = False

        # 2. Drain pending actions immediately
        drained_count = self._drain_queue()
        self._actions_drained += drained_count

        # 3. Release mouse buttons (mouse_up)
        try:
            if self.motor_client and self.motor_client.is_connected():
                self.motor_client.mouse_up(button=0)
            elif self.actuator and not self.mock_actuation:
                self.actuator.mouse_up(button=0)
        except Exception as e:
            logger.debug(f"mouse_up during abort: {e}")

        # 4. Clear all keyboard modifier masks
        try:
            if self.motor_client and self.motor_client.is_connected():
                self.motor_client.clear_modifiers()
            elif self.actuator:
                if not self.mock_actuation:
                    self.actuator.clear_all_modifiers()
                elif hasattr(self.actuator, "clear_modifiers_count"):
                    self.actuator.clear_modifiers_count += 1
        except Exception as e:
            logger.debug(f"clear_all_modifiers during abort: {e}")

        # Abort streaming decoder if attached
        if getattr(self, "streaming_decoder", None) is not None:
            try:
                self.streaming_decoder.abort(reason)
            except Exception as e:
                logger.debug(f"streaming_decoder abort error: {e}")

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self._last_abort_latency_ms = elapsed_ms

        logger.warning(
            f"DecoupledCoordinator: ABORT triggered (reason={reason}, "
            f"drained={drained_count}, latency={elapsed_ms:.3f}ms)"
        )

        # 5. Invoke on_abort callback
        if self.on_abort:
            try:
                self.on_abort(reason)
            except Exception as e:
                logger.error(f"Error in on_abort callback: {e}")

    def is_interrupted(self) -> bool:
        """Returns True if the abort signal is currently active."""
        return self._abort_event.is_set()

    def reset_abort(self) -> None:
        """
        Resets abort state, allowing new actions to be queued and executed.
        Re-aligns the baseline cursor tracking to the current physical position.
        """
        self._abort_event.clear()
        self._abort_reason = None
        self._is_autonomous_active = False
        self._expected_cursor_pos = self.get_cursor_position()
        if getattr(self, "streaming_decoder", None) is not None:
            try:
                self.streaming_decoder.reset()
            except Exception as e:
                logger.debug(f"streaming_decoder reset error: {e}")
        logger.info("DecoupledCoordinator: Abort state reset; ready for new tasks")

    def _drain_queue(self) -> int:
        """Flushes all items from the action queue in sub-millisecond time."""
        count = 0
        while True:
            try:
                self._action_queue.get_nowait()
                self._action_queue.task_done()
                count += 1
            except (queue.Empty, ValueError):
                break
        return count

    # =========================================================================
    # Loop 1: Fast Perception Overseer (5-10 Hz & High-Speed Interrupt Monitor)
    # =========================================================================

    def _perception_loop(self) -> None:
        """
        Loop 1 worker thread:
          - Monitors physical cursor position and Escape key at ~100-200 Hz.
          - Reads video frames from SharedMemoryFrameReader at 5-10 Hz (perception_hz).
          - Detects human operator mouse delta (>12px threshold) during autonomous tasks.
        """
        logger.debug("Loop 1 (Perception Overseer) thread started")
        frame_interval = 1.0 / max(self.perception_hz, 1.0)
        last_frame_time = 0.0

        while not self._stop_event.is_set():
            now = time.monotonic()

            # High-speed interrupt detection (cursor & escape key)
            if not self._abort_event.is_set():
                self.check_interrupt()

            # Zero-copy shared memory frame reading at perception_hz
            if (now - last_frame_time) >= frame_interval:
                last_frame_time = now
                self._read_perception_frame()

            # Sleep short interval (5ms) for rapid interrupt responsiveness
            self._stop_event.wait(timeout=self.interrupt_check_interval)

        logger.debug("Loop 1 (Perception Overseer) thread stopped")

    def _read_perception_frame(self) -> None:
        """Reads latest frame from POSIX shared memory ring buffer."""
        if self.frame_reader is None:
            return

        try:
            if not self.frame_reader.is_available():
                return

            frame_data = self.frame_reader.get_latest_frame(wait_for_dirty=False)
            if frame_data:
                self._latest_frame = frame_data
                self._frames_read += 1
                self._latest_frame_index = frame_data.get("frame_index", -1)
                if self.on_frame:
                    try:
                        self.on_frame(frame_data)
                    except Exception as e:
                        logger.debug(f"Error in on_frame callback: {e}")
        except Exception as e:
            logger.debug(f"Frame read exception in Loop 1: {e}")

    def check_interrupt(self) -> bool:
        """
        Performs high-speed check for user interrupts:
          1. Escape key (keyCode 53)
          2. Physical mouse movement (>12px delta threshold during autonomous execution)
        Returns True if an interrupt occurred and abort was triggered.
        """
        if self._abort_event.is_set():
            return False

        # 1. Escape key check (keyCode 53)
        if self._is_escape_key_pressed():
            self.abort("escape_key_pressed")
            return True

        # 2. Human mouse movement check
        curr_pos = self.get_cursor_position()
        self._current_cursor_pos = curr_pos

        # Autonomous task is active if Loop 2 is running an action or actions are queued
        is_autonomous = self._is_autonomous_active or not self._action_queue.empty()

        if is_autonomous:
            if self._expected_cursor_pos is not None:
                exp_x, exp_y = self._expected_cursor_pos
                delta = math.hypot(curr_pos[0] - exp_x, curr_pos[1] - exp_y)
                if delta > self.mouse_interrupt_threshold:
                    self.abort(
                        f"human_mouse_movement (delta={delta:.1f}px > {self.mouse_interrupt_threshold}px)"
                    )
                    return True
            else:
                self._expected_cursor_pos = curr_pos
        else:
            # When idle, update expected cursor to track normal operator mouse moves
            self._expected_cursor_pos = curr_pos

        return False

    def _is_escape_key_pressed(self) -> bool:
        """Checks if Escape key (keyCode 53) is physically or simulated pressed."""
        if self._simulated_escape_pressed:
            return True
        if _cg is not None and hasattr(_cg, "CGEventSourceKeyState"):
            try:
                # 0 = kCGEventSourceStateCombinedSessionState, 1 = kCGEventSourceStateHIDSystemState
                return bool(_cg.CGEventSourceKeyState(0, 53) or _cg.CGEventSourceKeyState(1, 53))
            except Exception:
                return False
        return False

    # =========================================================================
    # Loop 2: Actuation Executor (PriorityQueue-Driven Motor Dispatcher)
    # =========================================================================

    def _actuation_loop(self) -> None:
        """
        Loop 2 worker thread:
          - Consumes motor primitives and batch macros from PriorityQueue.
          - Checks abort signal before every single action dispatch.
          - Updates expected cursor coordinates to prevent false-positive interrupts.
        """
        logger.debug("Loop 2 (Actuation Executor) thread started")

        while not self._stop_event.is_set():
            try:
                priority, seq, item = self._action_queue.get(timeout=0.02)
            except queue.Empty:
                if self._is_autonomous_active and self._action_queue.empty():
                    self._is_autonomous_active = False
                continue

            try:
                # Check abort signal before dispatch
                if self._abort_event.is_set():
                    self._actions_drained += 1
                    self._action_queue.task_done()
                    continue

                self._is_autonomous_active = True

                if isinstance(item, list):
                    # Direct action list
                    for sub_act in item:
                        if self._abort_event.is_set() or self._stop_event.is_set():
                            break
                        self._dispatch_single_action(sub_act)
                elif isinstance(item, dict) and item.get("type") == "batch":
                    # Macro batch object
                    for sub_act in item.get("actions", []):
                        if self._abort_event.is_set() or self._stop_event.is_set():
                            break
                        self._dispatch_single_action(sub_act)
                elif isinstance(item, dict):
                    self._dispatch_single_action(item)

            finally:
                try:
                    self._action_queue.task_done()
                except ValueError:
                    pass

            if self._action_queue.empty():
                self._is_autonomous_active = False

        logger.debug("Loop 2 (Actuation Executor) thread stopped")

    def _dispatch_single_action(self, action: Dict[str, Any]) -> Dict[str, Any]:
        """
        Dispatches a single motor primitive via MotorSocketClient or FastActuator.
        Translates normalized coordinates, updates expected cursor position, and
        fires on_action_complete callback.
        """
        if self._abort_event.is_set():
            return {"ok": False, "aborted": True, "error": "Aborted before dispatch"}

        act_type = (action.get("type") or action.get("action") or "").lower()

        # Coordinate translation if normalized [0..1000] values are provided
        if "x" not in action and "norm_x" in action:
            nx = float(action["norm_x"])
            ny = float(action.get("norm_y", 0.0))
            if to_physical_coords is not None:
                px, py = to_physical_coords(nx, ny, self.screen_width, self.screen_height)
            else:
                px = (nx / 1000.0) * self.screen_width
                py = (ny / 1000.0) * self.screen_height
            action["x"] = px
            action["y"] = py

        if act_type == "drag":
            if "start_x" not in action and "start_norm_x" in action:
                sx = float(action["start_norm_x"])
                sy = float(action.get("start_norm_y", 0.0))
                if to_physical_coords is not None:
                    px, py = to_physical_coords(sx, sy, self.screen_width, self.screen_height)
                else:
                    px, py = (sx / 1000.0) * self.screen_width, (sy / 1000.0) * self.screen_height
                action["start_x"] = px
                action["start_y"] = py
            if "end_x" not in action and "end_norm_x" in action:
                ex = float(action["end_norm_x"])
                ey = float(action.get("end_norm_y", 0.0))
                if to_physical_coords is not None:
                    px, py = to_physical_coords(ex, ey, self.screen_width, self.screen_height)
                else:
                    px, py = (ex / 1000.0) * self.screen_width, (ey / 1000.0) * self.screen_height
                action["end_x"] = px
                action["end_y"] = py

        # Pre-align expected cursor position with target destination to avoid false interrupts
        if "x" in action and "y" in action:
            self._expected_cursor_pos = (float(action["x"]), float(action["y"]))
        elif act_type == "drag" and "end_x" in action:
            self._expected_cursor_pos = (float(action["end_x"]), float(action["end_y"]))

        # Universal pause/sleep primitive with interruptible sleep loop
        if act_type in ("pause", "sleep"):
            ms = float(action.get("duration_ms", action.get("ms", 50.0)))
            deadline = time.monotonic() + (ms / 1000.0)
            while time.monotonic() < deadline:
                if self._abort_event.is_set() or self._stop_event.is_set():
                    break
                time.sleep(min(0.005, max(0.0, deadline - time.monotonic())))
            result = {"ok": True, "action": "pause", "ms": ms}
            self._actions_executed += 1
            if self.on_action_complete:
                try:
                    self.on_action_complete(action, result)
                except Exception as e:
                    logger.debug(f"Error in on_action_complete: {e}")
            return result

        result: Dict[str, Any] = {"ok": False}

        # Mock actuation branch
        if self.mock_actuation:
            self.dispatched_actions.append(dict(action))
            if "x" in action and "y" in action:
                self.set_cursor_position(action["x"], action["y"])
            result = {"ok": True, "action": act_type, "mock": True}
            self._actions_executed += 1
            if self.on_action_complete:
                try:
                    self.on_action_complete(action, result)
                except Exception as e:
                    logger.debug(f"Error in on_action_complete: {e}")
            return result

        try:
            # Motor client dispatch (socket daemon or ctypes fallback)
            if self.motor_client:
                result = self.motor_client.execute_action(action)

            # Direct FastActuator fallback
            elif self.actuator:
                result = self._execute_actuator_action(action)

            else:
                result = {"ok": False, "error": "No actuation engine available"}

            self._actions_executed += 1

        except Exception as e:
            logger.error(f"Action dispatch failed: {e}", exc_info=True)
            result = {"ok": False, "error": str(e)}

        # Update expected cursor position post-actuation
        if self.actuator and not self.mock_actuation:
            try:
                self._expected_cursor_pos = self.actuator.get_cursor_position()
            except Exception:
                pass

        if self.on_action_complete:
            try:
                self.on_action_complete(action, result)
            except Exception as e:
                logger.debug(f"Error in on_action_complete: {e}")

        return result

    def _execute_actuator_action(self, action: Dict[str, Any]) -> Dict[str, Any]:
        """Executes action directly on FastActuator instance."""
        act = self.actuator
        act_type = (action.get("type") or action.get("action") or "").lower()
        modifiers = action.get("modifiers") or []

        if act_type in ("click", "left_click", "right_click"):
            btn = action.get("button", "right" if act_type == "right_click" else "left")
            x = action.get("x")
            y = action.get("y")
            if btn == "right":
                res = act.right_click(x, y)
            else:
                res = act.left_click(x, y)
            return {"ok": True, "action": "click", "result": res}

        elif act_type == "double_click":
            res = act.double_click(action.get("x"), action.get("y"))
            return {"ok": True, "action": "double_click", "result": res}

        elif act_type == "mouse_down":
            res = act.mouse_down(action.get("x"), action.get("y"), button=action.get("button", 0))
            return {"ok": True, "action": "mouse_down", "result": res}

        elif act_type == "mouse_up":
            res = act.mouse_up(action.get("x"), action.get("y"), button=action.get("button", 0))
            return {"ok": True, "action": "mouse_up", "result": res}

        elif act_type == "drag":
            res = act.drag(
                action["start_x"], action["start_y"],
                action["end_x"], action["end_y"],
                speed_mode=action.get("speed_mode", "instant")
            )
            return {"ok": True, "action": "drag", "result": res}

        elif act_type in ("keystroke", "key_press", "hotkey"):
            key = action.get("key", "")
            if modifiers:
                res = act.hotkey(modifiers + ([key] if key else []))
            else:
                res = act.key_press(key)
            return {"ok": True, "action": "keystroke", "result": res}

        elif act_type in ("type", "type_text"):
            res = act.type_text(action.get("text", ""))
            return {"ok": True, "action": "type", "result": res}

        else:
            return {"ok": False, "error": f"Unsupported direct actuator action: {act_type}"}

    # =========================================================================
    # Cursor Tracking & Simulation Hooks
    # =========================================================================

    def get_cursor_position(self) -> Tuple[float, float]:
        """Returns current cursor position via override or FastActuator."""
        if self._simulated_cursor_pos is not None:
            return self._simulated_cursor_pos
        if self.actuator is not None:
            try:
                return self.actuator.get_cursor_position()
            except Exception:
                pass
        return (0.0, 0.0)

    def set_cursor_position(self, x: float, y: float) -> None:
        """Sets cursor position override for testing or simulated user motion."""
        pos = (float(x), float(y))
        self._simulated_cursor_pos = pos
        self._expected_cursor_pos = pos
        if self.actuator is not None:
            self.actuator._cursor_position_override = pos

    def simulate_mouse_interrupt(self, delta: float = 25.0) -> None:
        """Simulates physical user mouse movement exceeding interrupt threshold."""
        if self._expected_cursor_pos is not None:
            bx, by = self._expected_cursor_pos
        else:
            bx, by = self.get_cursor_position()
        pos = (bx + delta, by + delta)
        self._simulated_cursor_pos = pos
        if self.actuator is not None:
            self.actuator._cursor_position_override = pos

    def simulate_escape_key(self, pressed: bool = True) -> None:
        """Simulates physical Escape key press for automated unit testing."""
        self._simulated_escape_pressed = bool(pressed)

    def clear_cursor_simulation(self) -> None:
        """Clears simulated cursor position and restores native CoreGraphics reading."""
        self._simulated_cursor_pos = None
        self._simulated_escape_pressed = False
        if self.actuator is not None:
            self.actuator._cursor_position_override = None

    # =========================================================================
    # Telemetry and Observability
    # =========================================================================

    def get_telemetry(self) -> Dict[str, Any]:
        """Returns comprehensive telemetry dictionary for real-time observability."""
        curr_pos = self.get_cursor_position()
        return {
            "is_running": self.is_running(),
            "is_interrupted": self._abort_event.is_set(),
            "abort_reason": self._abort_reason,
            "last_abort_latency_ms": self._last_abort_latency_ms,
            "queue_size": self._action_queue.qsize(),
            "actions_submitted": self._actions_submitted,
            "actions_executed": self._actions_executed,
            "actions_drained": self._actions_drained,
            "current_cursor": curr_pos,
            "expected_cursor": self._expected_cursor_pos,
            "is_autonomous_active": self._is_autonomous_active,
            "perception_hz": self.perception_hz,
            "frames_read": self._frames_read,
            "latest_frame_index": self._latest_frame_index,
            "screen_width": self.screen_width,
            "screen_height": self.screen_height,
            "grind_active": self._grind_session is not None,
            "grind_turns": self._grind_session.turn_count if self._grind_session else 0,
            "grind_can_terminate": self._grind_session.can_terminate()[0] if self._grind_session else True,
            "sandboxes_active": self._sandbox_pool.get_active_count() if self._sandbox_pool else 0,
            "sandboxes_pooled": self._sandbox_pool.get_pooled_count() if self._sandbox_pool else 0,
        }

    # =========================================================================
    # Grind Tool & Non-Surrender Invariant Integration
    # =========================================================================

    def attach_grind_budget(self, budget: Any) -> Any:
        """
        Attaches a GrindSession with the specified GoalBudget to enforce
        the Grind Tool non-surrender invariant during autonomous execution.
        """
        if GrindSession is None or PrematureExitInterceptor is None:
            raise RuntimeError("GrindTool subsystem is unavailable")

        self._grind_session = GrindSession(budget=budget)
        if self._grind_interceptor is None:
            self._grind_interceptor = PrematureExitInterceptor()
        logger.info(
            f"DecoupledCoordinator: Attached GrindSession with budget "
            f"(min_turns={budget.min_exploration_turns}, min_time={budget.min_wall_clock_sec}s, "
            f"assertions={budget.required_assertions})"
        )
        return self._grind_session

    def get_grind_session(self) -> Optional[Any]:
        """Returns currently attached GrindSession if any."""
        return getattr(self, "_grind_session", None)

    def intercept_completion_attempt(
        self,
        attempted_result: Dict[str, Any],
        context: Optional[Dict[str, Any]] = None
    ) -> Tuple[bool, Union[Dict[str, Any], str]]:
        """
        Intercepts an agent completion/DONE signal.
        If a GrindSession is active and can_terminate() is False,
        blocks exit and returns (False, retry_prompt) enforcing non-surrender.
        Otherwise returns (True, attempted_result).
        """
        session = self.get_grind_session()
        if session is None:
            return True, attempted_result

        if self._grind_interceptor is None and PrematureExitInterceptor is not None:
            self._grind_interceptor = PrematureExitInterceptor()

        if self._grind_interceptor is None:
            return True, attempted_result

        return self._grind_interceptor.intercept(
            signal_payload=attempted_result,
            session=session,
            context=context
        )

    # =========================================================================
    # Ephemeral Subagent Dispatcher & Sandbox Pool Integration
    # =========================================================================

    def get_sandbox_pool(self) -> Optional[Any]:
        """Returns the active EphemeralSandboxPool instance."""
        return getattr(self, "_sandbox_pool", None)

    def dispatch_ephemeral_task(
        self,
        envelope: Dict[str, Any],
        runner_fn: Any,
        sandbox_type: Optional[Any] = None
    ) -> Dict[str, Any]:
        """
        Dispatches an ephemeral subagent task in an isolated clean-room sandbox
        governed by GrindSession non-surrender sensory gates.
        """
        if self._ephemeral_dispatcher is None:
            if EphemeralDispatcher is not None:
                pool = self.get_sandbox_pool()
                if pool is None and EphemeralSandboxPool is not None:
                    pool = EphemeralSandboxPool()
                    self._sandbox_pool = pool
                self._ephemeral_dispatcher = EphemeralDispatcher(pool=pool)
            else:
                raise RuntimeError("EphemeralDispatcher subsystem is unavailable")

        return self._ephemeral_dispatcher.dispatch(
            envelope=envelope,
            runner_fn=runner_fn,
            sandbox_type=sandbox_type
        )
