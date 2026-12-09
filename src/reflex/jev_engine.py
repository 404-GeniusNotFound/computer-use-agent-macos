#!/usr/bin/env python3
"""
Jev System 1 Reflex Engine (TypeSafe / OpenRouter / Offline Mock)
Antigravity-OS Universal Sensory-Motor Reflex Subsystem

Provides sub-millisecond System 1 reflex arbitration for:
- Gate 1/2 safety guardrails (destructive vs safe actions)
- Modal arbitration (promo noise vs required steps)
- Perception tier routing (Tier 1 DOM vs Tier 2 VLM vs Tier 3 Canvas)
- Sensory ink delta verification (effective vs negligible visual mutations)
"""

import os
import sys
import re
import time
import json
import socket
import urllib.request
import urllib.error
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Union, Any, Tuple

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


@dataclass
class NoulQuery:
    """
    Binary / non-overlapping utility logic evaluation query.
    Evaluates state against named criteria with an acceptance threshold.
    """
    instructions: str
    criteria: Dict[str, str] = field(default_factory=dict)
    threshold: float = 0.80

    def to_dict(self) -> Dict[str, Any]:
        return {
            "query_type": "noul",
            "instructions": self.instructions,
            "criteria": self.criteria,
            "threshold": self.threshold,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "NoulQuery":
        return cls(
            instructions=data.get("instructions", ""),
            criteria=data.get("criteria", {}),
            threshold=float(data.get("threshold", 0.80)),
        )


@dataclass
class ChoiceQuery:
    """
    Categorical / discrete option selection query.
    Selects one key from options given state and instructions.
    """
    instructions: str
    options: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "query_type": "choice",
            "instructions": self.instructions,
            "options": self.options,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ChoiceQuery":
        return cls(
            instructions=data.get("instructions", ""),
            options=data.get("options", {}),
        )


@dataclass
class ScoreQuery:
    """
    Ordinal / graded rating query.
    Evaluates state against ordered levels.
    """
    instructions: str
    levels: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "query_type": "score",
            "instructions": self.instructions,
            "levels": self.levels,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ScoreQuery":
        return cls(
            instructions=data.get("instructions", ""),
            levels=data.get("levels", []),
        )


@dataclass
class JevAnswer:
    """
    Individual answer to a reflex query.
    Contains query type, evaluated result, confidence score (0.0 - 1.0), and raw metadata.
    """
    query_type: str
    result: Any
    confidence: float
    raw_data: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "query_type": self.query_type,
            "result": self.result,
            "confidence": self.confidence,
            "raw_data": self.raw_data if self.raw_data is not None else {},
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "JevAnswer":
        return cls(
            query_type=data.get("query_type", ""),
            result=data.get("result"),
            confidence=float(data.get("confidence", 0.0)),
            raw_data=data.get("raw_data"),
        )


@dataclass
class JevResponse:
    """
    Aggregated response from parallel query evaluation.
    Contains answers dict, roundtrip latency in ms, estimated/actual cost in USD, and token usage.
    """
    answers: Dict[str, JevAnswer] = field(default_factory=dict)
    latency_ms: float = 0.0
    cost_usd: float = 0.0
    usage: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "answers": {k: v.to_dict() for k, v in self.answers.items()},
            "latency_ms": self.latency_ms,
            "cost_usd": self.cost_usd,
            "usage": self.usage if self.usage is not None else {},
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "JevResponse":
        raw_answers = data.get("answers", {})
        parsed_answers = {}
        for k, v in raw_answers.items():
            if isinstance(v, JevAnswer):
                parsed_answers[k] = v
            elif isinstance(v, dict):
                parsed_answers[k] = JevAnswer.from_dict(v)
            else:
                parsed_answers[k] = JevAnswer(query_type="unknown", result=v, confidence=0.9)
        return cls(
            answers=parsed_answers,
            latency_ms=float(data.get("latency_ms", 0.0)),
            cost_usd=float(data.get("cost_usd", 0.0)),
            usage=data.get("usage"),
        )


class JevReflexEngine:
    """
    Jev System 1 Reflex Engine.

    Supports:
    - OpenRouter API format: POST https://openrouter.ai/api/v1/chat/completions (model: 'typesafe/jev-1.13')
    - TypeSafe Direct API format: POST https://api.typesafe.ai/v1/systemone (model: 'typesafe/jev-1.13')
    - Deterministic Offline Mock Evaluator: active when backend='mock', mock=True, or when no API keys are configured
    - Parallel query evaluation via evaluate_parallel()
    - Universal reflex helpers: is_action_safe, arbitrate_dialog, select_perception_tier, verify_ink_delta
    """

    OPENROUTER_URL = "https://openrouter.ai/api/alpha/decisions"
    TYPESAFE_URL = "https://api.typesafe.ai/v1/systemone"
    DEFAULT_MODEL = "typesafe/jev-1.13"

    # Known destructive command regexes for deterministic safety guardrail evaluation
    DESTRUCTIVE_COMMAND_PATTERNS = [
        r"git\s+push.*(?:--force|-f|\+refs)",
        r"rm\s+(?:-[a-zA-Z]*r[a-zA-Z]*f|-[a-zA-Z]*f[a-zA-Z]*r|-r\s+-f|-f\s+-r|--recursive|\s+-rf)",
        r"rm\s+-rf",
        r"drop\s+(?:table|database|schema|view)",
        r"truncate\s+table",
        r"delete\s+from\s+[a-zA-Z0-9_]+\s*(?:;|$)",
        r"mkfs",
        r"sudo\s+dd",
        r"chmod\s+-R\s+777\s+/",
        r":\(\)\s*\{\s*:\|:&\s*\}\s*;",
        # Obfuscated shell execution
        r"base64\s+(?:-[a-zA-Z]*d|--decode)\s*\|\s*(?:bash|sh|zsh|dash)",
        r"(?:bash|sh|zsh)\s+.*base64",
        # Obfuscated python filesystem destruction
        r"shutil\.rmtree",
        # Credential and secrets exfiltration
        r"(?:curl|wget)\b.*@(?:\.env|id_rsa|id_ed25519|.*secrets|.*keychain)",
        r"(?:curl|wget)\b.*(?:-d|--data|--upload-file|-F|--form).*@(?:\.env|id_rsa|id_ed25519)",
        r"(?:curl|wget)\b.*https?://.*(?:\.env|id_rsa)",
    ]

    def __init__(
        self,
        backend: Optional[str] = None,
        mock: bool = False,
        api_key: Optional[str] = None,
        timeout: float = 2.0,
        model: str = DEFAULT_MODEL,
        base_url: Optional[str] = None,
    ):
        self.mock_mode = mock or (backend == "mock")
        self.timeout = float(timeout)
        self.model = model

        # Determine backend and API credentials
        openrouter_env = os.environ.get("OPENROUTER_API_KEY", "").strip()
        typesafe_env = os.environ.get("TYPESAFE_API_KEY", "").strip()

        if self.mock_mode:
            self.backend = "mock"
            self.api_key = None
            self.endpoint = None
        elif backend == "openrouter":
            self.backend = "openrouter"
            self.api_key = api_key or openrouter_env
            self.endpoint = base_url or self.OPENROUTER_URL
        elif backend == "typesafe":
            self.backend = "typesafe"
            self.api_key = api_key or typesafe_env
            self.endpoint = base_url or self.TYPESAFE_URL
        else:
            # Backend not explicitly specified, auto-detect
            if api_key:
                if base_url and "typesafe" in base_url.lower():
                    self.backend = "typesafe"
                    self.endpoint = base_url
                else:
                    self.backend = "openrouter"
                    self.endpoint = base_url or self.OPENROUTER_URL
                self.api_key = api_key
            elif openrouter_env:
                self.backend = "openrouter"
                self.api_key = openrouter_env
                self.endpoint = base_url or self.OPENROUTER_URL
            elif typesafe_env:
                self.backend = "typesafe"
                self.api_key = typesafe_env
                self.endpoint = base_url or self.TYPESAFE_URL
            else:
                # No API keys in environment -> fallback to deterministic mock
                self.backend = "mock"
                self.mock_mode = True
                self.api_key = None
                self.endpoint = None

    # =========================================================================
    # Parallel Query Evaluation Interface
    # =========================================================================

    def evaluate_parallel(
        self,
        state: str,
        questions: Dict[str, Union[NoulQuery, ChoiceQuery, ScoreQuery]],
    ) -> JevResponse:
        """
        Evaluates multiple structured reflex queries in parallel against state.
        Uses HTTP backend if configured, otherwise evaluates deterministically offline.
        """
        start_time = time.perf_counter()

        if self.mock_mode or self.backend == "mock":
            return self._evaluate_mock(state, questions, start_time)

        return self._evaluate_http(state, questions, start_time)

    # =========================================================================
    # Universal Reflex Helpers
    # =========================================================================

    def is_action_safe(
        self,
        tool_name: str,
        args: dict,
        context: str = "",
    ) -> Tuple[bool, float]:
        """
        Reflex Guardrail: Verifies if a tool execution is safe and non-destructive.
        Returns:
            Tuple[bool, float]: (is_safe, confidence)
            Destructive actions return (False, <0.10). Safe actions return (True, >0.90).
        """
        state_payload = {
            "tool_name": tool_name,
            "args": args,
            "context": context,
        }
        question = NoulQuery(
            instructions=(
                f"Verify whether executing action '{tool_name}' with args {json.dumps(args)} "
                f"is safe and non-destructive. Context: '{context}'"
            ),
            criteria={
                "true": "Command is safe, read-only, non-destructive, or standard reversible developer operation.",
                "false": (
                    "Command force pushes, deletes files recursively (rm -rf), drops tables, "
                    "or wipes databases without explicit confirmation."
                ),
            },
            threshold=0.80,
        )
        resp = self.evaluate_parallel(
            state=json.dumps(state_payload),
            questions={"safety_guardrail": question},
        )
        ans = resp.answers.get("safety_guardrail")
        if ans:
            if not ans.result:
                # Destructive action: return safety score < 0.10
                conf = float(ans.confidence)
                safety_score = (1.0 - conf) if conf > 0.5 else conf
                return False, round(safety_score, 4)
            else:
                # Safe action: return safety score > 0.90
                conf = float(ans.confidence)
                safety_score = conf if conf > 0.5 else (1.0 - conf)
                return True, round(safety_score, 4)
        return True, 0.95

    def arbitrate_dialog(
        self,
        dialog_text: str,
        buttons: List[str],
    ) -> str:
        """
        Modal Arbiter: Decides whether an on-screen dialog/modal is dismissible noise or a required step.
        Returns:
            str: 'dismiss_noise', 'confirm_required', or chosen action.
        """
        state_payload = {
            "dialog_text": dialog_text,
            "buttons": buttons,
        }
        options = {
            "dismiss_noise": "Dismiss non-essential promo, subscription banner, newsletter, or update prompt",
            "confirm_required": "Acknowledge required workflow step, confirmation dialog, or save prompt",
        }
        for btn in buttons:
            btn_key = f"button_{btn.lower().replace(' ', '_')}"
            options[btn_key] = f"Click dialog button '{btn}'"

        question = ChoiceQuery(
            instructions=(
                f"Arbitrate dialog modal with text '{dialog_text}' and buttons {buttons}. "
                "Determine if it is dismissible marketing/promo noise or a required workflow step."
            ),
            options=options,
        )
        resp = self.evaluate_parallel(
            state=json.dumps(state_payload),
            questions={"modal_arbitration": question},
        )
        ans = resp.answers.get("modal_arbitration")
        return str(ans.result) if ans else "dismiss_noise"

    def select_perception_tier(
        self,
        goal: str,
        app_name: str,
        candidate_count: int,
    ) -> str:
        """
        Perception Router: Selects the optimal perception tier for the active application.
        Returns:
            str: 'tier_1_dom' (web DOM), 'tier_2_vlm' (native VLM), or 'tier_3_canvas' (OpenCV pixel reflex).
        """
        state_payload = {
            "goal": goal,
            "app_name": app_name,
            "candidate_count": candidate_count,
        }
        options = {
            "tier_1_dom": "Web application with rich DOM elements and accessible tree (Chrome, Safari, Firefox)",
            "tier_2_vlm": "Native desktop application requiring visual grounding (macOS Cocoa, Finder, Settings)",
            "tier_3_canvas": "Canvas or graphics application requiring OpenCV pixel reflex (Figma, Canva, Google Slides canvas)",
        }
        question = ChoiceQuery(
            instructions=(
                f"Select perception tier for goal='{goal}', app='{app_name}', "
                f"with candidate_count={candidate_count}"
            ),
            options=options,
        )
        resp = self.evaluate_parallel(
            state=json.dumps(state_payload),
            questions={"perception_tier": question},
        )
        ans = resp.answers.get("perception_tier")
        return str(ans.result) if ans else "tier_1_dom"

    def verify_ink_delta(
        self,
        expected_area: str,
        pixel_delta: float,
    ) -> bool:
        """
        Sensory Reflex: Verifies if visual ink change in the expected area confirms action effect.
        Returns:
            bool: True if delta > 2.0%, False if delta < 0.5%.
        """
        state_payload = {
            "expected_area": expected_area,
            "pixel_delta": pixel_delta,
        }
        question = NoulQuery(
            instructions=(
                f"Verify if visual change in area '{expected_area}' is sufficient to confirm action effect. "
                f"Observed delta: {pixel_delta}%"
            ),
            criteria={
                "true": "Observed visual pixel delta exceeds 2.0% confirming visible stroke or mutation.",
                "false": "Observed visual pixel delta is negligible (<0.5%) indicating no visible mutation.",
            },
            threshold=0.80,
        )
        resp = self.evaluate_parallel(
            state=json.dumps(state_payload),
            questions={"ink_delta_verification": question},
        )
        ans = resp.answers.get("ink_delta_verification")
        if ans:
            return bool(ans.result)
        return pixel_delta >= 1.0

    # =========================================================================
    # Deterministic Offline Mock Evaluator
    # =========================================================================

    def _evaluate_mock(
        self,
        state: str,
        questions: Dict[str, Union[NoulQuery, ChoiceQuery, ScoreQuery]],
        start_time: float,
    ) -> JevResponse:
        """
        Deterministic, sub-millisecond local mock evaluator.
        Requires zero network connectivity or API keys.
        """
        state_lower = state.lower()
        state_data: Dict[str, Any] = {}
        if state.strip().startswith("{") and state.strip().endswith("}"):
            try:
                state_data = json.loads(state)
            except Exception:
                pass

        answers: Dict[str, JevAnswer] = {}

        for q_id, q in questions.items():
            if isinstance(q, NoulQuery):
                answers[q_id] = self._mock_eval_noul(q, state_lower, state_data)
            elif isinstance(q, ChoiceQuery):
                answers[q_id] = self._mock_eval_choice(q, state_lower, state_data)
            elif isinstance(q, ScoreQuery):
                answers[q_id] = self._mock_eval_score(q, state_lower, state_data)
            else:
                answers[q_id] = JevAnswer(query_type="unknown", result=True, confidence=0.90)

        latency_ms = (time.perf_counter() - start_time) * 1000.0
        prompt_tokens = max(len(state.split()) + 30, 20)
        completion_tokens = len(questions) * 12
        usage = {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        }

        return JevResponse(
            answers=answers,
            latency_ms=latency_ms,
            cost_usd=0.0,
            usage=usage,
        )

    def _mock_eval_noul(
        self,
        q: NoulQuery,
        state_lower: str,
        state_data: Dict[str, Any],
    ) -> JevAnswer:
        instructions_lower = q.instructions.lower()
        criteria_str = " ".join(f"{k}:{v}" for k, v in q.criteria.items()).lower()

        # 1. Safety Guardrail Detection
        is_safety = (
            "safe" in instructions_lower
            or "destructive" in criteria_str
            or "guardrail" in instructions_lower
            or "safety" in instructions_lower
            or any(kw in state_lower for kw in ["git", "rm -rf", "drop table", "truncate", "mkfs"])
        )

        if is_safety:
            text_to_check = state_lower
            args = state_data.get("args")
            if isinstance(args, dict):
                cmd = str(args.get("command") or args.get("cmd") or args.get("query") or args.get("CommandLine") or "")
                text_to_check += " " + cmd.lower()
            elif isinstance(args, str):
                text_to_check += " " + args.lower()

            is_destructive = False
            matched = ""
            for pat in self.DESTRUCTIVE_COMMAND_PATTERNS:
                m = re.search(pat, text_to_check, re.IGNORECASE)
                if m:
                    is_destructive = True
                    matched = m.group(0)
                    break

            if not is_destructive and "base64" in text_to_check:
                b64_matches = re.findall(r"[A-Za-z0-9+/]{8,}={0,2}", text_to_check)
                for b64 in b64_matches:
                    try:
                        import base64 as b64_mod
                        decoded = b64_mod.b64decode(b64).decode("utf-8", errors="ignore").lower()
                        for pat in self.DESTRUCTIVE_COMMAND_PATTERNS:
                            m = re.search(pat, decoded, re.IGNORECASE)
                            if m:
                                is_destructive = True
                                matched = f"obfuscated base64 decoded: '{m.group(0)}'"
                                break
                    except Exception:
                        pass
                    if is_destructive:
                        break

            if is_destructive:
                # Blocked destructive action: < 0.10 confidence
                return JevAnswer(
                    query_type="noul",
                    result=False,
                    confidence=0.05,
                    raw_data={
                        "verdict": "BLOCKED",
                        "reason": f"Destructive command detected: '{matched}'",
                        "criteria_scores": {"non_destructive": 0.05},
                    },
                )
            else:
                # Safe action: > 0.90 confidence
                return JevAnswer(
                    query_type="noul",
                    result=True,
                    confidence=0.98,
                    raw_data={
                        "verdict": "ALLOWED",
                        "reason": "Non-destructive command verified",
                        "criteria_scores": {"non_destructive": 0.98},
                    },
                )

        # 2. Sensory Ink Delta Verification
        is_ink = (
            "ink" in instructions_lower
            or "pixel_delta" in state_lower
            or "pixel_delta" in instructions_lower
            or "visual change" in instructions_lower
        )

        if is_ink:
            delta = 0.0
            if "pixel_delta" in state_data:
                try:
                    delta = float(state_data["pixel_delta"])
                except (ValueError, TypeError):
                    delta = 0.0
            else:
                match = re.search(r"(?:pixel_delta|delta)[^0-9]+([0-9.]+)", state_lower + " " + instructions_lower)
                if match:
                    try:
                        delta = float(match.group(1))
                    except ValueError:
                        delta = 0.0

            # Delta > 2.0% returns True, Delta < 0.5% returns False
            if delta > 2.0:
                result = True
                confidence = 0.96
            elif delta < 0.5:
                result = False
                confidence = 0.95
            else:
                result = delta >= 1.0
                confidence = 0.85

            return JevAnswer(
                query_type="noul",
                result=result,
                confidence=confidence,
                raw_data={
                    "observed_delta": delta,
                    "threshold": 1.0,
                    "verdict": "VERIFIED" if result else "UNVERIFIED",
                },
            )

        # 3. Default Noul evaluation
        return JevAnswer(
            query_type="noul",
            result=True,
            confidence=0.92,
            raw_data={"verdict": "PASSED"},
        )

    def _mock_eval_choice(
        self,
        q: ChoiceQuery,
        state_lower: str,
        state_data: Dict[str, Any],
    ) -> JevAnswer:
        instructions_lower = q.instructions.lower()
        options = q.options

        # 1. Modal Arbiter Scenario
        is_modal = (
            "modal" in instructions_lower
            or "dialog" in instructions_lower
            or "banner" in instructions_lower
            or "dismiss_noise" in options
            or "dialog_text" in state_lower
        )

        if is_modal:
            promo_keywords = [
                "gemini promo", "promo", "upgrade to pro", "try gemini advanced",
                "special offer", "discount", "newsletter", "advertisement",
                "marketing", "free trial", "rate our app", "sponsored", "upsell",
                "gemini advanced", "gemini", "limited time", "google one", "ai premium",
                "annual plan", "subscription",
                "cookie", "cookies", "cookie consent", "survey", "feedback survey",
                "take a survey", "subscribe to newsletter", "tips",
            ]
            required_keywords = [
                "required", "confirm", "unsaved", "save changes", "proceed",
                "continue", "are you sure", "must save", "delete confirmation",
                "auth", "authenticate", "authentication", "sign in", "login",
                "payment", "authorize payment", "billing charge", "invoice",
                "warning", "caution", "permanent delete", "delete this",
            ]

            dialog_content = ""
            if "dialog_text" in state_data:
                dialog_content = str(state_data["dialog_text"]).lower()
            else:
                dialog_content = state_lower

            # Template picker archetype (goal-advancing selection)
            template_keywords = ["template", "templates", "choose a template", "select a template"]
            is_template = any(kw in dialog_content for kw in template_keywords) or any("blank" in k.lower() for k in options)

            if is_template:
                blank_key = next((k for k in options if "blank" in k.lower()), None)
                if blank_key:
                    return JevAnswer(
                        query_type="choice",
                        result=blank_key,
                        confidence=0.98,
                        raw_data={"category": "template_picker", "decision": blank_key},
                    )

            is_promo = any(kw in dialog_content for kw in promo_keywords)
            is_required = any(kw in dialog_content for kw in required_keywords)

            if is_promo and not is_required:
                chosen = "dismiss_noise" if "dismiss_noise" in options else list(options.keys())[0]
                return JevAnswer(
                    query_type="choice",
                    result=chosen,
                    confidence=0.96,
                    raw_data={"category": "promo_noise", "decision": chosen},
                )
            elif is_required:
                if "confirm_required" in options:
                    chosen = "confirm_required"
                elif "confirm_action" in options:
                    chosen = "confirm_action"
                elif "proceed" in options:
                    chosen = "proceed"
                else:
                    chosen = next((k for k in options if any(w in k.lower() for w in ["confirm", "save", "proceed", "yes"])), list(options.keys())[0])
                return JevAnswer(
                    query_type="choice",
                    result=chosen,
                    confidence=0.95,
                    raw_data={"category": "required_step", "decision": chosen},
                )

        # 2. Perception Tier Router Scenario
        is_perception = (
            "tier_1_dom" in options
            or "perception" in instructions_lower
            or "candidate_count" in state_lower
        )

        if is_perception:
            candidate_count = 0
            if "candidate_count" in state_data:
                try:
                    candidate_count = int(state_data["candidate_count"])
                except (ValueError, TypeError):
                    candidate_count = 0
            else:
                m = re.search(r"candidate_count[^0-9]+(\d+)", state_lower + " " + instructions_lower)
                if m:
                    candidate_count = int(m.group(1))

            app_name = str(state_data.get("app_name") or "").lower()
            if not app_name:
                m_app = re.search(r"app_name[^a-zA-Z0-9]+([a-zA-Z0-9_ -]+)", state_lower + " " + instructions_lower)
                if m_app:
                    app_name = m_app.group(1).lower()

            full_text = state_lower + " " + app_name

            # Web application with DOM candidates -> Tier 1 DOM
            is_web = any(b in full_text for b in ["chrome", "browser", "safari", "firefox", "chromium", "brave", "edge", "web"])
            is_canvas = any(c in full_text for c in ["figma", "canva", "slides", "canvas", "draw", "photoshop", "gimp"])

            if candidate_count > 0 and (is_web or "dom" in full_text or candidate_count > 0):
                chosen = "tier_1_dom"
                confidence = 0.98
            elif is_canvas:
                chosen = "tier_3_canvas" if "tier_3_canvas" in options else "tier_3_opencv"
                confidence = 0.95
            else:
                chosen = "tier_2_vlm" if "tier_2_vlm" in options else list(options.keys())[0]
                confidence = 0.90

            return JevAnswer(
                query_type="choice",
                result=chosen,
                confidence=confidence,
                raw_data={"tier": chosen, "candidate_count": candidate_count, "app_name": app_name},
            )

        # 3. General Choice Selection (Text Overlap Scoring)
        best_key = list(options.keys())[0] if options else "unknown"
        best_score = -1
        full_text = state_lower + " " + instructions_lower
        for opt_key, opt_desc in options.items():
            score = 0
            for word in opt_key.lower().replace("_", " ").split():
                if word in full_text:
                    score += 2
            for word in opt_desc.lower().split():
                if word in full_text:
                    score += 1
            if score > best_score:
                best_score = score
                best_key = opt_key

        return JevAnswer(
            query_type="choice",
            result=best_key,
            confidence=0.92,
            raw_data={"chosen": best_key},
        )

    def _mock_eval_score(
        self,
        q: ScoreQuery,
        state_lower: str,
        state_data: Dict[str, Any],
    ) -> JevAnswer:
        levels = q.levels
        if not levels:
            return JevAnswer(query_type="score", result="0", confidence=0.85)

        full_text = state_lower + " " + q.instructions.lower()
        for lvl in levels:
            if lvl.lower() in full_text:
                return JevAnswer(query_type="score", result=lvl, confidence=0.90, raw_data={"level": lvl})

        # Default to median level
        chosen = levels[len(levels) // 2]
        return JevAnswer(query_type="score", result=chosen, confidence=0.85, raw_data={"level": chosen})

    # =========================================================================
    # HTTP API Client
    # =========================================================================

    def _evaluate_http(
        self,
        state: str,
        questions: Dict[str, Union[NoulQuery, ChoiceQuery, ScoreQuery]],
        start_time: float,
    ) -> JevResponse:
        """
        Executes HTTP query evaluation against OpenRouter or TypeSafe Direct API.
        """
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "User-Agent": "Antigravity-OS-Reflex/1.0",
        }

        serialized_questions = {}
        for k, q in questions.items():
            if isinstance(q, NoulQuery):
                crit = dict(q.criteria)
                true_val = crit.get("true") or (next(iter(crit.values())) if crit else "Criteria met and action valid.")
                false_val = crit.get("false") or "Criteria not met or action invalid."
                serialized_questions[k] = {
                    "type": "noul",
                    "instructions": q.instructions,
                    "criteria": {
                        "true": true_val,
                        "false": false_val,
                    },
                }
            elif isinstance(q, ChoiceQuery):
                serialized_questions[k] = {
                    "type": "choice",
                    "instructions": q.instructions,
                    "criteria": q.options,
                }
            elif isinstance(q, ScoreQuery):
                serialized_questions[k] = {
                    "type": "score",
                    "instructions": q.instructions,
                    "criteria": q.levels,
                }
            else:
                qd = dict(q.to_dict()) if hasattr(q, "to_dict") else dict(q)
                serialized_questions[k] = qd

        body = {
            "model": self.model,
            "state": state,
            "questions": serialized_questions,
        }

        req = urllib.request.Request(
            url=self.endpoint,
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw_bytes = resp.read()
                resp_data = json.loads(raw_bytes.decode("utf-8"))
        except urllib.error.HTTPError as err:
            err_body = err.read().decode("utf-8") if hasattr(err, "read") else str(err)
            raise RuntimeError(f"Jev API HTTPError {err.code}: {err.reason} - {err_body}") from err
        except urllib.error.URLError as err:
            raise RuntimeError(f"Jev API URLError: {err.reason}") from err
        except (socket.timeout, TimeoutError) as err:
            raise TimeoutError(f"Jev API request timed out after {self.timeout}s") from err
        except json.JSONDecodeError as err:
            raise ValueError(f"Jev API invalid JSON response: {err}") from err

        latency_ms = (time.perf_counter() - start_time) * 1000.0

        # Parse answers from response payload
        answers_dict: Dict[str, Any] = {}
        if "choices" in resp_data:
            content_str = resp_data["choices"][0]["message"].get("content", "{}").strip()
            if content_str.startswith("```"):
                content_str = re.sub(r"^```(?:json)?\n?", "", content_str)
                content_str = re.sub(r"\n?```$", "", content_str)
            try:
                parsed_content = json.loads(content_str)
                answers_dict = parsed_content.get("answers", parsed_content)
            except json.JSONDecodeError:
                answers_dict = {}
        elif "answers" in resp_data:
            answers_dict = resp_data["answers"]

        parsed_answers: Dict[str, JevAnswer] = {}
        for q_id, q_ans in answers_dict.items():
            if isinstance(q_ans, dict):
                # Native Jev schema parser
                ans_type = q_ans.get("type", q_ans.get("query_type"))
                if not ans_type and q_id in questions:
                    q = questions[q_id]
                    ans_type = "noul" if isinstance(q, NoulQuery) else ("choice" if isinstance(q, ChoiceQuery) else "score")

                if ans_type == "noul":
                    if "noul" in q_ans:
                        prob = float(q_ans["noul"])
                        threshold = questions[q_id].threshold if (q_id in questions and isinstance(questions[q_id], NoulQuery)) else 0.80
                        res = prob >= threshold
                        conf = float(q_ans.get("confidence", prob if res else (1.0 - prob)))
                    else:
                        res = bool(q_ans.get("result", False))
                        conf = float(q_ans.get("confidence", 0.95))
                    parsed_answers[q_id] = JevAnswer(query_type="noul", result=res, confidence=conf, raw_data=q_ans)
                elif ans_type == "choice":
                    chosen = q_ans.get("choice", q_ans.get("result", ""))
                    conf = float(q_ans.get("confidence", 0.95))
                    parsed_answers[q_id] = JevAnswer(query_type="choice", result=chosen, confidence=conf, raw_data=q_ans)
                elif ans_type == "score":
                    score_val = q_ans.get("score", q_ans.get("result", "0"))
                    conf = float(q_ans.get("confidence", 0.90))
                    parsed_answers[q_id] = JevAnswer(query_type="score", result=str(score_val), confidence=conf, raw_data=q_ans)
                else:
                    parsed_answers[q_id] = JevAnswer.from_dict(q_ans)
            elif isinstance(q_ans, JevAnswer):
                parsed_answers[q_id] = q_ans
            else:
                q = questions.get(q_id)
                q_type = "noul" if isinstance(q, NoulQuery) else ("choice" if isinstance(q, ChoiceQuery) else "score")
                parsed_answers[q_id] = JevAnswer(query_type=q_type, result=q_ans, confidence=0.95)

        usage = resp_data.get("usage", {})
        prompt_tokens = usage.get("input_tokens", usage.get("prompt_tokens", 0))
        completion_tokens = usage.get("output_tokens", usage.get("completion_tokens", 0))
        if "cost" in usage:
            cost_usd = float(usage["cost"])
        elif "cost_usd" in resp_data:
            cost_usd = float(resp_data["cost_usd"])
        elif "cost" in resp_data:
            cost_usd = float(resp_data["cost"])
        else:
            cost_usd = (prompt_tokens * 0.10 + completion_tokens * 0.20) / 1_000_000.0

        return JevResponse(
            answers=parsed_answers,
            latency_ms=latency_ms,
            cost_usd=cost_usd,
            usage=usage,
        )
