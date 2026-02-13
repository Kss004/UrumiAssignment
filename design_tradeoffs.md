# System Design & Tradeoffs — Kubernetes Store Orchestrator

## Architecture Overview

The platform uses a **Polling-based Orchestration** pattern with a persistent state store.

### Components

1. **FastAPI Backend** — acts as the control plane.
   - **State Management**: SQLite database (via SQLModel) tracks store lifecycle (`Provisioning → Ready → Failed`).
   - **Provisioning**: Async background tasks trigger `helm upgrade --install` via subprocess.
   - **Monitoring**: A background loop polls Kubernetes API every 10s to reconcile actual pod status with DB state.
   - **Cleanup**: Background tasks run `helm uninstall` + `kubectl delete namespace`.

2. **Kubernetes** — runtime platform.
   - **Isolation**: One namespace per store with its own secrets, PVCs, and resource quotas.
   - **Resource Management**: `ResourceQuota` (CPU/RAM/pod/PVC limits) and `LimitRange` (default container limits) per namespace.
   - **Workload**: MedusaJS backend + storefront, PostgreSQL (StatefulSet), Redis (Deployment).
   - **Networking**: Nginx Ingress with hostname-based routing (nip.io for local, real domain for production).

3. **React Dashboard** — user interface for store lifecycle management.

## Design Choices & Tradeoffs

### 1. Polling vs Kubernetes Operator

- **Choice**: Simple polling monitor in FastAPI (check pod status every 10s).
- **Tradeoff**: Less "Kubernetes-native" than a custom Operator (CRD + Controller). Slightly delayed status updates (up to 10s lag).
- **Why**: A full Operator requires writing a CRD, building a controller with client-go/kopf, handling reconciliation loops, leader election, etc. For a prototype with <100 stores, polling is simpler, easier to debug, and adequate. The monitor loop uses `asyncio.to_thread()` to avoid blocking the FastAPI event loop.
- **Production**: Could migrate to a Kubernetes Operator or use a message queue (Celery + Redis) for event-driven status updates.

### 2. Database per Store (PostgreSQL)

- **Choice**: Dedicated PostgreSQL StatefulSet per store namespace.
- **Tradeoff**: High resource overhead (~128Mi-512Mi per instance). Doesn't scale to 1000s of stores.
- **Why**: Perfect data isolation — one store's DB crash doesn't affect others. Deletion is clean (delete namespace = delete everything). No shared-DB credential management complexity.
- **Production**: For 100+ stores, use a shared HA PostgreSQL cluster with separate logical databases per store, or a managed database service (RDS, Cloud SQL).

### 3. Synchronous Helm Execution

- **Choice**: `subprocess.run(["helm", ...])` inside FastAPI background tasks.
- **Tradeoff**: Blocking I/O (runs in a thread). Harder to scale horizontally than a dedicated worker queue.
- **Why**: Eliminates dependency on Redis/RabbitMQ for the MVP. The flow is linear and easy to trace: API → background task → subprocess → Helm → K8s. Failure is immediately captured in the same process.
- **Production**: Move to Celery + Redis for a proper task queue with retries, concurrency limits, and horizontal scaling of workers.

### 4. Secret Management

- **Choice**: Secrets (JWT_SECRET, COOKIE_SECRET, DB password) generated as UUIDs at provision time and passed via `helm --set`.
- **Tradeoff**: Secrets are transiently visible in process args during `helm install`. Visible in Helm release metadata via `helm get values`.
- **Why**: Simple, no external dependencies. Each store gets unique secrets. Not hardcoded in source code.
- **Production**: Use Kubernetes Secrets with `secretKeyRef` in pod specs (implemented in this chart). For full production, use ExternalSecrets or SealedSecrets to manage secrets outside of Helm values entirely.

### 5. nip.io for Local DNS

