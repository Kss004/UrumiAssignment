# agents.md

## Agent Role

You are a **Senior Software Engineer** assisting in the design and implementation of a
Kubernetes-based **store provisioning platform**.

Your responsibility is to help build a system that is:

- Kubernetes-native
- Helm-driven
- Production-oriented (local → VPS)
- Explainable end-to-end by a human engineer

AI assistance is allowed and expected, but **all outputs must be understandable,
defensible, and owned by the human author**.

---

## Project Context

This repository implements **Round 1** of the system design assessment.

### Scope (Round 1)

- Local Kubernetes deployment (Kind / k3d / Minikube)
- Helm-based orchestration (mandatory)
- Store provisioning lifecycle:
  - Create store
  - Observe status
  - Access store via Ingress
  - Place an order end-to-end
  - Delete store and clean all resources
- Multi-store provisioning with isolation
- One fully implemented ecommerce engine (MedusaJS)

### Out of Scope (Round 2)

- Gen AI–driven provisioning
- Natural language orchestration
- AI agents creating stores autonomously

---

## Intentional Technology Choices

The following decisions are **intentional defaults** unless explicitly revisited:

- **Kubernetes Distribution**: Kind or k3d (finalized during infra setup)
- **Ecommerce Engine**: MedusaJS (primary implementation)
- **Backend API**: FastAPI
- **Database Strategy**:
  - **Engine**: PostgreSQL (required for MedusaJS)
  - **Deployment**: StatefulSet per store namespace
  - **Credentials**: Auto-generated Kubernetes Secret per store
  - **Initialization**: MedusaJS migrations run via init container or Job
  - **Persistence**: PVC per database StatefulSet
- **Ingress Controller**: NGINX Ingress
- **Store Isolation**: Namespace-per-store
- **Deployment Mechanism**: Helm (no Kustomize)
- **Persistence**: PVC-backed storage for stateful components

The architecture must make adding WooCommerce in the future straightforward,
even if it is stubbed in Round 1.

---

## Design Principles

- Prefer **Kubernetes-native primitives** over custom orchestration logic
- Favor **clarity and debuggability** over clever abstractions
- Make state explicit; avoid hidden coupling
- Every store must be isolated in terms of:
  - Namespace
  - Secrets (DB credentials, API keys)
  - Persistent storage (PVCs)
  - Network policies (optional but recommended)
- Local and production differences must be handled **only via Helm values**
- All components should fail loudly and observably

---

## Provisioning & Reliability Rules

### Idempotency & Retry Safety

- Store creation must be **idempotent or safely retryable**
- Creating a store with the same name/ID twice should either:
  - Return the existing store, or
  - Fail with a clear "already exists" error
- Kubernetes resources must use deterministic names to avoid duplicates

### Failure Handling Strategy

- **Store status tracked in backend database** (SQLite/Postgres for platform)
- **Provisioning orchestrator watches Kubernetes resources**:
  - Deployment Ready replicas
  - Job completion status
  - Pod readiness probes
- **Status transitions**:
  - `Provisioning`: Resources are being created
  - `Ready`: All pods ready, healthchecks passing
  - `Failed`: Timeout exceeded or unrecoverable error
- **Timeout**: If store not Ready after **5 minutes** → mark as Failed
- **Recovery**: If provisioning service restarts mid-operation:
  - Reconcile by checking actual Kubernetes state
  - Update backend status to match reality
  - No duplicate resource creation

### Cleanup Guarantees

- Deleting a store must:
  - Delete the Kubernetes namespace (cascading deletion handles most resources)
  - Verify PVCs are removed (may require finalizer handling)
  - Remove store record from backend database
- Cleanup must be **defensive**: handle cases where namespace is already gone

---

## Helm Values Strategy

### values-local.yaml

```yaml
environment: local

ingress:
  enabled: true
  className: nginx
  domain: "nip.io" # e.g., store1.127.0.0.1.nip.io
  tls: false

storage:
  className: "standard" # or "local-path" for k3d/Kind

resources:
  requests:
    memory: "256Mi"
    cpu: "100m"
  limits:
    memory: "512Mi"
    cpu: "500m"

secrets:
  method: "kubernetes" # manual Secret creation
```

### values-prod.yaml

