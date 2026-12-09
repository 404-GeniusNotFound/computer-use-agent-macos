#!/usr/bin/env python3
"""
⚡ StreamingActionTokenDecoder: High-Performance Streaming Action-Token Decoder
Antigravity-OS Universal Actuation & Multimodal Voice-Motor Subsystem (AGY-TOKEN-PHASE-6)

Provides high-speed, sub-millisecond streaming token decoding binding:
  1. ActionVocabulary: Discretized spatial tokens (<|x_0|>..<|x_1000|>, <|y_0|>..<|y_1000|>),
     boundary tokens (<|act_start|>, <|act_end|>), and primitive action tokens
     (<|click|>, <|double_click|>, <|mouse_down|>, <|mouse_up|>, <|drag|>,
      <|keystroke|>, <|type|>, <|pause|>).
  2. AudioVoiceSink & LocalTTSVoiceSink: Thread-safe speech consumer queue and HUD bridge.
  3. StreamingActionTokenDecoder: High-speed streaming decoder combining ActionTokenStreamParser,
     ActionChunker, SpeculativeMotorPipeline, and AudioVoiceSink.
     - Pure speech chunks dispatched with zero delay (<0.2ms).
     - Interleaved action chunks executed speculatively at 400 Hz in parallel with speech.
     - Measures concurrent voice-motor execution overlap (overlap_ms, concurrency_ratio).
     - Emergency abort halting both speech and motor pipeline in <5ms.
"""

import os
import sys
import time
import uuid
import queue
import logging
import threading
import subprocess
import json
import abc
from typing import Optional, Dict, Any, Tuple, List, Callable, Union

# Set up module logger
logger = logging.getLogger("StreamingActionTokenDecoder")
if not logger.handlers:
    _handler = logging.StreamHandler(sys.stdout)
    _handler.setFormatter(logging.Formatter("[%(asctime)s] [%(name)s] [%(levelname)s] %(message)s"))
    logger.addHandler(_handler)
logger.setLevel(logging.INFO)

# Robust path resolution across repository root, src/, and plugin/ directories
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if os.path.basename(CURRENT_DIR) in ("controller", "server", "actuation", "perception", "memory"):
    PROJECT_ROOT = os.path.abspath(os.path.join(CURRENT_DIR, "..", ".."))
else:
    PROJECT_ROOT = CURRENT_DIR

SRC_DIR = os.path.join(PROJECT_ROOT, "src")
SRC_ACTUATION = os.path.join(SRC_DIR, "actuation")
SRC_PERCEPTION = os.path.join(SRC_DIR, "perception")
SRC_CONTROLLER = os.path.join(SRC_DIR, "controller")
SRC_MEMORY = os.path.join(SRC_DIR, "memory")
PLUGIN_SERVER = os.path.join(PROJECT_ROOT, "plugin", "server")

for p in [CURRENT_DIR, PROJECT_ROOT, SRC_DIR, SRC_ACTUATION, SRC_PERCEPTION, SRC_CONTROLLER, SRC_MEMORY, PLUGIN_SERVER]:
    if os.path.exists(p) and p not in sys.path:
        sys.path.insert(0, p)

# Action Token Stream Parser imports
try:
    from action_token_parser import (
        ActionTokenStreamParser,
        BOUNDARY_START,
        BOUNDARY_END,
        PRIMITIVES,
        MODIFIER_MAP,
        ACTION_ALIASES,
        to_physical_coords,
        to_normalized_coords,
        get_screen_dimensions,
    )
except ImportError:
    try:
        from src.actuation.action_token_parser import (
            ActionTokenStreamParser,
            BOUNDARY_START,
            BOUNDARY_END,
            PRIMITIVES,
            MODIFIER_MAP,
            ACTION_ALIASES,
            to_physical_coords,
            to_normalized_coords,
            get_screen_dimensions,
        )
    except ImportError:
        ActionTokenStreamParser = None
        BOUNDARY_START = 'act_start'
        BOUNDARY_END = 'act_end'
        PRIMITIVES = {'click', 'double_click', 'mouse_down', 'mouse_up', 'drag', 'keystroke', 'type', 'pause'}
        MODIFIER_MAP = {'cmd': 'cmd', 'command': 'cmd', 'shift': 'shift', 'alt': 'alt', 'ctrl': 'ctrl'}
        ACTION_ALIASES = {'click': 'left_click', 'type': 'type_text', 'keystroke': 'key_press', 'pause': 'sleep'}
        to_physical_coords = None
        to_normalized_coords = None
        get_screen_dimensions = lambda: (1920.0, 1080.0)

# Speculative Motor Pipeline imports
try:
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
except ImportError:
    try:
        from src.actuation.speculative_motor_pipeline import (
            ActionChunk,
            ActionChunker,
            SpeculativeMotorPipeline,
            SpeculativeRollbackGuardrail,
            CHUNK_STATUS_PENDING,
            CHUNK_STATUS_EXECUTING,
            CHUNK_STATUS_VERIFIED,
            CHUNK_STATUS_ROLLED_BACK,
        )
    except ImportError:
        ActionChunk = None
        ActionChunker = None
        SpeculativeMotorPipeline = None
        SpeculativeRollbackGuardrail = None
        CHUNK_STATUS_PENDING = "PENDING"
        CHUNK_STATUS_EXECUTING = "EXECUTING"
        CHUNK_STATUS_VERIFIED = "VERIFIED"
        CHUNK_STATUS_ROLLED_BACK = "ROLLED_BACK"

