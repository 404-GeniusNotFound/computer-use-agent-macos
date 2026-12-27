"""The steps behind ./bin/start: check, explain what to fix, try one task, and start the voice panel."""
import json
import os
import plistlib
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src/agent"), str(ROOT / "src")]
import agent_v2  # noqa: E402
import chrome_host  # noqa: E402
from daemon.client import AXDaemonClient  # noqa: E402

APP = ROOT / "bin/Mac Agent.app"
PANEL_LOG = Path.home() / ".antigravity/run-v2/panel.log"  # only of the last start, and it stays on this Mac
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


def answers(port):
    """Whether the panel can be used. While macOS asks about the microphone, its port is open but it doesn't answer."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/status", timeout=1):
            return True
    except (OSError, ValueError):
        return False


def running():
    """The process of an agent that was started from this folder, or ''."""
    return (says("pgrep", "-f", str(ROOT / "plugin/server/bridge_daemon.py"))[1].split() or [""])[0]


def free_ports():
    """Two ports that nothing else on this Mac uses. Not 8765 and 8767, which belong to version 1: an older copy may start by itself."""
    for first in range(28765, 28865, 10):
        if not in_use(first) and not in_use(first + 2):
            return first, first + 2
    sys.exit("I found no free port for the agent.")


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
    panel, sources = APP / "Contents/MacOS/MacAgent", [ROOT / "bin/build_hud.sh", *(ROOT / "src/hud").iterdir()]
    if panel.exists() and panel.stat().st_mtime > max(source.stat().st_mtime for source in sources):
        return True
    print("\nBuilding the voice panel. This takes about a minute the first time.")
    done = subprocess.run(["bash", str(ROOT / "bin/build_hud.sh")], capture_output=True, text=True)
    if done.returncode:
        print((done.stdout + done.stderr)[-1500:])
    return line(done.returncode == 0, "The voice panel is built", "Send me the lines above.")


def tell_when_listening_is_ready():
    """The open model loads after the panel has opened. Say so here when it is done, or when it can't be used."""
    deadline = time.time() + 1800  # the first start downloads it
    while time.time() < deadline:
        said = PANEL_LOG.read_text(errors="replace") if PANEL_LOG.exists() else ""
        if "Open speech model ready" in said:
            return print("The open listening model is ready.", flush=True)
        if "open speech model stopped" in said or "open speech model did not start" in said:
            return print("The open listening model can't be used now, so Apple's listening is used. If the model is on another disk, connect it.", flush=True)
        time.sleep(1)


def start_panel():
    if other := running():
        line(False, "The agent can start", f"It is already running (process {other}).\nQuit Mac Agent in the menu bar, or press Control+C in the window it was started from. Then run ./bin/start again.")
        return 1
    port, panel_port = free_ports()
    panel = str(APP)
    bridge = subprocess.Popen([sys.executable, str(ROOT / "plugin/server/bridge_daemon.py"), "--port", str(port)], cwd=ROOT,
                              env={**os.environ, "BRIDGE_PORT": str(port), "HUD_PORT": str(panel_port)})
    try:
        deadline = time.time() + 20
        while not in_use(port) and bridge.poll() is None and time.time() < deadline:
            time.sleep(0.2)
        if not in_use(port):
            line(False, "The agent started", "Send me the lines above.")
            return 1
        subprocess.run(["pkill", "-f", f"{panel}/Contents/MacOS/MacAgent"], check=False)  # left from last time, and it would listen on other ports
        PANEL_LOG.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        PANEL_LOG.write_text("")
        PANEL_LOG.chmod(0o600)
        subprocess.run(["open", "-n", "--stdout", str(PANEL_LOG), "--stderr", str(PANEL_LOG), "--env", f"BRIDGE_PORT={port}", "--env", f"HUD_PORT={panel_port}",
                        "--env", "HUD_CONFIG=~/.antigravity/config-v2.json", panel], check=False)
        deadline = time.time() + 20  # the first start after building it takes several seconds
        while not answers(panel_port) and time.time() < deadline:
            time.sleep(0.2)
        if not answers(panel_port):
            line(False, "The voice panel opened", "Look for a question from macOS and answer it. I'm waiting for the panel. If there is no question, press Control+C and run ./bin/start again.")
            while not answers(panel_port) and bridge.poll() is None:
                time.sleep(0.5)
            if bridge.poll() is not None:
                return 1
        print("\nReady. Click the panel and type a task, or click the microphone and say \"open Calculator\". Escape stops it.\n"
              "Allow the microphone when macOS asks. The listening model needs about half a minute after each start. The first start downloads the voices and the listening model, about 1 GB;\n"
              "until then Apple's voice and listening are used. Leave this window open. Control+C ends the agent.\n", flush=True)
        threading.Thread(target=tell_when_listening_is_ready, daemon=True).start()
        return bridge.wait()
    except KeyboardInterrupt:
        return 0
    finally:
        subprocess.run(["pkill", "-f", f"{panel}/Contents/MacOS/MacAgent"], check=False)  # it can do nothing without the agent
        if bridge.poll() is None:  # Control+C reached it too, so give it a moment to close the rest
            try:
                bridge.wait(5)
            except subprocess.TimeoutExpired:
                bridge.kill()


