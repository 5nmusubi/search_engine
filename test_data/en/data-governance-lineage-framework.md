# Data Governance, Lineage, and Quality Framework

## Data Governance Pillars

### Data Catalog and Discovery

A data catalog provides a searchable inventory of all data assets in the
organization. Key components:

- **Business glossary**: Standardized definitions for business terms
- **Technical metadata**: Schema, data types, storage location, refresh frequency
- **Data lineage**: Upstream sources and downstream consumers
- **Data quality scores**: Automated quality metrics per dataset
- **Access policies**: Who can read, write, or administer each dataset

### Data Classification

| Classification | Description | Examples | Controls |
|---------------|-------------|----------|----------|
| Public | No restrictions | Marketing materials, docs | None required |
| Internal | Organization only | Revenue reports, roadmaps | Auth required |
| Confidential | Need-to-know basis | Customer PII, financials | Encryption + RBAC |
| Restricted | Regulatory protected | PHI, PCI, GDPR data | Encryption + audit + DLP |

### Master Data Management (MDM)

MDM ensures a single source of truth for critical business entities
(customers, products, locations). Approaches:

- **Registry**: MDM system references source data without copying
- **Consolidation**: MDM system aggregates data from sources into golden records
- **Coexistence**: Bidirectional sync between MDM and source systems
- **Centralized**: MDM system is the authoritative source; all changes go through it

## Data Lineage

### Column-Level Lineage

Track data transformations at the column level, not just table level.
This enables impact analysis: "If I change the definition of `revenue`,
which dashboards are affected?"

```
source_db.orders.total_amount
    ↓ (SUM, GROUP BY date)
staging.daily_revenue.revenue
    ↓ (JOIN with exchange_rates)
warehouse.revenue_usd.revenue_usd
    ↓ (WINDOW SUM, 7-day rolling)
analytics.revenue_trend.rolling_7d_revenue
    ↓ (Tableau dashboard)
executive_dashboard.Revenue Trend Chart
```

### Lineage Implementation with dbt

dbt (data build tool) automatically generates lineage from SQL references:

```sql
-- models/staging/stg_orders.sql
SELECT
    order_id,
    customer_id,
    order_date,
    total_amount,
    CASE
        WHEN status = 'completed' THEN 'delivered'
        WHEN status = 'pending' THEN 'processing'
        ELSE status
    END AS normalized_status
FROM {{ source('raw', 'orders') }}
WHERE order_date >= '2024-01-01'
```

## Data Quality

### dbt Tests

#### Generic Tests (Built-in)

```yaml
models:
  - name: stg_orders
    columns:
      - name: order_id
        tests:
          - unique
          - not_null
      - name: total_amount
        tests:
          - not_null
          - dbt_utils.accepted_range:
              min_value: 0
              max_value: 1000000
      - name: status
        tests:
          - accepted_values:
              values: ['delivered', 'processing', 'canceled', 'refunded']
```

#### Singular Tests (Custom SQL)

```sql
-- tests/assert_positive_revenue.sql
-- This is a singular test: it fails if any rows are returned
SELECT
    date,
    revenue
FROM {{ ref('daily_revenue') }}
WHERE revenue < 0
  AND date >= CURRENT_DATE - INTERVAL '30 days'
```

### Statistical Data Quality

#### KS Test (Kolmogorov-Smirnov)

Compare the distribution of a numeric column against its historical baseline.
If the KS statistic exceeds the critical value (p < 0.05), the distribution
has shifted significantly — indicating a data quality issue.

### Data Freshness Monitoring

Track the age of data in each table. Alert when data exceeds its expected
refresh interval:

| Table | Expected Refresh | Alert Threshold |
|-------|-----------------|-----------------|
| orders | Every 15 minutes | > 30 minutes stale |
| daily_revenue | Daily at 6 AM | > 2 hours past schedule |
| user_profiles | Hourly | > 3 hours stale |
| exchange_rates | Every 5 minutes | > 15 minutes stale |

### Schema Drift Detection

Automatically detect when upstream schemas change:
- New columns added
- Columns removed or renamed
- Data type changes
- Constraint modifications (nullable → not null)

Implement via `detect_schema_drift()` function that compares current schema
against a stored baseline and alerts on differences.

## Incremental Processing Strategies

### Merge Strategy (Upsert)

For fact tables with late-arriving data:

```sql
-- models/incremental/fct_orders.sql
{{
  config(
    materialized='incremental',
    unique_key='order_id',
    incremental_strategy='merge',
    on_schema_change='sync_all_columns'
  )
}}

SELECT
    order_id,
    customer_id,
    order_date,
    total_amount,
    updated_at
FROM {{ ref('stg_orders') }}

{% if is_incremental() %}
WHERE updated_at > (SELECT MAX(updated_at) FROM {{ this }})
{% endif %}
```

### Append Strategy

For immutable event logs where records are never updated:

```sql
{{
  config(
    materialized='incremental',
    incremental_strategy='append'
  )
}}

SELECT * FROM {{ ref('stg_events') }}
{% if is_incremental() %}
WHERE event_timestamp > (SELECT MAX(event_timestamp) FROM {{ this }})
{% endif %}
```

## Data Contracts

Define explicit agreements between data producers and consumers:

```yaml
dataContractSpecification: 0.9.3
id: urn:datacontract:orders
info:
  title: Orders Data Contract
  version: 1.0.0
  owner: data-engineering-team
  contact:
    email: data-eng@example.com
servers:
  production:
    type: snowflake
    account: acme.us-east-1
    database: ANALYTICS
    schema: PUBLIC
models:
  orders:
    description: "Completed customer orders"
    type: table
    fields:
      order_id:
        type: string
        required: true
        unique: true
        description: "Unique order identifier (UUID v4)"
      total_amount:
        type: decimal
        required: true
        description: "Order total in USD"
        constraints:
          minimum: 0
quality:
  type: SodaCL
  specification:
    checks for orders:
      - row_count > 0
      - missing_count(order_id) = 0
      - duplicate_count(order_id) = 0
```