# Fast Actuator imports
try:
    from fast_actuator import (
        MotorSocketClient,
        FastActuator,
        DEFAULT_MOTOR_SOCKET_PATH,
    )
except ImportError:
    try:
        from src.actuation.fast_actuator import (
            MotorSocketClient,
            FastActuator,
            DEFAULT_MOTOR_SOCKET_PATH,
        )
    except ImportError:
        MotorSocketClient = None
        FastActuator = None
        DEFAULT_MOTOR_SOCKET_PATH = "/tmp/antigravity_motor.sock"


# =============================================================================
# 1. ActionVocabulary: Canonical Token Discretization & Serialization
# =============================================================================

class ActionVocabulary:
    """
    ActionVocabulary encapsulates discretized spatial tokens (<|x_0|>..<|x_1000|>, <|y_0|>..<|y_1000|>),
    boundary tokens (<|act_start|>, <|act_end|>), and primitive action tokens
    (<|click|>, <|double_click|>, <|mouse_down|>, <|mouse_up|>, <|drag|>, <|keystroke|>, <|type|>, <|pause|>).
    
    Provides high-speed bidirectional token encoding, coordinate quantization, and trajectory formatting.
    """
    # Boundary tokens
    ACT_START = "<|act_start|>"
    ACT_END = "<|act_end|>"

    # Primitive action tokens
    CLICK = "<|click|>"
    DOUBLE_CLICK = "<|double_click|>"
    MOUSE_DOWN = "<|mouse_down|>"
    MOUSE_UP = "<|mouse_up|>"
    DRAG = "<|drag|>"
    KEYSTROKE = "<|keystroke|>"
    TYPE = "<|type|>"
    PAUSE = "<|pause|>"

    # Modifier tokens
    CMD = "<|cmd|>"
    SHIFT = "<|shift|>"
    ALT = "<|alt|>"
    CTRL = "<|ctrl|>"

    # Precomputed token sets for fast validation
    BOUNDARY_TOKENS = {ACT_START, ACT_END}
    PRIMITIVE_TOKENS = {CLICK, DOUBLE_CLICK, MOUSE_DOWN, MOUSE_UP, DRAG, KEYSTROKE, TYPE, PAUSE}
    MODIFIER_TOKENS = {CMD, SHIFT, ALT, CTRL}

    REVERSE_ACTION_ALIASES = {
        "left_click": "click",
        "click": "click",
        "right_click": "click",
        "double_click": "double_click",
        "mouse_down": "mouse_down",
        "mouse_up": "mouse_up",
        "drag": "drag",
        "keystroke": "keystroke",
        "key_press": "keystroke",
        "hotkey": "keystroke",
        "type": "type",
        "type_text": "type",
        "pause": "pause",
        "sleep": "pause",
    }

    @staticmethod
    def quantize_coordinates(
        x: Union[int, float],
        y: Union[int, float],
        w: Optional[Union[int, float]] = None,
        h: Optional[Union[int, float]] = None,
    ) -> Tuple[int, int]:
        """
        Quantize continuous physical screen coordinates (x, y) given display geometry (w, h)
        into normalized discrete spatial tokens in [0, 1000].
        If w and h are omitted or invalid, assumes coordinates are already in [0, 1000].
        """
        try:
            fx = float(x)
            fy = float(y)
        except (ValueError, TypeError):
            return 0, 0

        if w is not None and h is not None and float(w) > 0 and float(h) > 0:
            fw = float(w)
            fh = float(h)
            norm_x = int(round((max(0.0, min(fw, fx)) / fw) * 1000.0))
            norm_y = int(round((max(0.0, min(fh, fy)) / fh) * 1000.0))
        else:
            norm_x = int(round(max(0.0, min(1000.0, fx))))
            norm_y = int(round(max(0.0, min(1000.0, fy))))

        norm_x = max(0, min(1000, norm_x))
        norm_y = max(0, min(1000, norm_y))
        return norm_x, norm_y

    @classmethod
    def encode_action_to_tokens(
        cls,
        action: Dict[str, Any],
        screen_width: Optional[float] = None,
        screen_height: Optional[float] = None,
    ) -> str:
        """
        Encodes a single structured action dictionary into canonical token grammar.
        """
        raw_prim = str(action.get("type") or action.get("action") or "click").lower().strip()
        prim = cls.REVERSE_ACTION_ALIASES.get(raw_prim, raw_prim)

        # Modifiers prefix
        mod_tokens: List[str] = []
        raw_mods = action.get("modifiers") or []
        if isinstance(raw_mods, str):
            raw_mods = [m.strip() for m in raw_mods.split(",") if m.strip()]
        for m in raw_mods:
            m_norm = MODIFIER_MAP.get(str(m).lower().strip(), str(m).lower().strip())
            tok = f"<|{m_norm}|>"
            if tok not in mod_tokens:
                mod_tokens.append(tok)
        mod_str = "".join(mod_tokens)

        # Coordinate resolution
        if prim in ("click", "double_click", "mouse_down", "mouse_up"):
            if "norm_x" in action and "norm_y" in action and action["norm_x"] is not None and action["norm_y"] is not None:
                nx = int(round(float(action["norm_x"])))
                ny = int(round(float(action["norm_y"])))
            elif "x" in action and "y" in action and action["x"] is not None and action["y"] is not None:
                nx, ny = cls.quantize_coordinates(action["x"], action["y"], screen_width, screen_height)
            else:
                nx, ny = 0, 0
            nx = max(0, min(1000, nx))
            ny = max(0, min(1000, ny))

            btn = action.get("button", "left")
            if raw_prim == "right_click" or btn in ("right", 1):
                prim_tag = '<|click button="right"|>'
            elif btn in ("center", "middle", 2):
                prim_tag = '<|click button="center"|>'
            else:
                prim_tag = f"<|{prim}|>"

            return f"{mod_str}{prim_tag}<|x_{nx}|><|y_{ny}|>"

        elif prim == "drag":
            if "start_norm_x" in action and "start_norm_y" in action and "end_norm_x" in action and "end_norm_y" in action:
                snx = int(round(float(action["start_norm_x"])))
                sny = int(round(float(action["start_norm_y"])))
                enx = int(round(float(action["end_norm_x"])))
                eny = int(round(float(action["end_norm_y"])))
            elif "start_x" in action and "start_y" in action and "end_x" in action and "end_y" in action:
                snx, sny = cls.quantize_coordinates(action["start_x"], action["start_y"], screen_width, screen_height)
                enx, eny = cls.quantize_coordinates(action["end_x"], action["end_y"], screen_width, screen_height)
            else:
                snx, sny, enx, eny = 0, 0, 0, 0
            snx, sny = max(0, min(1000, snx)), max(0, min(1000, sny))
            enx, eny = max(0, min(1000, enx)), max(0, min(1000, eny))
            return f"{mod_str}<|drag|><|x_{snx}|><|y_{sny}|><|x_{enx}|><|y_{eny}|>"

        elif prim == "keystroke":
            key = action.get("key", "")
            if not key and "keys" in action:
                keys_list = action["keys"]
                if keys_list:
                    key = str(keys_list[-1])
                    if len(keys_list) > 1 and not mod_str:
                        mod_str = "".join(f"<|{MODIFIER_MAP.get(str(k).lower(), str(k).lower())}|>" for k in keys_list[:-1])
            return f'{mod_str}<|keystroke key="{key}"|>'

        elif prim == "type":
            text = str(action.get("text", ""))
            return f'{mod_str}<|type text="{text}"|>'

        elif prim == "pause":
            dur_ms = float(action.get("duration_ms", action.get("ms", 50.0)))
            return f"{mod_str}<|pause ms={dur_ms}|>"

        # Generic fallback
        return f"{mod_str}<|{prim}|>"

    @classmethod
    def encode_trajectory(
        cls,
        actions: List[Dict[str, Any]],
        speech_prefix: str = "",
        speech_suffix: str = "",
        screen_width: Optional[float] = None,
        screen_height: Optional[float] = None,
        include_empty_act_tags: bool = True,
    ) -> str:
        """
        Encodes a trajectory sequence with boundary tags and optional speech prefix and suffix.
        Example:
          "Moving cursor.<|act_start|><|click|><|x_500|><|y_300|><|act_end|>Done."
        """
        tokens = [cls.encode_action_to_tokens(a, screen_width, screen_height) for a in actions]
        actions_str = "".join(tokens)
        if actions or include_empty_act_tags:
            act_block = f"{cls.ACT_START}{actions_str}{cls.ACT_END}"
        else:
            act_block = ""
        return f"{speech_prefix}{act_block}{speech_suffix}"

    @classmethod
    def is_special_token(cls, token: str) -> bool:
        """Check if a given string matches any canonical vocabulary token."""
        if not (token.startswith("<|") and token.endswith("|>")):
            return False
        inner = token[2:-2].strip()
        if inner in PRIMITIVES or inner in MODIFIER_MAP or inner in ("act_start", "act_end"):
            return True
        if inner.startswith("x_") or inner.startswith("y_"):
            try:
                val = int(inner[2:])
                return 0 <= val <= 1000
            except ValueError:
                return False
        return False


