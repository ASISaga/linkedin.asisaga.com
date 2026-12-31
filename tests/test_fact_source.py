"""Contract tests for the LinkedIn read-only fact source."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastmcp import Client

from linkedin_mcp_server.exceptions import AuthenticationError
from linkedin_mcp_server.server import create_linkedin_mcp_server
from linkedin_mcp_server.tools import facts

URN = "urn:li:organization:123"
START = 1704067200000
END = 1704153600000


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> Mock:
    """Provide an isolated read-only LinkedIn client."""
    manager = Mock()
    manager.introspect_token.return_value = {
        "active": True,
        "scope": "r_organization_social",
    }
    manager.get_access_token.return_value = "test-token"
    manager.get_restli_client.return_value.finder.return_value = SimpleNamespace(
        status_code=200,
        elements=[
            {
                "organizationalEntity": URN,
                "timeRange": {"start": START, "end": END},
                "followerGains": {"organicFollowerGain": 12, "paidFollowerGain": 3},
            }
        ],
    )
    monkeypatch.setattr(facts, "get_oauth_manager", lambda: manager)
    return manager


@pytest.mark.asyncio
async def test_lnk5_1_typed_market_facts_over_mcp(api: Mock) -> None:
    async with Client(create_linkedin_mcp_server()) as client:
        result = await client.call_tool(
            "get_organization_follower_facts",
            {"organization_urn": URN, "start": START, "end": END},
        )
    payload = json.loads(result.content[0].text)
    assert [fact["value"] for fact in payload] == [12, 3]
    assert all(fact["source_id"] == URN and fact["unit"] == "count" for fact in payload)
    assert all(fact["interval_start"] == "2024-01-01T00:00:00Z" for fact in payload)
    assert all(fact["observed_at"] == "2024-01-02T00:00:00Z" for fact in payload)
    api.get_restli_client.return_value.finder.assert_called_once()
    query = api.get_restli_client.return_value.finder.call_args.kwargs["query_params"]
    assert query["timeIntervals.timeRange.start"] == START
    assert query["timeIntervals.timeRange.end"] == END
    assert query["timeIntervals.timeGranularityType"] == "DAY"


@pytest.mark.asyncio
async def test_lnk5_2_no_publishing_or_linkedin_writes(api: Mock) -> None:
    async with Client(create_linkedin_mcp_server()) as client:
        await client.call_tool(
            "get_organization_follower_facts",
            {"organization_urn": URN, "start": START, "end": END},
        )
    client_api = api.get_restli_client.return_value
    assert [call[0] for call in client_api.method_calls] == ["finder"]
    import function_app

    assert "mcp_service_bus" not in {
        function.get_function_name() for function in function_app.app.get_functions()
    }


@pytest.mark.asyncio
async def test_lnk5_3_only_read_tool_is_offered() -> None:
    async with Client(create_linkedin_mcp_server()) as client:
        tools = await client.list_tools()
    assert [tool.name for tool in tools] == ["get_organization_follower_facts"]


@pytest.mark.parametrize(
    "scope", ["w_member_social", "", "r_organization_social w_member_social", None]
)
def test_lnk5_3_rejects_non_read_only_credentials(api: Mock, scope: str | None) -> None:
    api.introspect_token.return_value["scope"] = scope
    with pytest.raises(AuthenticationError):
        facts._read_follower_facts(URN, START, END)
    api.get_restli_client.assert_not_called()


def test_lnk5_4_missing_numbers_and_unverifiable_records(api: Mock) -> None:
    records = api.get_restli_client.return_value.finder.return_value.elements
    records[0]["followerGains"] = {
        "organicFollowerGain": "12",
        "paidFollowerGain": True,
    }
    records.append(
        {"organizationalEntity": URN, "followerGains": {"organicFollowerGain": 1}}
    )
    records.append(
        {
            "organizationalEntity": "urn:li:organization:999",
            "timeRange": {"end": END},
            "followerGains": {},
        }
    )
    result = facts._read_follower_facts(URN, START, END)
    assert [fact.value for fact in result] == [None, None]
    assert len(result) == 2


def test_follower_facts_fetch_all_reported_pages(api: Mock) -> None:
    finder = api.get_restli_client.return_value.finder
    record = finder.return_value.elements[0]
    finder.side_effect = [
        SimpleNamespace(
            status_code=200, elements=[record], paging=SimpleNamespace(total=2)
        ),
        SimpleNamespace(
            status_code=200,
            elements=[{**record, "followerGains": {"organicFollowerGain": -1}}],
            paging=SimpleNamespace(total=2),
        ),
    ]
    result = facts._read_follower_facts(URN, START, END)
    assert [fact.value for fact in result] == [12, 3, -1, None]
    assert [call.kwargs["query_params"]["start"] for call in finder.call_args_list] == [
        0,
        1,
    ]


def test_lnk5_5_no_retired_dependencies() -> None:
    import tomllib

    root = Path(__file__).resolve().parents[1]
    project = tomllib.loads((root / "pyproject.toml").read_text())
    dependencies = " ".join(project["project"]["dependencies"]).lower()
    for name in ("aos-client-sdk", "aos-dispatcher", "realm-of-agents"):
        assert name not in dependencies


@pytest.mark.asyncio
async def test_azure_dispatch_lists_and_calls_the_same_fact_tool(api: Mock) -> None:
    import function_app

    listing = await function_app._dispatch(
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    )
    assert [tool["name"] for tool in listing["result"]["tools"]] == [
        "get_organization_follower_facts"
    ]
    call = await function_app._dispatch(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "get_organization_follower_facts",
                    "arguments": {
                        "organization_urn": URN,
                        "start": START,
                        "end": END,
                    },
                },
            }
        )
    )
    assert json.loads(call["result"]["content"][0]["text"])[0]["value"] == 12
