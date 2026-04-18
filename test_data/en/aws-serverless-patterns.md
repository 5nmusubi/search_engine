# AWS Serverless Architecture Patterns

## Lambda Function Patterns

### Event-Driven Processing

Lambda functions triggered by various AWS event sources:

| Trigger | Use Case | Configuration |
|---------|----------|---------------|
| API Gateway | REST/HTTP APIs | Synchronous invocation |
| SQS | Async message processing | Batch size: 10, visibility timeout |
| SNS | Fan-out notifications | Multiple subscribers per topic |
| S3 | File processing | Object created/deleted events |
| DynamoDB Streams | Change data capture | Stream view type: NEW_AND_OLD_IMAGES |
| EventBridge | Scheduled tasks, cross-account | Cron expressions, rules |
| Kinesis | Real-time streaming | Batch window: 60s, parallelization |

### Step Functions for Workflow Orchestration

```json
{
  "StartAt": "ValidateOrder",
  "States": {
    "ValidateOrder": {
      "Type": "Task",
      "Resource": "arn:aws:lambda:us-east-1:123:function:validate",
      "Next": "ProcessPayment",
      "Retry": [{
        "ErrorEquals": ["TransientError"],
        "IntervalSeconds": 2,
        "MaxAttempts": 3,
        "BackoffRate": 2.0
      }],
      "Catch": [{
        "ErrorEquals": ["ValidationError"],
        "Next": "NotifyFailure"
      }]
    },
    "ProcessPayment": {
      "Type": "Task",
      "Resource": "arn:aws:lambda:us-east-1:123:function:payment",
      "Next": "FulfillOrder"
    },
    "FulfillOrder": {
      "Type": "Task",
      "Resource": "arn:aws:lambda:us-east-1:123:function:fulfill",
      "End": true
    },
    "NotifyFailure": {
      "Type": "Task",
      "Resource": "arn:aws:lambda:us-east-1:123:function:notify",
      "End": true
    }
  }
}
```

## DynamoDB Design Patterns

### Single Table Design

Store multiple entity types in a single table using composite keys:

| PK | SK | Entity | Data |
|----|-----|--------|------|
| CUSTOMER#123 | PROFILE | Customer | {name, email, ...} |
| CUSTOMER#123 | ORDER#456 | Order | {total, status, ...} |
| CUSTOMER#123 | ORDER#789 | Order | {total, status, ...} |
| ORDER#456 | ITEM#1 | OrderItem | {product, qty, price} |
| ORDER#456 | ITEM#2 | OrderItem | {product, qty, price} |

### Global Secondary Index (GSI) Overloading

Use generic GSI key names (GSI1PK, GSI1SK) and store different access
patterns in the same index:

| GSI1PK | GSI1SK | Access Pattern |
|--------|--------|---------------|
| STATUS#pending | 2025-03-15 | Orders by status + date |
| REGION#us-east | CUSTOMER#123 | Customers by region |
| PRODUCT#widget | ORDER#456 | Orders by product |

## CloudFormation vs CDK vs Terraform

| Feature | CloudFormation | CDK | Terraform |
|---------|---------------|-----|-----------|
| Language | YAML/JSON | TypeScript, Python, Java | HCL |
| State management | AWS-managed | AWS-managed (via CFN) | S3 + DynamoDB |
| Multi-cloud | No | No | Yes |
| Drift detection | Yes | Via CFN | Yes |
| Import existing resources | Yes | Yes | Yes |
