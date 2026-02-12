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
- [x] Added deletion API tests (DELETE /stores/{id} + 404 for nonexistent)
- [x] All 9 tests passing

### End-to-End Flow (VERIFIED)
- [x] Create store via dashboard → status transitions Provisioning → Ready
- [x] Store URL accessible via `http://<name>-<id>.127.0.0.1.nip.io`
- [x] Storefront loads with seeded products (Medusa T-Shirt, Medusa Sweatshirt)
- [x] Add product to cart → cart persists across page navigation
- [x] Complete checkout (shipping address, shipping method, Manual Payment)
- [x] Order confirmed on storefront ("Thank you! Your order was placed successfully.")
- [x] Order visible in Medusa Admin UI (`/app/orders`) — Order #1, $3,500.00 USD
- [x] Admin UI accessible at `/app` (login: `admin@medusa-test.com` / `supersecret123`)

### Store Deletion (E2E Verified)
- [x] Delete store via dashboard → helm uninstall → namespace deleted → PVCs cleaned → DB record removed
- [x] Concurrent deletion of 3 stores — all cleaned up

### Multi-Store Concurrency (E2E Verified)
- [x] Created 3 stores simultaneously — all reached Ready
- [x] All 3 storefronts independently accessible (200 OK)
- [x] Namespace isolation confirmed per store

### Documentation
- [x] README.md — full rewrite with architecture diagram, step-by-step walkthrough, production deployment, multi-store isolation, project structure
- [x] design_tradeoffs.md — expanded to 10 sections: architecture, polling vs operator, DB-per-store, sync Helm, secret management, nip.io DNS, idempotency/failure handling, cleanup guarantees, horizontal scaling, abuse prevention, production migration table, upgrade/rollback
- [x] recordingInstructions.md — detailed demo video script with section-by-section guidance

### Security Hardening
- [x] Secrets moved to K8s Secret resource (`secret.yaml` template) — JWT_SECRET, COOKIE_SECRET, DB password, DATABASE_URL now referenced via `secretKeyRef` (not visible in `kubectl describe pod`)
- [x] securityContext added to all deployments — `allowPrivilegeEscalation: false`, `capabilities.drop: ALL` on all containers
- [x] Redis: `runAsNonRoot: true`, `readOnlyRootFilesystem: true`, runs as uid 999
- [x] Postgres: capabilities add-back for CHOWN/FOWNER/SETUID/SETGID/DAC_OVERRIDE (required by init script)
- [x] NetworkPolicy template — deny-by-default + allow intra-namespace + allow ingress-nginx + allow DNS (disabled locally, enabled in prod via `networkPolicy.enabled`)
- [x] All security changes validated on live cluster — store provisions to Ready, storefront returns 200

---

## "Ways to Stand Out" — Scorecard

| # | Differentiator | Status | Details |
|---|---|---|---|
| 1 | **Production VPS deployment** | **Not done** | `values-prod.yaml` exists, documented in README + design_tradeoffs.md, but not tested on actual VPS. Needs k3s, real domain, TLS. |
| 2 | **Multi-tenant isolation & guardrails** | **DONE** | ResourceQuota per namespace (CPU/RAM/pods/PVCs). LimitRange (default container limits). Per-pod resource requests/limits. |
| 3 | **Idempotency and recovery** | **DONE** | `helm upgrade --install` idempotent. Duplicate names return existing store. Monitor loop reconciles on restart. 600s timeout auto-fails. Seed script checks specific key title. |
| 4 | **Abuse prevention** | **Partial** | Timeout (600s) ✓, ResourceQuota ✓, idempotent creation ✓. **Missing**: rate limiting, per-user/store quotas, audit logging. |
| 5 | **Observability** | **Not done** | Backend logs to stdout only. No dashboard activity log, no metrics, no structured error reporting. |
| 6 | **Network & security hardening** | **Mostly done** | NetworkPolicies (deny-by-default) ✓, securityContext on all containers ✓, Redis non-root ✓, K8s Secrets ✓, read-only FS on Redis ✓. **Missing**: RBAC (least-privilege Role for provisioning ServiceAccount). |
| 7 | **Scaling plan (implemented)** | **Partial** | HPA template exists (disabled). Concurrent provisioning tested with 3 stores. **Missing**: multiple API instances demo, worker queue. |
| 8 | **Upgrades & rollback** | **Documented** | Covered in design_tradeoffs.md with Helm commands (`helm upgrade`, `helm rollback`, `helm history`). Not demonstrated live. |

---

## Remaining Work — Prioritized

### Quick Wins (< 30 min each, high demo value)

#### Max stores limit
Add `MAX_STORES` check in create endpoint — reject if limit exceeded.
**Files:** `backend/main.py`
**Effort:** ~10 min

#### Structured audit logging
Replace `print()` with Python `logging` module. Log create/delete actions with timestamp, store ID, action type, client IP as JSON.
**Files:** `backend/main.py`
**Effort:** ~20 min

#### Rate limiting
Add `slowapi` middleware to FastAPI — per-IP limits on POST /stores and DELETE /stores/{id}.
**Files:** `backend/main.py`, `backend/requirements.txt`
**Effort:** ~15 min

### Medium Effort (30-60 min)

#### Dashboard activity log
Show recent create/delete events in the dashboard UI. Backend already logs actions — expose via a new GET /events endpoint.
**Files:** `backend/main.py`, `backend/models.py`, `dashboard/src/App.jsx`
**Effort:** ~45 min

### Large Effort (not recommended before submission)

#### Production VPS deployment
Needs actual VPS access, k3s setup, domain, image registry.
**Effort:** 2+ hours

#### Image optimization
Multi-stage Docker builds. Needs image rebuild + reload + retest.
**Effort:** 1+ hour

---

## Architecture Summary

```
Browser → Dashboard (localhost:5173)
              ↓ API calls
         FastAPI Backend (localhost:8000)
              ↓ helm install / kubectl
         Kind Cluster (urumi-cluster)
              ↓ per-store namespace
         ┌──────────────────────────────────┐
         │  Namespace: store-<id>           │
         │                                  │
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
         │  K8s Secret (credentials)       │
         │  NetworkPolicy (prod only)      │
         └──────────────────────────────────┘
```

### Key Files Changed (Session 1)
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

### Key Files Changed (Session 2)
| File | Change |
|------|--------|
| `README.md` | Full rewrite with architecture, walkthrough, production deployment, security |
| `design_tradeoffs.md` | Expanded with idempotency, cleanup, scaling, abuse prevention, prod migration |
| `charts/medusa-store/templates/secret.yaml` | NEW — K8s Secret for JWT/cookie/postgres secrets |
| `charts/medusa-store/templates/networkpolicy.yaml` | NEW — deny-by-default + allow intra-namespace (prod-only) |
| `charts/medusa-store/templates/backend-deployment.yaml` | Added securityContext, switched to secretKeyRef |
| `charts/medusa-store/templates/storefront-deployment.yaml` | Added securityContext |
| `charts/medusa-store/templates/redis-deployment.yaml` | Added securityContext (runAsNonRoot, readOnlyRootFilesystem) |
| `charts/medusa-store/templates/postgres-statefulset.yaml` | Added securityContext, switched to secretKeyRef |
| `charts/medusa-store/values.yaml` | Added `networkPolicy.enabled: false` |
| `charts/medusa-store/values-prod.yaml` | Added `networkPolicy.enabled: true` |
| `backend/tests/test_api.py` | Added deletion and 404 tests (9 total) |
| `recordingInstructions.md` | NEW — demo video script |
