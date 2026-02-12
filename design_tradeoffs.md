# System Design & Tradeoffs - Kubernetes Store Orchestrator

## Architecture Overview

The platform uses a **Polling-based Orchestration** pattern with a persistent state store.

### Components

1.  **FastAPI Backend**: Acts as the control plane.
    - **State Management**: SQLite database (via SQLModel) tracks store lifecycle.
    - **Provisioning**: Async background tasks trigger Helm commands.
    - **Monitoring**: A background loop polls Kubernetes API every 10s to reconcile actual Pod status with DB state.
2.  **Kubernetes**:
    - **Isolation**: One Namespace per Store.
    - **Resource Management**: `ResourceQuota` limits total CPU/RAM per namespace.
    - **Workload**: MedusaJS (Backend + Storefront) and PostgreSQL (StatefulSet).

## Design Choices & Tradeoffs

### 1. Polling vs Kubernetes Operator

- **Choice**: Simple Polling Monitor in FastAPI.
- **Tradeoff**: Less "Kubernetes-native" than a custom Operator (CRD + Controller).
- **Why**: Specific for Round 1 simplicity. Writing a full Operator would be overkill for a prototype. Polling is easier to debug and reason about.

### 2. Database per Store (Postgres)

- **Choice**: Dedicated PostgreSQL Pod per store namespace.
- **Tradeoff**: High resource overhead (RAM).
- **Why**: Perfect isolation. If one store's DB crashes, others are unaffected. In production, we'd use a shared HA Postgres cluster with separate logical databases.

### 3. Synchronous Helm Execution

- **Choice**: `subprocess.run(["helm", ...])` inside background tasks.
- **Tradeoff**: Blocking IO (though in a thread/async task). Harder to scale horizontally than a dedicated worker queue (Celery/Redis).
- **Why**: Eliminates dependency on Redis for the MVP. Easy to understand flow.

### 4. Secret Management

- **Choice**: Generated UUIDs inserted via Helm `--set`.
- **Tradeoff**: Secrets are transiently visible in process args (low risk in container).
- **Production**: Should use `ExternalSecrets` or `SealedSecrets` to inject values directly into K8s Secrets without passing them through the orchestrator.

## Moving to Production (VPS/k3s)

To deploy this on a VPS (e.g., DigitalOcean Droplet with k3s):

1.  **Ingress**: switch from `nip.io` to a real domain and use `cert-manager` for Let's Encrypt TLS.
2.  **Storage**: Use `local-path` (default in k3s) or `longhorn` for replicated storage.
3.  **Database**: Point to a managed Postgres instance instead of running in-cluster.
4.  **Security**: Enable `NetworkPolicies` to deny cross-namespace traffic.
