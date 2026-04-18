# Zero Trust Security Architecture

## Core Principles

Zero Trust operates on the principle of "never trust, always verify." Every
request is authenticated, authorized, and encrypted regardless of network location.

### Identity-Based Access

| Component | Function | Implementation |
|-----------|----------|----------------|
| Identity Provider | Authenticate users and services | Okta, Azure AD, Google IAM |
| Policy Engine | Evaluate access policies | OPA (Open Policy Agent) |
| Policy Enforcement Point | Intercept and enforce decisions | Envoy proxy, Istio |
| Continuous Verification | Re-evaluate trust continuously | Device posture, behavior analytics |

## Service Mesh Security

### mTLS (Mutual TLS)

Every service-to-service call is encrypted with mutual TLS. Both the client
and server present certificates to authenticate each other.

### SPIFFE (Secure Production Identity Framework for Everyone)

SPIFFE provides a standard for service identity:

```
spiffe://cluster.example.com/ns/production/sa/order-service
```

#### SVID (SPIFFE Verifiable Identity Document)

Short-lived X.509 certificates (TTL: 1 hour) automatically rotated by the
SPIRE agent. No manual certificate management required.

## Network Security

### Cilium L7 Network Policies

Cilium enables HTTP-method-level access control:

```yaml
apiVersion: cilium.io/v2
kind: CiliumNetworkPolicy
metadata:
  name: api-l7-policy
spec:
  endpointSelector:
    matchLabels:
      app: api-server
  ingress:
  - fromEndpoints:
    - matchLabels:
        app: frontend
    toPorts:
    - ports:
      - port: "8080"
        protocol: TCP
      rules:
        http:
        - method: "GET"
          path: "/api/v1/products"
        - method: "POST"
          path: "/api/v1/orders"
```

### NodeLocalDNSCache

NodeLocalDNSCache reduces DNS latency by running a local DNS cache on each
node, decreasing CoreDNS load and improving DNS resolution performance
for all pods on the node.

## Certificate Management

### cert-manager Automatic Certificate Renewal

cert-manager automates certificate issuance and renewal for Kubernetes:

```yaml
apiVersion: cert-manager.io/v1
kind: Certificate
metadata:
  name: api-tls
spec:
  secretName: api-tls-secret
  issuerRef:
    name: letsencrypt-prod
    kind: ClusterIssuer
  dnsNames:
  - api.example.com
  - '*.api.example.com'
  duration: 2160h    # 90 days
  renewBefore: 360h  # Renew 15 days before expiry
```

## Headless Service for StatefulSet DNS

Headless services provide stable DNS hostnames for StatefulSet pods:

```yaml
apiVersion: v1
kind: Service
metadata:
  name: database
spec:
  clusterIP: None   # Headless service
  selector:
    app: postgres
  ports:
  - port: 5432
---
# Pod DNS: postgres-0.database.default.svc.cluster.local
#           postgres-1.database.default.svc.cluster.local
```

## Prompt Injection Defense

For AI-integrated systems, protect against prompt injection:

1. **Input sanitization**: Strip control characters and instruction-like patterns
2. **Output validation**: Verify AI outputs against expected schemas
3. **Privilege separation**: AI agents run with minimal permissions
4. **Audit logging**: Log all AI tool invocations and outputs
5. **Rate limiting**: Prevent automated prompt injection attacks
