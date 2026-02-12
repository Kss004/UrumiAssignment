# Urumi Store Orchestration (Round 1)

This project is a Kubernetes-native store provisioning platform. It allows users to provision isolated e-commerce stores (MedusaJS + PostgreSQL) on demand using a local Kubernetes cluster (Kind) or a production VPS (k3s).

## 🚀 Quick Start (Mock Mode)

If you don't have a Kubernetes cluster running or want to test the UI flow quickly:

1.  **Start Backend (Mock Mode)**
    ```bash
    cd backend
    MOCK_MODE=true uvicorn main:app --reload --port 8000
    ```
2.  **Start Dashboard**
    ```bash
    cd dashboard
    npm run dev
    ```
3.  **Open Browser**: [http://localhost:5173](http://localhost:5173)

---

## 🏗 Architecture

The system is designed as a microservices architecture orchestrated by Kubernetes:

- **Dashboard (React)**: User interface for creating and managing stores.
- **Backend (FastAPI)**: Orchestrator that interacts with the Kubernetes API (via Helm) to provision resources.
- **Infrastructure (Helm)**: A custom Helm chart (`charts/medusa-store`) that defines the store infrastructure.
- **Per-Store Resources**:
  - **PostgreSQL**: Dedicated StatefulSet with PersistentVolume for data isolation.
  - **Medusa Backend**: Deployment connecting to the dedicated DB.
  - **Medusa Storefront**: Deployment connecting to the specific backend.
  - **Ingress**: Nginx Ingress rule routing traffic (e.g., `store-abc.127.0.0.1.nip.io`).

## 🛠 Prerequisites (For Real Cluster)

- **Docker Desktop** (Required for Kind)
- **Kind** (`brew install kind`)
- **Helm** (`brew install helm`)
- **Node.js 20+**

## 📦 Local Kubernetes Setup

1.  **Create Cluster & Ingress Controller**

    ```bash
    # Create cluster with Ingress ports mapped
    kind create cluster --name urumi-cluster --config=- <<EOF
    kind: Cluster
    apiVersion: kind.x-k8s.io/v1alpha4
    nodes:
    - role: control-plane
      kubeadmConfigPatches:
      - |
        kind: InitConfiguration
        nodeRegistration:
          kubeletExtraArgs:
            node-labels: "ingress-ready=true"
      extraPortMappings:
      - containerPort: 80
        hostPort: 80
        protocol: TCP
    EOF

    # Install Nginx Ingress Controller
    kubectl apply -f https://raw.githubusercontent.com/kubernetes/ingress-nginx/main/deploy/static/provider/kind/deploy.yaml
    ```

2.  **Build Docker Images**
    (Requires ~2-3GB storage)

    ```bash
    ./build_images.sh
    ```

    _Note: If skipped, you can still inspect the Helm charts in `charts/medusa-store`._

3.  **Run Backend (Real Mode)**
    ```bash
    # Ensure Kubeconfig is set
    export KUBECONFIG=~/.kube/config
    cd backend
    uvicorn main:app --reload --port 8000
    ```

---

## 🚢 Production Deployment (VPS / k3s)

To deploy to a production server (Ubuntu/Debian):

1.  **Install k3s**
    ```bash
    curl -sfL https://get.k3s.io | sh -
    ```
2.  **Deploy Helm Chart**
    Use the `values-prod.yaml` configuration for production settings (SSL, storage class, replicas).
    ```bash
    helm upgrade --install my-store ./charts/medusa-store -f ./charts/medusa-store/values-prod.yaml
    ```

### Configuration Differences

| Feature      | Local (`values-local.yaml`) | Production (`values-prod.yaml`)     |
| :----------- | :-------------------------- | :---------------------------------- |
| **Domain**   | `127.0.0.1.nip.io`          | Custom Domain (e.g., `example.com`) |
| **SSL**      | Disabled                    | Enabled (via `cert-manager`)        |
| **Replicas** | 1                           | 2 (High Availability)               |
| **Storage**  | 500Mi (Standard)            | 10Gi (Longhorn/Local-Path)          |

---

## 🧪 Testing

### Unit Tests

Run the backend unit tests (requires `pytest`):

```bash
cd backend
python -m pytest tests/
```

### End-to-End Verification (Mock)

verify the full flow without a cluster:

```bash
# Start backend in mock mode
export MOCK_MODE=true
uvicorn main:app --reload

# In another terminal run the verification script
cd backend
python verify_e2e.py
```

## 📂 Project Structure

```
├── backend/                 # FastAPI Orchestrator (SQLite + Polling Monitor)
│   ├── main.py              # API & Background Loops
│   ├── database.py          # SQLModel DB Connection
│   ├── models.py            # Store Data Models
│   ├── services/            # Business Logic
│   │   ├── store_service.py # DB Interactions
│   │   └── k8s_service.py   # Helm/K8s Wrapper
│   └── tests/               # Unit Tests
├── dashboard/               # React Frontend
├── charts/                  # Helm Charts
│   └── medusa-store/        # Store Definition (with Quotas)
└── design_tradeoffs.md      # Architecture Decision Record
```
