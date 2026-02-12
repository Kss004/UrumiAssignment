# Urumi Store Orchestration — Progress Report

## COMPLETED

### Infrastructure
- [x] Kind cluster created (`urumi-cluster`) with Nginx Ingress Controller
- [x] Docker images built and loaded into Kind (`urumi/medusa-backend`, `urumi/medusa-storefront`)
- [x] `setup_local_cluster.sh` — working, idempotent
- [x] `build_images.sh` — working, builds + loads images

### Backend (FastAPI Orchestrator)
- [x] Fixed missing `k8s_service` global instantiation in `main.py` (was crashing on every provision)
- [x] Fixed missing CORS middleware in `main.py` (dashboard couldn't reach backend)
- [x] Fixed datetime timezone bug in monitor loop (SQLite strips timezone info)
- [x] Increased provisioning timeout from 300s to 600s (matching Helm's 10m timeout)
- [x] Removed duplicate ResourceQuota creation from `k8s_service.py` (conflicted with Helm-managed quota)
- [x] Fixed monitor loop blocking asyncio event loop — `check_status` now uses `asyncio.to_thread()`
- [x] Backend starts, serves API, monitor loop runs correctly
- [x] Store status correctly transitions Provisioning → Ready in dashboard

### Helm Charts
- [x] Fixed `REDIS_URL` — was referencing undefined `{{ .Values.redis.url }}`, now computed from service name
- [x] Fixed `DATABASE_URL` — added `?sslmode=disable` (Postgres container doesn't support SSL)
- [x] Added `resources:` blocks to backend, storefront, and postgres templates (required by ResourceQuota)
- [x] Templated PVC `storageClassName` and `storage size` in postgres-statefulset (was hardcoded)
- [x] Added `NODE_ENV` and `postgres.storage.class` defaults to base `values.yaml`
- [x] Fixed storefront readiness probe from HTTP (`/api/hello`) to TCP socket (Next.js middleware blocks HTTP checks)
- [x] Added ingress routes for `/app` (Admin UI), `/auth`, `/admin`, `/health` → backend (preserving path prefix via `/(app.*)` capture groups with global `rewrite-target: /$1`)
- [x] Added `__MEDUSA_ADMIN_ADDITIONAL_ALLOWED_HOSTS` env var to backend deployment (fixes Vite blocking external hosts)
- [x] Added `COOKIE_SECURE` env var to storefront deployment — `false` in local, `true` in prod
- [x] Added `NODE_ENV` env var to storefront deployment — `development` in local, `production` in prod
- [x] Helm template renders cleanly, validated with `helm template`

### Medusa Backend Image
- [x] Fixed `medusa-config.ts` — added `redisUrl: process.env.REDIS_URL` (was missing, Medusa used in-memory fake)
- [x] Fixed seed script idempotency — Medusa auto-creates a "Default Publishable API Key" on init; old check found it and skipped all seeding. Now checks for our specific "Storefront Publishable Key" title + region existence as fallback
- [x] Seed script creates: region (US/CA/GB), sales channel, tax regions, stock location, fulfillment/shipping, products (T-Shirt + Sweatshirt), inventory levels, publishable API key, admin user

### Medusa Storefront Image
- [x] Fixed cart/auth cookie `secure` flag — `process.env.NODE_ENV === "production"` was inlined as `true` at Next.js build time; changed to `process.env.COOKIE_SECURE === "true"` which evaluates at runtime

### Dashboard (React)
- [x] Installed Tailwind CSS v3 with PostCSS (was imported but never installed)
- [x] Created `postcss.config.js`, replaced `index.css` with Tailwind directives
- [x] Dashboard renders, polls backend, can create/delete stores

### Testing
- [x] Added CORS test to `test_api.py`
- [x] Added no-kubectl-quota test to `test_k8s_service.py`
- [x] All 7 tests passing

### End-to-End Flow (VERIFIED)
- [x] Create store via dashboard → status transitions Provisioning → Ready
- [x] Store URL accessible via `http://<name>-<id>.127.0.0.1.nip.io`
- [x] Storefront loads with seeded products (Medusa T-Shirt, Medusa Sweatshirt)
- [x] Add product to cart → cart persists across page navigation
- [x] Complete checkout (shipping address, shipping method, Manual Payment)
- [x] Order confirmed on storefront ("Thank you! Your order was placed successfully.")
- [x] Order visible in Medusa Admin UI (`/app/orders`) — Order #1, $3,500.00 USD
- [x] Admin UI accessible at `/app` (login: `admin@medusa-test.com` / `supersecret123`)

---

## NOT STARTED — Remaining Work

### P0: Store deletion E2E testing
The delete flow (`DELETE /stores/{id}` → helm uninstall → namespace cleanup) has not been tested end-to-end on a real cluster. Need to verify:
- Helm release is uninstalled
- Namespace and all resources are deleted
- PVCs are cleaned up
- DB record is removed
**Effort:** Small — just needs manual testing via the dashboard

### P0: Multi-store concurrent provisioning
Need to demonstrate that multiple stores can be provisioned and run simultaneously.
- Create 2+ stores and show both are independently functional
- Each in its own namespace with isolated resources
**Effort:** Small — just needs testing, code already supports it

### P1: README.md completion
Current README needs full rewrite to cover:
- Local setup instructions (prerequisites, cluster creation, image building, running backend/dashboard)
- How to create a store and place an order (step-by-step)
- VPS/production-like setup instructions (k3s)
- Architecture overview
**Effort:** Medium

### P1: System design & tradeoffs doc
`design_tradeoffs.md` exists but needs to be finalized covering:
- Architecture choices and why
- Idempotency / failure handling / cleanup approach
- What changes for production (DNS, ingress, storage class, secrets, etc.)
**Effort:** Medium

### P2: Production deployment (k3s / VPS) — Strong differentiator
`values-prod.yaml` exists but has not been tested. Would need:
- k3s cluster setup script (or manual instructions)
- Traefik ingress configuration (or nginx on k3s)
- Real domain setup (instead of nip.io)
- Proper secret management (Kubernetes Secrets instead of `--set`)
- TLS/HTTPS via cert-manager (optional)
**Files:** `values-prod.yaml`, new `setup_prod_cluster.sh`
**Effort:** Large

### P2: Security hardening — Differentiator
- Secrets (JWT_SECRET, COOKIE_SECRET, postgres password) are passed via `--set` in plain text and visible in Helm release metadata → move to Kubernetes Secrets
- CORS on FastAPI orchestrator allows all origins (`*`) → restrict in production
- No RBAC — provisioning component has full cluster access → create ServiceAccount with least-privilege Role
- No NetworkPolicies per store namespace → add deny-by-default + allow intra-namespace
- Containers run as root → add `securityContext` with `runAsNonRoot` where possible
**Files:** `k8s_service.py`, `main.py`, Helm templates
**Effort:** Medium-Large

### P3: Image optimization
Current Docker images are very large (~1.7GB each) because `node_modules` is fully copied. Should:
- Use multi-stage builds (build stage + slim runtime stage)
- Prune dev dependencies
- `.dockerignore` files exist but could be tighter
**Files:** `images/backend/Dockerfile`, `images/storefront/Dockerfile`
**Effort:** Medium

### P3: Observability — Differentiator
- Store-level events or activity log surfaced in the dashboard
- Basic metrics (stores created, provisioning failures, provisioning duration)
- Clear "why it failed" reporting when something breaks
- Currently backend just prints to stdout
**Effort:** Medium

### P4: Abuse prevention — Differentiator
- Rate limiting / quotas (per user or per IP)
- Max stores limit
- Provisioning timeouts (already exists: 600s)
- Audit trail: who created/deleted what and when
**Effort:** Medium

### P4: Upgrades and rollback story
- Document or demonstrate how to upgrade store versions (images/chart values) and roll back safely with Helm
**Effort:** Small — mostly documentation

---

## Architecture Summary (Current State)

```
Browser → Dashboard (localhost:5173)
              ↓ API calls
         FastAPI Backend (localhost:8000)
              ↓ helm install / kubectl
         Kind Cluster (urumi-cluster)
              ↓ per-store namespace
         ┌──────────────────────────────────┐
         │  Nginx Ingress                   │
         │    /api/*   → backend:9000       │
         │    /app/*   → backend:9000       │
         │    /auth/*  → backend:9000       │
         │    /admin/* → backend:9000       │
         │    /health  → backend:9000       │
         │    /*       → storefront:8000    │
         │                                  │
         │  Medusa Backend (9000)           │
         │  Storefront (8000)              │
         │  PostgreSQL (5432) [StatefulSet] │
         │  Redis (6379)                   │
         │  ResourceQuota + LimitRange     │
         └──────────────────────────────────┘
```

### Key Files Changed (This Session)
| File | Change |
|------|--------|
| `images/backend/src/scripts/seed.ts` | Fixed idempotency check (was finding auto-created API key and skipping) |
| `images/backend/medusa-config.ts` | Added `redisUrl: process.env.REDIS_URL` |
| `images/storefront/src/lib/data/cookies.ts` | Changed `secure` flag from `NODE_ENV` (inlined at build) to `COOKIE_SECURE` env var (runtime) |
| `charts/medusa-store/templates/ingress.yaml` | Added `/app`, `/auth`, `/admin`, `/health` routes to backend |
| `charts/medusa-store/templates/backend-deployment.yaml` | Added `__MEDUSA_ADMIN_ADDITIONAL_ALLOWED_HOSTS` env var |
| `charts/medusa-store/templates/storefront-deployment.yaml` | Added `NODE_ENV` and `COOKIE_SECURE` env vars |
| `charts/medusa-store/values.yaml` | Added `storefront.env.NODE_ENV` and `storefront.env.COOKIE_SECURE` defaults |
| `charts/medusa-store/values-local.yaml` | Set `storefront.env.NODE_ENV=development`, `COOKIE_SECURE=false` |
| `charts/medusa-store/values-prod.yaml` | Set `storefront.env.NODE_ENV=production`, `COOKIE_SECURE=true` |
| `backend/main.py` | Monitor loop uses `asyncio.to_thread()` for `check_status` to avoid blocking event loop |
