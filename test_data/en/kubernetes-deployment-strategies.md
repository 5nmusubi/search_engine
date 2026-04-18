# Kubernetes Deployment Strategies and Container Orchestration

## Deployment Strategies

### Rolling Update (Default)

Kubernetes default deployment strategy. Gradually replaces old pods with new ones,
ensuring zero downtime. Controlled by `maxSurge` and `maxUnavailable` parameters.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web-application
spec:
  replicas: 4
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 1          # Max pods above desired count during update
      maxUnavailable: 0    # No pods unavailable during update
  selector:
    matchLabels:
      app: web
  template:
    metadata:
      labels:
        app: web
    spec:
      containers:
      - name: web
        image: myapp:v2.0
        ports:
        - containerPort: 8080
        readinessProbe:
          httpGet:
            path: /readyz
            port: 8080
          initialDelaySeconds: 5
          periodSeconds: 10
        livenessProbe:
          httpGet:
            path: /healthz
            port: 8080
          initialDelaySeconds: 15
          periodSeconds: 20
        resources:
          requests:
            cpu: "250m"
            memory: "256Mi"
          limits:
            cpu: "500m"
            memory: "512Mi"
```

### Blue-Green Deployment

Maintains two identical production environments. Traffic is switched from Blue
(current) to Green (new) atomically via Service selector update. Enables instant
rollback by switching the Service back to Blue.

### Canary Deployment with Istio

Progressive traffic shifting using Istio VirtualService:

```yaml
apiVersion: networking.istio.io/v1beta1
kind: VirtualService
metadata:
  name: web-canary
spec:
  hosts:
  - web.example.com
  http:
  - route:
    - destination:
        host: web-stable
        port:
          number: 8080
      weight: 90
    - destination:
        host: web-canary
        port:
          number: 8080
      weight: 10
```

## Horizontal Pod Autoscaler (HPA)

HPA automatically scales the number of pods based on observed CPU utilization,
memory usage, or custom metrics. The controller queries metrics every 15 seconds
by default.

```yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: web-hpa
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: web-application
  minReplicas: 2
  maxReplicas: 20
  metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 70
  - type: Resource
    resource:
      name: memory
      target:
        type: Utilization
        averageUtilization: 80
  behavior:
    scaleUp:
      stabilizationWindowSeconds: 60
      policies:
      - type: Percent
        value: 100
        periodSeconds: 60
    scaleDown:
      stabilizationWindowSeconds: 300
      policies:
      - type: Percent
        value: 10
        periodSeconds: 60
```

## Pod Disruption Budget (PDB)

PDB limits the number of pods that can be simultaneously disrupted during
voluntary disruptions (node drains, cluster upgrades). Essential for
maintaining service availability during maintenance.

```yaml
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: web-pdb
spec:
  minAvailable: 2    # OR maxUnavailable: 1
  selector:
    matchLabels:
      app: web
```

## Pod Security Standards (PSS)

Kubernetes Pod Security Standards define three policy levels:

| Level | Description | Restrictions |
|-------|-------------|-------------|
| Privileged | Unrestricted | No restrictions applied |
| Baseline | Minimally restrictive | Prevents known privilege escalations |
| Restricted | Heavily restricted | Best practices for pod hardening |

### Restricted Pod Example

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: restricted-pod
spec:
  securityContext:
    runAsNonRoot: true
    seccompProfile:
      type: RuntimeDefault
  containers:
  - name: app
    image: myapp:latest
    securityContext:
      allowPrivilegeEscalation: false
      readOnlyRootFilesystem: true
      capabilities:
        drop: ["ALL"]
    volumeMounts:
    - name: tmp
      mountPath: /tmp
  volumes:
  - name: tmp
    emptyDir: {}
```

## Topology Spread Constraints

Distribute pods evenly across failure domains (zones, nodes, racks) to improve
availability during partial infrastructure failures:

```yaml
topologySpreadConstraints:
- maxSkew: 1
  topologyKey: topology.kubernetes.io/zone
  whenUnsatisfiable: DoNotSchedule
  labelSelector:
    matchLabels:
      app: web
- maxSkew: 1
  topologyKey: kubernetes.io/hostname
  whenUnsatisfiable: ScheduleAnyway
  labelSelector:
    matchLabels:
      app: web
```

## Resource Quotas and Limit Ranges

### Namespace Resource Quota

```yaml
apiVersion: v1
kind: ResourceQuota
metadata:
  name: team-quota
  namespace: team-alpha
spec:
  hard:
    requests.cpu: "20"
    requests.memory: 40Gi
    limits.cpu: "40"
    limits.memory: 80Gi
    pods: "50"
    services.loadbalancers: "2"
    persistentvolumeclaims: "10"
```

## Network Policies

Restrict pod-to-pod communication using Network Policies. Default deny all
ingress and egress, then explicitly allow required traffic:

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: api-network-policy
spec:
  podSelector:
    matchLabels:
      app: api
  policyTypes:
  - Ingress
  - Egress
  ingress:
  - from:
    - podSelector:
        matchLabels:
          app: frontend
    ports:
    - protocol: TCP
      port: 8080
  egress:
  - to:
    - podSelector:
        matchLabels:
          app: database
    ports:
    - protocol: TCP
      port: 5432
```

## ConfigMap and Secret Management

### ConfigMap for Application Configuration

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: app-config
data:
  DATABASE_URL: "postgres://db:5432/myapp"
  LOG_LEVEL: "info"
  FEATURE_FLAGS: |
    {
      "new_dashboard": true,
      "beta_api": false
    }
```

### External Secrets Operator

For production secrets management, use External Secrets Operator to sync
secrets from AWS Secrets Manager, HashiCorp Vault, or GCP Secret Manager:

```yaml
apiVersion: external-secrets.io/v1beta1
kind: ExternalSecret
metadata:
  name: db-credentials
spec:
  refreshInterval: 1h
  secretStoreRef:
    name: aws-secrets-manager
    kind: ClusterSecretStore
  target:
    name: db-secret
  data:
  - secretKey: password
    remoteRef:
      key: production/database
      property: password
```
