#!/usr/bin/env python3
"""
🤖 Antigravity-OS: Autonomous Browser Agent CLI
Takes any natural language prompt, plans the execution pipeline, and executes
multi-step browser actions live in Chrome with the native Virtual Cursor.

Usage:
  # Single Mystery Task
  python3 examples/demo_browser_agent.py --prompt "Open a new tab, go to wikipedia.org, search for Alan Turing, and click the first link"

  # Interactive REPL Mode
  python3 examples/demo_browser_agent.py --interactive
"""

import sys
import argparse
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.bridge.browser_action_loop import BrowserActionLoop


def main():
    parser = argparse.ArgumentParser(description="Antigravity-OS Autonomous Browser Agent")
    parser.add_argument("--prompt", type=str, default=None, help="Natural language browser task prompt")
    parser.add_argument("--interactive", action="store_true", help="Launch interactive prompt REPL mode")
    parser.add_argument("--speed", type=str, choices=["instant", "fast", "human"], default="fast", help="Virtual Cursor speed mode (default: fast)")
    parser.add_argument("--hold", type=float, default=0.8, help="Hold seconds between steps for human visual inspection (default: 0.8s)")
    args = parser.parse_args()

    if not args.prompt and not args.interactive:
        parser.print_help()
        print("\n💡 Example:")
        print('  python3 examples/demo_browser_agent.py --prompt "Open a new tab, go to news.ycombinator.com, and click comments"')
        print('  python3 examples/demo_browser_agent.py --interactive\n')
        return 1

    agent = BrowserActionLoop(speed_mode=args.speed, hold_time=args.hold)

    try:
        if args.interactive:
            print("\n" + "=" * 76)
            print("  🌐 Antigravity-OS Interactive Autonomous Browser Agent REPL")
            print("  Type your task prompt below, or type 'exit' / 'quit' to end.")
            print("=" * 76 + "\n")

            while True:
                try:
                    user_input = input("👉 Enter your mystery browser task: ").strip()
                except (KeyboardInterrupt, EOFError):
                    print("\nExiting...")
                    break

                if not user_input:
                    continue
                if user_input.lower() in ("exit", "quit", "q"):
                    print("Goodbye!")
                    break

                agent.run_autonomous_task(user_input)

        else:
            agent.run_autonomous_task(args.prompt)

    finally:
        agent.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
