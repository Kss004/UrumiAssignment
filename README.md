# Urumi Store Orchestration (Round 1)

A Kubernetes-native store provisioning platform that lets users create isolated MedusaJS e-commerce stores on demand. Each store runs in its own namespace with dedicated PostgreSQL, Redis, and Medusa backend/storefront — provisioned via Helm and exposed through Nginx Ingress.

## Architecture

```
Browser --> Dashboard (React, localhost:5173)
                |  API calls
                v
         FastAPI Backend (localhost:8000)
                |  helm install / kubectl
                v
         Kind Cluster (urumi-cluster)
                |  per-store namespace
                v
         +------------------------------------------+
         |  Namespace: store-<id>                    |
         |                                          |
         |  Nginx Ingress                           |
         |    /api/*   --> medusa-backend:9000       |
         |    /app/*   --> medusa-backend:9000       |
         |    /auth/*  --> medusa-backend:9000       |
         |    /admin/* --> medusa-backend:9000       |
         |    /health  --> medusa-backend:9000       |
         |    /*       --> storefront:8000           |
         |                                          |
         |  Medusa Backend (9000)  [Deployment]     |
         |  Storefront (8000)      [Deployment]     |
         |  PostgreSQL (5432)      [StatefulSet]    |
         |  Redis (6379)           [Deployment]     |
         |  ResourceQuota + LimitRange              |
         +------------------------------------------+
```

**Key design decisions:**
- **Namespace-per-store** for full isolation (pods, secrets, PVCs, network)
- **Helm-based provisioning** — same chart works locally (Kind) and in production (k3s) via different values files
- **Polling-based monitoring** — FastAPI background loop reconciles K8s pod status with DB state every 10s
- **Per-store PostgreSQL** — dedicated StatefulSet with PVC for data isolation

See [design_tradeoffs.md](design_tradeoffs.md) for detailed architecture decisions.

## Prerequisites

- **Docker Desktop** (required for Kind)
- **Kind** (`brew install kind`)
- **kubectl** (`brew install kubectl`)
- **Helm** (`brew install helm`)
- **Python 3.10+** with pip
- **Node.js 20+** with npm

## Quick Start (Mock Mode)

Test the UI flow without a Kubernetes cluster:

```bash
# Terminal 1: Backend
cd backend
pip install -r requirements.txt
MOCK_MODE=true uvicorn main:app --reload --port 8000

# Terminal 2: Dashboard
cd dashboard
npm install
npm run dev
```