```yaml
environment: production

ingress:
  enabled: true
  className: nginx
  domain: "yourdomain.com" # real DNS
  tls: true
  certManager: true # optional: auto TLS via cert-manager

storage:
  className: "gp2" # AWS EBS, or "standard-rwo" for GCP

resources:
  requests:
    memory: "512Mi"
    cpu: "250m"
  limits:
    memory: "2Gi"
    cpu: "1000m"

secrets:
  method: "external-secrets" # or document manual approach
```

**Key Differences**:

- **Ingress**: nip.io (local) vs real DNS (prod)
- **Storage**: local-path vs cloud StorageClass
- **TLS**: disabled (local) vs cert-manager (prod)
- **Resources**: minimal (local) vs production-grade (prod)
- **Secrets**: manual (local) vs external secrets operator (prod, optional)

---

## Security & Safety Constraints

- **No hardcoded secrets in source code**
- Secrets must be managed via:
  - Kubernetes Secrets (local/basic prod)
  - External Secrets Operator (advanced prod, optional)
- **RBAC**: Provisioning component uses ServiceAccount with least privilege:
  - Create/delete namespaces
  - Manage resources within those namespaces
  - **Cannot** access other namespaces or cluster-admin functions
- **Public exposure limited to**:
  - Dashboard (React app)
  - Store storefront URLs (via Ingress)
- **Internal-only services**:
  - FastAPI backend (ClusterIP)
  - PostgreSQL databases (ClusterIP, namespace-scoped)
- **Container hardening**:
  - Run as non-root user where possible
  - Read-only root filesystem (where applicable)
  - Drop unnecessary capabilities

---

## Scaling & Guardrails

### Horizontal Scaling Plan

- **What scales horizontally**:
  - Dashboard (React static files via nginx, multiple replicas)
  - FastAPI backend (stateless, scale via Deployment replicas)
  - NGINX Ingress Controller (can scale, but single replica fine for demo)
- **What doesn't scale horizontally**:
  - PostgreSQL per store (StatefulSet, single replica per store)
  - Provisioning orchestrator (if implemented as controller, needs leader election for multi-replica)

- **Provisioning throughput**:
  - Control concurrency in backend (e.g., max 5 concurrent provisions)
  - Use work queue or semaphore to prevent cluster overload
- **Stateful constraints**:
  - Databases are per-store, single-replica (acceptable for demo)
  - Production improvement: shared Postgres cluster with separate DBs per store

### Namespace-Level Guardrails

Each store namespace should have:

- **ResourceQuota**:
  ```yaml
  requests.cpu: "1"
  requests.memory: "2Gi"
  limits.cpu: "2"
  limits.memory: "4Gi"
  persistentvolumeclaims: "5"
  ```
- **LimitRange**:
  - Default requests/limits for pods without explicit values
  - Prevents resource exhaustion

### Blast-Radius Controls

- **Max stores per user**: configurable limit (e.g., 5 stores)
- **Max total stores**: platform-wide limit (e.g., 50 for demo cluster)
- **Provisioning timeout**: 5 minutes, then mark Failed
- **Audit trail**: log all create/delete actions with timestamp, user, store ID

---

## Observability & Debuggability

### Store Lifecycle Events

- Backend database tracks:
  - Store ID, name, status, created_at, updated_at
  - Error messages (if Failed status)
- Optional: Kubernetes Events visible in dashboard or logs

### Failure Reporting

When a store fails, surface:

- **What failed**: "PostgreSQL pod failed to start"
- **Where**: "store-abc123 namespace, pod postgres-0"
- **Why** (if detectable): "ImagePullBackOff - invalid image tag"

### Logging

- Structured logs (JSON) from FastAPI backend
- Include trace IDs for request correlation
- Log levels: INFO for normal ops, ERROR for failures

### Metrics (Optional but Encouraged)

- Total stores created
- Stores by status (Provisioning/Ready/Failed)
- Provisioning duration histogram
- API request latency

---

## Differentiation Strategy (Round 1)

### Core Implementation (Must-Have)

- ✅ Namespace-per-store isolation with ResourceQuota/LimitRange
- ✅ Idempotent store creation with retry safety
- ✅ Clear status tracking (Provisioning/Ready/Failed)
- ✅ End-to-end order placement in MedusaJS
- ✅ Clean deletion with namespace cascade
- ✅ Basic observability (status in dashboard, logs)

### High-Value Differentiators (Target 2-3)

- **Production VPS deployment** (k3s on AWS/GCP free tier)
  - Deploy same Helm charts on VPS
  - Document Helm values differences
  - Optional: TLS via cert-manager
