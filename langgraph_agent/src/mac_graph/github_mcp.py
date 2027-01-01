"""Separate read-only MCP server for a preconfigured list of GitHub repositories."""
import json
import re
import subprocess
import time
from collections import Counter
from typing import Literal

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

server = FastMCP("GitHub review status")
Repo = Literal["computer-use-agent-macos", "swami-vivekananda-bot"]
OWNER = "404-GeniusNotFound"


class Review(BaseModel):
    url: str
    revision: str
    state: str
    draft: bool
    checks: dict[str, int]
    total_checks: int
    truncated: bool


def get(path: str) -> dict:
    """Keep auth in gh. Never return raw responses, headers or stderr on errors."""
    for attempt in range(3):
        try:
            result = subprocess.run(
                ["gh", "api", "--hostname", "github.com", "--method", "GET", path],
                capture_output=True, text=True, timeout=12, stdin=subprocess.DEVNULL,
            )
        except subprocess.TimeoutExpired:
            pass
        except OSError:
            raise RuntimeError("GitHub CLI unavailable") from None
        else:
            if not result.returncode:
                try:
                    return json.loads(result.stdout)
                except ValueError:
                    raise RuntimeError("Invalid GitHub response") from None
            if not re.search(r"HTTP (502|503|504)\b", result.stderr):
                raise RuntimeError("GitHub read failed. Check access, rate limit and PR number.")
        if attempt < 2:
            time.sleep(0.5 * 2**attempt)
    raise RuntimeError("GitHub unavailable after three attempts")


@server.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
def review_status(repo: Repo, number: int = Field(gt=0, le=2147483647)) -> Review:
    """Read PR state and latest check-run counts for its exact head commit. No merge decision."""
    if repo not in ("computer-use-agent-macos", "swami-vivekananda-bot") or type(number) is not int or number < 1:
        raise ValueError("Invalid repository or pull request number")
    root = f"repos/{OWNER}/{repo}"
    pr = get(f"{root}/pulls/{number}")
    sha = pr["head"]["sha"]
    if not re.fullmatch("[0-9a-f]{40}", sha):
        raise ValueError("Invalid head revision")
    data = get(f"{root}/commits/{sha}/check-runs?filter=latest&per_page=100")
    runs = data["check_runs"]
    return Review(url=f"https://github.com/{OWNER}/{repo}/pull/{number}", revision=sha,
                  state="merged" if pr["merged"] else pr["state"], draft=pr["draft"],
                  checks=Counter(run["conclusion"] or run["status"] for run in runs),
                  total_checks=data["total_count"], truncated=len(runs) < data["total_count"])


if __name__ == "__main__":
    server.run(transport="stdio")
