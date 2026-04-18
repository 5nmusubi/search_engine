# Circuit Breaker and Resilience Patterns

## Overview

Resilience patterns are essential for building fault-tolerant distributed systems.
The Circuit Breaker pattern prevents cascading failures by wrapping calls to
external services in a stateful proxy that monitors failure rates.

## Circuit Breaker States

The Circuit Breaker operates in three states:

### Closed State (Normal Operation)

In the closed state, all requests pass through normally. The circuit breaker
monitors the failure rate using a sliding window counter. When the failure
threshold is exceeded (typically 50% failure rate over 10 requests), the
circuit transitions to the Open state.

| Parameter | Default | Description |
|-----------|---------|-------------|
| failure_threshold | 0.5 | Ratio of failures to total requests |
| sliding_window_size | 10 | Number of requests in the evaluation window |
| slow_call_duration | 2000ms | Threshold for slow call detection |
| slow_call_rate_threshold | 0.8 | Ratio of slow calls triggering open |

### Open State (Rejecting Requests)

When open, all requests are immediately rejected with a `CircuitBreakerOpenException`.
This prevents the failing service from being overwhelmed and gives it time to recover.
After a configurable wait duration (typically 30-60 seconds), the circuit transitions
to Half-Open.

### Half-Open State (Testing Recovery)

In the half-open state, a limited number of probe requests are allowed through.
If these succeed, the circuit returns to Closed. If they fail, it returns to Open.

## Bulkhead Pattern

The Bulkhead pattern isolates different parts of a system to prevent a failure
in one component from affecting others. Named after the watertight compartments
in a ship's hull.

### Thread Pool Bulkhead

Each service call gets its own thread pool with a maximum size. When the pool
is exhausted, additional requests are queued or rejected. This prevents one
slow service from consuming all available threads.

```
Service A → ThreadPool(maxSize=10, queueSize=20)
Service B → ThreadPool(maxSize=5, queueSize=10)
Service C → ThreadPool(maxSize=15, queueSize=30)
```

### Semaphore Bulkhead

A lighter-weight alternative using semaphores instead of dedicated thread pools.
Limits the number of concurrent calls to a service without the overhead of
managing separate thread pools.

## Retry with Exponential Backoff

The retry pattern automatically retries failed operations with increasing delays.
Exponential backoff prevents thundering herd problems by spreading retry attempts
over time.

### Retry Configuration

| Strategy | Formula | Use Case |
|----------|---------|----------|
| Fixed delay | `delay = base` | Simple idempotent operations |
| Exponential backoff | `delay = base × 2^attempt` | Network calls, API requests |
| Exponential with jitter | `delay = random(0, base × 2^attempt)` | High-concurrency systems |
| Decorrelated jitter | `delay = random(base, prev_delay × 3)` | AWS recommended approach |

### Idempotency Keys

For retry safety, operations must be idempotent. Use idempotency keys to ensure
that retried requests produce the same result as the original:

```
POST /payments
Idempotency-Key: 550e8400-e29b-41d4-a716-446655440000
Content-Type: application/json

{
  "amount": 1000,
  "currency": "USD",
  "recipient": "merchant_123"
}
```

The server stores the idempotency key with the response. If the same key is
received again, the stored response is returned without re-executing the operation.

## Timeout Pattern

Every external call must have a timeout. Without timeouts, a hanging service
can block threads indefinitely, leading to resource exhaustion and cascading
failures across the entire system.

### Timeout Hierarchy

```
Client Request (30s total)
  └── API Gateway (25s)
      └── Service A (10s)
          ├── Database Query (5s)
          └── Cache Lookup (1s)
      └── Service B (15s)
          └── External API (10s)
```

## Rate Limiting

Rate limiting protects services from being overwhelmed by too many requests.
Common algorithms include:

### Token Bucket Algorithm

Tokens are added to a bucket at a fixed rate. Each request consumes one token.
When the bucket is empty, requests are throttled. This allows burst traffic
up to the bucket capacity while maintaining a steady-state rate limit.

### Sliding Window Log

Maintains a log of request timestamps. For each new request, count the number
of requests in the current window. More accurate than fixed windows but requires
more memory.

## Fallback Pattern

When a service call fails, provide a degraded but functional response. Fallback
strategies include:

- **Cache fallback**: Return the last known good response from cache
- **Default value**: Return a reasonable default (e.g., empty list, default config)
- **Alternative service**: Route to a backup service or read replica
- **Graceful degradation**: Disable non-essential features while maintaining core functionality

## Health Check Endpoints

### Liveness Probe

Indicates whether the application is running. A failed liveness probe causes
the container orchestrator to restart the container.

```
GET /healthz
200 OK {"status": "alive"}
```

### Readiness Probe

Indicates whether the application is ready to accept traffic. A failed readiness
probe removes the pod from the service's load balancer.

```
GET /readyz
200 OK {"status": "ready", "checks": {"database": "up", "cache": "up"}}
503 Service Unavailable {"status": "not_ready", "checks": {"database": "down"}}
```

### Startup Probe

Used for applications with long initialization times. Prevents liveness probes
from killing the container before it has finished starting up.

## Dead Letter Queue (DLQ)

Messages that cannot be processed after a configurable number of attempts are
moved to a Dead Letter Queue for later analysis and reprocessing. This prevents
poison messages from blocking the main processing queue.

### DLQ Processing Strategy

1. Monitor DLQ depth with alerting (CloudWatch, Prometheus)
2. Investigate root cause of failures
3. Fix the processing logic or data format
4. Replay messages from DLQ to the main queue
5. Implement automated retry policies for transient failures