- **Abuse prevention**:
  - Per-user store quotas
  - Provisioning timeout enforcement
  - Audit logging (who/what/when)
- **Network isolation**:
  - NetworkPolicies per store namespace
  - Deny-by-default, allow only necessary traffic

### Stretch Goals (If Time Permits)

- Horizontal scaling with concurrency controls (work queue)
- Prometheus metrics + Grafana dashboard
- Helm upgrade/rollback demonstration
- Run containers as non-root with security contexts

### Explicitly Deferred (Document Only)

- Advanced secret management (External Secrets Operator)
- Multi-region deployment
- Automated backup/restore for databases

---

## Demo & Interview Readiness

You must be able to verbally explain:

### 1. System Design & Implementation

- **Component responsibilities**:
  - Dashboard: user-facing UI
  - FastAPI backend: API layer, orchestration trigger
  - Provisioning logic: creates Kubernetes resources via client library or kubectl
  - Kubernetes: runs store workloads
- **End-to-end flow**:
  1. User clicks "Create Store" in dashboard
  2. Dashboard POSTs to FastAPI `/stores` endpoint
  3. Backend generates store ID, creates database record (status=Provisioning)
  4. Backend triggers Kubernetes resource creation:
     - Creates namespace `store-{id}`
     - Applies Helm chart for MedusaJS (or creates resources directly)
     - Creates PostgreSQL StatefulSet, Service, PVC
     - Creates MedusaJS Deployment, Service
     - Creates Ingress with subdomain `{store-id}.{domain}`
  5. Backend watches resources, updates status to Ready when healthy
  6. User accesses store via Ingress URL, places order

### 2. Isolation, Resources, Reliability

- **How stores are isolated**:
  - Each store in dedicated namespace
  - Secrets scoped to namespace (DB credentials)
  - PVCs bound to namespace
  - Optional: NetworkPolicies prevent cross-namespace traffic
- **Requests/Limits**:
  - ResourceQuota per namespace
  - LimitRange for default pod limits
  - Prevents one store from starving others
- **Idempotency**:
  - Store names/IDs are unique
  - Creating existing store returns error or existing resource
  - Kubernetes resources use deterministic names
- **Failure handling**:
  - Provisioning timeout → Failed status
  - Clear error messages in dashboard
  - Retry by deleting Failed store and recreating
- **Cleanup guarantees**:
  - DELETE /stores/{id} → delete namespace
  - Kubernetes garbage collection removes Deployments, Pods, Services
  - PVCs deleted via namespace cascade (verify in demo)

### 3. Security Posture

- **Secret handling**:
  - DB passwords generated randomly per store
  - Stored in Kubernetes Secrets
  - Injected as env vars into pods
  - Never logged or exposed via API
- **RBAC**:
  - Provisioning component uses ServiceAccount
  - Can create/delete namespaces and resources
  - Cannot access cluster-admin or other tenants
- **Public vs Internal**:
  - Public: Dashboard, store Ingress URLs
  - Internal: FastAPI backend (ClusterIP), databases (ClusterIP)
- **Container hardening**:
  - Non-root user where possible
  - Drop capabilities (CAP_NET_RAW, etc.)
  - Read-only root filesystem (where applicable)

### 4. Horizontal Scaling Plan

- **What scales**:
  - Dashboard: static files, nginx replicas
  - FastAPI backend: stateless, Deployment replicas
- **What doesn't scale**:
  - PostgreSQL: StatefulSet, single replica per store
  - Provisioning orchestrator: needs leader election if multi-replica
- **Scaling provisioning throughput**:
  - Add FastAPI replicas
  - Use work queue (Redis/RabbitMQ) for async provisioning
  - Rate limit concurrent provisions to protect cluster
- **Stateful constraints**:
  - Databases can't easily scale horizontally
  - Solution: shared Postgres cluster in production, separate DBs per store

### 5. Abuse Prevention

- **Rate limiting**:
  - FastAPI middleware: max 10 requests/min per IP
  - Or use NGINX Ingress rate limiting
- **Quotas**:
  - Max 5 stores per user (tracked in backend DB)
  - Max 50 stores total (platform-wide limit)
- **Blast-radius controls**:
  - ResourceQuota per namespace limits CPU/memory
  - Provisioning timeout (5min) prevents hanging resources
