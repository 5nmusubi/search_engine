# Observability and Distributed Tracing with OpenTelemetry

## Three Pillars of Observability

### Metrics (Aggregated Numeric Data)

Time-series data that represents the health of a system. Key metric types:

| Type | Description | Example |
|------|-------------|---------|
| Counter | Monotonically increasing value | request_count, error_count |
| Gauge | Current value that can go up or down | active_connections, queue_depth |
| Histogram | Distribution of values in buckets | request_duration, response_size |
| Summary | Similar to histogram with quantile calculation | P50, P95, P99 latencies |

### Logs (Structured Event Records)

Structured log format for machine parsing:

```json
{
  "timestamp": "2025-03-15T10:30:45.123Z",
  "level": "ERROR",
  "service": "order-service",
  "trace_id": "abc123def456",
  "span_id": "span789",
  "message": "Failed to process payment",
  "error": {
    "type": "PaymentGatewayTimeout",
    "message": "Connection timed out after 5000ms"
  },
  "context": {
    "order_id": "ord_12345",
    "amount": 99.99,
    "currency": "USD"
  }
}
```

### Traces (Request Flow Across Services)

A trace represents the complete journey of a request through the system.
Each trace contains multiple spans, where each span represents a unit of
work (HTTP call, database query, message publish).

## OpenTelemetry Collector Pipeline

### Collector Configuration

```yaml
receivers:
  otlp:
    protocols:
      grpc:
        endpoint: 0.0.0.0:4317
      http:
        endpoint: 0.0.0.0:4318

processors:
  batch:
    send_batch_size: 1024
    timeout: 5s
  memory_limiter:
    check_interval: 1s
    limit_mib: 512
    spike_limit_mib: 128
  resourcedetection:
    detectors: [env, gcp, aws, azure]
    timeout: 5s

exporters:
  otlp:
    endpoint: tempo.monitoring:4317
  prometheus:
    endpoint: 0.0.0.0:8889

service:
  pipelines:
    traces:
      receivers: [otlp]
      processors: [memory_limiter, batch]
      exporters: [otlp]
    metrics:
      receivers: [otlp]
      processors: [memory_limiter, batch]
      exporters: [prometheus]
```

## Sampling Strategies

### Head-Based Sampling

Decision made at trace start. Simple but may miss important errors.

### Tail-Based Sampling

Decision made after trace completes. Can sample based on:
- Error status
- High latency (> P99)
- Specific service involvement
- Custom attributes

Tail-based sampling requires buffering complete traces in memory before
making a decision, which increases memory consumption significantly.

### Adaptive Sampling

Dynamically adjust sampling rate based on traffic volume. During low
traffic, sample 100%. During peak, reduce to maintain a constant
number of sampled traces per second.

## Baggage Propagation

OpenTelemetry Baggage propagates key-value pairs across service boundaries.
Use for tenant ID, feature flags, or correlation IDs:

```python
from opentelemetry import baggage
from opentelemetry.context import attach

ctx = baggage.set_baggage("tenant.id", "acme-corp")
attach(ctx)
# All downstream services receive tenant.id in headers
```

## Trace-Based SLIs and Error Budget

### SLI Definition

```
Availability SLI = (successful requests) / (total requests)
Latency SLI = (requests < 500ms) / (total requests)
```

### Error Budget Calculation

```
SLO = 99.9% availability
Error Budget = 1 - SLO = 0.1%

Monthly Error Budget:
  Total minutes = 30 × 24 × 60 = 43,200
  Error budget = 43,200 × 0.001 = 43.2 minutes of downtime

Burn Rate Alert:
  If error budget consumption > 2% in 1 hour → Page on-call
  If error budget consumption > 5% in 6 hours → Create incident
  If error budget consumption > 10% in 24 hours → Reduce deployments
```

## Resource Detection

OpenTelemetry resource detection automatically enriches telemetry with
environment metadata:

| Detector | Attributes Added |
|----------|-----------------|
| env | OTEL_RESOURCE_ATTRIBUTES from env var |
| gcp | cloud.provider, cloud.region, host.id |
| aws | cloud.provider, cloud.region, host.id, cloud.account.id |
| azure | cloud.provider, cloud.region, host.id |
| container | container.name, container.id, container.runtime |
| k8s | k8s.pod.name, k8s.namespace.name, k8s.node.name |
