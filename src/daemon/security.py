#!/usr/bin/env python3
"""
🔒 Antigravity AX Daemon Security Subsystem
Antigravity-OS Native Core Subsystem

Key Invariants:
  1. Secure Runtime Directory: Enforces ~/.antigravity/run-v2/ with strict mode 0700 (user-only read/write/exec).
  2. Ephemeral Cryptographic Token: Generates 256-bit cryptographic auth token stored in
     ~/.antigravity/run-v2/daemon.token with strict mode 0600 (user-only read/write).
  3. Constant-Time Authentication: Validates client auth handshake tokens via hmac.compare_digest.
  4. Default Socket Path: ~/.antigravity/run-v2/ax_daemon.sock (mode 0700).
"""

import os
import stat
import hmac
import secrets
from typing import Optional, Dict, Any


# A folder of its own, so that an older copy of this project running on the same Mac never answers for this one.
DEFAULT_RUN_DIR = os.path.expanduser("~/.antigravity/run-v2")
DEFAULT_SOCKET_PATH = os.path.join(DEFAULT_RUN_DIR, "ax_daemon.sock")
DEFAULT_TOKEN_PATH = os.path.join(DEFAULT_RUN_DIR, "daemon.token")


class DaemonSecurity:
    """
    Manages security primitives, runtime directory permissions,
    and ephemeral cryptographic authentication tokens for the resident AX daemon.
    """

    def __init__(
        self,
        run_dir: Optional[str] = None,
        socket_path: Optional[str] = None,
        token_path: Optional[str] = None
    ):
        self.run_dir = os.path.abspath(os.path.expanduser(run_dir or DEFAULT_RUN_DIR))
        if socket_path:
            self.socket_path = os.path.abspath(os.path.expanduser(socket_path))
        else:
            self.socket_path = os.path.join(self.run_dir, "ax_daemon.sock")

        if token_path:
            self.token_path = os.path.abspath(os.path.expanduser(token_path))
        else:
            self.token_path = os.path.join(self.run_dir, "daemon.token")

        self._token: Optional[str] = None

    def ensure_run_dir(self) -> str:
        """
        Ensures the runtime directory exists with strict permissions (mode 0700).
        """
        if not os.path.exists(self.run_dir):
            os.makedirs(self.run_dir, mode=0o700, exist_ok=True)
        try:
            os.chmod(self.run_dir, 0o700)
        except OSError:
            pass
        return self.run_dir

    def generate_token(self) -> str:
        """
        Generates an ephemeral 256-bit cryptographic token, writes it to token_path
        with mode 0600 (user read/write only), and returns the hex string.
        """
        self.ensure_run_dir()
        # 32 bytes = 256 bits of cryptographic entropy -> 64 hex characters
        raw_token = secrets.token_hex(32)

        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
        fd = os.open(self.token_path, flags, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(raw_token)
        except Exception:
            try:
                os.close(fd)
            except OSError:
                pass
            raise

        try:
            os.chmod(self.token_path, 0o600)
        except OSError:
            pass

        self._token = raw_token
        return self._token

    def get_token(self) -> Optional[str]:
        """
        Retrieves the active authentication token.
        If cached in memory, returns cached token; otherwise reads from token_path.
        """
        if self._token:
            return self._token

        if os.path.exists(self.token_path):
            try:
                with open(self.token_path, "r", encoding="utf-8") as f:
                    self._token = f.read().strip()
                return self._token
            except OSError:
                return None
        return None

    def verify_token(self, provided_token: Optional[str]) -> bool:
        """
        Validates the provided token against the expected token using constant-time comparison.
        Returns False if provided_token is None, empty, or mismatched.
        """
        if not provided_token or not isinstance(provided_token, str):
            return False

        stored_token = self.get_token()
        if not stored_token:
            return False

        return hmac.compare_digest(stored_token.strip(), provided_token.strip())

    def verify_file_permissions(self) -> Dict[str, Any]:
        """
        Validates runtime directory and token file permissions against security invariants.
        Returns dict with compliance statuses.
        """
        report = {
            "run_dir_exists": os.path.exists(self.run_dir),
            "run_dir_mode": None,
            "run_dir_compliant": False,
            "token_exists": os.path.exists(self.token_path),
            "token_mode": None,
            "token_compliant": False
        }

        if report["run_dir_exists"]:
            mode = stat.S_IMODE(os.stat(self.run_dir).st_mode)
            report["run_dir_mode"] = oct(mode)
            report["run_dir_compliant"] = (mode == 0o700)

        if report["token_exists"]:
            mode = stat.S_IMODE(os.stat(self.token_path).st_mode)
            report["token_mode"] = oct(mode)
            report["token_compliant"] = (mode == 0o600)

        return report

    def cleanup(self):
        """
        Removes token file and unlinks socket file on daemon shutdown.
        """
        if os.path.exists(self.token_path):
            try:
                os.unlink(self.token_path)
            except OSError:
                pass
        self._token = None

        if os.path.exists(self.socket_path) or os.path.lexists(self.socket_path):
            try:
                os.unlink(self.socket_path)
            except OSError:
                pass
