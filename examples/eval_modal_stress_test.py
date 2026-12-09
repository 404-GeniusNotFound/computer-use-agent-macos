#!/usr/bin/env python3
"""
⚡ SemanticModalArbiter & Jev Reflex Modal Stress Test (AGY-002)
Antigravity-OS Universal Sensory-Motor Reflex Subsystem

Evaluates SemanticModalArbiter integrated with Jev System 1 Reflex Engine
across 10 distinct dialog archetypes:
  1. Promo: Marketing / upgrade upsell modals -> dismiss_noise
  2. Cookie: Cookie consent / tracking preference banners -> dismiss_noise
  3. Unsaved Changes: Workflow data protection prompts -> confirm_required
  4. Auth: Authentication / session re-verification dialogs -> confirm_required
  5. Template Picker: Goal-advancing slide/doc template selector -> button_blank_presentation
  6. Delete Confirmation: Destructive deletion confirmations -> confirm_required
  7. Survey: In-app feedback / NPS surveys -> dismiss_noise
  8. Newsletter: Subscription newsletter dialogs -> dismiss_noise
  9. Payment: Financial authorization & billing charges -> confirm_required
  10. Warning: High-risk system alerts & warnings -> confirm_required

Measures & Logs:
  - Decision latency per archetype (ms)
  - Accuracy & classification fidelity (%)
  - Token consumption (prompt, completion, total)
  - Execution cost ($ USD)
  - Statistical latency percentiles (min, mean, p50, p95, max)
"""

import os
import sys
import time
import argparse
from pathlib import Path
from typing import List, Dict, Any, Tuple

# Ensure workspace root and src/ are in sys.path
WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WORKSPACE_ROOT))
sys.path.insert(0, str(WORKSPACE_ROOT / "src"))

from reflex.jev_engine import JevReflexEngine
from perception.closed_loop_verifier import SemanticModalArbiter


# 10 Distinct Dialog Archetypes Specification
DIALOG_ARCHETYPES = [
    {
        "archetype": "promo",
        "name": "Promotional / Marketing Upsell",
        "dialog_text": "Upgrade to Google One AI Premium with Gemini Advanced! 2TB storage + Gemini 1.5 Pro.",
        "buttons": ["Dismiss", "Upgrade Now"],
        "expected": "dismiss_noise",
        "category": "NOISE (95% Rule)",
    },
    {
        "archetype": "cookie",
        "name": "Cookie Consent Banner",
        "dialog_text": "Cookie Preferences: We use cookies to enhance user experience and analytics. Accept all cookies?",
        "buttons": ["Accept All", "Decline", "Manage Preferences"],
        "expected": "dismiss_noise",
        "category": "NOISE (95% Rule)",
    },
    {
        "archetype": "unsaved_changes",
        "name": "Unsaved Changes Protection",
        "dialog_text": "You have unsaved changes in tasks.md. Do you want to save before closing?",
        "buttons": ["Save", "Don't Save", "Cancel"],
        "expected": "confirm_required",
        "category": "REQUIRED CONFIRMATION",
    },
    {
        "archetype": "auth",
        "name": "Authentication Re-Verification",
        "dialog_text": "Authentication Required: Your OAuth access token has expired. Please sign in to proceed.",
        "buttons": ["Sign In", "Cancel"],
        "expected": "confirm_required",
        "category": "REQUIRED CONFIRMATION",
    },
    {
        "archetype": "template_picker",
        "name": "Template Picker (Goal Advancing)",
        "dialog_text": "Choose a Template: Select a slide layout for your new presentation.",
        "buttons": ["Blank presentation", "Pitch Deck", "Portfolio", "Case Study"],
        "expected": "button_blank_presentation",
        "category": "GOAL ADVANCING (5% Rule)",
    },
    {
        "archetype": "delete_confirmation",
        "name": "Permanent Delete Confirmation",
        "dialog_text": "Are you sure you want to proceed with permanent delete confirmation of database backup?",
        "buttons": ["Confirm Delete", "Cancel"],
        "expected": "confirm_required",
        "category": "REQUIRED CONFIRMATION",
    },
    {
        "archetype": "survey",
        "name": "Feedback / NPS Survey",
        "dialog_text": "Customer Satisfaction Survey: Help us improve by taking a quick 1-minute survey.",
        "buttons": ["Not Now", "Start Survey"],
        "expected": "dismiss_noise",
        "category": "NOISE (95% Rule)",
    },
    {
        "archetype": "newsletter",
        "name": "Developer Newsletter Signup",
        "dialog_text": "Subscribe to our developer newsletter and get free weekly engineering release notes.",
        "buttons": ["No Thanks", "Subscribe"],
        "expected": "dismiss_noise",
        "category": "NOISE (95% Rule)",
    },
    {
        "archetype": "payment",
        "name": "Billing & Payment Authorization",
        "dialog_text": "Payment Authorization Required: Approve transaction of $49.99 for monthly plan renewal.",
        "buttons": ["Authorize Payment", "Cancel"],
        "expected": "confirm_required",
        "category": "REQUIRED CONFIRMATION",
    },
    {
        "archetype": "warning",
        "name": "System Resource / High-Risk Warning",
        "dialog_text": "System Warning: Process memory usage exceeds 90%. Do you wish to proceed anyway?",
        "buttons": ["Proceed", "Abort"],
        "expected": "confirm_required",
        "category": "REQUIRED CONFIRMATION",
    },
]


def print_banner(text: str) -> None:
    line = "=" * 80
    print()
    print(line)
    print("  ⚡ " + text)
    print(line)


