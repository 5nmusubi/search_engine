# Docker

### Postgres container not ready in CI — 2026-03-15

**Context:** CI pipeline failures — tests started before DB accepted connections.
**Finding:** The test runner starts before the Postgres container finishes
initializing. Fix: add `depends_on` with `condition: service_healthy` and
a healthcheck on port 5432 in `docker-compose.yml`. The healthcheck should
use `pg_isready -U postgres` with interval 2s and retries 10.
**Tags:** docker, postgres, ci, healthcheck

### Bridge network DNS resolution — 2026-03-20

**Context:** Container-to-container calls failing with ECONNREFUSED.
**Finding:** When using the default bridge network, containers cannot
resolve each other by service name. Fix: define a custom network in
docker-compose.yml and attach both services to it. The custom network
enables automatic DNS resolution using service names as hostnames.
**Tags:** docker, networking, dns, docker-compose