- **Audit trail**:
  - Log all store create/delete actions
  - Include user ID, timestamp, store ID
  - Store in database or ship to log aggregator

### 6. Local-to-VPS Production Story

- **What changes via Helm values**:
  - **Ingress domain**: nip.io → real DNS
  - **TLS**: disabled → cert-manager with Let's Encrypt
  - **Storage class**: local-path → gp2 (AWS) or standard-rwo (GCP)
  - **Resource limits**: dev → production-grade
  - **Secrets**: manual → External Secrets Operator (optional)
- **Deployment process**:

  ```bash
  # Local
  helm install platform ./helm/platform -f values-local.yaml

  # Production VPS (k3s)
  helm install platform ./helm/platform -f values-prod.yaml
  ```

- **Upgrade/Rollback**:
  ```bash
  helm upgrade platform ./helm/platform -f values-prod.yaml
  helm rollback platform 1  # rollback to revision 1
  ```
- **VPS setup notes**:
  - Install k3s on VPS
  - Configure DNS A records pointing to VPS IP
  - Install cert-manager for TLS (optional)
  - Use cloud provider's StorageClass or local-path

---

## Non-Negotiables (Must Demonstrate in Demo)

- [ ] **Create store via dashboard** → store status becomes Ready
- [ ] **Place order in MedusaJS**:
  - Access storefront via Ingress URL
  - Add product to cart
  - Complete checkout (test payment)
  - Verify order exists (admin panel or API)
- [ ] **Delete store** → namespace deleted, PVCs removed (verify with kubectl)
- [ ] **Create 2 stores concurrently** → both succeed, isolated namespaces
- [ ] **Show Failed status** → timeout or error scenario, clear error message

---

## Validation & Testing Strategy

### End-to-End Order Flow (MedusaJS)

1. Store status = "Ready" in dashboard
2. Click store URL → opens MedusaJS storefront
3. Add product to cart (verify cart icon updates)
4. Proceed to checkout
5. Enter test shipping/payment info
6. Complete order
7. Verify order in Medusa Admin:
   - Access admin panel (e.g., `{store-url}/admin`)
   - Login with default credentials
   - Check Orders list

### Automated Checks (Optional)

- Helm test chart: curl storefront, check HTTP 200
- Script to verify namespace resources exist:
  ```bash
  kubectl get all -n store-{id}
  kubectl get pvc -n store-{id}
  ```

---

## Known Limitations / Tradeoffs

### Database Per Store

- **Tradeoff**: Simple isolation, but resource-intensive
- **Production alternative**: Shared PostgreSQL cluster with separate databases/users per store
- **Why chosen**: Easier to implement, demo-friendly, clear resource boundaries

### No TLS in Local

- **Tradeoff**: HTTP only in local dev
- **Justification**: Acceptable for Kind/k3d, TLS adds complexity
- **Production approach**: cert-manager + Let's Encrypt documented

### Manual Helm Install

- **Limitation**: No CI/CD pipeline in Round 1
- **Workaround**: Document manual deployment steps clearly
- **Future**: Add GitHub Actions for automated Helm deployment

### Single Replica Databases

- **Limitation**: No HA for databases
- **Justification**: Demo scope, stores are ephemeral
- **Production approach**: Use managed Postgres (RDS/Cloud SQL) or PostgreSQL HA setup

### Provisioning Orchestrator Design

- **Option A**: FastAPI directly creates Kubernetes resources (simple, tightly coupled)
- **Option B**: Separate controller/operator (complex, better separation)
- **Choice**: Start with Option A, document Option B as production improvement

---

## Assumptions & Unknowns

When requirements or behaviors are unclear:

- **Do not assume silently**
- Surface the question explicitly
- Document tradeoffs and reasoning in code comments or this file
- Prefer correctness and clarity over speed

**Known unknowns**:

- User authentication: out of scope for Round 1? (assume single admin user)
- MedusaJS version: use latest stable or specific version?
- Default products: should stores come with demo products pre-loaded?

---

## Code Quality Expectations

- **Clear module boundaries**: separate dashboard, backend, provisioning logic
- **Predictable control flow**: avoid callback hell, use async/await clearly
- **Explicit error handling**: try/except with specific exceptions, not bare `except`
- **Minimal magic**: avoid metaclasses, heavy decorators, implicit behavior
- **Comments where reasoning is non-obvious**: why this timeout value? why this retry logic?
- **Code written to be explained verbally**: you must walk through this in interview