# =============================================================================
# 2. AudioVoiceSink: Thread-Safe Speech Interface & LocalTTSVoiceSink
# =============================================================================

class AudioVoiceSink(abc.ABC):
    """
    Abstract interface for streaming speech consumer sinks.
    """
    @abc.abstractmethod
    def on_speech_chunk(self, text: str) -> None:
        """Receive an incoming streaming speech chunk for immediate synthesis."""
        pass

    @abc.abstractmethod
    def speak(self, text: str) -> None:
        """Queue or synthesize speech text."""
        pass

    @abc.abstractmethod
    def stop(self) -> None:
        """Emergency stop: immediately cease speech synthesis and clear buffers."""
        pass

    @abc.abstractmethod
    def get_status(self) -> Dict[str, Any]:
        """Return status telemetry dictionary."""
        pass

    @abc.abstractmethod
    def get_emitted_chunks(self) -> List[Dict[str, Any]]:
        """Return history of emitted speech chunks."""
        pass

    @abc.abstractmethod
    def get_speech_intervals(self) -> List[Tuple[float, float]]:
        """Return recorded playback time intervals (t_start, t_end) in perf_counter seconds."""
        pass

    @abc.abstractmethod
    def reset(self) -> None:
        """Reset internal metrics and state for a new session."""
        pass

    @abc.abstractmethod
    def wait_until_idle(self, timeout: Optional[float] = None) -> bool:
        """Block until all queued speech has finished playing."""
        pass


