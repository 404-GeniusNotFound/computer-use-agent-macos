#!/usr/bin/env python3
"""
🧪 Automated Test Suite for Antigravity-OS Zero-Copy POSIX Shared Memory Screencap Engine
Architectural Tier: Perception Layer (AGY-ASTRA-PHASE-2)
Validates AntigravityFrameHeader format, zero-copy mmap reader, latency < 2.0ms, and graceful fallback.
"""

import os
import sys
import time
import mmap
import struct
import unittest
import tempfile
from typing import Optional

try:
    import _posixshmem
except ImportError:
    _posixshmem = None

# Ensure plugin/server and workspace root are in import path
WORKSPACE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN_SERVER_DIR = os.path.join(WORKSPACE_ROOT, "plugin", "server")
if PLUGIN_SERVER_DIR not in sys.path:
    sys.path.insert(0, PLUGIN_SERVER_DIR)
if WORKSPACE_ROOT not in sys.path:
    sys.path.insert(0, WORKSPACE_ROOT)

from screencap import (
    SharedMemoryFrameReader,
    capture_screen,
    ANTIGRAVITY_MAGIC,
    HEADER_FORMAT,
    HEADER_SIZE,
    SHM_DEFAULT_NAME
)


class TestSharedMemoryFrameReader(unittest.TestCase):
    """Unit and integration tests for SharedMemoryFrameReader and zero-copy streaming."""

    def setUp(self):
        self.shm_name = f"/test_shm_{os.getpid()}_{int(time.time() * 1000) % 100000}"
        self.width = 1280
        self.height = 800
        self.bytes_per_row = 1280 * 4
        self.pixel_size = self.bytes_per_row * self.height
        self.total_size = HEADER_SIZE + self.pixel_size
        self.created_shm = False
        self.fd = None
        self.mmap_buf = None

    def tearDown(self):
        if self.mmap_buf is not None:
            try:
                self.mmap_buf.close()
            except Exception:
                pass
            self.mmap_buf = None
        if self.fd is not None:
            try:
                os.close(self.fd)
            except Exception:
                pass
            self.fd = None
        if self.created_shm and _posixshmem is not None:
            try:
                _posixshmem.shm_unlink(self.shm_name)
            except Exception:
                pass

    def _create_mock_shm(
        self,
        shm_name=None,
        magic=ANTIGRAVITY_MAGIC,
        version=2,
        width=1280,
        height=800,
        bytes_per_row=5120,
        frame_index=1,
        timestamp_ns=1000000,
        is_dirty=1,
        min_x=0,
        min_y=0,
        max_x=1280,
        max_y=800,
        fill_byte=0x7F
    ):
        if _posixshmem is None:
            self.skipTest("_posixshmem is not supported on this platform")

        target_name = shm_name or self.shm_name
        self.fd = _posixshmem.shm_open(target_name, os.O_CREAT | os.O_RDWR, 0o666)
        if shm_name is None:
            self.created_shm = True
        os.ftruncate(self.fd, self.total_size)
        self.mmap_buf = mmap.mmap(self.fd, self.total_size, prot=mmap.PROT_READ | mmap.PROT_WRITE)

        header_bytes = struct.pack(
            HEADER_FORMAT,
            magic,
            version,
            width,
            height,
            bytes_per_row,
            frame_index,
            timestamp_ns,
            is_dirty,
            min_x,
            min_y,
            max_x,
            max_y
        )
        self.mmap_buf[:HEADER_SIZE] = header_bytes
        chunk = bytes([fill_byte]) * min(4096, self.pixel_size)
        self.mmap_buf[HEADER_SIZE:HEADER_SIZE + len(chunk)] = chunk

    def test_01_missing_shm_graceful_fallback(self):
        """Assert that non-existent SHM buffer returns is_available=False and falls back gracefully."""
        reader = SharedMemoryFrameReader("/nonexistent_antigravity_shm_xyz_9999")
        self.assertFalse(reader.is_available())
        self.assertIsNone(reader.get_latest_frame())
        reader.close()

        # Test capture_screen fallback to screencapture
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=True) as tmp:
            tmp_path = tmp.name
            res = capture_screen(output_path=tmp_path, engine="shm")
            self.assertTrue(res.get("ok"))
            self.assertEqual(res.get("engine"), "screencapture")
            self.assertTrue(os.path.exists(tmp_path))
            self.assertGreater(os.path.getsize(tmp_path), 0)

    def test_02_header_magic_and_geometry(self):
        """Assert AntigravityFrameHeader parses magic 0x41475953, dimensions, and stride accurately."""
        self._create_mock_shm(
            magic=ANTIGRAVITY_MAGIC,
            version=2,
            width=1280,
            height=800,
            bytes_per_row=5120,
            frame_index=12345,
            timestamp_ns=9876543210,
            is_dirty=1,
            min_x=10,
            min_y=20,
            max_x=300,
            max_y=400
        )

        with SharedMemoryFrameReader(self.shm_name) as reader:
            self.assertTrue(reader.is_available())
            hdr = reader.get_header()
            self.assertEqual(hdr["magic"], 0x41475953)
            self.assertEqual(hdr["version"], 2)
            self.assertEqual(hdr["width"], 1280)
            self.assertEqual(hdr["height"], 800)
            self.assertEqual(hdr["bytes_per_row"], 5120)
            self.assertEqual(hdr["stride"], 5120)
            self.assertEqual(hdr["frame_index"], 12345)
            self.assertEqual(hdr["timestamp_ns"], 9876543210)
            self.assertTrue(hdr["is_dirty"])
            self.assertEqual(hdr["dirty_rect"], (10, 20, 300, 400))
            self.assertEqual(hdr["min_x"], 10)
            self.assertEqual(hdr["min_y"], 20)
            self.assertEqual(hdr["max_x"], 300)
            self.assertEqual(hdr["max_y"], 400)

    def test_03_corrupt_magic_rejection(self):
        """Assert that SHM with invalid magic is rejected by is_available()."""
        self._create_mock_shm(magic=0xDEADBEEF)
        with SharedMemoryFrameReader(self.shm_name) as reader:
            self.assertFalse(reader.is_available())
            self.assertIsNone(reader.get_latest_frame())

    def test_04_dirty_rect_variations(self):
        """Assert dirty rect parsing for fullscreen dirty and non-dirty states."""
        self._create_mock_shm(is_dirty=0, min_x=0, min_y=0, max_x=0, max_y=0)
        with SharedMemoryFrameReader(self.shm_name) as reader:
            hdr = reader.get_header()
            self.assertFalse(hdr["is_dirty"])
            self.assertEqual(hdr["dirty_rect"], (0, 0, 0, 0))

        # Full-screen dirty state
        header_bytes = struct.pack(
            HEADER_FORMAT,
            ANTIGRAVITY_MAGIC,
            2,
            1280,
            800,
            5120,
            2,
            2000000,
            1,
            0,
            0,
            1280,
            800
        )
        self.mmap_buf[:HEADER_SIZE] = header_bytes
        with SharedMemoryFrameReader(self.shm_name) as reader:
            hdr = reader.get_header()
            self.assertTrue(hdr["is_dirty"])
            self.assertEqual(hdr["dirty_rect"], (0, 0, 1280, 800))

    def test_05_read_latency_sub_2ms_invariant(self):
        """Assert read latency < 2.0ms invariant across 100 consecutive frames."""
        self._create_mock_shm(frame_index=1, fill_byte=0x42)
        reader = SharedMemoryFrameReader(self.shm_name)
        self.assertTrue(reader.is_available())

        latencies = []
        for i in range(100):
            frame = reader.get_latest_frame(wait_for_dirty=False)
            self.assertIsNotNone(frame)
            latencies.append(frame["elapsed_ms"])

        avg_latency = sum(latencies) / len(latencies)
        max_latency = max(latencies)
        print(f"\n  [SharedMemoryFrameReader] Latency benchmark: avg={avg_latency:.4f}ms, max={max_latency:.4f}ms")

        self.assertLess(avg_latency, 2.0, f"Average latency {avg_latency}ms exceeds 2.0ms limit")
        self.assertLess(max_latency, 2.0, f"Max latency {max_latency}ms exceeds 2.0ms limit")
        reader.close()

    def test_06_zero_copy_memoryview_integrity(self):
        """Assert get_raw_frame returns a zero-copy memoryview that reflects direct memory mutations."""
        self._create_mock_shm(frame_index=1, fill_byte=0x11)
        with SharedMemoryFrameReader(self.shm_name) as reader:
            raw = reader.get_raw_frame()
            self.assertIsInstance(raw, memoryview)
            self.assertEqual(len(raw), self.pixel_size)
            self.assertEqual(raw[0], 0x11)

            # Direct memory mutation in writer buffer
            self.mmap_buf[HEADER_SIZE] = 0x99
            self.assertEqual(raw[0], 0x99)

    def test_07_capture_screen_engine_shm_with_live_shm(self):
        """Assert capture_screen(engine='shm') captures from default /antigravity_frame_shm when active."""
        shm_name = SHM_DEFAULT_NAME
        fd = _posixshmem.shm_open(shm_name, os.O_CREAT | os.O_RDWR, 0o666)
        total_size = HEADER_SIZE + (1280 * 800 * 4)
        os.ftruncate(fd, total_size)
        mm = mmap.mmap(fd, total_size, prot=mmap.PROT_READ | mmap.PROT_WRITE)

        try:
            hdr_bytes = struct.pack(HEADER_FORMAT, ANTIGRAVITY_MAGIC, 2, 1280, 800, 5120, 77, 12345, 1, 0, 0, 1280, 800)
            mm[:HEADER_SIZE] = hdr_bytes
            mm[HEADER_SIZE:] = b"\x00\x7f\xff\xff" * (1280 * 800)

            with tempfile.NamedTemporaryFile(suffix=".jpg", delete=True) as tmp:
                tmp_path = tmp.name
                res = capture_screen(output_path=tmp_path, engine="shm")
                self.assertTrue(res.get("ok"))
                self.assertEqual(res.get("engine"), "shm")
                self.assertEqual(res.get("frame_index"), 77)
                self.assertTrue(os.path.exists(tmp_path))
                self.assertGreater(os.path.getsize(tmp_path), 0)

            with tempfile.NamedTemporaryFile(suffix=".png", delete=True) as tmp:
                tmp_path = tmp.name
                res = capture_screen(output_path=tmp_path, rect=(50, 50, 200, 150), engine="shm")
                self.assertTrue(res.get("ok"))
                self.assertEqual(res.get("engine"), "shm")
                self.assertTrue(os.path.exists(tmp_path))
                self.assertGreater(os.path.getsize(tmp_path), 0)
        finally:
            mm.close()
            os.close(fd)
            try:
                _posixshmem.shm_unlink(shm_name)
            except Exception:
                pass

    def test_08_streamer_binary_exists_and_executable(self):
        """Assert bin/screencap_stream exists and has executable permissions."""
        streamer_bin = os.path.join(WORKSPACE_ROOT, "bin", "screencap_stream")
        self.assertTrue(os.path.exists(streamer_bin), f"Binary not found at {streamer_bin}")
        self.assertTrue(os.access(streamer_bin, os.X_OK), f"Binary {streamer_bin} is not executable")

    def test_09_build_streamer_script_executable(self):
        """Assert bin/build_streamer.sh exists and is executable."""
        script_path = os.path.join(WORKSPACE_ROOT, "bin", "build_streamer.sh")
        self.assertTrue(os.path.exists(script_path), f"Build script not found at {script_path}")
        self.assertTrue(os.access(script_path, os.X_OK), f"Build script {script_path} is not executable")


if __name__ == "__main__":
    unittest.main()
