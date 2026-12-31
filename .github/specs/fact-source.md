# linkedin.asisaga.com · The LinkedIn fact source (`boardroom/0.4`)

Repository: **linkedin.asisaga.com**. Possibility, cascaded from the whitepaper (ASISaga/architect-agent `whitepaper/boardroom-whitepaper.md`, §2.6, §7.3, §13). The repository's `repository.md` is its What's So, written by its Copilot from the code; this file wins where they differ.

This repository is an MCP server: a market intelligence fact source that the Boardroom reads. It is not an agent, runs no orchestration and has no Azure Functions workflow scaffolding of its own beyond hosting the server.

---

## 1. Role

| Req | Requirement |
|---|---|
| LNK5-1 | The server exposes LinkedIn's data as MCP tools that return typed values. Its one reader is the ingest runner (aos-kernel, business-agent `events-and-facts.md` BUS-17), which calls it on a schedule through the company's fact-source mapping (business-agent `events-and-facts.md` §4). It serves `market` facts (competitor facts with a typed value), from which the ingest runner raises events such as `market.competitor.signal` for the CMO (whitepaper §2.6, §7.3). |
| LNK5-2 | It raises no event and publishes nothing on Service Bus: thresholds, events and routing are the ingest runner's and business-agent's (BUS5-4). It writes nothing to the Mind. |
| LNK5-3 | For the MVP every tool is read-only: no tool creates, changes or deletes anything in LinkedIn (whitepaper §13). Its credential holds read access only (business-agent `business-language.md` §7.4). |
| LNK5-4 | Each returned value carries the source's own id for the record, its unit or currency and the time it was true, so the ingest runner can map it to one canonical fact (BUS-13). A value it can't type is returned as missing, never as text in a number field. |
| LNK5-5 | It depends on no retired repository: not `aos-client-sdk`, not `aos-dispatcher`, not `realm-of-agents` (whitepaper §7.1). |

## 2. Vectors

| ID | Given | Expected |
|---|---|---|
| V-LNK5-1 | The ingest runner calls a mapped tool | Typed values with source id, unit and time; nothing written anywhere |
| V-LNK5-2 | Any tool that would write to LinkedIn | Not offered in the MVP tool list |