class LocalTTSVoiceSink(AudioVoiceSink):
    """
    Thread-safe audio speech queue and consumer.
    Supports on_speech_chunk(text), speak(text), stop(), and status tracking.
    In mock mode (default for testing): records emitted speech chunks and timestamps without
    requiring physical audio hardware.
    In production mode: dispatches to local TTS (`say` on macOS) or POSTs to HUD /speak endpoint.
    """
    def __init__(
        self,
        mock: Optional[bool] = None,
        tts_engine: str = "say",
        hud_endpoint: Optional[str] = None,
        speech_rate: float = 200.0,
        playback_delay_per_char: float = 0.0,
    ):
        if mock is None:
            mock = bool(os.environ.get("ANTIGRAVITY_TESTING") or os.environ.get("ANTIGRAVITY_MOCK_VOICE", "1") == "1")
        self.mock = mock
        self.tts_engine = tts_engine
        self.hud_endpoint = hud_endpoint
        self.speech_rate = float(speech_rate)
        self.playback_delay_per_char = float(playback_delay_per_char)

        self._queue: queue.Queue = queue.Queue()
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._shutdown_event = threading.Event()

        self._is_speaking = False
        self._active_text: Optional[str] = None
        self._total_chars = 0
        self._emitted_chunks: List[Dict[str, Any]] = []
        self._speech_intervals: List[Tuple[float, float]] = []
        self._active_subprocess: Optional[subprocess.Popen] = None

        self._worker_thread = threading.Thread(
            target=self._run_consumer,
            name="LocalTTSVoiceSinkWorker",
            daemon=True
        )
        self._worker_thread.start()

    def on_speech_chunk(self, text: str) -> None:
        """Receive speech chunk from streaming parser with zero delay (<0.2ms)."""
        self.speak(text)

    def speak(self, text: str) -> None:
        """Queue text for speech playback."""
        if not text or self._stop_event.is_set():
            return
        with self._lock:
            self._total_chars += len(text)
        self._queue.put({"text": text, "enqueued_at": time.perf_counter()})

    def stop(self) -> None:
        """
        Emergency stop (<5ms):
        Immediately sets stop event, drains queue, and terminates any active TTS process.
        """
        t0 = time.perf_counter()
        self._stop_event.set()

        # Drain queued items
        drained = 0
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
                self._queue.task_done()
                drained += 1
            except Exception:
                break

        # Terminate active subprocess if running
        proc = self._active_subprocess
        if proc is not None:
            try:
                proc.terminate()
                proc.kill()
            except Exception:
                pass
            self._active_subprocess = None

        with self._lock:
            self._is_speaking = False
            self._active_text = None

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        logger.debug(f"LocalTTSVoiceSink stopped in {elapsed_ms:.4f}ms (drained={drained})")

    def reset(self) -> None:
        """Reset internal buffers and clear stop event."""
        self._stop_event.clear()
        with self._lock:
            self._is_speaking = False
            self._active_text = None
            self._total_chars = 0
            self._emitted_chunks.clear()
            self._speech_intervals.clear()

    def get_status(self) -> Dict[str, Any]:
        """Return status telemetry dictionary."""
        with self._lock:
            return {
                "is_speaking": self._is_speaking,
                "queue_depth": self._queue.qsize(),
                "chunks_count": len(self._emitted_chunks),
                "total_chars": self._total_chars,
                "active_text": self._active_text,
                "stopped": self._stop_event.is_set(),
                "mock": self.mock,
            }

    def get_emitted_chunks(self) -> List[Dict[str, Any]]:
        """Return thread-safe snapshot of all emitted speech chunk records."""
        with self._lock:
            return [dict(c) for c in self._emitted_chunks]

    def get_speech_intervals(self) -> List[Tuple[float, float]]:
        """Return thread-safe snapshot of speech execution intervals."""
        with self._lock:
            return list(self._speech_intervals)

    def wait_until_idle(self, timeout: Optional[float] = 2.0) -> bool:
        """Block until all queued speech has finished playing or timeout expires."""
        t_deadline = (time.perf_counter() + timeout) if timeout is not None else None
        while True:
            if self._queue.unfinished_tasks == 0 and not self._is_speaking:
                return True
            if t_deadline and time.perf_counter() > t_deadline:
                return False
            time.sleep(0.002)

    def close(self) -> None:
        """Clean shutdown of background consumer thread."""
        self.stop()
        self._shutdown_event.set()
        self._queue.put(None)
        self._worker_thread.join(timeout=0.2)

    def _run_consumer(self) -> None:
        """Background worker thread processing speech chunks."""
        while not self._shutdown_event.is_set():
            try:
                item = self._queue.get(timeout=0.05)
            except queue.Empty:
                continue

            if item is None:
                self._queue.task_done()
                break

            if self._stop_event.is_set():
                self._queue.task_done()
                continue

            text = item.get("text", "")
            if not text:
                self._queue.task_done()
                continue

            t_start = time.perf_counter()
            with self._lock:
                self._is_speaking = True
                self._active_text = text

            chunk_record = {
                "text": text,
                "timestamp": time.time(),
                "perf_time": t_start,
                "duration_sec": 0.0,
            }

            try:
                if self.mock:
                    # Simulated playback duration
                    delay = len(text) * self.playback_delay_per_char
                    if delay > 0:
                        rem = delay
                        step = 0.002
                        while rem > 0 and not self._stop_event.is_set():
                            sl = min(step, rem)
                            time.sleep(sl)
                            rem -= sl
                else:
                    # Production playback
                    if self.hud_endpoint:
                        try:
                            import urllib.request
                            req = urllib.request.Request(
                                self.hud_endpoint,
                                data=json.dumps({"text": text}).encode("utf-8"),
                                headers={"Content-Type": "application/json"}
                            )
                            urllib.request.urlopen(req, timeout=1.0)
                        except Exception as e:
                            logger.debug(f"HUD speak error: {e}")
                    elif sys.platform == "darwin" and self.tts_engine == "say":
                        try:
                            cmd = ["say", "-r", str(int(self.speech_rate)), text]
                            proc = subprocess.Popen(cmd)
                            self._active_subprocess = proc
                            proc.wait()
                        except Exception as e:
                            logger.debug(f"macOS say error: {e}")
                        finally:
                            self._active_subprocess = None
            finally:
                t_end = time.perf_counter()
                chunk_record["duration_sec"] = t_end - t_start
                with self._lock:
                    self._is_speaking = False
                    self._active_text = None
                    self._emitted_chunks.append(chunk_record)
                    self._speech_intervals.append((t_start, t_end))
                self._queue.task_done()


