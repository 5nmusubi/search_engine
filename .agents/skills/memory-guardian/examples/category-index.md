# Debugging Findings

_Updated 2026-03-20 14:30_

## Quick Reference

_If these answer your question, stop here._

- **Postgres container not ready in CI** (docker) — Test runner starts before DB. Add depends_on with condition: service_healthy.
- **Bridge network DNS resolution** (docker) — Default bridge can't resolve service names. Use a custom network.

## Topics

| Topic | Entries | Latest |
|-------|---------|--------|
| [docker](docker.md) | 2 | 2026-03-20 |
| [general](general.md) | 0 | — |

_Total: 2_