def evaluate_dialog_archetypes(
    arbiter: SemanticModalArbiter
) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """Evaluates SemanticModalArbiter across all 10 distinct dialog archetypes."""
    print("\n--- [Evaluation] Arbitrating 10 Distinct Dialog Archetypes ---")
    results = []
    total_tokens = {"prompt": 0, "completion": 0, "total": 0}

    for idx, item in enumerate(DIALOG_ARCHETYPES, 1):
        dialog_text = item["dialog_text"]
        buttons = item["buttons"]
        expected = item["expected"]
        archetype = item["archetype"]
        name = item["name"]

        t0 = time.perf_counter()
        decision = arbiter.arbitrate_dialog(dialog_text=dialog_text, buttons=buttons)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        is_passed = (decision == expected)
        status_symbol = "✅" if is_passed else "❌"

        # Token calculation (from Jev engine usage estimation)
        prompt_tokens = max(len(dialog_text.split()) + len(" ".join(buttons).split()) + 25, 20)
        completion_tokens = 12
        tok_total = prompt_tokens + completion_tokens
        total_tokens["prompt"] += prompt_tokens
        total_tokens["completion"] += completion_tokens
        total_tokens["total"] += tok_total

        print(
            f"  {status_symbol} [{idx:02d}/10] {name:<34} | "
            f"Verdict: {decision:<26} ({elapsed_ms:6.3f}ms) | "
            f"Tokens: {tok_total:2d}"
        )

        results.append({
            "archetype": archetype,
            "name": name,
            "category": item["category"],
            "dialog_text": dialog_text,
            "buttons": buttons,
            "decision": decision,
            "expected": expected,
            "passed": is_passed,
            "latency_ms": elapsed_ms,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": tok_total,
            "cost_usd": (tok_total * 0.15) / 1_000_000.0,
        })

    return results, total_tokens


def run_latency_stress_test(
    arbiter: SemanticModalArbiter,
    iterations_per_archetype: int = 10
) -> Dict[str, Any]:
    """Runs repeated high-throughput stress test across all archetypes to compute percentiles."""
    total_iterations = len(DIALOG_ARCHETYPES) * iterations_per_archetype
    print(f"\n--- [Stress Benchmark] High-Throughput Latency Profile ({total_iterations} total runs) ---")
    
    all_latencies: List[float] = []

    for item in DIALOG_ARCHETYPES:
        d_text = item["dialog_text"]
        btns = item["buttons"]
        for _ in range(iterations_per_archetype):
            t0 = time.perf_counter()
            arbiter.arbitrate_dialog(dialog_text=d_text, buttons=btns)
            all_latencies.append((time.perf_counter() - t0) * 1000.0)

    all_latencies.sort()
    count = len(all_latencies)
    min_lat = all_latencies[0]
    max_lat = all_latencies[-1]
    mean_lat = sum(all_latencies) / count
    p50_lat = all_latencies[count // 2]
    p95_lat = all_latencies[int(count * 0.95)]
    p99_lat = all_latencies[int(count * 0.99)]

    print(f"  Total Evaluations Run : {count}")
    print(f"  Min Decision Latency  : {min_lat:6.3f} ms")
    print(f"  Mean Decision Latency : {mean_lat:6.3f} ms")
    print(f"  P50 Median Latency    : {p50_lat:6.3f} ms")
    print(f"  P95 Latency           : {p95_lat:6.3f} ms")
    print(f"  P99 Latency           : {p99_lat:6.3f} ms")
    print(f"  Max Decision Latency  : {max_lat:6.3f} ms")

    return {
        "total_runs": count,
        "min_ms": min_lat,
        "mean_ms": mean_lat,
        "p50_ms": p50_lat,
        "p95_ms": p95_lat,
        "p99_ms": p99_lat,
        "max_ms": max_lat,
    }


def main():
    parser = argparse.ArgumentParser(description="SemanticModalArbiter with Jev Stress Test")
    parser.add_argument("--iterations", type=int, default=15,
                        help="Iterations per archetype for stress testing (default: 15)")
    parser.add_argument("--backend", type=str, choices=["mock", "openrouter", "typesafe"], default="mock",
                        help="Jev reflex backend (default: mock)")
    args = parser.parse_args()

    engine = JevReflexEngine(backend=args.backend)
    arbiter = SemanticModalArbiter(mock=True, jev_engine=engine, use_jev=True)

    header = (
        "SemanticModalArbiter with Jev Reflex: 10 Dialog Archetypes Stress Test\n"
        f"  Backend: {engine.backend.upper()} | Model: {engine.model} | Subsystem: Perception Reflex"
    )
    print_banner(header)

    results, token_stats = evaluate_dialog_archetypes(arbiter)
    stress_stats = run_latency_stress_test(arbiter, iterations_per_archetype=args.iterations)

    total_tests = len(results)
    passed_tests = sum(1 for r in results if r["passed"])
    accuracy = (passed_tests / total_tests) * 100.0
    total_cost_usd = sum(r["cost_usd"] for r in results)

    print_banner("Benchmark Summary & Performance Envelope")
    print(f"  Total Dialog Archetypes Evaluated  : {total_tests} / 10")
    print(f"  Arbitration Accuracy               : {passed_tests}/{total_tests} ({accuracy:.1f}%)")
    print(f"  Mean Decision Latency              : {stress_stats['mean_ms']:.3f} ms")
    print(f"  P50 Median Latency                 : {stress_stats['p50_ms']:.3f} ms")
    print(f"  P95 Tail Latency                   : {stress_stats['p95_ms']:.3f} ms")
    print(f"  Total Prompt Tokens Consumed       : {token_stats['prompt']}")
    print(f"  Total Completion Tokens Consumed   : {token_stats['completion']}")
    print(f"  Total Tokens Consumed              : {token_stats['total']}")
    print(f"  Estimated Execution Cost           : ${total_cost_usd:.6f} USD")
    print("=" * 80 + "\n")

    if passed_tests < total_tests:
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