def serve():
    """Run the agent for the app, which reads one line of JSON for each piece of news. It ends when the app closes our input."""
    def tell(**news):
        print(json.dumps(news), flush=True)
    if other := running():
        tell(trouble=f"Another copy of the agent is running (process {other}). Close the Terminal window it runs in, then try again.")
        return 1
    AXDaemonClient(auto_spawn=False).stop_daemon()  # one that Terminal started would work with Terminal's permission
    if not agent_v2.Antigravity(None).available():
        tell(trouble="Google's Antigravity CLI is missing. Install it, then sign in once with the account that has your AI plan.", link="https://antigravity.google/")
        return 1
    try:
        chrome_host.register()  # so that the extension in the person's Chrome finds this program
    except OSError as error:
        print(f"[chrome] not registered: {error}", file=sys.stderr, flush=True)
    port, panel_port = free_ports()
    tell(bridge=port, panel=panel_port)
    bridge = subprocess.Popen([sys.executable, str(ROOT / "plugin/server/bridge_daemon.py"), "--port", str(port)], cwd=ROOT, stdin=subprocess.DEVNULL, stdout=sys.stderr,
                              env={**os.environ, "BRIDGE_PORT": str(port), "HUD_PORT": str(panel_port), "PYTHONUNBUFFERED": "1"}, start_new_session=True)

    def end_with_the_app():
        while os.read(0, 1024):  # not sys.stdin, which would be locked when this program ends
            pass
        if bridge.poll() is None:
            bridge.send_signal(signal.SIGINT)
    threading.Thread(target=end_with_the_app, daemon=True).start()
    deadline = time.time() + 20
    while not in_use(port) and bridge.poll() is None and time.time() < deadline:
        time.sleep(0.1)
    if in_use(port):
        tell(ready=True)
    elif bridge.poll() is None:
        bridge.kill()
    try:
        bridge.wait()
    finally:
        AXDaemonClient(auto_spawn=False).stop_daemon()
    return 0


def same_app(one, other):
    try:
        return len({plistlib.loads((app / "Contents/Info.plist").read_bytes())["CFBundleIdentifier"] for app in (one, other)}) == 1
    except (OSError, KeyError, ValueError):
        return False


def install():
    """Build the app, put it where Spotlight and the Dock find it, and open it."""
    if line(says("xcode-select", "-p")[0] == 0, "Apple's command line tools", "Run: xcode-select --install") and build():
        before = Path.home() / "Applications" / APP.name
        place = Path("/Applications") / APP.name if os.access("/Applications", os.W_OK) else before
        place.parent.mkdir(exist_ok=True)
        for one in {place, before}:
            subprocess.run(["pkill", "-f", f"{one}/Contents/MacOS/MacAgent"], check=False)  # the copy from before this update
        deadline = time.time() + 10
        while running() and time.time() < deadline:  # its agent ends with it
            time.sleep(0.2)
        subprocess.run(["ditto", str(APP), str(place)], check=True)
        if place != before and before.exists() and same_app(before, place):
            shutil.rmtree(before)  # only the one that an earlier install put there
        shutil.rmtree(APP)  # or Spotlight would list the app twice
        subprocess.run(["open", str(place)], check=False)
        print(f"\nMac Agent is in {place.parent}. From now on, open it from there or with Spotlight. You can drag it to the Dock.")
        return 0
    return 1


def main():
    if "--serve" in sys.argv:
        return serve()
    if "--app" in sys.argv:
        return install()
    only_check, typed = "--check" in sys.argv, "--type" in sys.argv
    if sys.platform == "darwin" and not running():
        AXDaemonClient(auto_spawn=False).stop_daemon()  # one from before an update may still be running, with the old code
    works, calculator, compiler = check()
    if only_check:
        return 0 if works else 1
    if works and "--tasks" in sys.argv:
        return subprocess.run([sys.executable, str(ROOT / "tests/real_tasks.py"), *sys.argv[sys.argv.index("--tasks") + 1:]]).returncode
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
