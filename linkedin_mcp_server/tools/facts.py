"""Read-only LinkedIn market facts."""

import asyncio
from datetime import UTC, datetime
from typing import Literal

from fastmcp import FastMCP
from pydantic import BaseModel

from linkedin_mcp_server.exceptions import APIError, AuthenticationError
from linkedin_mcp_server.linkedin_auth import get_oauth_manager


class FollowerFact(BaseModel):
    """A LinkedIn organization follower count for a reported interval."""

    source_id: str
    metric: Literal["organic_followers", "paid_followers"]
    value: int | None
    unit: Literal["count"] = "count"
    observed_at: datetime


def _read_follower_facts(
    organization_urn: str, start: int, end: int
) -> list[FollowerFact]:
    manager = get_oauth_manager()
    token_info = manager.introspect_token()
    scopes = token_info.get("scope")
    if isinstance(scopes, str):
        scopes = scopes.split()
    if (
        not token_info.get("active")
        or not isinstance(scopes, (list, tuple))
        or not scopes
        or not set(scopes) <= {"r_organization_social"}
    ):
        raise AuthenticationError("An active read-only organization token is required")

    response = manager.get_restli_client().finder(
        resource_path="/organizationFollowerStatistics",
        finder_name="organizationalEntity",
        access_token=manager.get_access_token(),
        query_params={
            "organizationalEntity": organization_urn,
            "timeIntervals": {
                "timeRange": {"start": start, "end": end},
                "timeGranularityType": "DAY",
            },
        },
    )
    if response.status_code != 200:
        raise APIError(f"LinkedIn API returned status {response.status_code}")

    facts = []
    for record in response.elements:
        if (
            not isinstance(record, dict)
            or record.get("organizationalEntity") != organization_urn
        ):
            continue
        time_range = record.get("timeRange")
        counts = record.get("followerCounts")
        if not isinstance(time_range, dict) or not isinstance(counts, dict):
            continue
        timestamp = time_range.get("end")
        if type(timestamp) is not int or not start < timestamp <= end:
            continue
        try:
            observed_at = datetime.fromtimestamp(timestamp / 1000, tz=UTC)
        except (OverflowError, OSError, ValueError):
            continue
        for field, metric in (
            ("organicFollowerCount", "organic_followers"),
            ("paidFollowerCount", "paid_followers"),
        ):
            value = counts.get(field)
            if type(value) is not int or value < 0:
                value = None
            facts.append(
                FollowerFact(
                    source_id=organization_urn,
                    metric=metric,
                    value=value,
                    observed_at=observed_at,
                )
            )
    return facts


def register_fact_tools(mcp: FastMCP) -> None:
    """Register the read-only market fact tool."""

    @mcp.tool()
    async def get_organization_follower_facts(
        organization_urn: str, start: int, end: int
    ) -> list[FollowerFact]:
        """Read daily follower counts; start and end are Unix milliseconds."""
        prefix = "urn:li:organization:"
        if (
            not organization_urn.startswith(prefix)
            or not organization_urn[len(prefix) :].isdigit()
        ):
            raise ValueError("organization_urn must be a LinkedIn organization URN")
        if start < 0 or end <= start:
            raise ValueError(
                "start and end must be an increasing Unix millisecond range"
            )
        return await asyncio.to_thread(
            _read_follower_facts, organization_urn, start, end
        )
