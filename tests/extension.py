"""Mac Agent's extension in a Chrome with a tab of somebody else's: it works in a tab of its own without being asked, finds its tab
again after a restart of Mac Agent, and can't reach any other tab. Needs Chrome or Chromium that takes an extension on the command line.

    python3 tests/extension.py
"""
import faulthandler
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "src"), str(ROOT / "src/agent")]
folder = tempfile.mkdtemp()
os.environ["MAC_AGENT_CHROME_LINK"] = folder + "/link"
import agent_v2  # noqa: E402
import chrome_host  # noqa: E402
import own_chrome  # noqa: E402
import web  # noqa: E402

CHROME = os.environ.get("MAC_AGENT_TEST_CHROME") or own_chrome.CHROME


def connected(tab, seconds=20):
    until = time.time() + seconds
    while not tab.connect():
        assert time.time() < until, "the extension did not connect"
        time.sleep(0.2)


def main():
    faulthandler.dump_traceback_later(100, exit=True)
    chrome_host.register(Path(folder))
    chrome = subprocess.Popen([CHROME, "--headless=new", "--no-first-run", f"--user-data-dir={folder}", f"--load-extension={ROOT / 'chrome-extension'}",
                               "--disable-features=DisableLoadExtensionCommandLineSwitch", own_chrome.page("Private")]
                              + (["--no-sandbox"] if os.name == "posix" and os.geteuid() == 0 else []), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    tools = agent_v2.Tools()
    try:
        web.OwnTab.FILE = Path(folder, "nowhere", "nothing")
        connected(tools.own_tab)
        asked = []
        tools.waiting = asked.append
        address = "http://127.0.0.1:%d" % own_chrome.site().server_port
        for title, path in (("Links", "/"), ("Paint", "/paint")):
            tools.open_url(address + path)
            time.sleep(0.5)
            seen = tools.look()
            assert title in seen["title"] and "Private" not in json.dumps(seen), seen
        assert tools.own_tab.process() == chrome.pid, (tools.own_tab.process(), chrome.pid)
        assert len(tools.own_tab.send("Target.getTargets")["targetInfos"]) == 1, "it can see the tabs of the person"
        for method, given in (("Target.attachToTarget", {"targetId": "1234"}), ("Browser.close", {}), ("Storage.getCookies", {})):
            try:
                tools.own_tab.send(method, **given)
                raise AssertionError(f"{method} was allowed")
            except web.ChromeError:
                pass
        own_chrome.a_file(tools, address)
        own_chrome.behind_another_tab(tools, address)
        tools.close()  # Mac Agent is started again, and nobody is asked
        time.sleep(0.5)
        tools = agent_v2.Tools()
        tools.waiting = asked.append
        connected(tools.own_tab)
        tools.open_url(address + "/")
        time.sleep(0.5)
        assert "Links" in tools.look()["title"] and not asked, asked
        print("OK: the extension works in tabs of its own, also after a restart, and asks nobody")
    finally:
        tools.close()
        chrome.terminate()
        chrome.wait(10)
        shutil.rmtree(folder, ignore_errors=True)


main()
