# LinkedIn MCP Server Repository Specification

**Version**: 2.0.0
**Status**: Active
**Last Updated**: 2026-12-31

## Overview

This repository hosts a read-only LinkedIn MCP fact source for the Boardroom
ingest runner. It does not implement scheduling, fact mapping, event generation,
or agent orchestration. The requirements are defined by
[fact-source.md](fact-source.md).

## Scope and implementation

| Component | Current implementation |
|---|---|
| MCP server | `linkedin_mcp_server/server.py`, `mcp_platform/server.py`, FastMCP |
| Market facts | `linkedin_mcp_server/tools/facts.py`: daily organization follower gains |
| Credentials | `linkedin_mcp_server/linkedin_auth.py`: LinkedIn OAuth client and token introspection |
| Hosting | CLI (`linkedin_mcp_server/cli_main.py`) and Azure Functions HTTP (`function_app.py`) |
| Infrastructure | `azure/bicep/`: Functions, storage, and monitoring |
| Validation | `tests/test_fact_source.py` (pytest), Ruff and pre-commit |

The old tool modules remain in the tree but are **not registered** by the MCP
server. The active server exposes only `get_organization_follower_facts`.

## Requirement states

| Requirement | State in this repository |
|---|---|
| LNK5-1 | Implemented for daily organic and paid follower gains, using LinkedIn's organization follower statistics API. Availability depends on LinkedIn's permission and organization access restrictions; arbitrary competitor access is not guaranteed. The ingest runner owns scheduling and mapping. |
| LNK5-2 | Implemented: the registered tool reads LinkedIn and returns facts; it does not publish events, use Service Bus, or write to the Mind. The Azure host has no Service Bus trigger or provisioned queue. |
| LNK5-3 | Implemented: only the fact tool is registered. Token introspection requires an active token whose only scope is `r_organization_social`; write-scoped or unverifiable tokens are rejected. The operator provisions the token outside the server. |
| LNK5-4 | Implemented for returned follower facts: organization URN, metric, integer or null value, count unit, and source interval start and exclusive end in UTC. Records without a matching source ID or valid interval are omitted. |
| LNK5-5 | Implemented: project dependencies do not include `aos-client-sdk`, `aos-dispatcher`, or `realm-of-agents`. |
| V-LNK5-1 | Covered by MCP and Azure dispatch tests using a mocked LinkedIn client. |
| V-LNK5-2 | Covered by a test of the actual MCP tool list. |

## Tool contract

`get_organization_follower_facts(organization_urn, start, end)` accepts a
LinkedIn organization URN and an increasing range of Unix milliseconds.
Each returned fact identifies an organic or paid follower gain for a daily
interval. `observed_at` is the exclusive interval end reported by LinkedIn, not the
ingestion time. Invalid numeric values become null; records without usable
provenance are not returned. LinkedIn may deny access or return no records.

## Validation

```bash
pytest tests/test_fact_source.py -v
ruff check linkedin_mcp_server/tools/facts.py tests/test_fact_source.py
```

Tests mock the LinkedIn API and do not establish that a real tenant has the
necessary permissions. LinkedIn's token introspection and follower statistics
endpoints must be available to the provisioned application.

## References

- [Fact source requirements](fact-source.md)
- [LinkedIn permissions setup](../../LINKEDIN_PERMISSIONS_SETUP.md)
- [Agent framework](agent-intelligence-framework.md)
