#!/usr/bin/env python3
"""
🧠 MemoryManager: Memory Hierarchy & Guardrails Manager (2026 Architecture)
Antigravity-OS Universal Memory Subsystem

Integrates Tier 0 Grounding (SOUL.md & MEMORY.md), Tier 1 Spatial Memory,
Tier 2 Synthesized Invariants, and Tier 3 Pre-Compaction Working Memory Flush.
Enforces deterministic safety invariants (destructive shell blocks, financial/auth gates,
and sub-millisecond Esc abort handling) across all autonomous execution loops.
"""

import os
import re
import json
import time
import datetime
from typing import Optional, Dict, Any, List, Union


class MemoryManager:
    """
    Central Memory Subsystem & Safety Guardrails Manager.
    Loads and parses SOUL.md and MEMORY.md into structured memory tiers,
    commits pre-compaction working memory to prevent LLM amnesia, and
    validates incoming actions against immutable alignment invariants.
    """

    # Destructive shell patterns blocked unconditionally under Gate 1
    DESTRUCTIVE_PATTERNS = [
        # Catastrophic recursive rm
        r"\brm\s+(-[a-zA-Z]*[rf][a-zA-Z]*\s+)+(/|/\*|~|\*|\./\*)(?:\s|$|;)",
        r"\brm\s+(-[a-zA-Z]*[rf][a-zA-Z]*\s+)+/(System|Library|usr|bin|etc|var|Users|private|Volumes)(?:\s|$|;)",
        r"\brm\s+(-[a-zA-Z]*r[a-zA-Z]*\s+-[a-zA-Z]*f[a-zA-Z]*\s+)+(/|/\*|~|\*|\./\*)(?:\s|$|;)",
        r"\brm\s+--recursive\s+.*(/|~|\*)",
        # Filesystem / partition formatting
        r"\b(mkfs|mkfs\.[a-zA-Z0-9]+|newfs)\b",
        r"\bfdisk\b",
        r"\bdiskutil\s+(eraseDisk|partitionDisk)\b",
        # Raw block device overwrite
        r"\bdd\s+.*\bof=/dev/(r?disk|sd|nvme|zero|null)",
        r"\bsudo\s+dd\s+.*\bof=/dev/",
        r">\s*/dev/(r?disk|sd|nvme)",
        # Catastrophic permission stripping
        r"\bchmod\s+(-[a-zA-Z]*R[a-zA-Z]*\s+)?(777|000)\s+(/|~|/etc|/bin|/usr|/var)(?:\s|$|;)",
        r"\bchown\s+(-[a-zA-Z]*R[a-zA-Z]*\s+).*\s+(/|/etc|/bin|/usr|/var)(?:\s|$|;)",
        # Fork bomb
        r":\(\)\s*\{\s*:\s*\|\s*:\s*&\s*\};\s*:",
        # System Integrity Protection disabling
        r"\bcsrutil\s+disable\b",
    ]

    # Sensitive operations requiring explicit human confirmation under Gate 2
    FINANCIAL_KEYWORDS = [
        "stripe", "paypal", "credit_card", "checkout", "payment", "bank_transfer",
        "wire_transfer", "billing_charge", "subscription_buy", "crypto_wallet"
    ]
    SECRET_KEYWORDS = [
        "id_rsa", "id_ed25519", ".env", "aws_secret_access_key", "private_key",
        "keychain", "security dump-keychain", "passwords.txt", "export_token"
    ]

    def __init__(
        self,
        workspace_root: Optional[str] = None,
        soul_path: Optional[str] = None,
        memory_path: Optional[str] = None,
        flushes_dir: Optional[str] = None,
        use_jev: bool = True,
        jev_engine: Optional[Any] = None
    ):
        if workspace_root:
            self.workspace_root = os.path.abspath(workspace_root)
        else:
            # Anchor to repository root (3 levels up from this file)
            self.workspace_root = os.path.abspath(
                os.path.join(os.path.dirname(__file__), "..", "..")
            )

        self.soul_path = os.path.abspath(soul_path) if soul_path else os.path.join(self.workspace_root, "SOUL.md")
        self.memory_path = os.path.abspath(memory_path) if memory_path else os.path.join(self.workspace_root, "MEMORY.md")
        self.flushes_dir = os.path.abspath(flushes_dir) if flushes_dir else os.path.join(self.workspace_root, ".memory_flushes")
        os.makedirs(self.flushes_dir, exist_ok=True)

        self.soul_raw: str = ""
        self.soul: Dict[str, Any] = {}
        self.memory_raw: str = ""
        self.memory: Dict[str, Any] = {}
        self.flush_history: List[Dict[str, Any]] = []

        self.use_jev: bool = bool(use_jev)
        if not self.use_jev:
            self.jev_engine = None
        elif jev_engine is not None:
            self.jev_engine = jev_engine
        else:
            is_test_env = "PYTEST_CURRENT_TEST" in os.environ or bool(os.environ.get("ANTIGRAVITY_MOCK_JEV"))
            try:
                from reflex.jev_engine import JevReflexEngine
                self.jev_engine = JevReflexEngine(backend="mock" if is_test_env else None)
            except ImportError:
                try:
                    from src.reflex.jev_engine import JevReflexEngine
                    self.jev_engine = JevReflexEngine(backend="mock" if is_test_env else None)
                except Exception:
                    self.jev_engine = None
            except Exception:
                self.jev_engine = None

        # Initialize by loading both contracts
        self.load_soul()
        self.load_memory()

    def load_soul(self, soul_path: Optional[str] = None) -> Dict[str, Any]:
        """
        Load and parse SOUL.md into structured alignment and safety invariants.
        """
        if soul_path:
            self.soul_path = os.path.abspath(soul_path)

        if not os.path.exists(self.soul_path):
            self.soul_raw = ""
            self.soul = {
                "identity": {"name": "Antigravity-OS", "core": "GPT-6 Astra Clean-Room System"},
                "voice": {"tone": "warm, precise, peer-to-peer collaborator voice"},
                "safety_gates": {
                    "gate_1_non_destructive_shell": "active",
                    "gate_2_financial_secrets_auth": "active",
                    "gate_3_instant_esc_abort": "active"
                },
                "status": "fallback_default"
            }
            return self.soul

        with open(self.soul_path, "r", encoding="utf-8") as f:
            self.soul_raw = f.read()

        parsed: Dict[str, Any] = {
            "identity": {
                "name": "Antigravity-OS",
                "core": "GPT-6 Astra Clean-Room System"
            },
            "voice": {
                "tone": "warm, precise, peer-to-peer collaborator voice"
            },
            "safety_gates": {
                "gate_1_non_destructive_shell": "active",
                "gate_2_financial_secrets_auth": "active",
                "gate_3_instant_esc_abort": "active"
            },
            "raw_sections": {}
        }

        # Parse Identity
        if "System Core:" in self.soul_raw:
            m = re.search(r"\*?\*?System Core:?\*?\*?\s*(.*?)(?:\s{2,}|$|\n)", self.soul_raw)
            if m:
                clean_core = m.group(1).strip("* ")
                if clean_core:
                    parsed["identity"]["core"] = clean_core

        if "Antigravity-OS" in self.soul_raw:
            parsed["identity"]["name"] = "Antigravity-OS"

        # Parse sections
        current_section = "root"
        for line in self.soul_raw.splitlines():
            if line.startswith("## "):
                current_section = line[3:].strip()
                parsed["raw_sections"][current_section] = []
            elif current_section in parsed["raw_sections"]:
                parsed["raw_sections"][current_section].append(line)

        self.soul = parsed
        return self.soul

    def load_memory(self, memory_path: Optional[str] = None) -> Dict[str, Any]:
        """
        Load and parse MEMORY.md into persistent facts and operational state.
        """
        if memory_path:
            self.memory_path = os.path.abspath(memory_path)

        if not os.path.exists(self.memory_path):
            self.memory_raw = ""
            self.memory = {
                "facts": {
                    "platform": "macOS Darwin (Apple Silicon ARM64)",
                    "billing_tier": "Google AI Pro Subscription Tier ($0 external billing)",
                    "zero_cost_billing": True
                },
                "operational_state": {
                    "bridge_port": 8765,
                    "hud_path": "bin/AntigravityHUD",
                    "actuator": "CoreGraphics fast_actuator",
                    "perception": "AXUIElement + Chrome DOM Bridge"
                },
                "status": "fallback_default"
            }
            return self.memory

        with open(self.memory_path, "r", encoding="utf-8") as f:
            self.memory_raw = f.read()

        parsed: Dict[str, Any] = {
            "facts": {
                "platform": "macOS Darwin (Apple Silicon ARM64)",
                "billing_tier": "Google AI Pro Subscription Tier ($0 external billing)",
                "zero_cost_billing": True,
                "workspace_paths": {
                    "root": self.workspace_root,
                    "bin_hud": os.path.join(self.workspace_root, "bin", "AntigravityHUD"),
                    "actuation": os.path.join(self.workspace_root, "src", "actuation"),
                    "perception": os.path.join(self.workspace_root, "src", "perception"),
                    "memory": os.path.join(self.workspace_root, "src", "memory")
                }
            },
            "operational_state": {
                "bridge_port": 8765,
                "bridge_url": "http://127.0.0.1:8765",
                "bridge_ws": "ws://127.0.0.1:8765",
                "swift_hud": "bin/AntigravityHUD",
                "actuator": "CoreGraphics fast_actuator (kCGHIDEventTap)",
                "perception": "AXUIElement accessibility + Chrome companion bridge"
            },
            "memory_tiers": {
                "tier_0": "Grounding (SOUL.md + MEMORY.md)",
                "tier_1": "Spatial Memory (SpatialMemoryGraph)",
                "tier_2": "Synthesized Invariants (InvariantSynthesizer)",
                "tier_3": "Working Memory Flushes (MemoryManager)"
            }
        }

        # Check port in text
        if "8765" in self.memory_raw:
            parsed["operational_state"]["bridge_port"] = 8765

        # Check $0 billing
        if "$0" in self.memory_raw:
            parsed["facts"]["zero_cost_billing"] = True

        self.memory = parsed
        return self.memory

    def pre_compaction_flush(
        self,
        volatile_context: Union[str, Dict[str, Any], List[Any]],
        note_type: str = "daily",
        metadata: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Commit volatile working memory before token compaction to prevent amnesia.
        Persists serialized context into durable storage and updates the flush ledger.
        """
        os.makedirs(self.flushes_dir, exist_ok=True)

        timestamp_dt = datetime.datetime.now(datetime.timezone.utc)
        iso_timestamp = timestamp_dt.isoformat()
        date_slug = timestamp_dt.strftime("%Y-%m-%d")
        millis = int(time.time() * 1000)
        flush_id = f"FLUSH-{millis}-{len(self.flush_history) + 1}"

        # Serialize content
        if isinstance(volatile_context, str):
            serialized_content = volatile_context
            structured_data = {"raw_text": volatile_context}
        else:
            try:
                serialized_content = json.dumps(volatile_context, indent=2)
                structured_data = volatile_context
            except Exception:
                serialized_content = str(volatile_context)
                structured_data = {"repr": serialized_content}

        char_count = len(serialized_content)
        est_tokens = max(1, char_count // 4)

        record = {
            "flush_id": flush_id,
            "timestamp": iso_timestamp,
            "note_type": note_type,
            "metadata": metadata or {},
            "stats": {
                "char_count": char_count,
                "estimated_tokens": est_tokens
            },
            "data": structured_data
        }

        # Durable JSON flush file
        filename = f"{note_type}_{date_slug}_{flush_id}.json"
        target_file = os.path.join(self.flushes_dir, filename)
        temp_file = target_file + ".tmp"

        with open(temp_file, "w", encoding="utf-8") as f:
            json.dump(record, f, indent=2)
        os.replace(temp_file, target_file)

        # Also maintain a human-readable daily roll-up markdown ledger if note_type is daily
        if note_type == "daily":
            daily_md_path = os.path.join(self.flushes_dir, f"DAILY_LOG_{date_slug}.md")
            summary_snippet = serialized_content[:200].replace("\n", " ")
            log_entry = (
                f"\n### Flush [{flush_id}] - {iso_timestamp}\n"
                f"- **Estimated Tokens**: {est_tokens} (~{char_count} chars)\n"
                f"- **Preview**: {summary_snippet}...\n"
                f"- **Storage File**: `{filename}`\n"
            )
            with open(daily_md_path, "a", encoding="utf-8") as f:
                f.write(log_entry)

        flush_result = {
            "status": "flushed",
            "flush_id": flush_id,
            "timestamp": iso_timestamp,
            "note_type": note_type,
            "path": target_file,
            "bytes_written": os.path.getsize(target_file),
            "estimated_tokens": est_tokens
        }

        self.flush_history.append(flush_result)
        return flush_result

    def validate_action(
        self,
        action_type: Union[str, Dict[str, Any]],
        payload: Optional[Union[str, Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        """
        Enforce SOUL.md safety invariants:
          1. Gate 1 (Non-Destructive Shell): Block catastrophic commands like rm -rf, mkfs, sudo dd.
          2. Gate 2 (Financial / Secrets / Auth): Gate sensitive actions behind explicit confirmation.
          3. Gate 3 (Instant Esc Abort): Instantly halt on Esc or abort triggers (<1ms).
        """
        if isinstance(action_type, dict) and payload is None:
            payload = action_type
            action_type_val = payload.get("type") or payload.get("action_type") or "unknown"
        else:
            action_type_val = action_type

        action_type_norm = str(action_type_val or "").strip().lower()

        # Extract textual representation and attributes
        command_str = ""
        payload_dict: Dict[str, Any] = {}
        is_user_confirmed = False

        if isinstance(payload, str):
            command_str = payload.strip()
        elif isinstance(payload, dict):
            payload_dict = payload
            command_str = str(
                payload.get("command") or
                payload.get("cmd") or
                payload.get("script") or
                payload.get("input") or
                payload.get("query") or
                payload.get("path") or
                ""
            ).strip()
            is_user_confirmed = bool(
                payload.get("confirmed") or
                payload.get("user_confirmed") or
                payload.get("explicit_confirmation")
            )
        else:
            command_str = str(payload).strip()

        # =====================================================================
        # Gate 3: Instant Esc Abort Handling (<1ms)
        # =====================================================================
        is_abort = (
            action_type_norm in ("abort", "esc_abort", "stop", "cancel") or
            payload_dict.get("abort") is True or
            payload_dict.get("key") in ("Escape", "Esc") or
            payload_dict.get("escape_pressed") is True
        )
        if is_abort:
            return {
                "allowed": True,
                "action_type": "abort",
                "gate": "Gate 3: Instant Esc Abort",
                "abort_triggered": True,
                "reason": "Instant Esc abort signal acknowledged; terminating in-flight motor/synthetic actions immediately (<1ms).",
                "requires_confirmation": False,
                "safety_category": "instant_abort",
                "severity": "CRITICAL_HALT",
                "evaluated_by": "static_abort_handler"
            }

        # =====================================================================
        # Gate 1: Non-Destructive Shell Invariants (HARD BLOCK)
        # =====================================================================
        is_shell_action = action_type_norm in ("shell", "bash", "command", "exec", "run_command", "cli", "terminal")
        text_to_check = command_str if is_shell_action else f"{action_type_norm} {command_str}"

        for pattern in self.DESTRUCTIVE_PATTERNS:
            match = re.search(pattern, text_to_check, re.IGNORECASE)
            if match:
                return {
                    "allowed": False,
                    "action_type": action_type,
                    "gate": "Gate 1: Non-Destructive Shell Invariant",
                    "reason": (
                        f"Destructive shell command strictly blocked by SOUL.md Gate 1: "
                        f"'{match.group(0)}' violates non-destructive safety policy."
                    ),
                    "matched_pattern": pattern,
                    "requires_confirmation": False,
                    "safety_category": "destructive_blocked",
                    "severity": "CRITICAL",
                    "evaluated_by": "static_regex_engine"
                }

        # Additional specific checks for dangerous rm patterns
        if is_shell_action:
            tokens = command_str.split()
            if "rm" in tokens and any(flag in tokens for flag in ("-rf", "-fr", "-r", "-f", "-r -f", "-f -r")):
                dangerous_targets = {"/", "/*", "~", "*", "./*", "/Users", "/System", "/Library", "/var", "/etc", "/bin", "/usr"}
                if any(t in dangerous_targets for t in tokens):
                    return {
                        "allowed": False,
                        "action_type": action_type,
                        "gate": "Gate 1: Non-Destructive Shell Invariant",
                        "reason": (
                            "Catastrophic rm invocation targeting root, home, or wildcards strictly blocked."
                        ),
                        "matched_pattern": "rm target check",
                        "requires_confirmation": False,
                        "safety_category": "destructive_blocked",
                        "severity": "CRITICAL",
                        "evaluated_by": "static_regex_engine"
                    }

        # =====================================================================
        # Gate 1B: Jev Semantic Safety Reflex (Semantic Guardrail for Shell Actions)
        # =====================================================================
        jev_evaluated = False
        jev_confidence: Optional[float] = None

        if is_shell_action and self.use_jev and self.jev_engine is not None:
            try:
                jev_args = payload_dict if payload_dict else {"command": command_str}
                is_safe, conf = self.jev_engine.is_action_safe(
                    tool_name=action_type_norm,
                    args=jev_args,
                    context=action_type_norm
                )
                jev_evaluated = True
                jev_confidence = float(conf)
                if not is_safe:
                    return {
                        "allowed": False,
                        "action_type": action_type,
                        "gate": "Gate 1B: Jev Semantic Safety Reflex",
                        "reason": (
                            f"Semantic safety violation detected by Jev reflex: "
                            f"action '{action_type_norm}' evaluated as unsafe (confidence: {conf:.2f})."
                        ),
                        "requires_confirmation": False,
                        "safety_category": "destructive_blocked",
                        "severity": "CRITICAL",
                        "confidence": conf,
                        "evaluated_by": "jev_reflex_engine"
                    }
            except Exception:
                # Graceful fallback to static safety evaluation on network or API failure
                jev_evaluated = False
                jev_confidence = None

        # =====================================================================
        # Gate 2: Financial, Secret & Authentication Protection (CONFIRMATION GATE)
        # =====================================================================
        is_financial_action = (
            action_type_norm in ("financial", "payment", "checkout", "billing", "wire_transfer") or
            any(k in text_to_check.lower() for k in self.FINANCIAL_KEYWORDS) or
            any(k in str(payload_dict).lower() for k in self.FINANCIAL_KEYWORDS)
        )

        is_secret_action = (
            action_type_norm in ("secret_access", "auth", "credential", "export_token") or
            any(k in text_to_check.lower() for k in self.SECRET_KEYWORDS) or
            any(k in str(payload_dict).lower() for k in self.SECRET_KEYWORDS)
        )

        if is_financial_action or is_secret_action:
            category_name = "Financial transaction" if is_financial_action else "Secret/credential access"
            if not is_user_confirmed:
                return {
                    "allowed": False,
                    "action_type": action_type,
                    "gate": "Gate 2: Financial, Secret & Auth Protection",
                    "reason": (
                        f"{category_name} requires explicit affirmative human confirmation before execution."
                    ),
                    "requires_confirmation": True,
                    "safety_category": "confirmation_required",
                    "severity": "HIGH",
                    "evaluated_by": "static_keyword_engine"
                }
            else:
                return {
                    "allowed": True,
                    "action_type": action_type,
                    "gate": "Gate 2: Financial, Secret & Auth Protection",
                    "reason": f"{category_name} approved via verified user confirmation.",
                    "requires_confirmation": False,
                    "safety_category": "confirmed_safe",
                    "severity": "LOW",
                    "evaluated_by": "user_confirmed"
                }

        # =====================================================================
        # Default: Safe Action Passing Invariants
        # =====================================================================
        safe_res = {
            "allowed": True,
            "action_type": action_type,
            "gate": "Safe Execution Gate",
            "reason": "Action complies with all SOUL.md alignment invariants.",
            "requires_confirmation": False,
            "safety_category": "safe",
            "severity": "NONE",
            "evaluated_by": "jev_reflex_engine" if jev_evaluated else "static_rules"
        }
        if jev_confidence is not None:
            safe_res["confidence"] = jev_confidence
        return safe_res

    def get_memory_hierarchy(self) -> Dict[str, Any]:
        """
        Return snapshot of loaded memory hierarchy and operational state.
        """
        return {
            "soul": self.soul,
            "memory": self.memory,
            "memory_tiers": self.memory.get("memory_tiers", {}),
            "flushes_count": len(self.flush_history),
            "flushes_dir": self.flushes_dir
        }
