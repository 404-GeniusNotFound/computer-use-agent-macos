#!/usr/bin/env python3
"""
📚 Resident Application Playbook Registry
Antigravity-OS Native Core Subsystem

Key Invariants:
  1. In-Memory Pre-warming: Compiles and pre-warms application playbooks at daemon boot.
  2. Zero Disk Reads at Task Time: Playbooks are resident in RAM; zero subprocess/script loading during actuation.
  3. Deterministic Fast-Path Dispatch: O(1) in-memory lookup by application name or alias (<1ms).
  4. Structured Contract: AppPlaybook interface enforcing prepare() and execute() lifecycle.
"""

import time
from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional


class AppPlaybook(ABC):
    """
    Abstract base interface for resident application playbooks.
    Executes entirely in memory with zero disk reads or dynamic script loading.
    """

    @property
    @abstractmethod
    def app_name(self) -> str:
        """Canonical application name (e.g. 'Photo Booth')."""
        pass

    @property
    def aliases(self) -> List[str]:
        """Alternative names or bundle identifiers for matching."""
        return []

    @property
    @abstractmethod
    def supported_actions(self) -> List[str]:
        """List of actions supported by this playbook."""
        pass

    @abstractmethod
    def prepare(self, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Ensure application state (e.g. window focus/AXRaise) before actuation.
        """
        pass

    @abstractmethod
    def execute(self, action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Execute the requested action in memory.
        """
        pass


class PlaybookRegistry:
    """
    Resident in-memory registry of pre-warmed application playbooks.
    Guarantees sub-millisecond lookup and zero disk reads or script execution at task time.
    """

    def __init__(self, prewarm_defaults: bool = True, mock: bool = False):
        self.mock = mock
        self._playbooks: Dict[str, AppPlaybook] = {}
        self._alias_map: Dict[str, str] = {}
        if prewarm_defaults:
            self.prewarm()

    def _normalize(self, name: str) -> str:
        return name.lower().strip().replace("-", "").replace("_", "").replace(" ", "").replace(".", "")

    def register(self, playbook: AppPlaybook) -> None:
        """Register and pre-warm a playbook instance in memory."""
        norm_canonical = self._normalize(playbook.app_name)
        self._playbooks[norm_canonical] = playbook
        self._alias_map[norm_canonical] = norm_canonical

        for alias in playbook.aliases:
            norm_alias = self._normalize(alias)
            self._alias_map[norm_alias] = norm_canonical

    def get_playbook(self, app_name: str) -> Optional[AppPlaybook]:
        """Retrieve pre-warmed playbook by app name or alias in O(1) time."""
        if not app_name:
            return None
        norm_name = self._normalize(app_name)
        canonical_key = self._alias_map.get(norm_name)
        if canonical_key:
            return self._playbooks.get(canonical_key)
        return self._playbooks.get(norm_name)

    def list_playbooks(self) -> List[Dict[str, Any]]:
        """List all registered playbooks and their supported actions."""
        unique_pbs = set(self._playbooks.values())
        return [
            {
                "app_name": pb.app_name,
                "aliases": pb.aliases,
                "supported_actions": pb.supported_actions
            }
            for pb in unique_pbs
        ]

    def run_playbook(
        self,
        app_name: str,
        action: str,
        params: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Execute requested playbook action in-memory with sub-millisecond dispatch.
        Falls back gracefully with 404 code if application is unknown.
        """
        t0 = time.perf_counter()
        pb = self.get_playbook(app_name)
        if not pb:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return {
                "ok": False,
                "code": 404,
                "error": f"Unknown application playbook: '{app_name}'",
                "app_name": app_name,
                "available_playbooks": [p.app_name for p in set(self._playbooks.values())],
                "elapsed_ms": round(elapsed_ms, 3)
            }

        norm_action = (action or "").strip().lower()
        valid_actions = {a.lower(): a for a in pb.supported_actions}
        if "prepare" not in valid_actions:
            valid_actions["prepare"] = "prepare"

        if norm_action not in valid_actions:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return {
                "ok": False,
                "code": 400,
                "error": f"Unsupported action '{action}' for playbook '{pb.app_name}'. Supported: {pb.supported_actions}",
                "app_name": pb.app_name,
                "supported_actions": pb.supported_actions,
                "elapsed_ms": round(elapsed_ms, 3)
            }

        canonical_action = valid_actions[norm_action]
        try:
            res = pb.execute(canonical_action, params=params or {})
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            if "elapsed_ms" not in res:
                res["elapsed_ms"] = round(elapsed_ms, 3)
            return res
        except Exception as exc:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return {
                "ok": False,
                "code": 500,
                "error": f"Playbook execution failed: {exc}",
                "app_name": pb.app_name,
                "action": action,
                "elapsed_ms": round(elapsed_ms, 3)
            }

    def prewarm(self) -> None:
        """Pre-warm all default playbooks into memory at boot."""
        from .photo_booth import PhotoBoothPlaybook
        self.register(PhotoBoothPlaybook(mock=self.mock))


_registry_instance: Optional[PlaybookRegistry] = None

def get_registry(mock: bool = False, force_refresh: bool = False) -> PlaybookRegistry:
    """Get or create singleton PlaybookRegistry instance."""
    global _registry_instance
    if _registry_instance is None or force_refresh:
        _registry_instance = PlaybookRegistry(prewarm_defaults=True, mock=mock)
    return _registry_instance
