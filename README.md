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
| Secrets | Generated UUIDs via `--set` | Move to K8s Secrets / ExternalSecrets |

## Testing

### Unit Tests

```bash
cd backend
python -m pytest tests/ -v
```

7 tests covering: store CRUD, provisioning flow, CORS, resource quota handling.

### E2E Verification (on live cluster)

1. Create a store via dashboard, wait for Ready
2. Visit storefront, add product to cart, complete checkout
3. Verify order in admin UI (`/app/orders`)
4. Delete store, verify namespace is removed (`kubectl get ns`)

## Project Structure

```
├── backend/                    # FastAPI Orchestrator
│   ├── main.py                 # API endpoints + monitor loop
│   ├── database.py             # SQLModel DB setup (SQLite)
│   ├── models.py               # Store data models
│   ├── services/
│   │   ├── store_service.py    # DB CRUD operations
│   │   └── k8s_service.py      # Helm/kubectl wrapper
│   └── tests/                  # pytest unit tests
├── dashboard/                  # React + Vite frontend
│   └── src/App.jsx             # Store management UI
├── charts/
│   └── medusa-store/           # Helm chart
│       ├── templates/          # K8s resource templates
│       │   ├── backend-deployment.yaml
│       │   ├── storefront-deployment.yaml
│       │   ├── postgres-statefulset.yaml
│       │   ├── redis-deployment.yaml
│       │   ├── ingress.yaml
│       │   ├── resourcequota.yaml
│       │   └── limitrange.yaml
│       ├── values.yaml         # Base defaults
│       ├── values-local.yaml   # Local Kind overrides
│       └── values-prod.yaml    # Production overrides
├── images/
│   ├── backend/                # Medusa backend Dockerfile + config
│   └── storefront/             # Next.js storefront Dockerfile
├── setup_local_cluster.sh      # Kind cluster + ingress setup
├── build_images.sh             # Docker build + kind load
└── design_tradeoffs.md         # Architecture decisions
```
