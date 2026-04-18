# gRPC API Design and Protocol Buffers

## Protocol Buffer Definition

```protobuf
syntax = "proto3";

package order.v1;

import "google/protobuf/timestamp.proto";
import "google/protobuf/empty.proto";

service OrderService {
  // Create a new order
  rpc CreateOrder(CreateOrderRequest) returns (Order);

  // Get order by ID
  rpc GetOrder(GetOrderRequest) returns (Order);

  // List orders with pagination
  rpc ListOrders(ListOrdersRequest) returns (ListOrdersResponse);

  // Stream order status updates
  rpc WatchOrderStatus(WatchOrderStatusRequest) returns (stream OrderStatusUpdate);

  // Bidirectional streaming for real-time order processing
  rpc ProcessOrders(stream ProcessOrderRequest) returns (stream ProcessOrderResponse);
}

message Order {
  string order_id = 1;
  string customer_id = 2;
  repeated OrderItem items = 3;
  OrderStatus status = 4;
  google.protobuf.Timestamp created_at = 5;
  google.protobuf.Timestamp updated_at = 6;
  Money total_amount = 7;
}

message OrderItem {
  string product_id = 1;
  int32 quantity = 2;
  Money unit_price = 3;
}

message Money {
  string currency_code = 1;  // ISO 4217
  int64 units = 2;           // Whole units
  int32 nanos = 3;           // Nano units (10^-9)
}

enum OrderStatus {
  ORDER_STATUS_UNSPECIFIED = 0;
  ORDER_STATUS_PENDING = 1;
  ORDER_STATUS_CONFIRMED = 2;
  ORDER_STATUS_SHIPPED = 3;
  ORDER_STATUS_DELIVERED = 4;
  ORDER_STATUS_CANCELED = 5;
}
```

## API Versioning

### Package-based Versioning

```
api/
├── order/
│   ├── v1/
│   │   ├── order.proto
│   │   └── order_service.proto
│   └── v2/
│       ├── order.proto          # Breaking changes
│       └── order_service.proto
```

## Error Handling

```protobuf
import "google/rpc/status.proto";
import "google/rpc/error_details.proto";

// gRPC status codes mapping:
// INVALID_ARGUMENT (3)  → Validation errors
// NOT_FOUND (5)         → Resource not found
// ALREADY_EXISTS (6)    → Duplicate creation
// PERMISSION_DENIED (7) → Authorization failure
// RESOURCE_EXHAUSTED (8) → Rate limiting
// INTERNAL (13)         → Server errors
// UNAVAILABLE (14)      → Service temporarily unavailable
```

## Load Balancing for gRPC

gRPC uses HTTP/2 with long-lived connections, which breaks traditional
L4 (TCP) load balancing. Solutions:

| Approach | Description | Trade-offs |
|----------|-------------|------------|
| L7 proxy (Envoy) | Terminates HTTP/2, per-request LB | Higher latency, more resource usage |
| Client-side LB | Client discovers and balances across backends | More complex client logic |
| Lookaside LB | External LB service provides backend list | Additional infrastructure |
| Service mesh | Sidecar proxy handles LB transparently | Per-pod overhead |