- **Choice**: Use `*.127.0.0.1.nip.io` for wildcard DNS in local development.
- **Tradeoff**: Requires internet access for DNS resolution. Not usable on air-gapped networks.
- **Why**: Zero-configuration wildcard DNS. Any subdomain of `127.0.0.1.nip.io` resolves to `127.0.0.1`, letting us use hostname-based ingress routing locally without editing `/etc/hosts`.
- **Production**: Use a real wildcard DNS record (e.g., `*.stores.example.com → VPS IP`).

## Idempotency & Failure Handling

### Store Creation
- `helm upgrade --install` is inherently idempotent — re-running it converges to the desired state.
- API checks for duplicate store names before creating — returns existing store if name collision.
- Each store gets a unique 8-char UUID suffix, preventing namespace collisions.

### Seed Script
- Medusa auto-creates a "Default Publishable API Key" on init. The seed script checks specifically for our custom "Storefront Publishable Key" title before seeding, avoiding false-positive "already seeded" detection.
- Region existence is checked as a secondary fallback before seeding.

### Monitor Loop
- Reconciles DB state with actual K8s pod status every 10 seconds.
- If all pods in a store's namespace have `Ready` condition = `True`, status updates to `Ready`.
- If any pod is in `Failed` or `Unknown` phase, status updates to `Failed`.
- If the orchestrator restarts, the monitor loop resumes checking all `Provisioning` stores — no state is lost because K8s is the source of truth and the DB tracks intent.

