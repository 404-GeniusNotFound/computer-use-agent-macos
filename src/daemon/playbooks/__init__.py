#!/usr/bin/env python3
"""
Resident Application Playbooks Subsystem
Antigravity-OS Native Core Subsystem
"""

from .registry import AppPlaybook, PlaybookRegistry, get_registry
from .photo_booth import PhotoBoothPlaybook

__all__ = [
    "AppPlaybook",
    "PlaybookRegistry",
    "get_registry",
    "PhotoBoothPlaybook",
]
