#!/usr/bin/env python3
"""
Resident macOS Accessibility Daemon and Set-of-Marks Indexer
Antigravity-OS Native IPC Subsystem
"""

from .client import AXDaemonClient, get_daemon_client
from .security import DaemonSecurity, DEFAULT_SOCKET_PATH, DEFAULT_TOKEN_PATH, DEFAULT_RUN_DIR
from .playbooks import PlaybookRegistry, get_registry, PhotoBoothPlaybook, AppPlaybook

__all__ = [
    "AXDaemonClient",
    "get_daemon_client",
    "DaemonSecurity",
    "PlaybookRegistry",
    "get_registry",
    "PhotoBoothPlaybook",
    "AppPlaybook",
    "DEFAULT_SOCKET_PATH",
    "DEFAULT_TOKEN_PATH",
    "DEFAULT_RUN_DIR",
]
