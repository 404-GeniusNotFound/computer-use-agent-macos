"""The steps behind ./bin/start: check, explain what to fix, try one task, and start the voice panel."""
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src/agent"), str(ROOT / "src")]
import agent_v2  # noqa: E402
from daemon.client import AXDaemonClient  # noqa: E402

# Not 8765 and 8767, which version 1 uses: an older copy may start by itself and keep them.
BRIDGE_PORT, PANEL_PORT = (int(os.environ.setdefault(name, port)) for name, port in (("BRIDGE_PORT", "8775"), ("HUD_PORT", "8777")))
PERMISSION_LINK = "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"


def line(good, what, fix=""):
    print(f"  {'✓' if good else '✗'} {what}")
    for part in fix.splitlines() if not good else []:
        print(f"      {part}")
    return good


def says(command, *arguments):
    try:
        done = subprocess.run([command, *arguments], capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
        return done.returncode, (done.stdout + done.stderr).strip()
    except (OSError, subprocess.SubprocessError):
        return 1, ""


def yes(question):
    try:
        return input(f"\n{question} [Y/n] ").strip().lower() in ("", "y", "yes")
    except EOFError:
        return False


def in_use(port):
    with socket.socket() as link:
        link.settimeout(1)
        return link.connect_ex(("127.0.0.1", port)) == 0


def controller():
    """The app that macOS will ask about, which is the one this window belongs to."""
    return {"Apple_Terminal": "Terminal", "iTerm.app": "iTerm", "vscode": "Visual Studio Code", "WarpTerminal": "Warp", "ghostty": "Ghostty"}.get(
        os.environ.get("TERM_PROGRAM", ""), "the app that this window belongs to")


def permission_fix():
    page = agent_v2.permission_page()
    if page.endswith("Override"):
        return (f"Open {page}.\nPress + and add {controller()}. Pick Choose Apps, then add the apps you want it to use. Start with Calculator.\n"
                "Websites work without this.")
    return f"Open {page}, and turn on {controller()}.\nWebsites work without this."


def check():
    """Every check, with the fix for each that fails. Returns (Antigravity works, Calculator may be used, the panel can be built)."""
    print("Checking this Mac\n")
    line(sys.platform == "darwin", "This is a Mac", "The agent only works on macOS.")
    compiler = line(says("xcode-select", "-p")[0] == 0, "Apple's command line tools", "Only the voice panel needs them. Run: xcode-select --install")
    chrome = any(Path(folder, "Google Chrome.app").exists() for folder in ("/Applications", Path.home() / "Applications"))
    line(chrome, "Google Chrome", "It is needed for websites: https://www.google.com/chrome/")

    allowed, calculator = agent_v2.may_control(), agent_v2.may_control("Calculator")
    if allowed or not calculator:
        line(bool(allowed), "macOS lets it use your apps", permission_fix())
    else:
        line(True, "macOS lets it use Calculator, and any other app you chose")

    brain = agent_v2.Antigravity(None)
    if not line(brain.available(), "The Antigravity CLI is installed",
                "Run: curl -fsSL https://antigravity.google/cli/install.sh | bash\nThen sign in with the Google account that has your AI plan: agy login"):
        return False, bool(calculator), compiler
    print("    Asking Gemini to use a test tool. This takes a few seconds.")
    began = time.time()
    worked, message = agent_v2.check()
    fix = "" if worked else f"{message}\n" + ("" if "agy login" in message else "If you are not signed in, run: agy login\nIf your copy is old, run: agy update")
    line(worked, f"Gemini answers through your Google plan ({time.time() - began:.0f} s)" if worked else "Gemini answers through your Google plan", fix)
    return worked, bool(calculator), compiler


def try_calculator():
    print("\nTrying: What is 12 times 7 in Calculator?")
    agent = agent_v2.AgentV2(say=lambda text: None, ask=lambda question: agent.answer(input(f"  {question} ")), log=lambda text: print(f"    {text}"))
    began = time.time()
    try:
        worked, message = agent.run("What is 12 times 7 in Calculator?")
    except RuntimeError as error:
        worked, message = False, str(error)
    finally:
        agent.close()
    return line(worked and "84" in message, f"{message} ({time.time() - began:.0f} s)", "Send me the lines above, and I can see what went wrong.")


def build():
    panel, sources = ROOT / "bin/VoicePanel.app/Contents/MacOS/VoicePanel", [ROOT / "bin/build_hud.sh", *(ROOT / "src/hud").iterdir()]
    if panel.exists() and panel.stat().st_mtime > max(source.stat().st_mtime for source in sources):
        return True
    print("\nBuilding the voice panel. This takes about a minute the first time.")
    done = subprocess.run(["bash", str(ROOT / "bin/build_hud.sh")], capture_output=True, text=True)
    if done.returncode:
        print((done.stdout + done.stderr)[-1500:])
    return line(done.returncode == 0, "The voice panel is built", "Send me the lines above.")


def start_panel():
    if in_use(BRIDGE_PORT):
        owner = says("lsof", "-nP", f"-iTCP:{BRIDGE_PORT}", "-sTCP:LISTEN")[1].splitlines()[1:]
        line(False, "The agent can start", "An agent is already running, perhaps an older one" + (f" (process {owner[0].split()[1]})" if owner else "")
             + ".\nStop it with Control+C in its own window, then run ./bin/start again.")
        return 1
    bridge = subprocess.Popen([sys.executable, str(ROOT / "plugin/server/bridge_daemon.py"), "--port", str(BRIDGE_PORT)], cwd=ROOT)
    try:
        deadline = time.time() + 20
        while not in_use(BRIDGE_PORT) and bridge.poll() is None and time.time() < deadline:
            time.sleep(0.2)
        if not in_use(BRIDGE_PORT):
            line(False, "The agent started", "Send me the lines above.")
            return 1
        if in_use(PANEL_PORT):
            print("\nThe voice panel is already open. If it is an older one, quit it from the menu bar and run ./bin/start again.")
        else:
            subprocess.run(["open", "-n", "--env", f"BRIDGE_PORT={BRIDGE_PORT}", "--env", f"HUD_PORT={PANEL_PORT}",
                            str(ROOT / "bin/VoicePanel.app")], check=False)
        print("\nReady. Press Option+Space and say \"open Calculator\". Escape stops it.\n"
              "Allow the microphone when macOS asks. The first start downloads the voices and the listening model, about 1 GB;\n"
              "until then Apple's voice and listening are used. Leave this window open. Control+C ends the agent.\n")
        return bridge.wait()
    except KeyboardInterrupt:
        return 0
    finally:
        if bridge.poll() is None:  # Control+C reached it too, so give it a moment to close the rest
            try:
                bridge.wait(5)
            except subprocess.TimeoutExpired:
                bridge.kill()


def main():
    only_check, typed = "--check" in sys.argv, "--type" in sys.argv
    if sys.platform == "darwin" and not in_use(BRIDGE_PORT):
        AXDaemonClient(auto_spawn=False).stop_daemon()  # one from before an update may still be running, with the old code
    works, calculator, compiler = check()
    if only_check:
        return 0 if works else 1
    if works and "--tasks" in sys.argv:
        return subprocess.run([sys.executable, str(ROOT / "tests/real_tasks.py")]).returncode
    if not works:
        print("\nFix what is marked ✗ above, then run ./bin/start again.")
        return 1
    if not calculator:
        if shutil.which("open") and yes("Open that page of System Settings now?"):
            subprocess.run(["open", PERMISSION_LINK], check=False)
            input("Press Return when you have allowed it. ")
            calculator = bool(agent_v2.may_control("Calculator"))
            line(calculator, "macOS lets it use Calculator", "Not yet. You can go on with websites, and run ./bin/start again later.")
    if calculator and yes("Try one task now? It opens Calculator."):
        try_calculator()
    if typed or not compiler:
        sys.argv = sys.argv[:1]
        agent_v2.main()
        return 0
    if not build():
        print("You can still use it by typing: ./bin/start --type")
        return 1
    return start_panel()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError):
        print()
        sys.exit(130)