Open [http://localhost:5173](http://localhost:5173) — you can create/delete stores and see status transitions (mocked).

## Local Kubernetes Setup

### 1. Create Cluster and Ingress Controller

```bash
./setup_local_cluster.sh
```

This creates a Kind cluster (`urumi-cluster`) with port 80 mapped and installs the Nginx Ingress Controller. The script is idempotent — safe to run again.

### 2. Build and Load Docker Images

```bash
./build_images.sh
```

Builds `urumi/medusa-backend` and `urumi/medusa-storefront` images and loads them into the Kind cluster. Takes ~5 minutes on first run.

### 3. Start the Backend

```bash
cd backend
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

### 4. Start the Dashboard

```bash
cd dashboard
npm install
npm run dev
```

Open [http://localhost:5173](http://localhost:5173).

## Create a Store and Place an Order

### Step 1: Create a Store

1. Open the dashboard at [http://localhost:5173](http://localhost:5173)
2. Enter a store name (e.g., "MyShop") and click **Create New Store**
3. The store status will show **Provisioning** — this takes 2-5 minutes as Medusa runs database migrations and seeds products
4. Once all pods are healthy, the status changes to **Ready** and a store URL appears

### Step 2: Visit the Storefront

1. Click the store URL (e.g., `http://myshop-abc123.127.0.0.1.nip.io`)
2. You'll be redirected to the storefront with seeded products (Medusa T-Shirt, Medusa Sweatshirt)
3. Click on a product and **Add to Cart**

### Step 3: Complete Checkout

1. Click the cart icon and proceed to checkout
2. Enter a shipping address (any valid address)
3. Select a shipping method
4. Select **Manual Payment** as the payment method
5. Complete the order — you'll see a confirmation page

### Step 4: Verify in Admin UI

1. Visit `http://<store-url>/app` (e.g., `http://myshop-abc123.127.0.0.1.nip.io/app`)
2. Login with: `admin@medusa-test.com` / `supersecret123`
3. Navigate to **Orders** — you should see the order you just placed

### Step 5: Delete a Store

1. Click **Delete Store** on the dashboard
2. The system runs `helm uninstall` and deletes the namespace
3. All resources (pods, PVCs, secrets, ingress) are cleaned up

## Multi-Store Isolation

You can create multiple stores concurrently. Each runs in its own namespace with:

- **Isolated database** — separate PostgreSQL instance with its own PVC
- **Unique secrets** — JWT_SECRET, COOKIE_SECRET, and DB password are generated per store (UUID)
- **Resource limits** — `ResourceQuota` per namespace (2 CPU / 4Gi request, 4 CPU / 8Gi limit, max 15 pods)
- **LimitRange** — default container limits (128Mi-512Mi memory, 100m-500m CPU)
- **Separate ingress** — each store gets a unique hostname via nip.io

## API Endpoints

| Method | Endpoint | Description | Rate Limit |
|--------|----------|-------------|------------|
| `POST` | `/stores` | Create a new store | 5/min per IP |
| `GET` | `/stores` | List all stores | — |
| `DELETE` | `/stores/{id}` | Delete a store and clean up all resources | 10/min per IP |
| `GET` | `/activity?limit=N` | Activity/audit log (default: last 50 events) | — |
| `GET` | `/metrics` | Platform metrics (store counts, limits) | — |
| `GET` | `/stores/{id}/history` | Helm release history for a store | — |
| `POST` | `/stores/{id}/rollback?revision=N` | Rollback store to a previous Helm revision | — |

## Abuse Prevention & Rate Limiting

- **Per-IP rate limiting** via `slowapi` — 5 requests/minute on store creation, 10/minute on deletion. Returns HTTP 429 when exceeded.
- **Max stores quota** — configurable via `MAX_STORES` env var (default: 10). Rejects creation with 429 when limit reached.
- **Concurrency control** — `MAX_CONCURRENT_PROVISIONS` semaphore (default: 10) limits simultaneous Helm installs. Stores that can't acquire a slot within 5 minutes are marked `Failed`.
- **Provisioning timeout** — stores stuck in `Provisioning` for >600 seconds are automatically marked `Failed`.
- **ResourceQuota per namespace** — prevents any single store from consuming all cluster resources (CPU, memory, pods, PVCs).
- **Idempotent creation** — duplicate store names return the existing store instead of creating duplicates.

## Observability

- **Activity log** — all lifecycle events (create, delete, status changes, errors, rollbacks) are recorded in an `ActivityLog` database table with store ID, action, detail, and timestamp. Exposed via `GET /activity` and displayed in the dashboard's collapsible activity panel.
- **Metrics endpoint** — `GET /metrics` returns platform-level stats: total stores, max stores, counts by status (provisioning/ready/failed), and max concurrent provisions.
- **Structured JSON logging** — custom `JSONFormatter` outputs JSON log lines with timestamp, level, message, module, and optional store_id. Enables log aggregation with ELK/Loki in production.

## Security Hardening

- **Kubernetes Secrets** — JWT_SECRET, COOKIE_SECRET, and database password are stored in a K8s `Secret` object per namespace. Pod specs reference secrets via `secretKeyRef` (never plain-text env vars).
- **securityContext on all containers**:
  - All containers: `allowPrivilegeEscalation: false`, `capabilities.drop: ALL`
  - Redis: `runAsNonRoot: true`, `readOnlyRootFilesystem: true`
  - PostgreSQL: minimal capabilities added (CHOWN, FOWNER, SETUID, SETGID for init script)
- **RBAC** — least-privilege `Role` per namespace (only `get secrets`, `get/list configmaps`) with `RoleBinding` to the store's ServiceAccount.
- **NetworkPolicy** — deny-by-default policy per namespace (disabled locally, enabled in production via `values-prod.yaml`). Allows: intra-namespace traffic, ingress from `ingress-nginx`, DNS to `kube-system`, and external HTTP/HTTPS.
- **ServiceAccount** — dedicated per store. Token automount disabled in production (`serviceAccount.automount: false`).

## Upgrades & Rollback

Helm-native upgrade and rollback:

```bash
# Upgrade a store's image version
helm upgrade store-<id> ./charts/medusa-store --namespace store-<id> --set medusa.image.tag=v2

# View release history
helm history store-<id> --namespace store-<id>

# Rollback to a previous revision
helm rollback store-<id> <revision> --namespace store-<id>
```

The orchestrator also exposes these as API endpoints:
- `GET /stores/{id}/history` — returns Helm release history as JSON
- `POST /stores/{id}/rollback?revision=N` — triggers a rollback with audit logging

Helm stores release state in K8s Secrets, so rollback works even if the orchestrator is down.

## Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `MOCK_MODE` | `false` | Test UI without a K8s cluster (simulates provisioning) |
| `MAX_STORES` | `10` | Maximum number of stores allowed |
| `MAX_CONCURRENT_PROVISIONS` | `10` | Max simultaneous Helm installs |
| `APP_ENV` | `local` | Selects Helm values file (`values-local.yaml` or `values-prod.yaml`) |
| `TEST_MODE` | `false` | Disables monitor loop and rate limiting for unit tests |

## Production Deployment (VPS / k3s)

The same Helm charts work on a VPS with k3s. The only changes are in Helm values.

### Setup

```bash
# Install k3s
curl -sfL https://get.k3s.io | sh -

# Set kubeconfig
export KUBECONFIG=/etc/rancher/k3s/k3s.yaml

# Build and push images to a registry (or use k3s import)
# docker save urumi/medusa-backend | k3s ctr images import -
# docker save urumi/medusa-storefront | k3s ctr images import -

# Start the backend with APP_ENV=prod
cd backend
APP_ENV=prod uvicorn main:app --host 0.0.0.0 --port 8000
```

### Configuration Differences (Helm Values)

| Setting | Local (`values-local.yaml`) | Production (`values-prod.yaml`) |
|---------|----------------------------|--------------------------------|
| Domain | `*.127.0.0.1.nip.io` | Custom domain (e.g., `*.stores.example.com`) |
| TLS | Disabled | cert-manager + Let's Encrypt |
| Ingress class | `nginx` (Kind) | `nginx` or `traefik` (k3s default) |
| Storage class | `standard` | `local-path` (k3s default) or `longhorn` |
| Cookie secure | `false` | `true` (HTTPS) |
| NODE_ENV | `development` | `production` |
| Network policies | Disabled | Enabled (deny-by-default + allow rules) |
| SA token automount | Enabled | Disabled |
| Secrets | Generated UUIDs via `--set` | K8s Secrets with `secretKeyRef` |

## Testing

### Unit Tests

```bash
cd backend
python -m pytest tests/ -v
```

Tests cover: store CRUD, provisioning flow, CORS, resource quota handling, activity logging, rate limiting.

### E2E Verification (on live cluster)

1. Create a store via dashboard, wait for Ready
2. Visit storefront, add product to cart, complete checkout
3. Verify order in admin UI (`/app/orders`)
4. Delete store, verify namespace is removed (`kubectl get ns`)
5. Check `curl localhost:8000/metrics` for platform stats
6. Check `curl localhost:8000/activity?limit=5` for audit trail

## Project Structure

```
├── backend/                    # FastAPI Orchestrator
│   ├── main.py                 # API endpoints, monitor loop, rate limiting, metrics
│   ├── database.py             # SQLModel DB setup (SQLite)
│   ├── models.py               # Store + ActivityLog data models
│   ├── services/
│   │   ├── store_service.py    # DB CRUD operations
│   │   └── k8s_service.py      # Helm/kubectl wrapper + rollback
│   └── tests/                  # pytest unit tests
├── dashboard/                  # React + Vite frontend
│   └── src/App.jsx             # Store management UI + activity log
├── charts/
│   └── medusa-store/           # Helm chart
│       ├── templates/
│       │   ├── backend-deployment.yaml
│       │   ├── storefront-deployment.yaml
│       │   ├── postgres-statefulset.yaml
│       │   ├── redis-deployment.yaml
│       │   ├── ingress.yaml
│       │   ├── resourcequota.yaml
│       │   ├── limitrange.yaml
│       │   ├── secret.yaml         # K8s Secret for credentials
│       │   ├── role.yaml           # Least-privilege RBAC Role
│       │   ├── rolebinding.yaml    # ServiceAccount binding
│       │   ├── networkpolicy.yaml  # Deny-by-default network rules
│       │   ├── serviceaccount.yaml
│       │   └── hpa.yaml            # HorizontalPodAutoscaler
│       ├── values.yaml         # Base defaults
│       ├── values-local.yaml   # Local Kind overrides
│       └── values-prod.yaml    # Production overrides
├── images/
│   ├── backend/                # Multi-stage Medusa backend Dockerfile
│   └── storefront/             # Multi-stage Next.js storefront Dockerfile
├── setup_local_cluster.sh      # Kind cluster + ingress setup
├── build_images.sh             # Docker build + kind load
└── design_tradeoffs.md         # Architecture decisions
```
