"""Read-only LinkedIn market facts."""

import asyncio
from datetime import UTC, datetime
from typing import Literal

from fastmcp import FastMCP
from pydantic import BaseModel

from linkedin_mcp_server.exceptions import APIError, AuthenticationError
from linkedin_mcp_server.linkedin_auth import get_oauth_manager


class FollowerFact(BaseModel):
    """A LinkedIn organization follower gain for a reported interval."""

    source_id: str
    metric: Literal["organic_follower_gain", "paid_follower_gain"]
    value: int | None
    unit: Literal["count"] = "count"
    interval_start: datetime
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

    client = manager.get_restli_client()
    token = manager.get_access_token()
    offset = 0
    records = []
    while True:
        response = client.finder(
            resource_path="/organizationFollowerStatistics",
            finder_name="organizationalEntity",
            access_token=token,
            query_params={
                "organizationalEntity": organization_urn,
                "timeIntervals.timeRange.start": start,
                "timeIntervals.timeRange.end": end,
                "timeIntervals.timeGranularityType": "DAY",
                "start": offset,
                "count": 100,
            },
        )
        if response.status_code != 200:
            raise APIError(f"LinkedIn API returned status {response.status_code}")
        page = response.elements
        if offset and page and page == records[-len(page) :]:
            raise APIError("LinkedIn returned a repeated statistics page")
        records.extend(page)
        offset += len(page)
        paging = getattr(response, "paging", None)
        total = getattr(paging, "total", None)
        if not page and total is not None and offset < total:
            raise APIError("LinkedIn returned an incomplete statistics page")
        if (total is not None and offset >= total) or (
            total is None and len(page) < 100
        ):
            break
    facts = []
    for record in records:
        if (
            not isinstance(record, dict)
            or record.get("organizationalEntity") != organization_urn
        ):
            continue
        time_range = record.get("timeRange")
        counts = record.get("followerGains")
        if not isinstance(time_range, dict) or not isinstance(counts, dict):
            continue
        timestamp = time_range.get("end")
        interval_start = time_range.get("start")
        if (
            type(timestamp) is not int
            or type(interval_start) is not int
            or not start <= interval_start < timestamp <= end
        ):
            continue
        try:
            started_at = datetime.fromtimestamp(interval_start / 1000, tz=UTC)
            observed_at = datetime.fromtimestamp(timestamp / 1000, tz=UTC)
        except (OverflowError, OSError, ValueError):
            continue
        for field, metric in (
            ("organicFollowerGain", "organic_follower_gain"),
            ("paidFollowerGain", "paid_follower_gain"),
        ):
            value = counts.get(field)
            if type(value) is not int:
                value = None
            facts.append(
                FollowerFact(
                    source_id=organization_urn,
                    metric=metric,
                    value=value,
                    interval_start=started_at,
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
        """Read daily follower gains; start and end are Unix milliseconds."""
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
