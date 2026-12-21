from subprocess import CompletedProcess, TimeoutExpired
from unittest.mock import Mock

import pytest
from mac_graph import github_mcp as api

REPO = "computer-use-agent-macos"


async def test_registered_tool_uses_head_commit(monkeypatch):
    sha = "a" * 40
    get = Mock(side_effect=[dict(head=dict(sha=sha), draft=True, state="open", merged=False),
                            dict(total_count=2, check_runs=[dict(conclusion=None, status="queued")])])
    monkeypatch.setattr(api, "get", get)
    result = await api.server.call_tool("review_status", {"repo": REPO, "number": 1})
    assert result[1]["checks"] == {"queued": 1} and result[1]["truncated"]
    assert f"/commits/{sha}/" in get.call_args.args[0]


@pytest.mark.parametrize("repo,number", [("other", 1), (REPO, 0)])
def test_rejects_out_of_scope_inputs(repo, number, monkeypatch):
    get = Mock()
    monkeypatch.setattr(api, "get", get)
    with pytest.raises(ValueError):
        api.review_status(repo, number)
    get.assert_not_called()


def test_retries_timeout_and_gateway_failure(monkeypatch):
    run = Mock(side_effect=[TimeoutExpired("gh", 12), CompletedProcess([], 1, "", "HTTP 503"),
                            CompletedProcess([], 0, '{"ok":true}', "")])
    monkeypatch.setattr(api.subprocess, "run", run)
    monkeypatch.setattr(api.time, "sleep", Mock())
    assert api.get("repos/example") == {"ok": True}
    assert run.call_count == 3


def test_denial_does_not_retry_or_expose_stderr(monkeypatch):
    run = Mock(return_value=CompletedProcess([], 1, "", "HTTP 403 private detail"))
    monkeypatch.setattr(api.subprocess, "run", run)
    with pytest.raises(RuntimeError) as exc:
        api.get("repos/example")
    assert "private detail" not in str(exc.value)
    run.assert_called_once()


@pytest.mark.live
@pytest.mark.parametrize("repo", [REPO, "swami-vivekananda-bot"])
async def test_read_public_pull_request_over_stdio(repo):
    import sys
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    params = StdioServerParameters(command=sys.executable, args=["-m", "mac_graph.github_mcp"])
    async with stdio_client(params) as streams:
        async with ClientSession(*streams) as client:
            await client.initialize()
            result = await client.call_tool("review_status", {"repo": repo, "number": 1})
            assert not result.isError
            review = api.Review.model_validate_json(result.content[0].text)
            assert review.url == f"https://github.com/{api.OWNER}/{repo}/pull/1"
            assert len(review.revision) == 40
            assert sum(review.checks.values()) == min(review.total_checks, 100)