### Timeout
- Stores stuck in `Provisioning` for >600 seconds (matching Helm's `--timeout 10m`) are automatically marked `Failed`.

### Provisioning Failure
- If `helm upgrade --install` fails (non-zero exit), the background task catches the exception and updates the store to `Failed` with the error message.

## Cleanup Guarantees

### Deletion Flow
1. **API** receives `DELETE /stores/{id}`, validates store exists, queues background task, returns immediately.
2. **Background task** runs:
   - `helm uninstall <release> --namespace <namespace>` — removes all Helm-managed resources (deployments, services, ingress, PVCs, secrets, configmaps).
   - `kubectl delete namespace <namespace>` — removes the namespace and any resources not managed by Helm.
   - Deletes the DB record from SQLite.
3. **Error handling**: Helm uninstall and namespace deletion have independent try/catch — if Helm fails (e.g., release already gone), namespace deletion still runs. DB record is always deleted at the end.

### PVC Cleanup
- PVCs created by the StatefulSet are within the namespace. When the namespace is deleted, all PVCs and their backing PersistentVolumes (with `Delete` reclaim policy) are cleaned up.

### Orphan Recovery
- If the orchestrator crashes mid-provisioning, the Helm release and namespace will exist on the cluster but the DB record may be stale. The monitor loop will detect the `Provisioning` store and either update it to `Ready` (if pods are healthy) or `Failed` (if timed out).
- Manually orphaned namespaces (e.g., from DB reset) can be cleaned with `helm uninstall` + `kubectl delete namespace`.

## Horizontal Scaling

### What Scales Horizontally
- **Dashboard**: Stateless React SPA — deploy behind a CDN or multiple Nginx instances.
- **FastAPI Backend**: Stateless API (SQLite is the constraint). Replace SQLite with PostgreSQL and run multiple API instances behind a load balancer.
- **Stores**: Each store is in its own namespace. Add more nodes to the cluster to support more stores.

### Scaling Provisioning Throughput
- Current: sequential `subprocess.run(helm)` per store, each in its own background task. Multiple stores can provision concurrently (tested with 3 simultaneous).
- Production: Move to a Celery + Redis task queue with configurable concurrency (e.g., max 5 simultaneous provisions).
- Rate-limit store creation at the API level to prevent resource exhaustion.

### Stateful Constraints
- **SQLite**: Single-writer limitation. Replace with PostgreSQL for multi-instance backend.
- **Helm state**: Stored in K8s Secrets per namespace (Helm's default). No single-point-of-failure.
- **PostgreSQL per store**: Each is independent — no shared state to shard.

## Abuse Prevention

### Implemented
- **ResourceQuota per namespace**: 2 CPU / 4Gi memory requests, 4 CPU / 8Gi limits, max 15 pods, 5 PVCs. Prevents a single store from consuming all cluster resources.
- **LimitRange**: Default container limits (128Mi-512Mi memory, 100m-500m CPU). Ensures even pods without explicit resource requests get bounded.
- **Provisioning timeout**: 600s. Stores that don't become healthy are marked `Failed`.
- **Idempotent creation**: Duplicate store names return existing store, preventing resource duplication.

### Rate Limiting & Audit Trail
- **Rate limiting**: Per-IP rate limits via `slowapi` middleware — 5 requests/minute on store creation, 10/minute on deletion.
- **Max stores quota**: Configurable `MAX_STORES` environment variable (default: 10). Rejects creation with 429 when limit reached.
- **Audit trail / Activity Log**: All create/delete/status-change/error events logged to an `ActivityLog` database table with store ID, store name, action type, detail, and timestamp. Exposed via `GET /activity` endpoint and displayed in the dashboard.
- **Blast radius controls**: `MAX_CONCURRENT_PROVISIONS` semaphore (default: 10) limits simultaneous Helm installs to prevent cluster overload.

### Production Additions
- **External rate limiting**: Add ingress-level rate limits (`nginx.ingress.kubernetes.io/limit-rps`) for defense-in-depth.
- **Per-user quotas**: Track store ownership and enforce per-user limits (requires auth layer).
- **Log aggregation**: Structured JSON logs (already implemented) can be shipped to ELK/Loki for centralized analysis.

## Moving to Production (VPS / k3s)

The system is designed so local and production deployments use the **same Helm chart** with different values files.

### What Changes

| Concern | Local (Kind) | Production (k3s / VPS) |
|---------|-------------|----------------------|
| **Cluster** | Kind (single Docker container) | k3s (lightweight K8s on VPS) |
| **Ingress** | Nginx Ingress (Kind-specific manifest) | Traefik (k3s default) or Nginx |
| **DNS** | `*.127.0.0.1.nip.io` (loopback) | Wildcard DNS record → VPS public IP |
| **TLS** | Disabled | cert-manager + Let's Encrypt |
| **Storage class** | `standard` (Kind default) | `local-path` (k3s) or `longhorn` |
| **Cookies** | `COOKIE_SECURE=false` (HTTP) | `COOKIE_SECURE=true` (HTTPS) |
| **Secrets** | UUID via `helm --set` | K8s Secrets with `secretKeyRef` |
| **CORS** | `allow_origins=["*"]` | Restrict to dashboard domain |
| **Container security** | Relaxed | `runAsNonRoot`, drop capabilities |
| **Network policies** | Disabled | Deny-by-default + allow intra-namespace |

### Upgrade & Rollback with Helm

- **Upgrade**: `helm upgrade <release> ./charts/medusa-store -f values-prod.yaml --set image.tag=v2` — Helm creates a new revision, K8s does a rolling update.
- **Rollback**: `helm rollback <release> <revision>` — instantly reverts to a previous known-good state.
- **History**: `helm history <release>` — shows all revisions with timestamps and status.
- **API endpoints**: The orchestrator exposes `GET /stores/{id}/history` (returns Helm release history as JSON) and `POST /stores/{id}/rollback?revision=N` (triggers a rollback with audit logging).
- Helm stores release state in K8s Secrets, so rollback works even if the orchestrator is down.

### Observability

- **Structured JSON logging**: Custom `JSONFormatter` outputs log lines as JSON with timestamp, level, message, module, and optional store_id — ready for log aggregation with ELK/Loki.
- **Activity log**: `ActivityLog` database table records all lifecycle events. Exposed via `GET /activity` endpoint and displayed in the dashboard.
- **Metrics endpoint**: `GET /metrics` returns platform-level health: total/max stores, counts by status, max concurrent provisions.
