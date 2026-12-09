#!/usr/bin/env python3
"""
🛡️ InvariantSynthesizer: Weight-Free Invariant Rule Synthesizer (2026 Architecture)
Antigravity-OS Universal Invariant Subsystem

Implements ExpeL (Experiential Learning) and Reflexion discrepancy detection.
Captures runtime execution discrepancies, diagnoses environment friction
(e.g., coordinate drift, synthetic event drops, DPI scaling anomalies),
synthesizes natural-language operational diagnostics, and safely commits
permanent declarative invariants to rules/AGENTS.md.
"""

import os
import time
import datetime
from typing import Optional, Dict, Any, List


class InvariantSynthesizer:
    """
    Weight-Free Invariant Rule Synthesizer (ExpeL / Reflexion).
    Records runtime discrepancies, synthesizes declarative invariants,
    and commits them to repository and plugin rules/AGENTS.md.
    """

    def __init__(self, rules_path: Optional[str] = None):
        if rules_path:
            self.rules_path = os.path.abspath(rules_path)
        else:
            base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            candidates = [
                os.path.join(base_dir, 'plugin', 'rules', 'AGENTS.md'),
                os.path.join(base_dir, 'rules', 'AGENTS.md'),
                os.path.expanduser('~/.gemini/config/plugins/antigravity-os/rules/AGENTS.md')
            ]
            self.rules_path = None
            for c in candidates:
                if os.path.exists(c):
                    self.rules_path = os.path.abspath(c)
                    break
            if not self.rules_path:
                self.rules_path = os.path.abspath(candidates[0])

        self.history: List[Dict[str, Any]] = []

    def record_discrepancy(
        self,
        incident_type: str,
        observed: str,
        expected: str,
        context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Record an execution discrepancy or environment failure.
        Returns the recorded discrepancy dictionary.
        """
        record = {
            "id": f"DISC-{int(time.time() * 1000)}-{len(self.history) + 1}",
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "incident_type": incident_type,
            "observed": observed,
            "expected": expected,
            "context": context or {},
            "diagnostic": None,
            "invariant": None
        }
        self.history.append(record)
        return record

    def synthesize_invariant(self, discrepancy: Dict[str, Any]) -> str:
        """
        Synthesize a natural-language diagnostic and declarative invariant rule
        following Reflexion and ExpeL formulations.
        """
        incident = discrepancy.get("incident_type", "Execution").strip()
        observed = discrepancy.get("observed", "Unexpected behavior").strip()
        expected = discrepancy.get("expected", "Correct behavior").strip()
        context = discrepancy.get("context", {})

        diagnostic = (
            f"Root cause diagnostic for {incident}: observed '{observed}' "
            f"diverged from expected '{expected}' under context {context}."
        )
        discrepancy["diagnostic"] = diagnostic

        rule_slug = incident.replace("_", " ").title()
        timestamp = discrepancy.get("timestamp")
        rule_lines = [
            f"### Invariant Rule: {rule_slug} Safeguard",
            "",
            f"- **Trigger Condition**: When executing operations involving `{incident}`.",
            f"- **Declarative Mandate**: Autonomous agents **MUST** ensure: {expected}.",
            f"- **Strict Prohibition**: Agents are **STRICTLY FORBIDDEN** from allowing: {observed}.",
            f"- **Root Cause & Rationale**: {diagnostic}",
            f"- **Synthesized Timestamp**: {timestamp}",
            ""
        ]
        invariant_rule = "\n".join(rule_lines)
        discrepancy["invariant"] = invariant_rule
        return invariant_rule

    def commit_to_rules(self, invariant_rule: str, category: str = "Actuation") -> bool:
        """
        Atomically appends the synthesized invariant to rules/AGENTS.md.
        Safely deduplicates existing invariants and preserves all machine-wide rules.
        """
        if not self.rules_path:
            return False

        target_dir = os.path.dirname(self.rules_path)
        if target_dir:
            os.makedirs(target_dir, exist_ok=True)

        existing_content = ""
        if os.path.exists(self.rules_path):
            with open(self.rules_path, "r", encoding="utf-8") as f:
                existing_content = f.read()

        # Deduplication check
        rule_lines = invariant_rule.strip().split("\n")
        rule_title = rule_lines[0] if rule_lines else ""
        if rule_title and rule_title in existing_content:
            return True

        category_header = f"## Invariants: {category}"
        if category_header not in existing_content:
            addition = f"\n\n---\n\n{category_header}\n\n{invariant_rule.strip()}\n"
            new_content = existing_content.rstrip() + addition
        else:
            parts = existing_content.split(category_header, 1)
            new_content = parts[0] + category_header + "\n\n" + invariant_rule.strip() + "\n\n" + parts[1].lstrip()

        temp_path = self.rules_path + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as f:
            f.write(new_content)
        os.replace(temp_path, self.rules_path)

        return True

    def get_history(self) -> List[Dict[str, Any]]:
        """Return the discrepancy history list."""
        return list(self.history)