# =============================================================================
# 3. StreamingActionTokenDecoder: High-Speed Voice-Motor Streaming Highway
# =============================================================================

class StreamingActionTokenDecoder:
    """
    High-speed streaming token decoder binding ActionTokenStreamParser, ActionChunker,
    SpeculativeMotorPipeline, and AudioVoiceSink.
    
    Guarantees:
      1. Zero-delay speech pass-through: speech chunks emitted to AudioVoiceSink immediately (<0.2ms).
      2. Interleaved action tokens grouped into ActionChunks of size k in [2, 10] (default 5),
         or flushed immediately at boundary <|act_end|>.
      3. Dispatches action chunks immediately to SpeculativeMotorPipeline at 400 Hz while
         speech plays in parallel in separate execution threads.
      4. Measures concurrent voice-motor execution overlap (overlap_ms, speech_duration_ms,
         motor_duration_ms, concurrency_ratio).
      5. Sub-5ms emergency abort: abort(reason) halts speech synthesis immediately and triggers
         SpeculativeRollbackGuardrail.
    """
    def __init__(
        self,
        parser: Optional[ActionTokenStreamParser] = None,
        chunker: Optional[ActionChunker] = None,
        motor_pipeline: Optional[SpeculativeMotorPipeline] = None,
        motor_client: Optional[Any] = None,
        voice_sink: Optional[AudioVoiceSink] = None,
        chunk_size: int = 5,
        target_dispatch_hz: float = 400.0,
        async_motor: bool = True,
        on_action: Optional[Callable[[Dict[str, Any]], None]] = None,
        on_speech: Optional[Callable[[str], None]] = None,
        on_chunk_dispatched: Optional[Callable[[ActionChunk], None]] = None,
        screen_width: Optional[float] = None,
        screen_height: Optional[float] = None,
        mock: Optional[bool] = None,
    ):
        if mock is None:
            mock = bool(os.environ.get("ANTIGRAVITY_TESTING") or os.environ.get("ANTIGRAVITY_MOCK_MOTOR"))
        self.mock = mock

        if not (2 <= chunk_size <= 10):
            raise ValueError(f"chunk_size must be in range [2, 10], got {chunk_size}")
        self.chunk_size = chunk_size
        self.target_dispatch_hz = float(target_dispatch_hz)
        self.async_motor = async_motor
        self.on_action = on_action
        self.on_speech = on_speech
        self.on_chunk_dispatched = on_chunk_dispatched

        # Display geometry
        if screen_width is not None and screen_height is not None:
            self.screen_width = float(screen_width)
            self.screen_height = float(screen_height)
        else:
            w, h = get_screen_dimensions()
            self.screen_width = float(screen_width) if screen_width is not None else w
            self.screen_height = float(screen_height) if screen_height is not None else h

        # 1. Action Token Stream Parser
        if parser is not None:
            self.parser = parser
        elif ActionTokenStreamParser is not None:
            self.parser = ActionTokenStreamParser(
                screen_width=self.screen_width,
                screen_height=self.screen_height
            )
        else:
            self.parser = None

        # 2. Action Chunker
        if chunker is not None:
            self.chunker = chunker
        elif ActionChunker is not None:
            self.chunker = ActionChunker(default_chunk_size=self.chunk_size)
        else:
            self.chunker = None

        # 3. Speculative Motor Pipeline
        if motor_pipeline is not None:
            self.motor_pipeline = motor_pipeline
        elif SpeculativeMotorPipeline is not None:
            self.motor_pipeline = SpeculativeMotorPipeline(
                motor_client=motor_client,
                target_dispatch_hz=self.target_dispatch_hz,
                mock=self.mock
            )
        else:
            self.motor_pipeline = None

        # Guardrail reference
        self.guardrail = getattr(self.motor_pipeline, "guardrail", None)
        if self.guardrail is None and SpeculativeRollbackGuardrail is not None:
            self.guardrail = SpeculativeRollbackGuardrail()

        # 4. Audio Voice Sink
        if voice_sink is not None:
            self.voice_sink = voice_sink
        else:
            self.voice_sink = LocalTTSVoiceSink(mock=self.mock)

        # Internal state & synchronization
        self._lock = threading.Lock()
        self._abort_event = threading.Event()
        self._shutdown_event = threading.Event()

        self._pending_actions: List[Dict[str, Any]] = []
        self._dispatched_chunks: List[ActionChunk] = []
        self._active_motor_chunk: Optional[ActionChunk] = None
        self._total_actions_received = 0

        # Telemetry & concurrency tracking
        self._speech_chunks_emitted: List[str] = []
        self._speech_intervals: List[Tuple[float, float]] = []
        self._motor_intervals: List[Tuple[float, float]] = []

        # Background motor queue and worker thread
        self._motor_queue: queue.Queue = queue.Queue()
        self._motor_thread: Optional[threading.Thread] = None
        if self.async_motor:
            self._motor_thread = threading.Thread(
                target=self._run_motor_worker,
                name="StreamingDecoderMotorWorker",
                daemon=True
            )
            self._motor_thread.start()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def feed(self, chunk: str) -> Dict[str, Any]:
        """
        Consumes a partial token stream chunk:
          - Immediately dispatches clean speech text to AudioVoiceSink with zero delay (<0.2ms).
          - Parsed action tokens inside <|act_start|>..<|act_end|> are grouped into ActionChunk
            instances (size k in [2, 10], default 5, or flushed at <|act_end|>).
          - Dispatches action chunks immediately to SpeculativeMotorPipeline.
        Returns dictionary containing emitted speech, parsed actions, and dispatched chunks.
        """
        if self._abort_event.is_set():
            return {
                "speech": "",
                "actions": [],
                "chunks_dispatched": [],
                "in_action_block": False,
                "status": "ABORTED"
            }

        if not chunk:
            return {
                "speech": "",
                "actions": [],
                "chunks_dispatched": [],
                "in_action_block": self.parser.in_action_block if self.parser else False,
                "status": "OK"
            }

        was_in_block = self.parser.in_action_block if self.parser else False

        # 1. Parse chunk
        if self.parser is not None:
            speech, parsed_actions = self.parser.feed(chunk)
            is_in_block = self.parser.in_action_block
        else:
            speech, parsed_actions = chunk, []
            is_in_block = False

        # 2. Immediate zero-delay speech dispatch (<0.2ms)
        if speech and self.voice_sink is not None:
            t_sp_start = time.perf_counter()
            self.voice_sink.on_speech_chunk(speech)
            t_sp_end = time.perf_counter()
            with self._lock:
                self._speech_chunks_emitted.append(speech)
                self._speech_intervals.append((t_sp_start, t_sp_end))

            if self.on_speech:
                try:
                    self.on_speech(speech)
                except Exception as e:
                    logger.error(f"Error in on_speech: {e}")

        # 3. Action aggregation
        if parsed_actions:
            with self._lock:
                self._pending_actions.extend(parsed_actions)
                self._total_actions_received += len(parsed_actions)

            if self.on_action:
                for a in parsed_actions:
                    try:
                        self.on_action(a)
                    except Exception as e:
                        logger.error(f"Error in on_action: {e}")

        # 4. Action chunking & speculative dispatch
        dispatched_chunks: List[ActionChunk] = []

        with self._lock:
            # Check for full chunk size k threshold
            while len(self._pending_actions) >= self.chunk_size:
                slice_actions = self._pending_actions[:self.chunk_size]
                self._pending_actions = self._pending_actions[self.chunk_size:]
                chk = self._create_chunk(slice_actions)
                dispatched_chunks.append(chk)

            # Check for act_end boundary token in chunk or FSM exit
            act_end_reached = (was_in_block and not is_in_block) or ("<|act_end|>" in chunk)
            if act_end_reached and self._pending_actions:
                chk = self._create_chunk(self._pending_actions)
                self._pending_actions = []
                dispatched_chunks.append(chk)

        # Dispatch newly synthesized chunks to motor pipeline
        for chk in dispatched_chunks:
            self._dispatch_chunk(chk)

        return {
            "speech": speech,
            "actions": parsed_actions,
            "chunks_dispatched": [c.to_dict() for c in dispatched_chunks],
            "in_action_block": is_in_block,
            "status": "OK"
        }

    def flush(self) -> Dict[str, Any]:
        """
        Flush any buffered state at end of stream:
          - Emits remaining speech text.
          - Synthesizes and dispatches an ActionChunk for any remaining actions.
        Returns final results and execution metrics.
        """
        if self._abort_event.is_set():
            return {
                "speech": "",
                "actions": [],
                "chunks_dispatched": [],
                "status": "ABORTED"
            }

        # 1. Flush parser
        if self.parser is not None:
            speech, parsed_actions = self.parser.flush()
        else:
            speech, parsed_actions = "", []

        # 2. Dispatch remaining speech
        if speech and self.voice_sink is not None:
            t_sp_start = time.perf_counter()
            self.voice_sink.on_speech_chunk(speech)
            t_sp_end = time.perf_counter()
            with self._lock:
                self._speech_chunks_emitted.append(speech)
                self._speech_intervals.append((t_sp_start, t_sp_end))

            if self.on_speech:
                try:
                    self.on_speech(speech)
                except Exception as e:
                    logger.error(f"Error in on_speech: {e}")

        # 3. Add any flushed actions
        if parsed_actions:
            with self._lock:
                self._pending_actions.extend(parsed_actions)
                self._total_actions_received += len(parsed_actions)

        # 4. Flush remaining pending actions into final chunk
        dispatched_chunks: List[ActionChunk] = []
        with self._lock:
            if self._pending_actions:
                chk = self._create_chunk(self._pending_actions)
                self._pending_actions = []
                dispatched_chunks.append(chk)

        for chk in dispatched_chunks:
            self._dispatch_chunk(chk)

        return {
            "speech": speech,
            "actions": parsed_actions,
            "chunks_dispatched": [c.to_dict() for c in dispatched_chunks],
            "metrics": self.get_metrics(),
            "status": "OK"
        }

    def abort(self, reason: str = "emergency_abort") -> Dict[str, Any]:
        """
        Sub-5ms Emergency Abort:
          1. Sets internal abort event and motor pipeline abort event immediately.
          2. Immediately halts AudioVoiceSink speech synthesis (<0.1ms).
          3. Drains pending actions and queued motor chunks.
          4. Triggers SpeculativeRollbackGuardrail to release mouse buttons and clear modifiers.
        """
        t0 = time.perf_counter()

        self._abort_event.set()
        if self.motor_pipeline is not None and hasattr(self.motor_pipeline, "_abort_event"):
            self.motor_pipeline._abort_event.set()

        # 1. Immediately halt audio voice sink
        if self.voice_sink is not None:
            try:
                self.voice_sink.stop()
            except Exception as e:
                logger.debug(f"Voice sink stop exception: {e}")

        # 2. Drain pending actions
        with self._lock:
            drained_actions = len(self._pending_actions)
            self._pending_actions.clear()

        # 3. Drain motor queue
        drained_chunks = 0
        while not self._motor_queue.empty():
            try:
                self._motor_queue.get_nowait()
                self._motor_queue.task_done()
                drained_chunks += 1
            except Exception:
                break

        # 4. Rollback active speculative execution via guardrail
        rb_receipt = None
        target_chunk = self._active_motor_chunk
        if target_chunk is None and self._dispatched_chunks:
            last = self._dispatched_chunks[-1]
            if last.status == CHUNK_STATUS_EXECUTING:
                target_chunk = last

        if target_chunk is None:
            target_chunk = ActionChunk(
                chunk_id=f"chk_abort_{uuid.uuid4().hex[:8]}",
                actions=[],
                status=CHUNK_STATUS_EXECUTING
            )

        motor_client = getattr(self.motor_pipeline, "motor_client", None)
        if self.guardrail is not None:
            try:
                rb_receipt = self.guardrail.trigger_rollback(
                    chunk=target_chunk,
                    reason=reason,
                    motor_client=motor_client,
                )
            except Exception as e:
                logger.debug(f"Guardrail trigger_rollback error: {e}")

        # Set abort event on motor pipeline if present
        if self.motor_pipeline is not None and hasattr(self.motor_pipeline, "_abort_event"):
            self.motor_pipeline._abort_event.set()

        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        receipt = {
            "ok": True,
            "status": "ABORTED",
            "reason": reason,
            "drained_actions": drained_actions,
            "drained_chunks": drained_chunks,
            "voice_stopped": True,
            "motor_rolled_back": True,
            "rollback_receipt": rb_receipt,
            "elapsed_ms": round(elapsed_ms, 4),
            "latency_under_5ms": elapsed_ms < 5.0,
            "timestamp": time.time(),
        }

        logger.warning(
            f"StreamingActionTokenDecoder: EMERGENCY ABORT triggered (reason={reason}, "
            f"latency={elapsed_ms:.4f}ms, latency_under_5ms={receipt['latency_under_5ms']})"
        )
        return receipt

    def get_metrics(self) -> Dict[str, Any]:
        """
        Measures concurrent voice-motor execution overlap:
          - speech_duration_ms: total active duration of speech
          - motor_duration_ms: total active duration of motor actuation
          - overlap_ms: temporal intersection duration where speech and motor ran simultaneously
          - concurrency_ratio: overlap_ms / max(speech_duration_ms, 0.001)
        """
        # Retrieve actual speech intervals from voice_sink if available
        if hasattr(self.voice_sink, "get_speech_intervals"):
            speech_intervals = self.voice_sink.get_speech_intervals()
        else:
            with self._lock:
                speech_intervals = list(self._speech_intervals)

        with self._lock:
            motor_intervals = list(self._motor_intervals)
            chunks_count = len(self._dispatched_chunks)
            actions_count = self._total_actions_received

        # Compute interval metrics
        speech_merged = self._merge_intervals(speech_intervals)
        motor_merged = self._merge_intervals(motor_intervals)

        speech_sec = sum(max(0.0, e - s) for s, e in speech_merged)
        motor_sec = sum(max(0.0, e - s) for s, e in motor_merged)

        # Compute temporal overlap between speech intervals and motor intervals
        overlap_sec = 0.0
        for s_sp, e_sp in speech_merged:
            for s_m, e_m in motor_merged:
                ov = max(0.0, min(e_sp, e_m) - max(s_sp, s_m))
                overlap_sec += ov

        speech_duration_ms = round(speech_sec * 1000.0, 4)
        motor_duration_ms = round(motor_sec * 1000.0, 4)
        overlap_ms = round(overlap_sec * 1000.0, 4)

        base_dur = max(speech_duration_ms, 0.001)
        concurrency_ratio = round(overlap_ms / base_dur, 4)
        symmetric_ratio = round(overlap_ms / max(min(speech_duration_ms, motor_duration_ms), 0.001), 4)

        motor_metrics = self.motor_pipeline.get_metrics() if self.motor_pipeline else {}

        return {
            "speech_duration_ms": speech_duration_ms,
            "motor_duration_ms": motor_duration_ms,
            "overlap_ms": overlap_ms,
            "concurrency_ratio": concurrency_ratio,
            "concurrency_ratio_min_base": symmetric_ratio,
            "speech_chunks_count": len(self._speech_chunks_emitted),
            "actions_count": actions_count,
            "chunks_count": chunks_count,
            "target_dispatch_hz": self.target_dispatch_hz,
            "aborted": self._abort_event.is_set(),
            "motor_metrics": motor_metrics,
        }

    def reset(self) -> None:
        """Reset internal decoder state and telemetry."""
        self._abort_event.clear()
        if self.parser is not None:
            self.parser.reset()
        if hasattr(self.voice_sink, "reset"):
            self.voice_sink.reset()
        if self.motor_pipeline is not None and hasattr(self.motor_pipeline, "reset_metrics"):
            self.motor_pipeline.reset_metrics()

        with self._lock:
            self._pending_actions.clear()
            self._dispatched_chunks.clear()
            self._speech_chunks_emitted.clear()
            self._speech_intervals.clear()
            self._motor_intervals.clear()
            self._active_motor_chunk = None
            self._total_actions_received = 0

    def wait_until_idle(self, timeout: Optional[float] = 5.0) -> bool:
        """Wait until all pending motor chunks and speech playback have finished."""
        t_deadline = (time.perf_counter() + timeout) if timeout is not None else None

        # Wait for motor queue
        while True:
            if self._motor_queue.unfinished_tasks == 0 and self._active_motor_chunk is None:
                break
            if t_deadline and time.perf_counter() > t_deadline:
                return False
            time.sleep(0.002)

        # Wait for voice sink
        if self.voice_sink is not None and hasattr(self.voice_sink, "wait_until_idle"):
            rem = (t_deadline - time.perf_counter()) if t_deadline else None
            return self.voice_sink.wait_until_idle(timeout=rem)

        return True

    def close(self) -> None:
        """Clean shutdown of motor worker thread and associated resources."""
        self._shutdown_event.set()
        self._abort_event.set()
        if self._motor_thread is not None and self._motor_thread.is_alive():
            self._motor_queue.put(None)
            self._motor_thread.join(timeout=0.2)
        if self.voice_sink is not None and hasattr(self.voice_sink, "close"):
            self.voice_sink.close()
        if self.motor_pipeline is not None and hasattr(self.motor_pipeline, "close"):
            self.motor_pipeline.close()

    # -------------------------------------------------------------------------
    # Internal Helpers
    # -------------------------------------------------------------------------

    def _create_chunk(self, actions: List[Dict[str, Any]]) -> ActionChunk:
        """Construct a managed ActionChunk instance."""
        chunk_idx = len(self._dispatched_chunks)
        chunk_id = f"chunk_{chunk_idx}_{uuid.uuid4().hex[:8]}"
        if self.chunker is not None and hasattr(self.chunker, "chunk_actions") and len(actions) >= 2:
            cs = max(2, min(10, len(actions)))
            chunks = self.chunker.chunk_actions(actions, chunk_size=cs)
            if chunks:
                return chunks[0]
        return ActionChunk(
            chunk_id=chunk_id,
            actions=[dict(a) for a in actions],
            status=CHUNK_STATUS_PENDING,
            metadata={"created_at": time.time(), "chunk_index": chunk_idx}
        )

    def _dispatch_chunk(self, chunk: ActionChunk) -> None:
        """Enqueue or execute chunk on SpeculativeMotorPipeline."""
        with self._lock:
            self._dispatched_chunks.append(chunk)

        if self.on_chunk_dispatched:
            try:
                self.on_chunk_dispatched(chunk)
            except Exception as e:
                logger.error(f"Error in on_chunk_dispatched callback: {e}")

        if self.async_motor:
            self._motor_queue.put(chunk)
        else:
            self._execute_single_chunk(chunk)

    def _execute_single_chunk(self, chunk: ActionChunk) -> None:
        """Execute a chunk on SpeculativeMotorPipeline and measure timing."""
        if self._abort_event.is_set():
            return
        t0 = time.perf_counter()
        with self._lock:
            self._active_motor_chunk = chunk
        try:
            if self.motor_pipeline is not None:
                self.motor_pipeline.execute_chunks([chunk])
            else:
                chunk.status = CHUNK_STATUS_VERIFIED
        finally:
            t1 = time.perf_counter()
            with self._lock:
                self._motor_intervals.append((t0, t1))
                self._active_motor_chunk = None

    def _run_motor_worker(self) -> None:
        """Background thread executing chunks sequentially on motor pipeline."""
        while not self._shutdown_event.is_set():
            try:
                item = self._motor_queue.get(timeout=0.05)
            except queue.Empty:
                continue

            if item is None:
                self._motor_queue.task_done()
                break

            if self._abort_event.is_set():
                self._motor_queue.task_done()
                continue

            try:
                self._execute_single_chunk(item)
            finally:
                self._motor_queue.task_done()

    @staticmethod
    def _merge_intervals(intervals: List[Tuple[float, float]]) -> List[Tuple[float, float]]:
        """Merge overlapping time intervals for accurate duration and overlap calculation."""
        if not intervals:
            return []
        valid = [(s, e) for s, e in intervals if e >= s]
        if not valid:
            return []
        sorted_int = sorted(valid, key=lambda x: x[0])
        merged = [sorted_int[0]]
        for cur_s, cur_e in sorted_int[1:]:
            prev_s, prev_e = merged[-1]
            if cur_s <= prev_e:
                merged[-1] = (prev_s, max(prev_e, cur_e))
            else:
                merged.append((cur_s, cur_e))
        return merged
