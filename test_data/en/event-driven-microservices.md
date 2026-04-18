# Event-Driven Microservices Architecture

## Event Sourcing

Event Sourcing stores every state change as an immutable event in an append-only
event store. The current state is derived by replaying all events for an entity.

### Event Store Schema

| Column | Type | Description |
|--------|------|-------------|
| event_id | UUID | Unique event identifier |
| aggregate_id | UUID | Entity this event belongs to |
| aggregate_type | VARCHAR | Type of entity (Order, Payment) |
| event_type | VARCHAR | Type of event (OrderCreated, PaymentReceived) |
| event_data | JSONB | Event payload |
| metadata | JSONB | Correlation ID, causation ID, user ID |
| version | INTEGER | Optimistic concurrency version |
| created_at | TIMESTAMP | Event timestamp |

### CQRS (Command Query Responsibility Segregation)

Separate the write model (commands) from the read model (queries):

- **Command side**: Validates business rules, generates events, stores in event store
- **Query side**: Materializes events into read-optimized projections (denormalized views)
- **Eventual consistency**: Read model is updated asynchronously via event handlers

## Apache Kafka Architecture

### Topic Partitioning Strategy

| Strategy | Use Case | Key Selection |
|----------|----------|---------------|
| By entity ID | Order events | order_id |
| By tenant | Multi-tenant | tenant_id |
| By region | Geo-distributed | region_code |
| Round-robin | Load distribution | None (null key) |

### Consumer Group Patterns

```
Topic: order-events (6 partitions)

Consumer Group: order-processor
  Consumer 1 → Partitions 0, 1
  Consumer 2 → Partitions 2, 3
  Consumer 3 → Partitions 4, 5

Consumer Group: analytics-pipeline
  Consumer 1 → Partitions 0, 1, 2, 3, 4, 5
```

### Dead Letter Topic Pattern

```
order-events → order-processor
    ↓ (on failure after 3 retries)
order-events.DLT → dlq-processor
    ↓ (manual review)
order-events.DLT.retry → order-processor (reprocessing)
```

## Saga Pattern for Distributed Transactions

### Orchestration-based Saga

The saga orchestrator manages the sequence of local transactions across services:

```
1. OrderService.createOrder()     → OrderCreated
2. PaymentService.processPayment() → PaymentProcessed
3. InventoryService.reserveStock() → StockReserved
4. ShippingService.createShipment() → ShipmentCreated

Compensating transactions (on failure):
4'. ShippingService.cancelShipment()
3'. InventoryService.releaseStock()
2'. PaymentService.refundPayment()
1'. OrderService.cancelOrder()
```

### Choreography-based Saga

Each service listens for events and triggers the next step independently:

```
OrderService                    PaymentService
  │ OrderCreated ───────────────→ │
  │                               │ PaymentProcessed
  │                               │ ───────────→ InventoryService
  │                                               │ StockReserved
  │                                               │ ──────→ ShippingService
```

## Idempotent Event Processing

Every event consumer must be idempotent — processing the same event twice
must produce the same result. Strategies:

### Idempotency Key Table

```sql
CREATE TABLE processed_events (
    event_id UUID PRIMARY KEY,
    consumer_group VARCHAR(100) NOT NULL,
    processed_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(event_id, consumer_group)
);

-- Before processing:
INSERT INTO processed_events (event_id, consumer_group)
VALUES ($1, $2)
ON CONFLICT DO NOTHING
RETURNING event_id;
-- If no row returned, event was already processed — skip it
```

## Change Data Capture (CDC)

CDC captures row-level changes from database transaction logs and publishes
them as events. Debezium is the standard open-source CDC platform.

### Debezium Connector Configuration

```json
{
  "name": "postgres-connector",
  "config": {
    "connector.class": "io.debezium.connector.postgresql.PostgresConnector",
    "database.hostname": "db.example.com",
    "database.port": "5432",
    "database.user": "debezium",
    "database.dbname": "orders",
    "table.include.list": "public.orders,public.payments",
    "topic.prefix": "cdc",
    "plugin.name": "pgoutput",
    "slot.name": "debezium_slot",
    "publication.name": "debezium_publication"
  }
}
```

## Back Pressure and Flow Control

When consumers cannot keep up with producers, back pressure mechanisms
prevent resource exhaustion:

| Mechanism | Description | Implementation |
|-----------|-------------|----------------|
| Consumer lag monitoring | Track offset lag per partition | Kafka consumer metrics |
| Auto-scaling consumers | Scale consumer instances based on lag | KEDA, HPA with custom metrics |
| Producer rate limiting | Throttle producers when consumers are behind | Token bucket at producer |
| Buffering | Queue messages in durable storage | Kafka as buffer, SQS |
| Load shedding | Drop low-priority messages under pressure | Priority queues with TTL |
